"""Общие операции для графического приложения и диагностики."""

import csv
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess

from patcher.ide.discovery import find_install_root, find_main_js, get_ag_version, resolve_target_path
from patcher.ide.patcher import IDE_RE, is_already_patched, do_patch, do_restore
from patcher.ide.backend import bundle_status, bundled_loader, _loader_transform, transform_backend
from patcher.vscode.discovery import find_gemini_antigravity_binary


def resolve_ide(raw=""):
    target = resolve_target_path(raw) if raw else find_main_js(find_install_root())
    if not target or not Path(target).is_file() or Path(target).name.lower() != "main.js":
        raise ValueError("Antigravity IDE не найдена. Выберите папку установленной IDE.")
    return str(Path(target).resolve())


def inspect_ide(target):
    with open(target, encoding="utf-8", newline="") as stream:
        content = stream.read()
    state = "patched" if is_already_patched(content) else "unpatched" if IDE_RE.search(content) else "unsupported"
    components = {"IDE": state, **bundle_status(target)}
    if any(value in ("unsupported", "missing") for value in components.values()):
        code = 2
    elif all(value == "patched" for value in components.values()):
        code = 0
    else:
        code = 1
    return {"target": target, "version": get_ag_version(target)[0], "components": components, "code": code}


def _process_image(pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buffer))
        return buffer.value if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)) else None
    finally:
        kernel.CloseHandle(handle)


def running_ide_processes(target):
    if os.name != "nt":
        return []
    result = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
        text=True, errors="replace", timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise OSError("Не удалось проверить запущенные процессы Antigravity.")
    app = Path(target).parent.parent if Path(target).parent.name.lower() == "out" else Path(target).parent
    install = app.parent.parent if app.name.lower() == "app" and app.parent.name.lower() == "resources" else app
    paths = {str((install / "Antigravity IDE.exe").resolve()).lower()}
    if bundled_loader(target) is not None:
        binary = find_gemini_antigravity_binary()
        if binary:
            paths.add(str(Path(binary).resolve()).lower())
    names = {"antigravity ide.exe", "agy.exe"}
    running = set()
    for row in csv.reader(result.stdout.splitlines()):
        if not row or row[0].lower() not in names or len(row) < 2:
            continue
        image = _process_image(int(row[1]))
        if image is None or str(Path(image).resolve()).lower() in paths:
            running.add(row[0])
    return sorted(running)


def perform_action(action, target):
    if action == "check":
        return inspect_ide(target)
    processes = running_ide_processes(target)
    if processes:
        raise ValueError("Перед изменением файлов закройте Antigravity IDE и agy: " + ", ".join(processes))
    if action == "patch":
        # Проверяем все новые сигнатуры до изменения основного файла IDE.
        state = inspect_ide(target)
        if state["components"]["IDE"] == "unsupported":
            raise ValueError("Эта сборка IDE пока не поддерживается: шаблон авторизации не найден.")
        loader = bundled_loader(target)
        if loader is not None:
            binary = find_gemini_antigravity_binary()
            if not binary:
                raise ValueError("Backend ещё не скачан. Запустите IDE один раз, закройте её и повторите патч.")
            _loader_transform(loader.read_bytes())
            transform_backend(Path(binary).read_bytes())
        success = do_patch(target, interactive=False)
    elif action == "restore":
        success = do_restore(target, interactive=False)
    else:
        raise ValueError(f"Неизвестное действие: {action}")
    if not success:
        raise ValueError("Операция не завершена. Подробности указаны в журнале ниже.")
    report = inspect_ide(target)
    if action == "patch" and report["code"] != 0:
        raise ValueError("Не все компоненты пропатчены. Проверьте журнал и версии файлов.")
    if action == "restore" and any(state != "unpatched" for state in report["components"].values()):
        raise ValueError("Не все оригиналы восстановлены. Проверьте наличие бэкапов и журнал операции.")
    return report

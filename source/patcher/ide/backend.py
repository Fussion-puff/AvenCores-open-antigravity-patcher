"""Встроенное расширение новых IDE использует отдельный backend ~/.gemini/bin/agy."""

from pathlib import Path
import shutil
import time

from patcher.agy.patcher import ALL_GATES, CLI_GATE_X64
from patcher.manager.patcher import MANAGER_GATE, MANAGER_GATE_X64
from patcher.utils.atomic import atomic_replace, atomic_write_text
from patcher.utils.console import info, ok, err
from patcher.vscode.discovery import find_gemini_antigravity_binary
from patcher.vscode.patcher import _apply_part1, MODERN_MARKER


def bundled_loader(main_js):
    loader = Path(main_js).parent.parent / "extensions" / "agy" / "vscode" / "extension.js"
    return loader if loader.is_file() else None


def transform_backend(data):
    """Два независимых гейта: CLI-экран и hasValidAuth ответа для IDE."""
    state, offset, auth_gate = MANAGER_GATE.resolve(data)
    gates = [(state, offset, auth_gate)]
    # Архитектура уже установлена строгой auth-сигнатурой. Не сканируем сотни
    # мегабайт x64-бинаря ARM-шаблонами с wildcard в начале.
    cli_gates = [(CLI_GATE_X64, "CLI")] if auth_gate is MANAGER_GATE_X64 else ALL_GATES
    for gate, _ in cli_gates:
        for state, offsets, concrete in gate.resolve_all(data):
            gates.extend((state, offset, concrete) for offset in offsets)
    states = {state for state, _, _ in gates}
    status = "patched" if states == {"patched"} else "unpatched" if states == {"unpatched"} else "partial"
    if status == "patched":
        return data, status, []
    changed = bytearray(data)
    for state, offset, gate in gates:
        if state == "unpatched":
            changed[offset:offset + len(gate.fix)] = gate.fix
    return bytes(changed), status, [(offset, gate.desc) for state, offset, gate in gates if state == "unpatched"]


def _loader_transform(data):
    content, state = _apply_part1(data.decode("utf-8"))
    if state == "not-found" or MODERN_MARKER not in content:
        raise ValueError("Bundled extension installer is unsupported; no files changed.")
    return content.encode("utf-8")


def _backup(path, original, suffix, transform, partial=False):
    backup = Path(str(path) + suffix)
    if partial:
        if not backup.is_file() or transform(backup.read_bytes()) != transform(original):
            raise ValueError(f"Original backup missing or from another build: {backup}")
        return
    if backup.exists() and backup.read_bytes() != original:
        archive = Path(str(backup) + "." + time.strftime("%Y%m%d-%H%M%S"))
        counter = 1
        while archive.exists():
            archive = Path(str(backup) + f".{time.time_ns()}.{counter}")
            counter += 1
        shutil.copy2(backup, archive)
    if not backup.exists() or backup.read_bytes() != original:
        shutil.copy2(path, backup)


def bundle_status(main_js):
    loader = bundled_loader(main_js)
    if loader is None:
        return {}
    binary = find_gemini_antigravity_binary()
    statuses = {"bundled installer": "patched" if MODERN_MARKER in loader.read_text(encoding="utf-8") else "unpatched"}
    try:
        statuses["agy backend"] = transform_backend(Path(binary).read_bytes())[1] if binary else "missing"
    except (OSError, LookupError):
        statuses["agy backend"] = "unsupported"
    return statuses


def patch_bundle(main_js):
    loader = bundled_loader(main_js)
    if loader is None:
        return True
    binary = find_gemini_antigravity_binary()
    if not binary:
        err("Bundled backend is not installed. Start IDE once to download it, close IDE, then re-run the patch.")
        return False
    binary = Path(binary)
    try:
        # Все сигнатуры проверяем до первой записи; неизвестные сборки не меняем.
        loader_data = loader.read_bytes()
        new_loader = _loader_transform(loader_data)
        original = binary.read_bytes()
        patched, state, gates = transform_backend(original)
        if state == "patched" and not Path(str(binary) + ".agybak").is_file():
            raise ValueError("Patched backend has no original .agybak; the installer guard requires this backup.")
        if patched != original:
            _backup(binary, original, ".agybak", lambda data: transform_backend(data)[0], partial=state == "partial")
        if new_loader != loader_data:
            _backup(loader, loader_data, ".vscodebak", _loader_transform)
        if patched != original:
            atomic_replace(str(binary), patched)
            for offset, description in gates:
                info(f"Backend: {description} @ 0x{offset:x}")
        if new_loader != loader_data:
            atomic_write_text(str(loader), new_loader.decode("utf-8"))
        ok(f"Bundled backend patched: {binary}")
        ok("Bundled installer keeps the patched backend (including background updates).")
        return True
    except (OSError, LookupError, ValueError) as exc:
        err(f"Bundled backend patch failed: {exc}")
        return False


def restore_bundle(main_js):
    loader = bundled_loader(main_js)
    if loader is None:
        return True
    binary = find_gemini_antigravity_binary()
    try:
        changes = []
        for path, suffix, transform in (
            (Path(binary) if binary else None, ".agybak", lambda data: transform_backend(data)[0]),
            (loader, ".vscodebak", _loader_transform),
        ):
            if path is None:
                continue
            backup = Path(str(path) + suffix)
            if not backup.is_file():
                continue
            current, original = path.read_bytes(), backup.read_bytes()
            if current == original:
                continue
            if transform(original) != current:
                raise ValueError(f"Backup does not match current file: {path}")
            changes.append((path, original))
        for path, original in changes:
            atomic_replace(str(path), original)
            ok(f"Restored: {path}")
        return True
    except (OSError, LookupError, ValueError) as exc:
        err(f"Bundled backend restore failed: {exc}")
        return False

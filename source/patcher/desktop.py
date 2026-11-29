"""Windows GUI: интерфейс Tkinter поверх существующего движка патчера."""

import argparse
import contextlib
import io
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from patcher.constants import VERSION, GITHUB_REPO
from patcher.ide.operations import resolve_ide, inspect_ide, perform_action


RELEASES = f"https://github.com/{GITHUB_REPO}/releases"
STATE_LABELS = {
    "patched": "Патч применён", "unpatched": "Патч не применён",
    "partial": "Применён частично", "unsupported": "Сборка не поддерживается",
    "missing": "Файл не найден",
}


def enable_windows_dpi():
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()


class QueueOutput(io.TextIOBase):
    def __init__(self, events):
        self.events = events

    def write(self, text):
        if text:
            self.events.put(("log", text))
        return len(text)

    def flush(self):
        pass


class PatcherWindow:
    def __init__(self, root, target="", action="check", report_path=None):
        self.root = root
        self.events = queue.Queue()
        self.busy = False
        self.exit_code = 0
        self.report_path = Path(report_path) if report_path else None
        self.last_report = None
        self.log_text = ""
        root.title(f"Open AG Patcher {VERSION}")
        scale = max(1.0, root.winfo_fpixels("1i") / 96)
        root.geometry(f"{round(850 * scale)}x{round(660 * scale)}")
        root.minsize(round(770 * scale), round(600 * scale))
        root.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style(root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure(".", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 20, "bold"))
        style.configure("TButton", padding=(12, 7))
        style.configure("Status.TLabel", font=("Segoe UI", 10, "bold"))
        icon = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "icon.ico"
        if icon.exists():
            try:
                root.iconbitmap(str(icon))
            except tk.TclError:
                pass

        body = ttk.Frame(root, padding=24)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Open AG Patcher", style="Title.TLabel").pack(anchor="w")
        ttk.Label(body, text=f"Версия {VERSION} · Antigravity IDE · Windows x64").pack(anchor="w", pady=(3, 16))
        ttk.Label(body, text="Выберите установленную IDE, затем нажмите «Применить патч».").pack(anchor="w")
        ttk.Label(body, text="Перед применением или откатом закройте IDE и процесс agy.").pack(anchor="w", pady=(3, 14))
        row = ttk.Frame(body)
        row.pack(fill="x")
        self.path = tk.StringVar(value=target)
        self.path_entry = ttk.Entry(row, textvariable=self.path)
        self.path_entry.pack(side="left", fill="x", expand=True)
        self.browse_button = ttk.Button(row, text="Выбрать папку…", command=self.browse)
        self.browse_button.pack(side="right", padx=(8, 0))
        self.version = tk.StringVar(value="Поиск установленной IDE…")
        ttk.Label(body, textvariable=self.version).pack(anchor="w", pady=(8, 12))

        box = ttk.LabelFrame(body, text="Состояние компонентов", padding=12)
        box.pack(fill="x")
        self.components = {}
        for key, title in (("IDE", "Вход в IDE"), ("agy backend", "Встроенный агент"), ("bundled installer", "Сохранение патча агента")):
            line = ttk.Frame(box)
            line.pack(fill="x", pady=3)
            ttk.Label(line, text=title, width=30).pack(side="left")
            value = tk.StringVar(value="Ожидание проверки")
            self.components[key] = value
            ttk.Label(line, textvariable=value, style="Status.TLabel").pack(side="left")

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(16, 10))
        self.buttons = []
        for label, operation in (("Применить патч", "patch"), ("Проверить", "check"), ("Восстановить", "restore")):
            button = ttk.Button(actions, text=label, command=lambda value=operation: self.start(value))
            button.pack(side="left", padx=(0, 8))
            self.buttons.append(button)
        self.progress = ttk.Progressbar(body, mode="indeterminate")
        self.progress.pack(fill="x")
        self.message = tk.StringVar(value="Подготовка…")
        ttk.Label(body, textvariable=self.message, wraplength=round(790 * scale)).pack(anchor="w", pady=(8, 10))

        log_frame = ttk.Frame(body)
        log_frame.pack(fill="both", expand=True)
        self.log = tk.Text(log_frame, height=8, wrap="word", font=("Consolas", 9), state="disabled")
        scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True)
        footer = ttk.Frame(body)
        footer.pack(fill="x", pady=(10, 0))
        ttk.Button(footer, text="Скопировать журнал", command=self.copy_log).pack(side="left")
        self.admin_button = ttk.Button(footer, text="Запустить от администратора", command=self.elevate)
        ttk.Button(footer, text="Релизы на GitHub", command=lambda: webbrowser.open(RELEASES)).pack(side="right")
        if self.report_path:
            root.withdraw()
        root.after(50, self.poll)
        root.after(100, lambda: self.start(action))

    def browse(self):
        chosen = filedialog.askdirectory(parent=self.root, title="Папка Antigravity IDE")
        if chosen:
            self.path.set(chosen)
            self.start("check")

    def append_log(self, text):
        self.log_text += text
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")

    def start(self, action):
        if self.busy:
            return
        self.busy = True
        for widget in self.buttons + [self.browse_button, self.path_entry]:
            widget.configure(state="disabled")
        self.progress.configure(mode="indeterminate", value=0)
        self.progress.start(12)
        self.message.set({"check": "Проверяю файлы…", "patch": "Применяю патч…", "restore": "Восстанавливаю оригиналы…"}[action])
        raw_target = self.path.get()
        self.append_log(f"\n--- {action} ---\n")
        threading.Thread(target=self.work, args=(action, raw_target), daemon=True).start()

    def work(self, action, raw_target):
        output = QueueOutput(self.events)
        report = None
        target = None
        try:
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                target = resolve_ide(raw_target)
                self.events.put(("target", target))
                report = perform_action(action, target)
            result = {"ok": True, "action": action, **report}
        except Exception as exc:
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                if target:
                    try:
                        report = inspect_ide(target)
                    except Exception:
                        pass
            result = {"ok": False, "action": action, "error": str(exc), "code": 2, **(report or {})}
            result["code"] = 2
            output.write(str(exc) + "\n")
        self.events.put(("complete", result))

    def poll(self):
        try:
            while True:
                event, data = self.events.get_nowait()
                if event == "log":
                    self.append_log(data)
                elif event == "target":
                    self.path.set(data)
                elif event == "complete":
                    self.complete(data)
                    if self.report_path:
                        return
        except queue.Empty:
            pass
        self.root.after(60, self.poll)

    def complete(self, result):
        self.last_report = result
        self.busy = False
        self.progress.stop()
        self.progress.configure(mode="determinate", value=0)
        for widget in self.buttons + [self.browse_button, self.path_entry]:
            widget.configure(state="normal")
        self.version.set(f"Antigravity IDE: {result.get('version') or 'версия не определена'}")
        values = result.get("components", {})
        for key, variable in self.components.items():
            state = values.get(key)
            variable.set(STATE_LABELS.get(state, "Компонент отсутствует в этой установке" if values else "Не удалось проверить"))
        if not result["ok"]:
            self.message.set(result.get("error", "Операция не завершена."))
            if any(word in self.log_text.lower() for word in ("permission", "access is denied", "отказано в доступе", "winerror 5")):
                self.admin_button.pack(side="left", padx=(8, 0))
        elif result["action"] == "restore":
            self.message.set("Оригиналы восстановлены. Можно запустить IDE.")
        elif result["code"] == 0:
            self.message.set("Все обнаруженные компоненты пропатчены. Запустите IDE и повторите вход.")
        elif result["code"] == 1:
            self.message.set("Патч ещё не применён ко всем компонентам. Закройте IDE и нажмите «Применить патч».")
        else:
            self.message.set("Обнаружены отсутствующие или неподдерживаемые компоненты. Подробности — в журнале.")
        self.append_log(json.dumps({"version": result.get("version"), "components": values}, ensure_ascii=False) + "\n")
        self.exit_code = 2 if not result["ok"] else result.get("code", 0) if result["action"] == "check" else 0
        if self.report_path:
            self.report_path.write_text(json.dumps({**result, "log": self.log_text, "app_version": VERSION}, ensure_ascii=False, indent=2), encoding="utf-8")
            self.root.destroy()

    def copy_log(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.log_text)

    def elevate(self):
        import ctypes
        target = self.path.get()
        if getattr(sys, "frozen", False):
            executable, args = sys.executable, ["--target", target]
        else:
            executable = sys.executable
            args = [str(Path(__file__).resolve().parents[1] / "gui_main.py"), "--target", target]
        result = ctypes.windll.shell32.ShellExecuteW(None, "runas", executable, subprocess.list2cmdline(args), None, 1)
        if result > 32:
            self.root.destroy()

    def close(self):
        if self.busy:
            if not self.report_path:
                messagebox.showinfo("Операция выполняется", "Дождитесь завершения записи файлов.", parent=self.root)
            return
        self.root.destroy()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Open AG Patcher desktop")
    parser.add_argument("path", nargs="?", help="папка IDE или main.js")
    parser.add_argument("--target", default="")
    parser.add_argument("--report", help="сохранить JSON-отчёт и завершить работу")
    group = parser.add_mutually_exclusive_group()
    for flag in ("check", "patch", "restore"):
        group.add_argument(f"--{flag}-ide", nargs="?", const="", metavar="PATH")
    args = parser.parse_args(argv)
    action = next((value for value in ("check", "patch", "restore") if getattr(args, value + "_ide") is not None), "check")
    target = getattr(args, action + "_ide") or args.target or args.path or ""
    enable_windows_dpi()
    root = tk.Tk()
    window = PatcherWindow(root, target, action, args.report)
    root.mainloop()
    return window.exit_code

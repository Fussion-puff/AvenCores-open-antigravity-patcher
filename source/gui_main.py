"""Точка входа графической сборки Windows."""

import sys


if __name__ == "__main__":
    try:
        from patcher.desktop import main
        sys.exit(main())
    except Exception as exc:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Open AG Patcher", f"Не удалось запустить приложение:\n{exc}")
        root.destroy()
        sys.exit(2)

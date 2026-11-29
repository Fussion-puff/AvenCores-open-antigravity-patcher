"""Проверка готового EXE и обоих сценариев CMD на временной установке."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "source"), str(ROOT / "tests")]
from patcher.constants import VERSION
from patcher.ide.discovery import find_install_root, find_main_js
from patcher.ide.backend import bundled_loader
from patcher.vscode.discovery import find_gemini_antigravity_binary
from test_ide import ORIGINAL
from test_backend import BACKEND, LOADER


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path, default=ROOT / "dist" / "Open_AG_Patcher_Windows.exe")
    parser.add_argument("--real-installation", action="store_true")
    args = parser.parse_args()
    assert args.exe.is_file()
    originals = {"IDE": ORIGINAL.encode(), "backend": BACKEND, "loader": LOADER.encode()}
    actual_files = {}
    if args.real_installation:
        target = Path(find_main_js(find_install_root()))
        binary = Path(find_gemini_antigravity_binary())
        loader = bundled_loader(target)
        actual_files = {target: target.read_bytes(), binary: binary.read_bytes(), loader: loader.read_bytes()}
        originals = {"IDE": Path(str(target) + ".bak").read_bytes(),
                     "backend": Path(str(binary) + ".agybak").read_bytes(),
                     "loader": Path(str(loader) + ".vscodebak").read_bytes()}
    checks = []
    with tempfile.TemporaryDirectory(prefix="ag release проверка ") as temp:
        base = Path(temp)
        install = base / "IDE с пробелами"
        app = install / "resources" / "app"
        target = app / "out" / "main.js"
        loader = app / "extensions" / "agy" / "vscode" / "extension.js"
        home = base / "тестовый профиль"
        binary = home / ".gemini" / "bin" / "agy.exe"
        for path in (target, loader, binary):
            path.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(originals["IDE"])
        loader.write_bytes(originals["loader"])
        binary.write_bytes(originals["backend"])
        (app / "product.json").write_text('{"ideVersion":"2.9.0"}')
        env = os.environ.copy()
        env["USERPROFILE"] = str(home)
        env["APPDATA"] = str(base / "appdata")
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONHOME", None)
        standalone_env = {**env, "PATH": str(Path(os.environ["SystemRoot"]) / "System32")}

        def run(action, expected_exit, expected_state):
            report = base / f"report {len(checks)}.json"
            result = subprocess.run([str(args.exe.resolve()), f"--{action}-ide", str(app), "--report", str(report)],
                cwd=base, env=standalone_env, capture_output=True, timeout=45)
            assert report.exists(), (action, result.returncode, result.stderr)
            data = json.loads(report.read_text(encoding="utf-8"))
            assert result.returncode == expected_exit, data
            assert data["ok"], data
            assert set(data["components"].values()) == {expected_state}, data
            checks.append(f"EXE {action}: {expected_state}; no Python on PATH")

        run("check", 1, "unpatched")
        run("patch", 0, "patched")
        paths = {"IDE": target, "backend": binary, "loader": loader}
        after = {key: path.read_bytes() for key, path in paths.items()}
        stamps = {path: path.stat().st_mtime_ns for path in paths.values()}
        assert len(after["backend"]) == len(originals["backend"])
        run("patch", 0, "patched")
        assert all(path.stat().st_mtime_ns == stamp for path, stamp in stamps.items())
        assert Path(str(binary) + ".agybak").read_bytes() == originals["backend"]
        run("restore", 0, "unpatched")
        assert all(path.read_bytes() == originals[key] for key, path in paths.items())

        # Архивный запуск: отдельная папка, только EXE, CMD, README и LICENSE.
        portable = base / "распакованный архив"
        portable.mkdir()
        archive = ROOT / "dist" / f"Open_AG_Patcher_Windows-{VERSION}-x64.zip"
        with zipfile.ZipFile(archive) as package:
            assert set(package.namelist()) == {"Open_AG_Patcher_Windows.exe", "patch-ide.cmd", "LICENSE", "README.txt"}
            package.extractall(portable)

        def run_launcher(folder, current_env, label):
            report = base / f"launcher report {len(checks)}.json"
            line = f'cmd.exe /d /s /c ""{folder / "patch-ide.cmd"}" --check-ide "{app}" --report "{report}""'
            result = subprocess.run(line, cwd=base, env=current_env, capture_output=True, timeout=30)
            assert result.returncode == 0, result.stderr
            deadline = time.monotonic() + 30
            while not report.exists() and time.monotonic() < deadline:
                time.sleep(.1)
            assert report.exists(), (label, result.stdout, result.stderr)
            data = json.loads(report.read_text(encoding="utf-8"))
            assert data["ok"] and set(data["components"].values()) == {"unpatched"}, data
            checks.append(label)

        run_launcher(portable, standalone_env, "CMD from portable ZIP: no Python; path with spaces and Cyrillic")
        checkout = base / "исходники проекта"
        checkout.mkdir()
        shutil.copy2(ROOT / "patch-ide.cmd", checkout / "patch-ide.cmd")
        shutil.copytree(ROOT / "source", checkout / "source", ignore=shutil.ignore_patterns("__pycache__"))
        run_launcher(checkout, env, "CMD from sources: Python launcher; path with spaces and Cyrillic")
        assert all(path.read_bytes() == data for path, data in actual_files.items()), "Installed files changed during test"
        print(json.dumps({"version": VERSION, "checks": checks, "real_file_copies": args.real_installation,
            "original_sha256": {key: digest(data) for key, data in originals.items()}, "installed_files_unchanged": True}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

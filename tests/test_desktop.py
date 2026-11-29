import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from patcher.ide import operations
from patcher.utils import update
from test_ide import ORIGINAL
from test_backend import LOADER


class DesktopOperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ag gui тест ")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.app = self.base / "resources" / "app"
        self.target = self.app / "out" / "main.js"
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(ORIGINAL.encode())
        (self.app / "product.json").write_text('{"ideVersion":"2.9.0"}')

    def test_check_is_read_only_even_when_ide_is_running(self):
        with patch.object(operations, "running_ide_processes") as running:
            report = operations.perform_action("check", str(self.target))
        running.assert_not_called()
        self.assertEqual(report["code"], 1)
        self.assertEqual(self.target.read_bytes(), ORIGINAL.encode())

    def test_running_selected_ide_blocks_write_before_backup(self):
        with patch.object(operations, "running_ide_processes", return_value=["Antigravity IDE.exe"]):
            with self.assertRaisesRegex(ValueError, "закройте"):
                operations.perform_action("patch", str(self.target))
        self.assertEqual(self.target.read_bytes(), ORIGINAL.encode())
        self.assertFalse(Path(str(self.target) + ".bak").exists())

    def test_restore_does_not_report_success_when_backend_remains_patched(self):
        report = {"target": str(self.target), "version": "2.9.0", "code": 1,
                  "components": {"IDE": "unpatched", "agy backend": "patched"}}
        with patch.object(operations, "running_ide_processes", return_value=[]), patch.object(operations, "do_restore", return_value=True), patch.object(operations, "inspect_ide", return_value=report):
            with self.assertRaisesRegex(ValueError, "Не все оригиналы"):
                operations.perform_action("restore", str(self.target))

    def test_unknown_backend_is_rejected_before_main_js_changes(self):
        loader = self.app / "extensions" / "agy" / "vscode" / "extension.js"
        loader.parent.mkdir(parents=True)
        loader.write_text(LOADER)
        binary = self.base / "agy.exe"
        binary.write_bytes(b"unknown backend")
        with patch.object(operations, "running_ide_processes", return_value=[]), patch.object(operations, "find_gemini_antigravity_binary", return_value=str(binary)):
            with self.assertRaises(LookupError):
                operations.perform_action("patch", str(self.target))
        self.assertEqual(self.target.read_bytes(), ORIGINAL.encode())
        self.assertFalse(Path(str(self.target) + ".bak").exists())

    def test_resolve_folder_with_spaces_and_unicode(self):
        self.assertEqual(operations.resolve_ide(str(self.app)), str(self.target.resolve()))

    def test_resolve_missing_path_does_not_select_another_installation(self):
        with self.assertRaises(ValueError):
            operations.resolve_ide(str(self.base / "missing"))

    @unittest.skipUnless(os.name == "nt", "Windows process paths")
    def test_processes_of_another_installation_do_not_block_selected_target(self):
        listing = '"Antigravity IDE.exe","42","Console","1","1 K"\n'
        result = subprocess.CompletedProcess([], 0, listing, "")
        with patch.object(operations.subprocess, "run", return_value=result), patch.object(operations, "_process_image", return_value=r"C:\Other IDE\Antigravity IDE.exe"):
            self.assertEqual(operations.running_ide_processes(str(self.target)), [])

    def test_source_gui_reports_status_without_touching_files(self):
        report = self.base / "gui report.json"
        env = os.environ.copy()
        env["APPDATA"] = str(self.base / "appdata")
        env["USERPROFILE"] = str(self.base / "home")
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve().parents[1] / "source" / "gui_main.py"),
             "--check-ide", str(self.app), "--report", str(report)],
            env=env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertTrue(data["ok"])
        self.assertEqual(data["components"], {"IDE": "unpatched"})
        self.assertEqual(self.target.read_bytes(), ORIGINAL.encode())


class ReleaseUpdateTests(unittest.TestCase):
    def fetch(self, releases):
        response = io.BytesIO(json.dumps(releases).encode())
        with patch.object(update.urllib.request, "urlopen", return_value=contextlib.closing(response)):
            return update._fetch_latest_release()

    def test_fork_prerelease_is_available_to_update_checker(self):
        url = update.RELEASES_URL + "/tag/v1.4.0"
        result = self.fetch([{"tag_name":"v1.4.0", "html_url":url, "prerelease":True, "draft":False}])
        self.assertEqual(result, ("v1.4.0", url))

    def test_empty_release_list_is_not_a_network_error(self):
        self.assertEqual(self.fetch([]), (update.VERSION, update.RELEASES_URL))

    def test_update_link_outside_fork_is_rejected(self):
        self.assertEqual(self.fetch([{"tag_name":"v99.0.0", "html_url":"https://example.com/"}]), (None, None))


if __name__ == "__main__":
    unittest.main()

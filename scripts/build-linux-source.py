"""Пакет исходников Linux: скрипт запуска, движок, инструкция и лицензия."""

import gzip
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "source"))
from patcher.constants import VERSION


def main():
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    name = f"Open_AG_Patcher_Linux-{VERSION}-x64-source"
    archive = output / f"{name}.tar.gz"
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    timestamp = int(subprocess.check_output(["git", "show", "-s", "--format=%ct", "HEAD"], cwd=ROOT, text=True))
    paths = subprocess.check_output(["git", "ls-files", "-z", "source"], cwd=ROOT).decode("utf-8").split("\0")
    files = {path: (ROOT / path).read_bytes() for path in paths if path}
    files.update({
        "patch-cli.sh": (ROOT / "patch-cli.sh").read_bytes().replace(b"\r\n", b"\n"),
        "README.txt": (ROOT / "docs/LINUX-START.txt").read_bytes(),
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
        "SOURCE-COMMIT.txt": (revision + "\n").encode("ascii"),
    })
    with archive.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=timestamp) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as package:
                for path, data in sorted(files.items()):
                    member = tarfile.TarInfo(f"{name}/{path}")
                    member.size = len(data)
                    member.mode = 0o755 if path == "patch-cli.sh" else 0o644
                    member.mtime = timestamp
                    package.addfile(member, io.BytesIO(data))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (output / "SHA256SUMS-Linux.txt").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(f"{archive.name}: {archive.stat().st_size} bytes, SHA256 {digest}")


if __name__ == "__main__":
    main()

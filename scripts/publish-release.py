"""Публикация проверенных артефактов через Git Credential Manager, без записи токенов."""

import argparse
import hashlib
import json
import mimetypes
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from patcher.constants import GITHUB_REPO, VERSION


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--notes", required=True, type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--publish", action="store_true", help="publish after uploading all files")
    parser.add_argument("--title", help="release title; defaults to the version tag")
    parser.add_argument("--prerelease", action="store_true", help="publish a prerelease instead of a regular release")
    parser.add_argument("assets", nargs="+", type=Path)
    args = parser.parse_args()
    for path in [args.notes, *args.assets]:
        if not path.is_file():
            raise ValueError(f"File not found: {path}")
    owner = GITHUB_REPO.split("/", 1)[0]
    request = f"protocol=https\nhost=github.com\nusername={owner}\n\n"
    result = subprocess.run(["git", "-c", "credential.interactive=false", "credential", "fill"], input=request, text=True, capture_output=True, check=True)
    credential = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    token = credential["password"]
    headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "User-Agent": "OpenAGPatcher-release", "X-GitHub-Api-Version": "2022-11-28"}

    def api(path, data=None, method=None):
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request("https://api.github.com" + path, data=body, headers={**headers, "Content-Type": "application/json"}, method=method)
        with urllib.request.urlopen(req, timeout=60) as response:
            return json.load(response)

    user = api("/user")
    if user["login"].lower() != owner.lower():
        raise ValueError(f"Authenticated as {user['login']}; expected {owner}")
    tag = "v" + VERSION
    prefix = f"/repos/{GITHUB_REPO}/releases"
    try:
        release = api(prefix + "/tags/" + tag)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
        release = api(prefix, {"tag_name": tag, "target_commitish": args.commit,
            "name": args.title or tag, "body": args.notes.read_text(encoding="utf-8"),
            "draft": True, "prerelease": args.prerelease}, "POST")
    if not release["draft"]:
        raise ValueError("Release is already public; refusing to replace published files.")
    upload_url = release["upload_url"].split("{", 1)[0]
    expected = f"https://uploads.github.com/repos/{GITHUB_REPO}/releases/"
    if not upload_url.startswith(expected):
        raise ValueError("Unexpected upload host or repository")
    existing = {asset["name"]: asset for asset in release["assets"]}
    expected_hashes = {}
    for path in args.assets:
        data = path.read_bytes()
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        expected_hashes[path.name] = digest
        if path.name in existing:
            if existing[path.name].get("digest") != digest:
                raise ValueError(f"A different asset already exists: {path.name}")
            continue
        req = urllib.request.Request(upload_url + "?" + urllib.parse.urlencode({"name": path.name}), data=data,
            headers={**headers, "Content-Type": mimetypes.guess_type(path.name)[0] or "application/octet-stream"}, method="POST")
        with urllib.request.urlopen(req, timeout=60) as response:
            asset = json.load(response)
        if asset["size"] != len(data) or asset.get("digest") != digest:
            raise ValueError(f"Uploaded asset verification failed: {path.name}")
        print(f"Uploaded and SHA256 verified: {path.name} ({len(data)} bytes)")
    release = api(prefix + "/" + str(release["id"]))
    uploaded = {asset["name"]: asset.get("digest") for asset in release["assets"]}
    if any(uploaded.get(name) != digest for name, digest in expected_hashes.items()):
        raise ValueError("Release assets do not match the local build")
    if args.publish:
        release = api(prefix + "/" + str(release["id"]), {"draft": False, "prerelease": args.prerelease,
            "name": args.title or tag, "body": args.notes.read_text(encoding="utf-8"),
            "make_latest": "false" if args.prerelease else "true"}, "PATCH")
    print(json.dumps({"url": release["html_url"], "tag": release["tag_name"], "draft": release["draft"], "prerelease": release["prerelease"], "assets": uploaded}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Push this repo to GitHub using the API (no git transport needed).

Usage: python3 scripts/github_sync.py [commit message]
Creates the repo when missing, then commits all `git ls-files` files as one
commit on main. Requires an authenticated `gh` CLI.
"""
import base64
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = "nierainbow/mount-guardian"
DESC = "Cage plugin: watch shared project folders, mirror git metadata locally, self-heal when a mapping drops"


def gh(method, path, payload=None, ok404=False):
    cmd = ["gh", "api", "-X", method, path]
    if payload is not None:
        cmd += ["--input", "-"]
        p = subprocess.run(cmd, input=json.dumps(payload), capture_output=True, text=True)
    else:
        p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        if ok404 and ("404" in p.stderr or "409" in p.stderr):
            return None
        sys.exit(f"gh api {method} {path} failed: {p.stderr[:400]}")
    return json.loads(p.stdout) if p.stdout.strip() else {}


def main():
    message = sys.argv[1] if len(sys.argv) > 1 else "Update mount-guardian"
    files = subprocess.run(["git", "-C", str(ROOT), "ls-files"],
                           capture_output=True, text=True, check=True).stdout.split()

    if gh("GET", f"repos/{REPO}", ok404=True) is None:
        gh("POST", "user/repos", {"name": "mount-guardian", "description": DESC,
                                  "private": False, "auto_init": False})
        print("created repo", REPO)

    ref = gh("GET", f"repos/{REPO}/git/ref/heads/main", ok404=True)
    if ref is None:
        # Git Data API rejects empty repositories; seed main via Contents API first.
        readme = base64.b64encode((ROOT / "README.md").read_bytes()).decode()
        gh("PUT", f"repos/{REPO}/contents/README.md",
           {"message": "Initial commit", "content": readme})
        ref = gh("GET", f"repos/{REPO}/git/ref/heads/main")
    base_sha = ref["object"]["sha"] if ref else None
    parent = [base_sha] if base_sha else []

    entries = []
    for rel in files:
        data = (ROOT / rel).read_bytes()
        blob = gh("POST", f"repos/{REPO}/git/blobs",
                  {"content": base64.b64encode(data).decode(), "encoding": "base64"})
        entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        print("blob", rel)

    tree_payload = {"tree": entries}
    if base_sha:
        tree_payload["base_tree"] = base_sha
    tree = gh("POST", f"repos/{REPO}/git/trees", tree_payload)
    commit = gh("POST", f"repos/{REPO}/git/commits",
                {"message": message, "tree": tree["sha"], "parents": parent})
    if base_sha:
        gh("PATCH", f"repos/{REPO}/git/refs/heads/main", {"sha": commit["sha"]})
    else:
        gh("POST", f"repos/{REPO}/git/refs",
           {"ref": "refs/heads/main", "sha": commit["sha"]})
    print("pushed", REPO, "main @", commit["sha"][:8])


if __name__ == "__main__":
    main()

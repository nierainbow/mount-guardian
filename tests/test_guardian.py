#!/usr/bin/env python3
"""End-to-end checks for mount-guardian using a throwaway project.

Run from anywhere:  python3 tests/test_guardian.py
Exits non-zero when any check fails. Uses only temporary directories.
"""

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("mg", ROOT / "plugin" / "server.py")
mg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mg)

fails = []


def check(label, cond):
    print(("PASS" if cond else "FAIL"), label)
    if not cond:
        fails.append(label)


def main():
    base = Path(tempfile.mkdtemp(prefix="mg-test-"))
    proj_dir = base / "fakeproj"
    proj_dir.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(proj_dir)], check=True)
    (proj_dir / "a.txt").write_text("hello")
    subprocess.run(["git", "-C", str(proj_dir), "add", "."], check=True)
    subprocess.run(["git", "-C", str(proj_dir), "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "init"], check=True)

    cfg = {
        "projects": [{"name": "fakeproj", "path": str(proj_dir)}],
        "extra_projects": [],
        "mirror_dir": base / "mirrors",
        "state_file": base / "status.json",
        "orca_ide": "/nonexistent-catalog-tool",
        "auto_mirror": True,
        "auto_heal": True,
        "use_sudo": False,
        "watch_interval_sec": 300,
    }
    proj = cfg["projects"][0]
    live_table = [(str(proj_dir), "fuse.sshfs", "sshfs")]
    down_table = [("/", "ext4", "/dev/root")]

    discovered = mg.discover_projects(cfg, live_table)
    check("discovers project from live mount", any(p["path"] == str(proj_dir) for p in discovered))

    r = mg.mirror_sync_project(cfg, proj, live_table)
    check("sync while live -> synced", r.get("synced") is True)
    check("mirror dir exists", mg.mirror_path(cfg, proj).is_dir())

    r = mg.heal_project(cfg, proj, live_table)
    check("heal while live -> refused", r.get("healed") is False and "live" in r.get("reason", ""))

    shutil.rmtree(proj_dir / ".git")
    ok, _ = mg.git_ok(str(proj_dir))
    check("git broken after rm", not ok)

    mg.write_state(cfg, mg.collect_status(cfg))
    discovered = mg.discover_projects(cfg, down_table)
    check("learned project remembered while offline", any(p["path"] == str(proj_dir) for p in discovered))

    r = mg.heal_project(cfg, proj, down_table)
    check("heal while down -> healed", r.get("healed") is True)
    ok, _ = mg.git_ok(str(proj_dir))
    check("git resolves after heal", ok)

    rc = subprocess.run(["git", "-C", str(proj_dir), "log", "--oneline"], capture_output=True, text=True)
    check("history intact", "init" in rc.stdout)

    mg.mount_table = lambda: down_table
    st = mg.collect_status(cfg)
    check("status degraded when down+git ok", st["overall"] == "degraded")
    shutil.rmtree(proj_dir / ".git")
    st = mg.collect_status(cfg)
    check("status broken when down+git broken", st["overall"] == "broken")

    req = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    res = mg.answer(cfg, req)
    check("tools/list has 3 tools", len(res["tools"]) == 3)
    reserved = ("cage", "guest", "vm", "virtual machine", "虚拟机", "客机")
    blob = json.dumps(res, ensure_ascii=False).lower()
    check("tool text free of reserved words", not any(w in blob for w in reserved))

    shutil.rmtree(base, ignore_errors=True)
    print("FAILURES:", fails if fails else "none")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""End-to-end checks for mount-guardian using throwaway projects.

Run from anywhere:  python3 tests/test_guardian.py
Exits non-zero when any check fails. Uses only temporary directories.
"""

import importlib.util
import json
import os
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


def make_repo(path: Path) -> None:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    (path / "a.txt").write_text("hello")
    subprocess.run(["git", "-C", str(path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(path), "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "init"], check=True)


def make_cfg(base: Path, projects: list) -> dict:
    return {
        "authorized_projects": projects,
        "mirror_dir": base / "mirrors",
        "restore_dir": base / "restored",
        "state_file": base / "status.json",
        "catalog_cmd": None,
        "auto_mirror": True,
        "auto_heal": True,
        "use_sudo": False,
        "watch_interval_sec": 300,
    }


def live_table(path) -> list:
    # /proc/self/mounts reports canonical targets, so fake tables do too.
    return [(mg.normalized(str(path)), "fuse.sshfs", "sshfs")]


def main():
    base = Path(tempfile.mkdtemp(prefix="mg-test-"))
    down = [("/", "ext4", "/dev/root")]

    # --- identity: same display name, two different paths -------------------
    a = base / "alpha" / "app"
    b = base / "beta" / "app"
    make_repo(a)
    make_repo(b)
    cfg = make_cfg(base, [
        {"name": "app", "path": str(a)},
        {"name": "app", "path": str(b)},
    ])
    proj_a, proj_b = cfg["authorized_projects"]
    r1 = mg.mirror_sync_project(cfg, proj_a, live_table(a))
    r2 = mg.mirror_sync_project(cfg, proj_b, live_table(b))
    check("both repos mirrored", r1.get("synced") is True and r2.get("synced") is True)
    check("same-name repos get distinct mirrors",
          mg.mirror_path(cfg, proj_a) != mg.mirror_path(cfg, proj_b))

    # --- heal refuses a mirror taken from a different folder ----------------
    meta_file = mg.mirror_meta_path(cfg, proj_b)
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    meta["source"] = str(a)  # claim the wrong origin
    meta_file.write_text(json.dumps(meta), encoding="utf-8")
    os.rename(b / ".git", b / ".git.moved")
    r = mg.heal_project(cfg, proj_b, down)
    check("heal refuses mismatched mirror source",
          r.get("healed") is False and "does not match" in r.get("reason", ""))
    os.rename(b / ".git.moved", b / ".git")
    meta["source"] = mg.normalized(str(b))
    meta_file.write_text(json.dumps(meta), encoding="utf-8")

    # --- heal stages before switching and keeps the original ----------------
    os.rename(a / ".git" / "HEAD", a / ".git" / "HEAD.moved")  # break git
    (a / ".git" / "stale-marker").write_text("previous content")
    r = mg.heal_project(cfg, proj_a, down)
    check("heal while down -> healed", r.get("healed") is True)
    check("heal reports source and target",
          r.get("source", "").endswith(".git") and r.get("target", "").endswith(".git"))
    kept = sorted(mg.restore_dir(cfg, proj_a).glob("original-*.git"))
    check("original .git kept outside folder",
          len(kept) == 1 and (kept[0] / "stale-marker").exists() and (kept[0] / "HEAD.moved").exists()
          and not any(a.glob(".git.mg-kept-*")))
    check("restored .git replaces stale one", not (a / ".git" / "stale-marker").exists())
    check("restore marker written", (a / ".git" / mg.MARKER).is_file())
    ok, _ = mg.git_ok(str(a))
    check("git resolves after heal", ok)
    check("release refuses while shared", mg.release_project(cfg, proj_a, live_table(a)).get("released") is False)

    # --- release undoes a restore --------------------------------------------
    r = mg.release_project(cfg, proj_a, down)
    check("release moves restored copy outside folder", r.get("released") is True and str(mg.restore_dir(cfg, proj_a)) in r.get("moved_to", ""))
    check("no .git left after release", not (a / ".git").exists())
    check("release refuses when there is no marker",
          mg.release_project(cfg, proj_b, down).get("released") is False)

    # --- read-only objects survive the copy fallback -------------------------
    objs = [p for p in (b / ".git" / "objects").rglob("*") if p.is_file()]
    check("repo has loose objects to lock", len(objs) > 0)
    obj = objs[0]
    os.chmod(obj, 0o444)
    r = mg.mirror_sync_project(cfg, proj_b, live_table(b))
    check("mirror handles read-only objects", r.get("synced") is True)
    r = mg.mirror_sync_project(cfg, proj_b, live_table(b))  # second round hits rmtree
    check("second mirror round survives read-only objects", r.get("synced") is True)
    os.chmod(obj, 0o644)

    # --- failed atomic switch restores the last known-good mirror -------------
    original_rename = mg.os.rename
    mirror_b = mg.mirror_path(cfg, proj_b)
    def fail_new_switch(src, dst):
        if str(src).endswith(".tmp") and str(dst) == str(mirror_b):
            raise OSError("simulated switch failure")
        return original_rename(src, dst)
    mg.os.rename = fail_new_switch
    try:
        r = mg.mirror_sync_project(cfg, proj_b, live_table(b))
    finally:
        mg.os.rename = original_rename
    check("failed mirror switch reports failure", r.get("synced") is False)
    check("failed mirror switch keeps old mirror", mirror_b.is_dir() and not mirror_b.with_name(mirror_b.name + ".old").exists())

    # --- .git as a file (worktree) is refused, not crashed -------------------
    c = base / "gamma" / "wt"
    subprocess.run(["git", "-C", str(b), "worktree", "add", "-q", str(c)], check=True)
    cfg_c = make_cfg(base, [{"name": "wt", "path": str(c)}])
    r = mg.mirror_sync_project(cfg_c, cfg_c["authorized_projects"][0], live_table(c))
    check("worktree-style .git file refused gracefully",
          r.get("synced") is False and "not supported" in r.get("reason", ""))

    # --- symlinked config path still detects the live mapping ----------------
    sym = base / "link-app"
    sym.symlink_to(b, target_is_directory=True)
    live, why = mg.is_live_mount(str(sym), live_table(b))
    check("symlinked path still live-matches canonical mount", live is True)

    # --- authorization gating -------------------------------------------------
    d = base / "delta" / "proj"
    make_repo(d)
    cfg_watch = make_cfg(base, [])  # nobody authorized; d is only discovered
    mg.mount_table = lambda: live_table(d)
    resp = mg.handle_tool(cfg_watch, "mount_mirror_sync", {"project": "proj"})
    text = resp["content"][0]["text"]
    check("sync refuses unauthorized project", "not authorized" in text)
    resp = mg.handle_tool(cfg_watch, "mount_heal", {"project": "proj"})
    text = resp["content"][0]["text"]
    check("heal refuses unauthorized project", "not authorized" in text)
    cfg_noheal = make_cfg(base, [{"name": "proj", "path": str(d)}])
    cfg_noheal["auto_heal"] = False
    resp = mg.handle_tool(cfg_noheal, "mount_heal", {"project": "proj"})
    text = resp["content"][0]["text"]
    check("heal refuses when healing is disabled", "disabled" in text)
    mg.mount_table = lambda: down  # from here on nothing is live

    # --- bare "fuse" is not treated as a shared mapping -----------------------
    live_fake = [(mg.normalized(str(d)), "fuse", "loopfs")]
    live, why = mg.is_live_mount(str(d), live_fake)
    check("bare fuse fstype not live", live is False)

    # --- catalog not configured degrades gracefully ---------------------------
    st = mg.collect_status(cfg_watch)
    check("catalog reports unconfigured, not error",
          st["catalog"].get("configured") is False and st["catalog"].get("ok") is None)

    # --- status machine --------------------------------------------------------
    r = mg.heal_project(cfg, proj_a, down)
    check("heal again after release", r.get("healed") is True)
    mg.mount_table = lambda: down
    st = mg.collect_status(cfg)
    check("status degraded when down+git ok", st["overall"] == "degraded")
    os.rename(b / ".git", b / ".git.moved")
    st = mg.collect_status(cfg)
    check("status broken when down+git broken", st["overall"] == "broken")
    os.rename(b / ".git.moved", b / ".git")

    # --- protocol robustness ----------------------------------------------------
    res = mg.answer(cfg, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    check("tools/list has 4 tools", len(res["tools"]) == 4)
    reserved = ("cage", "guest", "vm", "virtual machine", "虚拟机", "客机")
    blob = json.dumps(res, ensure_ascii=False).lower()
    check("tool text free of reserved words", not any(w in blob for w in reserved))

    shutil.rmtree(base, ignore_errors=True)
    print("FAILURES:", fails if fails else "none")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

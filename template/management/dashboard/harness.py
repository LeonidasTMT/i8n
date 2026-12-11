#!/usr/bin/env python3
"""Translation Harness — ONE command for agents. No step 1/2/3 rituals.

    python harness.py up        seed if needed + start the server in the background
    python harness.py next      WHAT SHOULD I DO? — one ordered list of allowed next actions
    python harness.py status    is it up? health, line counts, drift state
    python harness.py check     closeout gate (harness_check) + scope option
    python harness.py commit    commit the audit trail (then re-check)
    python harness.py down      stop the server
    python harness.py test      run the test suite

Order is enforced, not remembered: `next` tells the agent the only legal moves;
out-of-order operations (ED before TR, builds on dirty trail, unseeded edits)
are refused loudly by the gates (G4/G6/G7) instead of silently corrupting data.

Everything an agent needs is here; `up` is idempotent (safe to call any time).
Config: harness.config.json (optional; see harness.config.example.json).
Stdlib only.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "harness.config.json"
LOCK = ROOT / "harness.lock"
LOGS = ROOT / "logs"


def _cfg():
    if CONFIG.exists():
        try:
            return json.loads(CONFIG.read_text(encoding="utf-8-sig"))
        except ValueError:
            print(f"WARNING: {CONFIG.name} is not valid JSON — using defaults")
    return {}


def _port():
    return int(_cfg().get("port", 8377))


def _health(timeout=2):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{_port()}/api/health", timeout=timeout) as r:
            return json.load(r)
    except Exception:
        return None


def _lock():
    try:
        return json.loads(LOCK.read_text(encoding="utf-8"))
    except Exception:
        return None


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return code.value == 259
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def cmd_up(_args):
    h = _health()
    if h:
        print(f"already up: http://127.0.0.1:{_port()}  ({h.get('lines')} lines / {h.get('units')} units)")
        return 0
    seeded = (ROOT / "project" / "project.json").exists()
    if not seeded:
        print("no store yet — seeding (one-time)...")
        r = subprocess.run([sys.executable, "-X", "utf8", "app/server.py", "--seed"], cwd=str(ROOT))
        if r.returncode != 0:
            return r.returncode
    LOGS.mkdir(exist_ok=True)
    logf = open(LOGS / "server.log", "a", encoding="utf-8")
    flags = 0
    if os.name == "nt":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([sys.executable, "-X", "utf8", "app/server.py", "--port", str(_port())],
                     cwd=str(ROOT), stdout=logf, stderr=logf, creationflags=flags)
    for _ in range(20):
        time.sleep(0.5)
        h = _health(timeout=1)
        if h:
            print(f"up: http://127.0.0.1:{_port()}  ({h.get('lines')} lines / {h.get('units')} units)")
            return 0
    print("ERROR: server did not answer /api/health within 10s — see logs/server.log")
    return 1


def cmd_down(_args):
    lock = _lock()
    if not lock or not _pid_alive(lock.get("pid")):
        if LOCK.exists():
            LOCK.unlink()
        print("not running")
        return 0
    pid = int(lock["pid"])
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    else:
        os.kill(pid, 15)
    for _ in range(10):
        time.sleep(0.3)
        if not _pid_alive(pid):
            break
    if LOCK.exists() and _pid_alive(( _lock() or {}).get("pid")):
        LOCK.unlink()  # server died without cleanup
    print(f"stopped (pid {pid})")
    return 0


def cmd_next(_args):
    """The anti-skip oracle: prints the ordered list of legal next actions."""
    import harness_check as hc
    steps = []
    if not (ROOT / "project" / "project.json").exists():
        steps.append("python harness.py up        (first run: seeds the store, starts the server)")
        for i, s in enumerate(steps, 1):
            print(f"{i}. {s}")
        return 0
    h = _health()
    if not h:
        steps.append("python harness.py up        (server is down)")
    dirty = hc.check_c1()
    if not dirty["ok"]:
        steps.append("python harness.py commit    (audit trail has uncommitted/untracked changes)")
    if h:
        if h.get("store_inconsistent"):
            steps.append("repair the unit/index mismatch shown at boot, then: harness.py down && up")
        if h.get("interrupted_ops"):
            steps.append(f"inspect {h['interrupted_ops']} interrupted journal op(s): history/transactions/journal.jsonl")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{_port()}/api/lint?status=open", timeout=5) as r:
                lj = json.load(r)
            n = len(lj.get("findings", [])) if isinstance(lj, dict) else len(lj)
            if n:
                steps.append(f"review {n} open lint finding(s): dashboard #/lint (dismiss-with-reason or resolve)")
        except Exception:
            pass
        p = h.get("parity") or {}
        if p.get("available") and p.get("divergent"):
            steps.append(f"parity: {p['divergent']} line(s) diverge from the SoT master — reconcile before release")
    if not steps:
        steps.append("nothing blocking — do the translation work in the dashboard/API (stage order "
                     "is enforced: TR before ED), then: python harness.py check")
    for i, s in enumerate(steps, 1):
        print(f"{i}. {s}")
    return 0


def cmd_status(_args):
    h = _health()
    if not h:
        print("server: DOWN — run: python harness.py up")
        return 1
    print(f"server: UP  http://127.0.0.1:{_port()}")
    print(f"  lines={h.get('lines')} units={h.get('units')} submissions={h.get('submissions')}")
    print(f"  interrupted_ops={h.get('interrupted_ops')} store_inconsistent={h.get('store_inconsistent')}")
    p = h.get("parity") or {}
    if p.get("available"):
        print(f"  parity vs SoT master: checked={p.get('checked')} divergent={p.get('divergent')}")
    else:
        print(f"  parity: unavailable ({p.get('reason', '?')})")
    return 0


def _run_check(extra=None):
    cmd = [sys.executable, "-X", "utf8", str(ROOT / "harness_check.py")] + (extra or [])
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


def cmd_check(args):
    extra = ["--scope", args.scope] if args.scope else []
    return _run_check(extra)


def cmd_commit(args):
    return _run_check(["--commit"] + ([args.m] if getattr(args, "m", None) else []))


def cmd_test(_args):
    return subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "tests/test_harness.py", "-q"],
                          cwd=str(ROOT)).returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("up").set_defaults(fn=cmd_up)
    sub.add_parser("next").set_defaults(fn=cmd_next)
    sub.add_parser("down").set_defaults(fn=cmd_down)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    p = sub.add_parser("check"); p.add_argument("--scope"); p.set_defaults(fn=cmd_check)
    p = sub.add_parser("commit"); p.add_argument("-m", "--m"); p.set_defaults(fn=cmd_commit)
    sub.add_parser("test").set_defaults(fn=cmd_test)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
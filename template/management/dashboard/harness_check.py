#!/usr/bin/env python3
"""Translation Harness closeout gate (G1) + audit-trail auto-commit (S1).

The harness store's only durable copy is git. This tool makes that an
enforced property instead of a ritual:

  C1  audit-trail hygiene — nothing uncommitted/untracked under
      project/, history/, imports/ (inside a git repo)
  C2  every history/submissions/SUB-*.json on disk is tracked in git
  C3  no interrupted journal ops (journal.jsonl started-without-done)
  C4  store integrity — project.json unit keys == files present in units/

Usage:
    python harness_check.py                 # report; exit 0 (pass) / 1 (fail)
    python harness_check.py --commit [-m M] # commit the audit trail, then re-check
    python harness_check.py --scope "work/**,exports/**"   # scoped write contract:
        # after an agent batch, verify NOTHING changed outside the given globs
        # (relative to repo root). Fails listing every out-of-lane path.
    python harness_check.py --json          # machine-readable

Outside a git repo the git checks degrade to warnings (nothing to enforce
against); C3/C4 always run.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AUDIT_DIRS = ("project", "history", "imports")
JOURNAL = ROOT / "history" / "transactions" / "journal.jsonl"
PROJECT_FILE = ROOT / "project" / "project.json"
UNITS_DIR = ROOT / "project" / "units"
SUBMISSIONS_DIR = ROOT / "history" / "submissions"


def _git(args, cwd=ROOT):
    r = subprocess.run(["git"] + args, cwd=str(cwd), capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def in_repo():
    rc, _out, _err = _git(["rev-parse", "--is-inside-work-tree"])
    return rc == 0


def check_c1():
    if not in_repo():
        return {"ok": True, "warn": "not a git repo — hygiene not enforceable"}
    rc, out, _err = _git(["status", "--porcelain", "--", *AUDIT_DIRS])
    lines = [ln for ln in out.splitlines() if ln.strip()]
    return {"ok": not lines, "dirty": lines}


def check_c2():
    if not in_repo() or not SUBMISSIONS_DIR.exists():
        return {"ok": True, "warn": None if in_repo() else "not a git repo"}
    on_disk = {p.name for p in SUBMISSIONS_DIR.glob("SUB-*.json")}
    rc, out, _err = _git(["ls-files", "history/submissions"])
    tracked = {Path(p).name for p in out.splitlines() if p.strip()}
    untracked = sorted(on_disk - tracked)
    return {"ok": not untracked, "untracked_submissions": untracked}


def check_c3():
    if not JOURNAL.exists():
        return {"ok": True, "pending": []}
    pending = {}
    for ln in JOURNAL.read_text(encoding="utf-8-sig").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        op = e.get("op_id")
        if e.get("status") == "started":
            pending[op] = e
        else:
            pending.pop(op, None)
    return {"ok": not pending, "pending": sorted(pending.values(), key=lambda e: e.get("ts", ""))}


def check_c4():
    if not PROJECT_FILE.exists():
        return {"ok": True, "warn": "no store seeded yet"}
    proj = json.loads(PROJECT_FILE.read_text(encoding="utf-8"))
    want = {u.replace(":", "_") + ".json" for u in proj.get("units", {})}
    # unit_filename maps ':' -> '_' (mirror server.unit_filename)
    have = {p.name for p in UNITS_DIR.glob("*.json")} if UNITS_DIR.exists() else set()
    missing, extra = sorted(want - have), sorted(have - want)
    return {"ok": not missing and not extra, "missing": missing, "extra": extra}


def check_scope(patterns):
    """Scoped write contract: within a git repo, every changed path must match one
    of the allowed globs (fnmatch on the repo-relative path; a pattern also covers
    everything under it). Used to verify an agent batch stayed in its lane."""
    if not in_repo():
        return {"ok": True, "warn": "not a git repo — scope not enforceable"}
    from fnmatch import fnmatch as _fm
    rc, out, _err = _git(["status", "porcelain", "--untracked-files=all"])
    outside = []
    for ln in out.splitlines():
        if not ln.strip():
            continue
        p = ln[3:].strip().strip('"')  # porcelain: XY<space>path — keep leading space intact
        if " -> " in p:  # rename: check the new path
            p = p.split(" -> ")[-1].strip().strip('"')
        if any(_fm(p, g) or _fm(p, g.rstrip("/**") + "/**") or _fm(p, g.rstrip("/**") + "/")
               for g in patterns):
            continue
        outside.append(p)
    return {"ok": not outside, "outside_scope": outside, "scope": patterns}


def run_all(scope=None):
    r = {"c1_hygiene": check_c1(), "c2_submissions_tracked": check_c2(),
         "c3_journal": check_c3(), "c4_store_integrity": check_c4()}
    if scope:
        r["scope_write_contract"] = check_scope(scope)
    return r


def do_commit(msg):
    if not in_repo():
        print("not a git repo — nothing to commit")
        return 1
    rc, out, err = _git(["status", "--porcelain", "--", *AUDIT_DIRS])
    if not out.strip():
        print("audit trail already clean — nothing to commit")
        return 0
    _git(["add", "--", *AUDIT_DIRS])
    rc, out, err = _git(["commit", "-m", msg])
    print(out.strip() or err.strip())
    return 0 if rc == 0 else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", action="store_true",
                    help="git add + commit project/, history/, imports/ first")
    ap.add_argument("-m", "--message",
                    default="harness: commit audit trail (submissions/revisions/journal)")
    ap.add_argument("--scope",
                    help="comma-separated globs; every changed path must be inside one "
                         "(scoped write contract — verify an agent batch stayed in its lane)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    rc = 0
    if args.commit:
        rc |= do_commit(args.message)

    scope = [g.strip() for g in args.scope.split(",") if g.strip()] if args.scope else None
    results = run_all(scope)
    ok = all(r["ok"] for r in results.values())
    if args.json:
        print(json.dumps({"ok": ok, "checks": results}, indent=1, ensure_ascii=False))
    else:
        names = {"c1_hygiene": "C1 audit-trail hygiene",
                 "c2_submissions_tracked": "C2 submissions tracked",
                 "c3_journal": "C3 journal no interrupted ops",
                 "c4_store_integrity": "C4 store integrity",
                 "scope_write_contract": "C5 scoped write contract"}
        for k, r in results.items():
            mark = "PASS" if r["ok"] else "FAIL"
            print(f"[{mark}] {names[k]}")
            if not r["ok"]:
                for key in ("dirty", "untracked_submissions", "pending", "missing", "extra",
                            "outside_scope"):
                    v = r.get(key)
                    if v:
                        for item in (v if isinstance(v, list) else [v])[:20]:
                            print("   ", item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)[:160])
            if r.get("warn"):
                print("    (warn:", r["warn"], ")")
        print("HARNESS CHECK", "OK" if ok and rc == 0 else "FAILED")
    return 0 if ok and rc == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
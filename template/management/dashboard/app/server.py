#!/usr/bin/env python3
"""Translation Harness — generic JP→EN project dashboard + record backend.

Design principle: the dashboard presents the work; this backend manages the
records, history and workflow rules. The browser never implements workflow
logic and never reads canonical files directly.

Project-specific paths come from `harness.config.json` next to `app/` (or the
path in env `HARNESS_CONFIG`); defaults follow the i8n workspace template
standard tree, so a freshly created workspace works with no config at all.
See harness/README.md for the config contract and the hardening gates
(preflight, reseed guard, lockfile, mutation gate, closeout check).

Run:
    python app/server.py            # serve on http://127.0.0.1:8377
    python app/server.py --seed     # one-time seed from project registers
    python app/server.py --port 8390

Stdlib only. Single user, loopback-only (no auth by design; binds 127.0.0.1).
"""
import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse, parse_qs

import git_adapter
import lint as lint_engine

# --------------------------------------------------------------------------- paths

APP_DIR = Path(__file__).resolve().parent            # .../management/harness/app
DASH_ROOT = APP_DIR.parent                            # .../management/harness
FRONTEND_DIR = APP_DIR / "frontend"

# ---- config (harness.config.json, or $HARNESS_CONFIG) -----------------------
CONFIG_PATH = Path(os.environ.get("HARNESS_CONFIG") or (DASH_ROOT / "harness.config.json"))
_cfg = {}
if CONFIG_PATH.exists():
    with open(CONFIG_PATH, "r", encoding="utf-8-sig") as _f:
        _cfg = json.load(_f)

_ws = _cfg.get("workspace_root")
WS_ROOT = Path(_ws).resolve() if _ws else DASH_ROOT.parent.parent   # workspace root

def _cp(key, default):
    """Config path value: absolute used as-is, relative resolved against WS_ROOT."""
    p = Path(_cfg.get(key) or default)
    return p if p.is_absolute() else WS_ROOT / p

PROJECT_DIR = DASH_ROOT / "project"
UNITS_DIR = PROJECT_DIR / "units"
HISTORY_DIR = DASH_ROOT / "history"
REVISIONS_DIR = HISTORY_DIR / "revisions"
SUBMISSIONS_DIR = HISTORY_DIR / "submissions"
TRANSACTIONS_DIR = HISTORY_DIR / "transactions"
IMPORTS_DIR = DASH_ROOT / "imports"
INCOMING_DIR = IMPORTS_DIR / "incoming"
PROCESSED_DIR = IMPORTS_DIR / "processed"
REJECTED_DIR = IMPORTS_DIR / "rejected"
EXPORTS_DIR = DASH_ROOT / "exports"
RELEASES_DIR = DASH_ROOT / "releases"

REGISTERS_DIR = _cp("registers_dir", "management/project_registers")
CATALOG_PATH = _cp("catalog_path", "04. translations/catalog/latest/en_catalog.json")
STATE_DIR = _cp("state_dir", "state")
PATCHER_DIR = _cp("patcher_dir", "05. patcher")
ACCEPTANCE_SCRIPT = _cp("acceptance_script", "management/acceptance_tests.py")

PROJECT_FILE = PROJECT_DIR / "project.json"
ISSUES_FILE = PROJECT_DIR / "issues.json"
IMPORTS_META_FILE = IMPORTS_DIR / "imports.json"
LINT_RULES_FILE = PROJECT_DIR / "lint_rules.json"
LINT_FINDINGS_FILE = PROJECT_DIR / "lint_findings.json"
REGISTRIES_FILE = PROJECT_DIR / "registries.json"
EVENTS_LOG = HISTORY_DIR / "events.jsonl"
MANIFESTS_DIR = RELEASES_DIR / "manifests"
TRANSACTIONS_LOG = TRANSACTIONS_DIR / "recent.jsonl"
JOURNAL_LOG = TRANSACTIONS_DIR / "journal.jsonl"
MASTER_TSV = _cp("master_tsv", "04. translations/master/lines.tsv")
DICT_JSON_REF = _cp("dict_json", str(MASTER_TSV.parent / "dict.json"))
SOURCE_REGISTRY_CSV = _cp("source_registry_csv", "02. research/sources/source_registry.csv")
_rd = _cfg.get("research_docs") or {}
RESEARCH_DOCS = {
    "style": _cp("research_style", _rd.get("style", "TRANSLATOR_BIBLE.md")),
    "decisions": _cp("research_decisions", _rd.get("decisions", "LESSONS.md")),
    "structure": _cp("research_structure", _rd.get("structure", "02. research/GAME_STRUCTURE.md")),
    "glossary": _cp("research_glossary", _rd.get("glossary", "04. translations/glossary.md")),
}
PROJECT_META = {
    "name": _cfg.get("project_name", "Translation Project"),
    "game": _cfg.get("game", ""),
    "version": _cfg.get("game_version", ""),
}
# seed heuristics (per-project, config-overridable; defaults = workspace-template layout)
RAW_SUB_BY_SURFACE = dict(_cfg.get("raw_submission_by_surface") or {})
SCENE_ARTIFACT_RE = re.compile(_cfg.get("scene_artifact_regex") or r"/retrans/([^/]+)/")

STAGES = ["RAW", "MTL", "TR", "ED", "QC", "FN"]
PORT_DEFAULT = int(_cfg.get("port", 8377))
HOST = "127.0.0.1"
WATCH_INTERVAL = float(os.environ.get("HARNESS_WATCH_INTERVAL", "2.0"))

for d in (PROJECT_DIR, UNITS_DIR, REVISIONS_DIR, SUBMISSIONS_DIR, TRANSACTIONS_DIR,
          INCOMING_DIR, PROCESSED_DIR, REJECTED_DIR, EXPORTS_DIR, RELEASES_DIR,
          MANIFESTS_DIR):
    d.mkdir(parents=True, exist_ok=True)

LOCK = threading.RLock()

# ---- hardening gates (see harness/README.md) ---------------------------------

STORE_INCONSISTENT = False   # unit-file/index mismatch at boot blocks mutations (G4)
LOCK_FILE = DASH_ROOT / "harness.lock"
DRIFT_GATE = bool(_cfg.get("drift_gate", True))   # G6: dirty audit trail blocks lint/build/export
STAGE_ORDER = bool(_cfg.get("stage_order", True))  # G7: per-line stage order enforced on edits

# Registers required by seed_project(); preflight reports missing ones loudly
# instead of dying in CSV parsing (G2).
REQUIRED_SEED_FILES = (
    "line_register.csv", "file_register.csv", "release_line_register.csv",
    "submission_register.csv", "submission_line_register.csv", "qc_findings_register.csv",
)


def preflight_seed():
    """G2: return list of missing seed-input paths (empty = OK)."""
    return [str(REGISTERS_DIR / n) for n in REQUIRED_SEED_FILES
            if not (REGISTERS_DIR / n).exists()]


def _fallback_raw_sub(subs):
    """Generic RAW submission id when config has no per-surface mapping."""
    raw_ids = sorted(sid for sid, s in (subs or {}).items() if s.get("STAGE") == "RAW")
    return raw_ids[0] if raw_ids else "SUB-RAW-SEED"


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        PROCESS_QUERY_LIMITED = 0x1000
        STILL_ACTIVE = 259
        k = ctypes.windll.kernel32
        h = k.OpenProcess(PROCESS_QUERY_LIMITED, False, pid)
        if not h:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return code.value == STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def acquire_lock(port, force=False):
    """PID lockfile: one server per store (L6/S4). Returns (ok, holder_or_None).
    A stale lock (dead pid) is taken over silently; a live one refuses unless force."""
    if LOCK_FILE.exists():
        try:
            old = json.loads(LOCK_FILE.read_text(encoding="utf-8"))
        except ValueError:
            old = {}
        if not force and _pid_alive(old.get("pid")):
            return False, old
    LOCK_FILE.write_text(json.dumps(
        {"pid": os.getpid(), "port": port, "started": now_iso()}), encoding="utf-8")
    return True, None


def release_lock():
    try:
        if LOCK_FILE.exists():
            LOCK_FILE.unlink()
    except OSError:
        pass


def trail_dirty():
    """G6 drift gate: uncommitted/untracked audit-trail paths = out-of-band state.
    Returns [] when clean OR when drift_gate is off / not a git repo (advisory only)."""
    if not DRIFT_GATE:
        return []
    return git_porcelain([PROJECT_DIR, HISTORY_DIR]) or []


def git_porcelain(paths):
    """`git status --porcelain -- <paths>` lines, or None if not a git repo."""
    try:
        r = subprocess.run(["git", "status", "--porcelain", "--"] + [str(p) for p in paths],
                           cwd=str(DASH_ROOT), capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return None
        return [ln for ln in r.stdout.splitlines() if ln.strip()]
    except (OSError, subprocess.TimeoutExpired):
        return None


def snapshot_store(dest):
    """Copy project/ + history/ into dest (pre-reseed safety snapshot, G3)."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for src in (PROJECT_DIR, HISTORY_DIR):
        if src.exists():
            shutil.copytree(src, dest / src.name, dirs_exist_ok=True)
    return str(dest)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha10(s):
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()[:10]


def norm_text(s):
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s.casefold()


def unit_filename(unit_id):
    """Windows-safe filename for a unit (unit ids contain ':')."""
    return unit_id.replace(":", "_") + ".json"


def unit_revisions_path(unit_id):
    return REVISIONS_DIR / (unit_id.replace(":", "_") + ".jsonl")


def atomic_write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    if path.exists():
        bak = path.with_name(path.name + ".bak")
        try:
            shutil.copy2(str(path), str(bak))
        except OSError:
            pass
    os.replace(tmp, path)


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (json.JSONDecodeError, OSError):
        bak = Path(str(path) + ".bak")
        if bak.exists():
            with open(bak, "r", encoding="utf-8-sig") as f:
                return json.load(f)
        raise


# --------------------------------------------------------------------------- store

def _file_sha256(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return ""


def _scan_interrupted_ops():
    """Journal entries started but never finished (§13.5 recovery detection)."""
    if not JOURNAL_LOG.exists():
        return []
    pending = {}
    with open(JOURNAL_LOG, "r", encoding="utf-8-sig") as f:
        for ln in f:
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
    return sorted(pending.values(), key=lambda e: e.get("ts", ""))[-20:]


class Store:
    def __init__(self):
        self.project = None
        self.units = {}          # unit_id -> {unit_id, surface, name, line_order, lines}
        self.line_index = {}     # line_id -> (unit_id, line)
        self.issues = {"next_issue_no": 1, "issues": {}}
        self.imports = {"next_import_no": 1, "imports": {}}
        self.lint_findings = {"next_finding_no": 1, "findings": {}}
        self.lint_rules = dict(lint_engine.DEFAULT_RULES)
        self.registries = {"next_source_no": 1, "next_extraction_no": 1,
                           "sources": {}, "extractions": {}}
        self.submissions = {}      # submission_id -> record (§3.7)
        self.loaded_hashes = {}    # unit_id -> sha256 at load time (§5.6)
        self.interrupted_ops = []  # journal ops started but never finished (§13.5)
        self._watch_mtimes = {}    # path -> mtime_ns; external-change watcher baseline
        self._last_sync_ns = 0     # bumped whenever the watcher reloads anything

    def load(self):
        if not PROJECT_FILE.exists():
            raise SystemExit(
                "project store not seeded yet — run: python app/server.py --seed")
        self.project = read_json(PROJECT_FILE)
        for unit_id in self.project.get("units", {}):
            data = read_json(UNITS_DIR / unit_filename(unit_id))
            if data is None:
                raise SystemExit(f"missing unit file for {unit_id}")
            self.units[unit_id] = data
            for lid, line in data["lines"].items():
                self.line_index[lid] = (unit_id, line)
        self.issues = read_json(ISSUES_FILE, {"next_issue_no": 1, "issues": {}})
        self.imports = read_json(IMPORTS_META_FILE, {"next_import_no": 1, "imports": {}})
        if LINT_RULES_FILE.exists():
            loaded = read_json(LINT_RULES_FILE, {})
            self.lint_rules = {**lint_engine.DEFAULT_RULES, **loaded}
            # forward-compatible: new rules arrive enabled-by-default unless the
            # file explicitly disabled them (old files lack the key entirely)
            merged_checks = {
                **lint_engine.DEFAULT_RULES.get("checks", {}),
                **loaded.get("checks", {})}
            self.lint_rules["checks"] = merged_checks
            if loaded.get("checks") != merged_checks or \
                    set(loaded.keys()) != set(self.lint_rules.keys()):
                atomic_write_json(LINT_RULES_FILE, self.lint_rules)
        else:
            atomic_write_json(LINT_RULES_FILE, self.lint_rules)
        self.lint_findings = read_json(LINT_FINDINGS_FILE,
                                       {"next_finding_no": 1, "findings": {}})
        self.registries = read_json(REGISTRIES_FILE, None)
        if self.registries is None:
            self._seed_registries()
        for p in SUBMISSIONS_DIR.glob("*.json"):
            try:
                rec = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(rec, dict) and rec.get("submission_id"):
                    self.submissions[rec["submission_id"]] = rec
            except (OSError, ValueError):
                pass
        for unit_id in self.units:
            p = UNITS_DIR / unit_filename(unit_id)
            if p.exists():
                self.loaded_hashes[unit_id] = _file_sha256(p)
        self.interrupted_ops = _scan_interrupted_ops()
        return self

    def _seed_registries(self):
        """One-time registry seed from 02. research CSVs (idempotent)."""
        reg = {"next_source_no": 1, "next_extraction_no": 1,
               "sources": {}, "extractions": {}}
        csv_path = SOURCE_REGISTRY_CSV
        if csv_path.exists():
            import csv as _csv
            with open(csv_path, encoding="utf-8-sig", newline="") as f:
                for r in _csv.DictReader(f):
                    sid = (r.get("SOURCE_ID") or "").strip()
                    if not sid:
                        continue
                    reg["sources"][sid] = {
                        "source_id": sid,
                        "filename": r.get("relpath", ""),
                        "size_bytes": int(r.get("size_bytes") or 0),
                        "sha256": r.get("sha256", ""),
                        "source_type": (r.get("relpath") or "").rsplit(".", 1)[-1],
                        "game_version": (self.project or {}).get("version", ""),
                        "registered_at": now_iso(),
                        "notes": "seeded from 02. research/sources/source_registry.csv",
                    }
                    no = int(re.sub(r"\D", "", sid) or 0)
                    reg["next_source_no"] = max(reg["next_source_no"], no + 1)
        self.registries = reg
        atomic_write_json(REGISTRIES_FILE, reg)

    def save_lint_findings(self):
        atomic_write_json(LINT_FINDINGS_FILE, self.lint_findings)

    def save_registries(self):
        atomic_write_json(REGISTRIES_FILE, self.registries)

    # ------------------------------------------------ external-change watcher (§5.6 live)

    def _watched_all(self):
        """(path, kind, ref) for every file the external-change watcher follows."""
        paths = [(PROJECT_FILE, "project", None)]
        if self.project:
            for uid in self.project.get("units", {}):
                paths.append((UNITS_DIR / unit_filename(uid), "unit", uid))
        paths += [(ISSUES_FILE, "issues", None),
                 (IMPORTS_META_FILE, "imports", None),
                 (LINT_FINDINGS_FILE, "lint_findings", None),
                 (REGISTRIES_FILE, "registries", None)]
        if SUBMISSIONS_DIR.exists():
            for p in sorted(SUBMISSIONS_DIR.glob("*.json")):
                paths.append((p, "submission", None))
        return paths

    def scan_external_changes(self):
        """One external-change watcher pass (§5.6 live). Caller holds LOCK.

        Compares disk to in-memory state and hot-reloads whatever changed, so
        ledger data written elsewhere (other agent, user, tooling) shows up
        without a server restart. First sight of a path is a silent baseline,
        except files the store does not hold yet (new submissions, new units
        listed by project.json, newly-created collection files), which load.
        Returns [{kind, unit_id}] for what was reloaded (empty = nothing).
        """
        changes = []
        for path, kind, ref in self._watched_all():
            key = str(path)
            try:
                st = path.stat()
            except OSError:
                if key in self._watch_mtimes and kind == "unit":
                    self.emit_event("STORE_EXTERNAL_MISSING", actor="watcher",
                                     unit_id=ref, details={"path": key})
                    changes.append({"kind": "unit_missing", "unit_id": ref})
                continue
            prev = self._watch_mtimes.get(key)
            if prev == st.st_mtime_ns:
                continue
            self._watch_mtimes[key] = st.st_mtime_ns
            if prev is None:
                if kind == "submission":
                    rec = read_json(path, None)
                    if isinstance(rec, dict) and rec.get("submission_id") \
                            and rec["submission_id"] not in self.submissions:
                        self.submissions[rec["submission_id"]] = rec
                        changes.append({"kind": "submissions_reloaded",
                                        "unit_id": rec["submission_id"]})
                elif kind == "unit" and ref not in self.units \
                        and self.project and ref in self.project.get("units", {}):
                    chg = self._apply_external_change(path, kind, ref)
                    if chg:
                        changes.append(chg)
                elif kind in ("issues", "imports", "lint_findings", "registries"):
                    chg = self._apply_external_change(path, kind, ref)
                    if chg:
                        changes.append(chg)
                continue
            chg = self._apply_external_change(path, kind, ref)
            if chg:
                changes.append(chg)
        if changes:
            self._last_sync_ns = time.time_ns()
        return changes

    def _apply_external_change(self, path, kind, ref):
        """Hot-reload one changed file into memory. Returns change dict or None.
        Memory is the reference: disk content equal to memory = silent no-op
        (covers our own writes and touched-but-identical files)."""
        if kind == "unit":
            try:
                data = read_json(path, None)
            except Exception:
                data = None
            if not isinstance(data, dict) or "lines" not in data:
                self.emit_event("STORE_EXTERNAL_INVALID", actor="watcher",
                                unit_id=ref, details={"path": str(path)})
                return {"kind": "unit_invalid", "unit_id": ref}
            if data == self.units.get(ref):
                return None
            for lid in [l for l, (u, _) in self.line_index.items() if u == ref]:
                del self.line_index[lid]
            self.units[ref] = data
            for lid, line in data["lines"].items():
                self.line_index[lid] = (ref, line)
            self.loaded_hashes[ref] = _file_sha256(path)
            self.emit_event("STORE_EXTERNAL_RELOAD", actor="watcher",
                           unit_id=ref, details={"lines": len(data["lines"])})
            return {"kind": "unit_reloaded", "unit_id": ref}
        if kind == "submission":
            subs = {}
            for p in SUBMISSIONS_DIR.glob("*.json"):
                rec = read_json(p, None)
                if isinstance(rec, dict) and rec.get("submission_id"):
                    subs[rec["submission_id"]] = rec
            if subs == self.submissions:
                return None
            self.submissions = subs
            self.emit_event("STORE_EXTERNAL_RELOAD", actor="watcher",
                           details={"submissions": len(subs)})
            return {"kind": "submissions_reloaded", "unit_id": None}
        if kind == "project":
            try:
                data = read_json(path, None)
            except Exception:
                data = None
            if not isinstance(data, dict):
                self.emit_event("STORE_EXTERNAL_INVALID", actor="watcher",
                                details={"path": str(path)})
                return {"kind": "project_invalid", "unit_id": None}
            if data == self.project:
                return None
            added = []
            for uid in data.get("units", {}):
                if uid not in self.units:
                    up = UNITS_DIR / unit_filename(uid)
                    udata = read_json(up, None)
                    if isinstance(udata, dict) and "lines" in udata:
                        self.units[uid] = udata
                        for lid, line in udata["lines"].items():
                            self.line_index[lid] = (uid, line)
                        self.loaded_hashes[uid] = _file_sha256(up)
                        added.append(uid)
            self.project = data
            self.emit_event("STORE_EXTERNAL_RELOAD", actor="watcher",
                           details={"project_units_added": added})
            return {"kind": "project_reloaded", "unit_id": None}
        attr, default = {"issues": ("issues", {"next_issue_no": 1, "issues": {}}),
                         "imports": ("imports",
                                      {"next_import_no": 1, "imports": {}}),
                         "lint_findings": ("lint_findings",
                                            {"next_finding_no": 1,
                                             "findings": {}}),
                         "registries": ("registries", None)}[kind]
        try:
            data = read_json(path, default)
        except Exception:
            self.emit_event("STORE_EXTERNAL_INVALID", actor="watcher",
                            details={"path": str(path)})
            return {"kind": kind + "_invalid", "unit_id": None}
        if data is None or data == getattr(self, attr):
            return None
        setattr(self, attr, data)
        self.emit_event("STORE_EXTERNAL_RELOAD", actor="watcher",
                        details={attr: True})
        return {"kind": kind + "_reloaded", "unit_id": None}

    def state_revision(self):
        """Freshness token for /api/health polling: max mtime_ns across watched
        files, plus the last watcher sync. Any ledger write — ours or external —
        bumps it, so clients detect changes with one cheap GET."""
        top = self._last_sync_ns
        for path, _, _ in self._watched_all():
            try:
                top = max(top, path.stat().st_mtime_ns)
            except OSError:
                pass
        return top

    def emit_event(self, event_type, actor="", line_id=None, unit_id=None, details=None):
        """Append-only workflow event (§4.6). Never fails the caller."""
        try:
            evt = {"event_id": "EVT-" + uuid.uuid4().hex[:8].upper(),
                   "event_type": event_type, "actor": actor, "ts": now_iso(),
                   "line_id": line_id, "unit_id": unit_id,
                   "details": details or {}}
            with open(EVENTS_LOG, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(evt, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def recent_events(self, limit=50):
        if not EVENTS_LOG.exists():
            return []
        out = []
        with open(EVENTS_LOG, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out[-limit:]

    def save_unit(self, unit_id):
        atomic_write_json(UNITS_DIR / unit_filename(unit_id), self.units[unit_id])

    def save_issues(self):
        atomic_write_json(ISSUES_FILE, self.issues)

    def save_imports(self):
        atomic_write_json(IMPORTS_META_FILE, self.imports)

    def append_revision(self, unit_id, entry):
        path = unit_revisions_path(unit_id)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def record_transaction(self, tx):
        tx["tx_id"] = "TX-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
        tx["ts"] = now_iso()
        with open(TRANSACTIONS_LOG, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(tx, ensure_ascii=False) + "\n")
        return tx["tx_id"]

    def journal_begin(self, op_id, kind, details=None):
        with open(JOURNAL_LOG, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"op_id": op_id, "ts": now_iso(), "kind": kind,
                                "status": "started", "details": details or {}},
                               ensure_ascii=False) + "\n")

    def journal_done(self, op_id, kind, ok=True, extra=None):
        with open(JOURNAL_LOG, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"op_id": op_id, "ts": now_iso(), "kind": kind,
                                "status": "done" if ok else "error",
                                "extra": extra or {}}, ensure_ascii=False) + "\n")

    def recent_transactions(self, limit=15):
        if not TRANSACTIONS_LOG.exists():
            return []
        out = []
        with open(TRANSACTIONS_LOG, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out[-limit:]


STORE = None  # set on start/seed

# --------------------------------------------------------------------------- workflow

def derived_state(line):
    """Derive the actionable workflow state of a line from its record.

    Returns (category, detail). Categories:
      final, awaiting_translation, awaiting_edit, awaiting_qc,
      needs_revision, out_of_scope, empty
    """
    if not (line.get("raw") or "").strip():
        return "empty", ""
    open_f = len(line.get("qc", {}).get("open_findings", []))
    stale = line.get("stale", [])
    if stale or open_f:
        why = []
        if stale:
            why.append("stale:" + "+".join(stale))
        if open_f:
            why.append(f"{open_f} open finding(s)")
        return "needs_revision", "; ".join(why)
    rel = line.get("release_status", "")
    tr_done = line["stages"]["TR"] in ("done", "scene")
    has_tr = bool((line.get("tr") or "").strip())
    has_ed = bool((line.get("ed") or "").strip())
    if rel == "included":
        # an edited final (ed) implies the translation exists and was edited,
        # so it satisfies both the TR and ED gates
        if not (has_tr or has_ed or tr_done):
            return "awaiting_translation", "no TR/ED value recorded"
        if not has_ed:
            return "awaiting_edit", "TR present, no edited final yet"
        qc = line.get("qc", {}).get("state", "none")
        if qc in ("pending", "stale"):
            return "awaiting_qc", f"QC {qc}"
        return "final", ""
    return "out_of_scope", rel or "no release status"


ATTENTION_ORDER = ["needs_revision", "awaiting_translation", "awaiting_edit", "awaiting_qc"]

# --------------------------------------------------------------------------- submissions (§3.7) + roles (§14)

ROLE_FIELDS = {"raw": ("intake",), "mtl": ("translator",),
               "tr": ("translator",), "ed": ("editor",)}


def role_for(store, actor):
    """Actor role from project.json['roles']; unknown actors default to owner."""
    roles = (store.project or {}).get("roles") or {}
    return roles.get(actor) or "owner"


def _check_field_roles(store, actor, fields):
    r = role_for(store, actor)
    if r == "owner":
        return None
    bad = [f for f in ("raw", "mtl", "tr", "ed")
           if f in fields and fields[f] is not None and r not in ROLE_FIELDS.get(f, ())]
    if not bad:
        return None
    return {"status": "forbidden", "role": r, "fields": bad,
            "required_roles": sorted({x for f in bad for x in ROLE_FIELDS[f]}),
            "line_id": None}


def _next_sub_no(family):
    pat = re.compile(rf"^SUB-{re.escape(family)}-(\d+)$")
    mx = 0
    for p in SUBMISSIONS_DIR.glob("*.json"):
        m = pat.match(p.stem)
        if m:
            mx = max(mx, int(m.group(1)))
    return mx + 1


def _git_head_short():
    try:
        c = git_adapter.get_current_commit()
        return (c or {}).get("sha", "")[:12]
    except Exception:
        return ""


def create_submission(store, stage, actor, note="", family="H", status="accepted",
                      validation_status="accepted", based_on=None, persist=True):
    """Create a submission record (§3.7). Returns the record (submission_id in it)."""
    no = _next_sub_no(family)
    sid = f"SUB-{family}-{no:04d}" if family == "H" else f"SUB-{family}-{no:03d}"
    rec = {
        "submission_id": sid,
        "stage": stage,
        "actor": actor,
        "ts": now_iso(),
        "source_revision": _git_head_short(),
        "affected_lines": [],
        "line_effects": {},
        "artifact_ref": "",
        "validation_status": validation_status,
        "workflow_effects": [],
        "note": note,
        "status": status,
    }
    if based_on:
        rec["based_on"] = based_on
    store.submissions[sid] = rec
    if persist:
        _submission_persist(store, sid)
    return rec


def _submission_persist(store, sid):
    rec = store.submissions.get(sid)
    if not rec:
        return
    atomic_write_json(SUBMISSIONS_DIR / f"{sid}.json", rec)
    store.emit_event("SUBMISSION_CREATED", actor=rec["actor"],
                     details={"submission": sid, "stage": rec["stage"]})


def _submission_add_line(store, sid, line_id, ok=True, effects=None):
    rec = store.submissions.get(sid)
    if not rec:
        return
    if line_id and line_id not in rec["affected_lines"]:
        rec["affected_lines"].append(line_id)
    if effects:
        rec["line_effects"][str(line_id)] = list(effects)
    _submission_persist(store, sid)


def verify_store(store):
    """Detect external changes to unit files since load (§5.6)."""
    out = {"ok": True, "checked_at": now_iso(), "units": []}
    for uid in store.units:
        p = UNITS_DIR / unit_filename(uid)
        if not p.exists():
            out["units"].append({"unit_id": uid, "status": "missing"})
            out["ok"] = False
            continue
        h = _file_sha256(p)
        st = "ok" if h == store.loaded_hashes.get(uid) else "changed_on_disk"
        if st != "ok":
            out["ok"] = False
        out["units"].append({"unit_id": uid, "status": st})
    return out


def _apply_changes_to_line(line, changes, meta_only, actor, note, ts, line_id):
    """Mutate one line record in place (pure w.r.t. the store).

    Returns (effects, revisions). Shared by apply_line_change (commit) and
    preview_line_change (dry-run on a deep copy), so both always agree.
    """
    effects, revisions = [], []
    sub_ref = note  # free-form reference (e.g. SUB-DASH-001) carried in history
    for field in ("raw", "mtl", "tr", "ed"):
        if field not in changes:
            continue
        line["rev"] += 1
        line[field] = changes[field]
        rev_no = line["rev"]
        revisions.append({
            "ts": ts, "actor": actor, "stage": field.upper(), "field": field,
            "value": changes[field], "sha10": sha10(changes[field]),
            "rev": rev_no, "submission_id": sub_ref, "note": note,
            "line_id": line_id,
        })
        if field == "raw":
            line["stages"]["RAW"] = "done"
            line["stale"] = ["TR", "ED", "QC", "FN"]
            effects.append("RAW changed → TR/ED/QC/FN require reassessment")
        elif field == "mtl":
            line["stages"]["MTL"] = "done"
            effects.append("MTL baseline updated (reference only; no downstream invalidation)")
        elif field == "tr":
            line["stages"]["TR"] = "done"
            if (line.get("ed") or "").strip():
                line["stale"] = ["ED", "QC"]
                line["ed_reviewed_tr_rev"] = None
                effects.append("TR changed → ED requires reconciliation; QC review stale")
            else:
                line["stale"] = []
                effects.append("TR recorded (no downstream values yet)")
        elif field == "ed":
            line["stages"]["ED"] = "done"
            if line.get("qc", {}).get("state") in ("passed",):
                line["stale"] = ["QC", "FN"]
                effects.append("ED changed → previous QC approval no longer applies to this revision; re-QC required")
            else:
                line["stale"] = ["QC"] if line["stages"]["QC"] in ("passed", "attention") else []
                effects.append("ED changed → QC review required")
            line["qc"]["state"] = "pending"
    for k, v in meta_only.items():
        line[k] = v
        effects.append(f"metadata-only update: {k} (no revision, no invalidation)")
    if changes:
        # clear stale flags for stages that now have fresh values
        still_stale = []
        for s in line.get("stale", []):
            if s == "TR" and "tr" in changes:
                continue
            if s == "ED" and "ed" in changes:
                continue
            still_stale.append(s)
        line["stale"] = still_stale
    line["updated_at"] = ts
    return effects, revisions


def apply_line_change(store, line_id, fields, actor, note="", base_rev=None,
                      force=False, submission_id=None):
    """Apply a field change to one line through the workflow engine.

    fields: dict with any of raw/mtl/tr/ed (values), speaker/note (metadata only).
    Returns result dict; never raises for conflict/noop cases.
    Creates a submission record (§3.7) unless submission_id is given (bulk/import
    callers own the parent submission).
    """
    hit = store.line_index.get(line_id)
    if not hit:
        return {"status": "not_found", "line_id": line_id}
    unit_id, line = hit
    forbidden = _check_field_roles(store, actor, fields)
    if forbidden:
        forbidden["line_id"] = line_id
        return forbidden
    changes = {}
    for k in ("raw", "mtl", "tr", "ed"):
        if k in fields and fields[k] is not None:
            newv = fields[k]
            if newv != (line.get(k) or ""):
                changes[k] = newv
    meta_only = {}
    for k in ("speaker",):
        if k in fields and fields[k] is not None and fields[k] != (line.get(k) or ""):
            meta_only[k] = fields[k]

    forced = False
    if base_rev is not None and base_rev != line["rev"]:
        if not force:
            stage_bits = "+".join(f.upper() for f in ("raw", "mtl", "tr", "ed")
                                  if fields.get(f) is not None) or "N/A"
            if submission_id:
                _submission_add_line(store, submission_id, line_id, ok=False,
                                     effects=["rejected: base revision conflict"])
                sub_id = submission_id
            else:
                sub = create_submission(store, stage=stage_bits, actor=actor,
                                        note=note, status="rejected",
                                        validation_status="base_rev_conflict")
                _submission_add_line(store, sub["submission_id"], line_id, ok=False,
                                     effects=["rejected: base revision conflict"])
                sub_id = sub["submission_id"]
            return {"status": "conflict", "line_id": line_id,
                    "expected_base_rev": line["rev"], "submitted_base_rev": base_rev,
                    "submission_id": sub_id}
        forced = True  # explicit override: proceeds, but is recorded below

    if not changes and not meta_only:
        return {"status": "noop", "line_id": line_id, "rev": line["rev"],
                "effects": ["no-op: submitted values identical; no revision created"]}

    # G7 stage-order gate: ED before TR breaks the RAW→MTL→TR→ED provenance chain.
    # Refused loudly (and recorded as a rejected submission) so a skipped step can
    # never silently corrupt the line. Config: stage_order=false disables.
    if STAGE_ORDER and "ed" in changes \
            and not (line.get("tr") or "").strip() and not (line.get("ed") or "").strip():
        msg = ("stage order (G7): ED requires a TR value on this line — translate first, "
               "then edit; out-of-order edits break the RAW→MTL→TR→ED chain")
        if submission_id:
            _submission_add_line(store, submission_id, line_id, ok=False,
                                 effects=["rejected: " + msg])
            return {"status": "rejected", "line_id": line_id, "error": msg}
        sub = create_submission(store, stage="ED", actor=actor, note=note,
                                status="rejected", validation_status="stage_order")
        _submission_add_line(store, sub["submission_id"], line_id, ok=False,
                             effects=["rejected: " + msg])
        return {"status": "rejected", "line_id": line_id, "error": msg,
                "submission_id": sub["submission_id"]}

    unit = store.units[unit_id]
    rev_before = line["rev"]
    ts = now_iso()
    op_id = "OP-" + uuid.uuid4().hex[:8].upper()
    store.journal_begin(op_id, "line_change",
                        {"line_id": line_id, "fields": list(changes),
                         "forced": forced,
                         "base_rev_mismatch": [base_rev, rev_before] if forced else None})
    effects, revisions = _apply_changes_to_line(line, changes, meta_only,
                                                 actor, note, ts, line_id)
    if forced:
        effects.insert(0, f"FORCED override: submitted base_rev {base_rev} != "
                          f"current rev {rev_before}; explicit force by {actor}")

    for r in revisions:
        store.append_revision(unit_id, r)
    lint_run(store, scope="line", line_id=line_id)  # §10.6: lint after accepted change
    stage_str = "+".join(f.upper() for f in ("raw", "mtl", "tr", "ed") if f in changes) or "META"
    if submission_id:
        sub_id = submission_id
    else:
        sub_id = create_submission(store, stage=stage_str, actor=actor, note=note,
                                   status="accepted", validation_status="accepted")["submission_id"]
    _submission_add_line(store, sub_id, line_id, ok=True, effects=effects)
    store.emit_event("LINE_CHANGED", actor=actor, line_id=line_id, unit_id=unit_id,
                     details={"changes": list(changes), "effects": effects,
                              "submission_ref": sub_id})
    store.save_unit(unit_id)
    store.journal_done(op_id, "line_change", True, {"submission": sub_id})
    return {"status": "applied", "line_id": line_id, "rev_before": rev_before,
            "rev_after": line["rev"], "changes": list(changes), "effects": effects,
            "submission_id": sub_id}


def preview_line_change(store, line_id, fields, base_rev=None):
    """Dry-run (§15.3): compute the exact change plan without mutating anything.

    Runs the same engine function as apply_line_change on a deep copy, so the
    reported effects/rev_after are exactly what a commit would produce.
    """
    hit = store.line_index.get(line_id)
    if not hit:
        return {"status": "not_found", "line_id": line_id}
    unit_id, line = hit
    changes = {}
    for k in ("raw", "mtl", "tr", "ed"):
        if k in fields and fields[k] is not None:
            newv = fields[k]
            if newv != (line.get(k) or ""):
                changes[k] = newv
    meta_only = {}
    for k in ("speaker",):
        if k in fields and fields[k] is not None and fields[k] != (line.get(k) or ""):
            meta_only[k] = fields[k]
    if base_rev is not None and base_rev != line["rev"]:
        return {"status": "conflict", "line_id": line_id,
                "expected_base_rev": line["rev"], "submitted_base_rev": base_rev}
    if not changes and not meta_only:
        return {"status": "noop", "line_id": line_id, "rev": line["rev"],
                "effects": ["no-op: submitted values identical"]}
    sim = copy.deepcopy(line)
    effects, revisions = _apply_changes_to_line(sim, changes, meta_only,
                                                 "preview", "[dry-run]", now_iso(), line_id)
    return {"status": "preview", "line_id": line_id,
            "changes": list(changes), "meta_only": list(meta_only),
            "effects": effects, "rev_before": line["rev"], "rev_after": sim["rev"]}


def qc_action(store, line_id, verdict, actor, note=""):
    hit = store.line_index.get(line_id)
    if not hit:
        return {"status": "not_found", "line_id": line_id}
    unit_id, line = hit
    r = role_for(store, actor)
    if r not in ("owner", "qc"):
        return {"status": "forbidden", "role": r, "required_roles": ["qc"],
                "line_id": line_id}
    ts = now_iso()
    if verdict == "pass":
        line["qc"]["state"] = "passed"
        line["qc"]["pinned_ed_rev"] = line["rev"]
        tr_done = line["stages"]["TR"] in ("done",)
        line["ed_reviewed_tr_rev"] = line.get("tr_rev") if tr_done else None
        line["stages"]["QC"] = "passed"
        line["stale"] = [s for s in line.get("stale", []) if s not in ("QC",)]
        effect = f"QC passed: approval pinned to ED revision {line['rev']}"
    elif verdict == "fail":
        line["qc"]["state"] = "failed"
        line["stages"]["QC"] = "attention"
        effect = "QC failed: correction required before FN"
    else:
        return {"status": "bad_verdict"}
    store.append_revision(unit_id, {
        "ts": ts, "actor": actor, "stage": "QC", "field": None,
        "value": verdict, "sha10": "", "rev": line["rev"],
        "submission_id": None, "note": note, "line_id": line_id,
    })
    sub = create_submission(store, stage="QC", actor=actor, note=note,
                            status="accepted", validation_status="accepted")
    _submission_add_line(store, sub["submission_id"], line_id, ok=True, effects=[effect])
    store.emit_event("QC_DECISION", actor=actor, line_id=line_id, unit_id=unit_id,
                     details={"verdict": verdict, "note": note})
    store.save_unit(unit_id)
    return {"status": "applied", "line_id": line_id, "effect": effect,
            "submission_id": sub["submission_id"]}


# --------------------------------------------------------------------------- lint (§10)

def lint_run(store, scope="project", line_id=None, unit_id=None):
    """Run mechanical lint over a scope and apply the finding lifecycle.

    Lifecycle rules:
      - re-fire on unchanged content: no duplicate (finding stays open).
      - re-fire on changed content: old finding SUPERSEDED, new one OPEN.
      - previously DISMISSED on identical content: suppressed (user decision).
      - open finding that no longer fires: RESOLVED (condition cleared).
        Scope-limited: a line/unit run only auto-resolves findings on the
        scanned lines; out-of-scope open findings are untouched (incident
        2026-11-25: post-submit line-scope lint mass-resolved project set).
    """
    rules = store.lint_rules
    findings = []
    if scope == "line":
        hit = store.line_index.get(line_id)
        if not hit:
            return {"error": "line not found"}
        uid, line = hit
        for f in lint_engine.lint_line(line, rules):
            f["unit_id"] = uid
            f["content_hash"] = lint_engine.line_content_hash(line)
            findings.append(f)
    elif scope == "unit":
        u = store.units.get(unit_id)
        if not u:
            return {"error": "unit not found"}
        for lid in u["line_order"]:
            line = u["lines"][lid]
            for f in lint_engine.lint_line(line, rules):
                f["unit_id"] = unit_id
                f["content_hash"] = lint_engine.line_content_hash(line)
                findings.append(f)
    else:
        findings = lint_engine.lint_project(store, rules)

    def _key(f):
        if f.get("line_id"):
            return (f["rule"], f["line_id"])
        dk = f.get("dedup_key")
        return (f["rule"], "DEDUP:" + dk) if dk else (f["rule"], None)

    open_map, dismissed_map = {}, {}
    for fid, f in store.lint_findings["findings"].items():
        key = _key(f)
        if f["status"] == "open":
            open_map[key] = fid
        elif f["status"] == "dismissed":
            dismissed_map[key] = fid

    new_ids, superseded, resolved, suppressed = [], [], [], 0
    fired = set()
    for f in findings:
        key = _key(f)
        fired.add(key)
        d_fid = dismissed_map.get(key)
        if d_fid and store.lint_findings["findings"][d_fid].get("content_hash") == f.get("content_hash"):
            suppressed += 1
            continue
        existing = open_map.get(key)
        if existing:
            ef = store.lint_findings["findings"][existing]
            if ef.get("content_hash") == f.get("content_hash"):
                continue
            ef["status"] = "superseded"
            superseded.append(existing)
        fid = f"LF-{store.lint_findings['next_finding_no']:04d}"
        store.lint_findings["next_finding_no"] += 1
        f.update({"id": fid, "status": "open", "created_at": now_iso(),
                  "dismiss_reason": None})
        store.lint_findings["findings"][fid] = f
        new_ids.append(fid)
    def _scope_cleared(f):
        # Only findings on scanned lines can be auto-resolved; a line/unit
        # run's `fired` set covers only those lines.
        if scope == "project":
            return True
        if scope == "line":
            return f.get("line_id") == line_id
        return f.get("unit_id") == unit_id

    for key, fid in list(open_map.items()):
        if key in fired:
            continue
        f = store.lint_findings["findings"][fid]
        if not _scope_cleared(f):
            continue
        hit = store.line_index.get(f.get("line_id")) if f.get("line_id") else None
        cur = lint_engine.line_content_hash(hit[1]) if hit else None
        f["status"] = "resolved"
        if not f.get("line_id"):
            f["resolution_note"] = "condition cleared on current project state"
        elif f.get("content_hash") != cur:
            f["resolution_note"] = "condition no longer holds on current content"
        else:
            f["resolution_note"] = "condition cleared; content unchanged since finding"
        resolved.append(fid)
    store.save_lint_findings()
    open_after = sum(1 for x in store.lint_findings["findings"].values()
                     if x["status"] == "open")
    return {"scope": scope, "fired": len(findings), "new": new_ids[:50],
            "superseded": superseded[:50], "resolved": resolved[:50],
            "suppressed_by_dismissal": suppressed,
            "open_after": open_after}


def _lint_summary(store):
    by_sev, by_rule = {}, {}
    for f in store.lint_findings["findings"].values():
        if f["status"] != "open":
            continue
        by_sev[f["severity"]] = by_sev.get(f["severity"], 0) + 1
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {"open": sum(by_sev.values()), "by_severity": by_sev, "by_rule": by_rule}


# --------------------------------------------------------------------------- reconciliation (§8.4)

def enrich_lint_findings(store, items):
    """Join live line text + numeric ratio into lint findings for display.

    Read-only: returns new dicts, store untouched. `ratio` (RAW→TR char
    multiple) is computed from the LIVE line values when available and falls
    back to the number recorded in the finding detail (findings are pinned
    to a content hash; live values may have moved on).
    """
    out = []
    for f in items:
        g = dict(f)
        raw = tr = ed = None
        if f.get("line_id"):
            hit = store.line_index.get(f["line_id"])
            if hit:
                line = hit[1]
                raw, tr, ed = line.get("raw"), line.get("tr"), line.get("ed")
        g["raw"], g["tr"], g["ed"] = raw, tr, ed
        ratio = None
        if f.get("rule") == "length_raw_to_tr":
            if raw and tr:
                n, dlen = len(tr), len(raw)
                ratio = round(n / dlen, 2) if dlen else None
            if ratio is None:
                m = re.search(r"ratio\s+([0-9]+(?:\.[0-9]+)?)",
                              f.get("detail") or "")
                if m:
                    ratio = float(m.group(1))
        g["ratio"] = ratio
        out.append(g)
    return out


def reconcile_edit(store, line_id, actor="dashboard-user", note=""):
    """Editor confirms the existing ED remains valid against the new TR.

    Records a reconciliation event; creates NO text revision (§8.4).
    QC stays stale: approval never transfers automatically (§9.3).
    """
    hit = store.line_index.get(line_id)
    if not hit:
        return {"status": "not_found", "line_id": line_id}
    unit_id, line = hit
    r = role_for(store, actor)
    if r not in ("owner", "editor"):
        return {"status": "forbidden", "role": r, "required_roles": ["editor"],
                "line_id": line_id}
    stale = list(line.get("stale", []))
    if "ED" not in stale and "TR" not in stale:
        return {"status": "noop", "line_id": line_id,
                "effects": ["no reconciliation needed: ED already current against TR"]}
    tr_rev = line.get("tr_rev")
    line["stale"] = [s for s in stale if s != "ED"]
    line["ed_reviewed_tr_rev"] = tr_rev
    ts = now_iso()
    note_txt = (f"reconciliation: ED confirmed current against TR rev {tr_rev}"
                + (f" ({note})" if note else ""))
    store.append_revision(unit_id, {
        "ts": ts, "actor": actor, "stage": "ED", "field": None,
        "value": None, "sha10": "", "rev": line["rev"],
        "submission_id": None, "note": note_txt, "line_id": line_id,
    })
    store.emit_event("ED_RECONCILED", actor=actor, line_id=line_id, unit_id=unit_id,
                     details={"tr_rev": tr_rev, "note": note})
    store.save_unit(unit_id)
    return {"status": "applied", "line_id": line_id,
            "effect": f"ED confirmed current against TR rev {tr_rev}; no text revision created",
            "stale_remaining": line["stale"]}


def reaffirm_line(store, line_id, stages, actor="dashboard-user", note=""):
    """Re-certify stale stages whose values are unchanged (§8.4 analogue).

    After an upstream change (e.g. a RAW fix) invalidates TR/ED/QC/FN, a human
    may confirm that the CURRENT stage values remain valid — without creating
    text revisions (values are byte-unchanged; LESSONS L9: never re-type
    ground truth). Ledgered as one REAFFIRM revision + LINE_REAFFIRMED event.

    Only stages currently in `stale` are cleared; note is mandatory so every
    re-certification is explicit and auditable.
    """
    hit = store.line_index.get(line_id)
    if not hit:
        return {"status": "not_found", "line_id": line_id}
    unit_id, line = hit
    r = role_for(store, actor)
    if r not in ("owner", "qc"):
        return {"status": "forbidden", "role": r,
                "required_roles": ["owner", "qc"], "line_id": line_id}
    stages = [s for s in (stages or []) if s in ("TR", "ED", "QC", "FN")]
    stale = list(line.get("stale", []))
    cleared = [s for s in stages if s in stale]
    if not note or not str(note).strip():
        return {"status": "bad_request",
                "error": "note is required (re-certification must be explicit)"}
    if not cleared:
        return {"status": "noop", "line_id": line_id,
                "effects": ["nothing to re-affirm: requested stages are not stale"]}
    line["stale"] = [s for s in stale if s not in cleared]
    ts = now_iso()
    note_txt = (f"reaffirm: {', '.join(cleared)} re-certified against current "
               f"values ({note})")
    store.append_revision(unit_id, {
        "ts": ts, "actor": actor, "stage": "REAFFIRM", "field": None,
        "value": None, "sha10": "", "rev": line["rev"],
        "submission_id": None, "note": note_txt, "line_id": line_id,
    })
    store.emit_event("LINE_REAFFIRMED", actor=actor, line_id=line_id,
                     unit_id=unit_id,
                     details={"stages": cleared,
                              "stale_remaining": line["stale"], "note": note})
    store.save_unit(unit_id)
    return {"status": "applied", "line_id": line_id, "cleared": cleared,
            "stale_remaining": line["stale"],
            "effect": f"{', '.join(cleared)} re-certified; no text revision created"}


# --------------------------------------------------------------------------- registries (§6)

def register_source(store, fields):
    r = role_for(store, fields.get("actor", ""))
    if r not in ("owner", "intake"):
        return {"error": f"forbidden: role '{r}' cannot register sources (needs intake/owner)"}
    filename = (fields.get("filename") or fields.get("source_path") or "").strip()
    if not filename:
        return {"error": "filename required"}
    no = store.registries["next_source_no"]
    sid = fields.get("source_id") or f"SRC-{no:04d}"
    if sid in store.registries["sources"]:
        return {"error": f"source id already registered: {sid}"}
    store.registries["sources"][sid] = {
        "source_id": sid, "filename": filename,
        "location": fields.get("location", ""),
        "source_type": fields.get("source_type") or filename.rsplit(".", 1)[-1],
        "game_version": fields.get("game_version") or store.project.get("version", ""),
        "size_bytes": int(fields.get("size_bytes") or 0),
        "sha256": fields.get("sha256", ""),
        "notes": fields.get("notes", ""),
        "registered_at": now_iso(),
    }
    store.registries["next_source_no"] = max(no + 1,
                                              int(re.sub(r"\D", "", sid) or 0) + 1)
    store.save_registries()
    store.emit_event("SOURCE_REGISTERED", actor=fields.get("actor", ""),
                     details={"source_id": sid, "filename": filename})
    return {"source_id": sid}


def register_extraction(store, fields):
    r = role_for(store, fields.get("actor", ""))
    if r not in ("owner", "intake"):
        return {"error": f"forbidden: role '{r}' cannot register extractions (needs intake/owner)"}
    source_id = (fields.get("source_id") or "").strip()
    if source_id and source_id not in store.registries["sources"]:
        return {"error": f"unknown source_id: {source_id}"}
    no = store.registries["next_extraction_no"]
    eid = fields.get("extraction_id") or f"EXT-{no:04d}"
    if eid in store.registries["extractions"]:
        return {"error": f"extraction id already registered: {eid}"}
    store.registries["extractions"][eid] = {
        "extraction_id": eid, "source_id": source_id or None,
        "tool": fields.get("tool", ""), "tool_version": fields.get("tool_version", ""),
        "procedure": fields.get("procedure") or fields.get("command", ""),
        "output_files": fields.get("output_files") or [],
        "verification": fields.get("verification", ""),
        "operator": fields.get("actor") or fields.get("operator", ""),
        "timestamp": now_iso(),
        "errors_warnings": fields.get("errors_warnings", ""),
    }
    store.registries["next_extraction_no"] = max(no + 1,
                                                 int(re.sub(r"\D", "", eid) or 0) + 1)
    store.save_registries()
    store.emit_event("EXTRACTION_REGISTERED",
                     actor=fields.get("actor", ""),
                     details={"extraction_id": eid, "source_id": source_id})
    return {"extraction_id": eid}


# --------------------------------------------------------------------------- release manifest (§17)

def generate_manifest(store, actor="dashboard-user"):
    """Build the release manifest for the current store state.

    Validation (§17.1): errors block; seed-era QC approvals (passed without a
    revision pin) are warnings, not errors — pins are enforced from now on.
    """
    head = None
    try:
        head = git_adapter.get_current_commit()["sha"]
    except Exception:
        pass
    units_out, errors, warnings = [], [], []
    n_lines = 0
    for uid in sorted(store.units,
                      key=lambda u: store.project["units"].get(u, {}).get("order", 999)):
        u = store.units[uid]
        ulines = []
        for lid in u["line_order"]:
            line = u["lines"][lid]
            raw = line.get("raw") or ""
            if not raw.strip():
                continue
            n_lines += 1
            final = (line.get("ed") or line.get("tr")) or ""
            h = hashlib.sha256((raw + "\u0001" + final).encode("utf-8")).hexdigest()[:16]
            entry = {"line_id": lid, "content_hash": h,
                     "release_status": line.get("release_status", "")}
            if line.get("release_status") == "included":
                entry["final"] = final
                entry["qc_state"] = line.get("qc", {}).get("state")
                if not final.strip():
                    errors.append(f"{lid}: release-included but no final value")
                else:
                    qc = line.get("qc", {})
                    pinned = qc.get("pinned_ed_rev")
                    if qc.get("state") != "passed":
                        errors.append(f"{lid}: QC not passed (state={qc.get('state')})")
                    elif pinned == line.get("rev"):
                        entry["qc_pin"] = True
                    elif pinned is None:
                        warnings.append(f"{lid}: seed-era QC approval without revision pin")
                    else:
                        errors.append(
                            f"{lid}: QC pinned to rev {pinned}, current rev {line.get('rev')}")
            ulines.append(entry)
        units_out.append({"unit_id": uid, "lines": ulines})
    rel_id = "REL-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    manifest = {
        "release_id": rel_id, "created_at": now_iso(),
        "project_version": store.project.get("version", ""),
        "git_commit": head,
        "generated_by": actor,
        "line_count": n_lines,
        "units": units_out,
        "validation": {"errors": errors, "warnings": warnings[:200],
                       "warning_count": len(warnings)},
    }
    path = MANIFESTS_DIR / f"{rel_id}.json"
    atomic_write_json(path, manifest)
    store.emit_event("MANIFEST_GENERATED", actor=actor,
                     details={"release_id": rel_id, "git_commit": head,
                              "errors": len(errors), "warnings": len(warnings)})
    return {"release_id": rel_id, "path": str(path), "line_count": n_lines,
            "git_commit": head,
            "validation": {"errors": errors[:200], "warning_count": len(warnings),
                           "warnings": warnings[:50]}}


# --------------------------------------------------------------------------- seed

POOL_SOURCE_NAMES = {
    "ui-systems": "UI systems pool",
    "hscenes": "H-scenes pool",
    "fan-comments": "Fan comments pool",
    "monologue": "Monologue pool",
    "vtuber": "VTuber pool",
}


def _sub_num(sid):
    return int(re.sub(r"\D", "", sid) or 0)


def _csv_rows(name):
    import csv as _csv
    _csv.field_size_limit(10 * 1024 * 1024)
    with open(REGISTERS_DIR / name, "r", encoding="utf-8-sig", newline="") as f:
        return list(_csv.DictReader(f))


def unit_for_line(line_row, file_map=None):
    surface = line_row["SURFACE"]
    lid = line_row["LINE_ID"]
    if surface == "scenario":
        scene = line_row.get("SCENARIO_ID") or "?"
        return f"scn:{scene}", "scenario", scene
    if surface == "asset_pool":
        m = re.search(r"registry:([\w-]+)\.tsv", line_row.get("NOTES", ""))
        src = m.group(1) if m else "other"
        name = POOL_SOURCE_NAMES.get(src, src)
        return f"pool:{src}", "asset_pool", name
    if surface == "asset_field":
        m = re.match(r"LN-AST-F-(.+)$", lid)
        f = m.group(1).split("#")[0] if m else "?"
        return f"ast:{f}", "asset_field", f
    if surface == "dll":
        fid = line_row.get("FILE_ID", "")
        if file_map and fid in file_map:
            f = file_map[fid]
        else:
            rest = lid[len("LN-DLL-"):]
            f = re.sub(r"-us[0-9a-f]+$", "", rest) or "?"
            f += ".dll"
        return f"dll:{f}", "dll", f
    if surface == "rule":
        return "rule", "rule", "BepInEx-era rules (historical)"
    return f"{surface}:?", surface, surface


def seed_project():
    """One-time seed: build the app store from the project registers.

    Canonical-after-seed = this store. Registers remain as frozen evidence
    for the seed moment and regenerate as exports.
    """
    if PROJECT_FILE.exists() and not (PROJECT_FILE.parent / "units").glob("*.json"):
        pass
    if PROJECT_FILE.exists():
        print("project store already exists; use --reseed to rebuild from registers")
        return 0

    missing = preflight_seed()
    if missing:
        print("ERROR: seed refused — missing register inputs (G2 preflight):")
        for m in missing:
            print("  -", m)
        print(f"expected registers dir: {REGISTERS_DIR}")
        return 1

    lines = _csv_rows("line_register.csv")
    file_map = {}
    for fr in _csv_rows("file_register.csv"):
        p = fr.get("path_or_label", "")
        if p:
            file_map[fr["FILE_ID"]] = p.rsplit("/", 1)[-1]
    rels = {r["LINE_ID"]: r for r in _csv_rows("release_line_register.csv")}
    subs = {r["SUBMISSION_ID"]: r for r in _csv_rows("submission_register.csv")}
    slines = _csv_rows("submission_line_register.csv")
    findings = _csv_rows("qc_findings_register.csv")

    # per-line stage rows
    per_line = {}
    for r in slines:
        per_line.setdefault(r["LINE_ID"], []).append(r)

    # scene-level TR/ED submissions (artifact path contains the scene name;
    # pattern is config-overridable via scene_artifact_regex)
    scene_tr, scene_ed = {}, {}
    for sid, s in subs.items():
        for stage, dst in (("TR", scene_tr), ("ED", scene_ed)):
            if s["STAGE"] == stage:
                m = SCENE_ARTIFACT_RE.search(s.get("artifact_path", ""))
                if m:
                    dst[m.group(1)] = sid

    raw_sub_default = _fallback_raw_sub(subs)

    def raw_sub_for(surface):
        return RAW_SUB_BY_SURFACE.get(surface) or raw_sub_default

    units = {}   # unit_id -> dict
    line_index = {}

    def get_unit(unit_id, surface, name):
        if unit_id not in units:
            units[unit_id] = {"unit_id": unit_id, "surface": surface, "name": name,
                              "line_order": [], "lines": {}}
        return units[unit_id]

    for idx, lr in enumerate(lines):
        lid = lr["LINE_ID"]
        unit_id, surface, unit_name = unit_for_line(lr, file_map)
        u = get_unit(unit_id, surface, unit_name)
        rel = rels.get(lid, {})
        release_status = rel.get("RELEASE_STATUS", "")

        rows = per_line.get(lid, [])
        mtl_rows_all = sorted((r for r in rows if subs.get(r["SUBMISSION_ID"], {}).get("STAGE") == "MTL"), key=lambda r: _sub_num(r["SUBMISSION_ID"]))
        mtl_val = mtl_rows_all[-1]["value_text"] if mtl_rows_all else None
        tr_rows = sorted((r for r in rows if subs.get(r["SUBMISSION_ID"], {}).get("STAGE") == "TR"), key=lambda r: _sub_num(r["SUBMISSION_ID"]))
        ed_rows = sorted((r for r in rows if subs.get(r["SUBMISSION_ID"], {}).get("STAGE") == "ED"), key=lambda r: _sub_num(r["SUBMISSION_ID"]))
        tr_val = tr_rows[-1]["value_text"] if tr_rows else None
        # NOTE: no .strip() — trailing whitespace is part of the shipped value;
        # byte-exact parity with release_line_register.value_text is required.
        ed_final = lr.get("EN_FINAL") or None
        # register final wins over per-line rows (register == shipped catalog state);
        # divergence is surfaced as a provenance note, never silently.
        prov_note = ""
        if ed_rows and ed_final and ed_rows[-1]["value_text"] != ed_final:
            prov_note = (f"last ED row {ed_rows[-1]['SUBMISSION_ID']} ('{ed_rows[-1]['value_text'][:40]}') "
                        f"differs from register final; register value wins (matches catalog)")
        raw = lr.get("JP_TEXT") or ""

        # revision sequence for this line (chronological seed order)
        revs = []
        raw_sub = raw_sub_for(surface)
        revs.append(("RAW", "raw", raw, raw_sub, 0))
        if mtl_val:
            mtls = [r for r in rows if subs.get(r["SUBMISSION_ID"], {}).get("STAGE") == "MTL"]
            revs.append(("MTL", "mtl", mtl_val, mtls[0]["SUBMISSION_ID"], 1))
        scene = lr.get("SCENARIO_ID") or ""
        tr_sid = scene_tr.get(scene) if surface in ("scenario", "asset_pool") and not tr_rows else None
        ed_sid = scene_ed.get(scene) if surface in ("scenario", "asset_pool") and ed_rows else None
        if tr_rows:
            revs.append(("TR", "tr", tr_val, tr_rows[-1]["SUBMISSION_ID"], 2))
        elif tr_sid:
            revs.append(("TR", "tr", None, tr_sid, 2))
        for r in ed_rows:
            revs.append(("ED", "ed", r["value_text"], r["SUBMISSION_ID"], 3))

        if release_status == "included" and rel.get("value_text"):
            revs.append(("FN", "fn", rel["value_text"], "SUB-FN-001", 9))

        stages = {
            "RAW": "done" if raw.strip() else "empty",
            "MTL": "done" if mtl_val else "none",
            "TR": ("done" if tr_rows else ("scene" if tr_sid else "pending")),
            "ED": "done" if (ed_final or ed_rows) else "pending",
            "QC": "none",
            "FN": {"included": "final", "untranslated_in_release": "shipped_jp",
                   "excluded_dead": "dead", "not_in_native_release": "excluded",
                   "n_a_empty_line": "n_a"}.get(release_status, "none"),
        }
        # tr/ed revision counters (position of the value within this line's seed revisions)
        tr_rev = None
        ed_rev = None
        for pos, entry in enumerate(revs, start=1):
            if entry[0] == "TR":
                tr_rev = pos
            if entry[0] == "ED":
                ed_rev = pos

        # QC state from findings
        open_f = [f["FINDING_ID"] for f in findings if f.get("LINE_ID") == lid and f.get("status") == "open"]
        any_f = [f["FINDING_ID"] for f in findings if f.get("LINE_ID") == lid]
        if open_f:
            qc_state = "attention"
        elif release_status == "included":
            qc_state = "passed"
        else:
            qc_state = "none"
        stages["QC"] = qc_state

        line = {
            "line_id": lid,
            "raw": raw,
            "mtl": mtl_val,
            "tr": tr_val,
            "ed": ed_final or (ed_rows[-1]["value_text"] if ed_rows else None),
            "provenance_note": prov_note,
            "speaker": None,
            "status": lr.get("STATUS", ""),
            "release_status": release_status,
            "release_note": rel.get("NOTES", ""),
            "rev": len(revs),
            "tr_rev": tr_rev,
            "ed_rev": ed_rev,
            "stages": stages,
            "qc": {"state": qc_state, "pinned_ed_rev": None, "open_findings": open_f},
            "stale": [],
            "ed_reviewed_tr_rev": None,
            "updated_at": (subs.get("SUB-FN-001", {}).get("date") or ""),
            "order": idx,
            "source": {
                "source_id": lr.get("SOURCE_ID", ""),
                "extraction_id": lr.get("EXTRACTION_ID", ""),
                "file_id": lr.get("FILE_ID", ""),
                "scenario_id": scene,
                "game_line_id": lr.get("GAME_LINE_ID", ""),
                "register_note": lr.get("NOTES", ""),
            },
        }
        u["lines"][lid] = line
        u["line_order"].append(lid)
        line_index[lid] = (unit_id, line)

    project = {
        "name": PROJECT_META["name"],
        "game": PROJECT_META["game"],
        "version": PROJECT_META["version"],
        "created_at": now_iso(),
        "stages": STAGES,
        "seeded": {
            "registers_dir": str(REGISTERS_DIR),
            "catalog": str(CATALOG_PATH),
            "at": now_iso(),
            "note": ("App store is canonical after seed. Registers are frozen evidence of the "
                     "seed moment; regenerate them as exports after dashboard changes."),
        },
        "units": {},
    }
    # deterministic unit ordering: scenarios by scene, then pools, ast, dll, rule
    def unit_sort_key(uid):
        u = units[uid]
        if u["surface"] == "scenario":
            scene = u["name"]
            m = re.search(r"Lv(\d+)$", scene)
            num = int(m.group(1)) if m else (0 if scene in ("EVT_1_1",) else 50 if scene in ("Intro", "Legacy") else 99)
            return (0, num, scene)
        if u["surface"] == "asset_pool":
            return (1, 0, uid)
        if u["surface"] == "asset_field":
            return (2, 0, uid)
        if u["surface"] == "dll":
            return (3, 0, uid)
        return (4, 0, uid)

    ordered = sorted(units.keys(), key=unit_sort_key)
    for i, uid in enumerate(ordered):
        project["units"][uid] = {"surface": units[uid]["surface"], "name": units[uid]["name"], "order": i}

    # write seed revision history first (it also stamps seed_rev_count on lines),
    # then unit files, so stored counts and jsonl blocks always agree.
    _write_seed_revisions(units, per_line, subs)
    for uid, u in units.items():
        atomic_write_json(UNITS_DIR / unit_filename(uid), u)
    atomic_write_json(PROJECT_FILE, project)

    # issues seed from findings
    issues = {"next_issue_no": 1, "issues": {}}
    status_map = {"open": "reported", "recorded": "resolved", "resolved": "resolved",
                 "accepted_by_design": "closed_accepted"}
    for f in findings:
        fid = f["FINDING_ID"]
        st = status_map.get(f.get("status", ""), "reported")
        issues["issues"][fid] = {
            "id": fid,
            "description": f.get("description", ""),
            "severity": f.get("SEVERITY", ""),
            "status": st,
            "line_id": f.get("LINE_ID") or None,
            "unit_id": line_index.get(f.get("LINE_ID"), (None,))[0] if f.get("LINE_ID") else None,
            "reported_by": f.get("REVIEWER", ""),
            "created_at": "",
            "updated_at": "",
            "history": [{"ts": "", "action": "seeded from qc_findings_register", "note": f"QC sub {f.get('QC_SUBMISSION_ID','')}", "by": "seed"}],
            "resolution_ref": f.get("RESOLUTION_SUBMISSION_ID", ""),
        }
    atomic_write_json(ISSUES_FILE, issues)
    atomic_write_json(IMPORTS_META_FILE, {"next_import_no": 1, "imports": {}})

    # seed submission records (history only)
    for sid, s in subs.items():
        if not (SUBMISSIONS_DIR / f"{sid}.json").exists():
            atomic_write_json(SUBMISSIONS_DIR / f"{sid}.json", {**s, "seeded": True})

    n_lines = len(line_index)
    print(f"seed complete: {len(units)} units, {n_lines} lines")
    by_surf = {}
    for uid, u in units.items():
        by_surf[u["surface"]] = by_surf.get(u["surface"], 0) + len(u["lines"])
    print("by surface:", by_surf)


def _write_seed_revisions(units, per_line, subs):
    """Write history/revisions/<unit>.jsonl reconstructed from registers."""
    raw_sub_default = _fallback_raw_sub(subs)
    for uid, u in units.items():
        path = unit_revisions_path(uid)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            for lid in u["line_order"]:
                line = u["lines"][lid]
                surface = u["surface"]
                scene = line.get("source", {}).get("scenario_id", "")
                rows = per_line.get(lid, [])
                entries = []

                def add(stage, field, value, sid, rev_no):
                    s = subs.get(sid, {})
                    entries.append({
                        "ts": s.get("date", ""), "actor": s.get("contributor_id", ""),
                        "stage": stage, "field": field, "value": value,
                        "sha10": sha10(value) if value else "",
                        "rev": rev_no, "submission_id": sid,
                        "note": ("scene-level (no per-line row)" if value is None and stage == "TR" else ""),
                    })

                add("RAW", "raw", line["raw"], RAW_SUB_BY_SURFACE.get(surface) or raw_sub_default, 1)
                mtl_rows = sorted((r for r in rows if subs.get(r["SUBMISSION_ID"], {}).get("STAGE") == "MTL"), key=lambda r: _sub_num(r["SUBMISSION_ID"]))
                tr_rows = sorted((r for r in rows if subs.get(r["SUBMISSION_ID"], {}).get("STAGE") == "TR"), key=lambda r: _sub_num(r["SUBMISSION_ID"]))
                ed_rows = sorted((r for r in rows if subs.get(r["SUBMISSION_ID"], {}).get("STAGE") == "ED"), key=lambda r: _sub_num(r["SUBMISSION_ID"]))
                rev_no = 1
                if mtl_rows:
                    add("MTL", "mtl", mtl_rows[-1]["value_text"], mtl_rows[-1]["SUBMISSION_ID"], None)
                    rev_no += 1
                scene_tr = None
                for s in subs.values():
                    if s["STAGE"] == "TR":
                        m = SCENE_ARTIFACT_RE.search(s.get("artifact_path", ""))
                        if m and m.group(1) == scene:
                            scene_tr = s["SUBMISSION_ID"]
                if tr_rows:
                    add("TR", "tr", tr_rows[-1]["value_text"], tr_rows[-1]["SUBMISSION_ID"], None)
                    rev_no += 1
                elif scene_tr:
                    add("TR", "tr", None, scene_tr, None)
                    rev_no += 1
                for r in ed_rows:
                    add("ED", "ed", r["value_text"], r["SUBMISSION_ID"], None)
                    rev_no += 1
                rel = line.get("release_status")
                if rel == "included" and line.get("ed"):
                    add("FN", "fn", line["ed"], "SUB-FN-001", None)
                    rev_no += 1
                # rev numbers are 1-based positions within this line's seed block
                for i, e in enumerate(entries):
                    e["rev"] = i + 1
                for e in entries:
                    f.write(json.dumps(e, ensure_ascii=False) + "\n")
                u["lines"][lid]["seed_rev_count"] = len(entries)


# --------------------------------------------------------------------------- imports

def scan_incoming(store):
    found = []
    for p in sorted(INCOMING_DIR.iterdir()):
        if p.is_file() and p.suffix.lower() in (".csv", ".tsv", ".json"):
            existing = None
            for imp in store.imports["imports"].values():
                if imp["filename"] == p.name:
                    existing = imp
                    break
            if not existing:
                no = store.imports["next_import_no"]
                iid = f"IMP-{no:03d}"
                store.imports["imports"][iid] = {
                    "id": iid, "filename": p.name, "format": p.suffix.lower().lstrip("."),
                    "received_at": now_iso(), "status": "pending", "error": "",
                    "rows_total": 0, "preview_counts": {}, "applied_as_sub": None,
                }
                store.imports["next_import_no"] = no + 1
                found.append(iid)
    if found:
        store.save_imports()
    return found


def import_preview(store, imp_id):
    imp = store.imports["imports"].get(imp_id)
    if not imp:
        return {"error": "import not found"}
    path = INCOMING_DIR / imp["filename"]
    if not path.exists():
        # maybe already moved; nothing to preview
        return {"error": f"file no longer in incoming/: {imp['filename']}"}
    from import_adapters import parse_any
    rows, errors = parse_any(path)
    imp["rows_total"] = len(rows)
    results = []
    counts = {"new_line": 0, "modified": 0, "unchanged": 0, "missing_id": 0, "invalid": 0}
    for row in rows:
        lid = (row.get("line_id") or "").strip()
        entry = {"row_no": row.get("_line_no"), "line_id": lid or None,
                 "match": None, "changes": {}, "effects": []}
        if lid and lid not in store.line_index:
            entry["match"] = "missing_id"
            counts["missing_id"] += 1
        elif not lid:
            # try to match by raw text
            raw = row.get("raw") or ""
            hit = _find_by_text(store, raw)
            if hit:
                entry["line_id"] = hit
                lid = hit
            else:
                entry["match"] = "invalid" if not (row.get("tr") or row.get("ed")) else "new_line"
                counts[entry["match"]] += 1
        if lid and lid in store.line_index and entry["match"] is None:
            unit_id, line = store.line_index[lid]
            changes = {}
            for k in ("raw", "mtl", "tr", "ed"):
                if row.get(k) is not None and row[k] != (line.get(k) or ""):
                    changes[k] = {"old": line.get(k) or "", "new": row[k]}
            if changes:
                entry["changes"] = changes
                entry["match"] = "modified"
                counts["modified"] += 1
                # workflow effects via a dry-run of the engine rules
                effs = []
                if "raw" in changes:
                    effs.append("RAW changed → TR/ED/QC/FN require reassessment")
                if "tr" in changes and (line.get("ed") or "").strip():
                    effs.append("TR changed → ED requires reconciliation; QC review stale")
                if "ed" in changes:
                    effs.append("ED changed → QC review required")
                if "mtl" in changes:
                    effs.append("MTL baseline updated (no downstream invalidation)")
                entry["effects"] = effs
            else:
                entry["match"] = "unchanged"
                counts["unchanged"] += 1
        results.append(entry)
    imp["preview_counts"] = counts
    store.save_imports()
    return {"import_id": imp_id, "rows_total": len(rows), "counts": counts,
            "errors": errors, "results": results}


def _find_by_text(store, text):
    if not (text or "").strip():
        return None
    nt = norm_text(text)
    for lid, (uid, line) in store.line_index.items():
        if norm_text(line.get("raw")) == nt:
            return lid
    return None


def import_apply(store, imp_id, actor="dashboard"):
    imp = store.imports["imports"].get(imp_id)
    if not imp:
        return {"error": "import not found"}
    preview = import_preview(store, imp_id)
    if preview.get("errors") and not preview.get("results"):
        imp["status"] = "rejected"
        imp["error"] = "; ".join(preview["errors"])
        store.save_imports()
        return {"error": imp["error"]}
    r = role_for(store, actor)
    if r == "viewer":
        return {"status": "forbidden", "role": r, "line_id": None,
                "note": "viewers cannot apply imports"}
    sub_rec = create_submission(store, stage="TR+ED (dashboard import)", actor=actor,
                                family="DASH", based_on=imp["id"], persist=False)
    sub_id = sub_rec["submission_id"]
    op_id = "OP-" + uuid.uuid4().hex[:8].upper()
    store.journal_begin(op_id, "import", {"imp": imp["id"]})
    applied, errors = [], []
    for r in preview["results"]:
        lid = r.get("line_id")
        if not lid or r["match"] in ("missing_id", "invalid", "unchanged"):
            continue
        row = next((x for x in _parse_rows_cached(imp) if x.get("_line_no") == r["row_no"]), {})
        fields = {k: v["new"] for k, v in r["changes"].items()}
        res = apply_line_change(store, lid, fields, actor=actor,
                               note=f"import {imp['id']}",
                               submission_id=sub_id)
        if res["status"] == "applied":
            applied.append(lid)
        elif res["status"] == "conflict":
            errors.append(f"{lid}: base revision conflict")
        else:
            # never silently count a no-op/forbidden as applied
            errors.append(f"{lid}: {res.get('status')} "
                          f"({res.get('error') or res.get('note', '')})")
    if errors:
        # partial failure: roll back applied lines is out of scope for v1 —
        # instead reject the whole import before applying (see below). This path
        # only triggers if preview changed between preview and apply.
        imp["status"] = "rejected"
        imp["error"] = "conflicts at apply time: " + "; ".join(errors)
        sub_rec["status"] = "rejected"
        _submission_persist(store, sub_id)
        store.save_imports()
        return {"error": imp["error"], "applied_before_conflict": applied}

    # record submission + transaction, move file
    sub_rec["artifact_ref"] = f"imports/processed/{imp['filename']}"
    if (INCOMING_DIR / imp['filename']).exists():
        sub_rec["artifact_sha256"] = hashlib.sha256(
            (INCOMING_DIR / imp['filename']).read_bytes()).hexdigest()
    for lid in applied:
        _submission_add_line(store, sub_id, lid, ok=True)
    _submission_persist(store, sub_id)
    shutil.move(str(INCOMING_DIR / imp["filename"]), str(PROCESSED_DIR / imp["filename"]))
    imp["status"] = "applied"
    imp["applied_as_sub"] = sub_id
    store.save_imports()
    tx = store.record_transaction({
        "kind": "import", "actor": actor, "submission_id": sub_id,
        "unit_ids": sorted({store.line_index[l][0] for l in applied}),
        "line_count": len(applied), "effects_summary": f"import {imp['id']} applied via {sub_id}",
        "submission_id": sub_id,
    })
    store.journal_done(op_id, "import", True, {"submission": sub_id})
    store.emit_event("IMPORT_APPLIED", actor=actor, details={
        "submission_id": sub_id, "unit_ids": sorted({store.line_index[l][0] for l in applied}),
        "line_count": len(applied)})
    return {"status": "applied", "submission_id": sub_id, "lines_applied": len(applied),
            "tx_id": tx}


def _parse_rows_cached(imp):
    from import_adapters import parse_any
    rows, _ = parse_any(INCOMING_DIR / imp["filename"])
    return rows


def import_reject(store, imp_id, note=""):
    imp = store.imports["imports"].get(imp_id)
    if not imp:
        return {"error": "import not found"}
    path = INCOMING_DIR / imp["filename"]
    if path.exists():
        shutil.move(str(path), str(REJECTED_DIR / imp["filename"]))
    imp["status"] = "rejected"
    imp["error"] = note or "rejected by user"
    store.save_imports()
    return {"status": "rejected"}


# --------------------------------------------------------------------------- releases

def releases_view():
    out = {"catalog": None, "state_files": [], "patcher": None, "acceptance": None}
    if CATALOG_PATH.exists():
        cat = read_json(CATALOG_PATH)
        out["catalog"] = {
            "generated_at_utc": cat.get("generated_at_utc"),
            "dll_entries": len(cat.get("dll_entries", [])),
            "asset_entries": len(cat.get("asset_entries", [])),
            "changed_data_files": len(cat.get("changed_data_files", [])),
        }
    for p in sorted(STATE_DIR.glob("*.json")) if STATE_DIR.exists() else []:
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        out["state_files"].append({"name": p.name, "sha256": h, "size": p.stat().st_size})
    pty = PATCHER_DIR / "patcher.py" if PATCHER_DIR.exists() else None
    if pty and pty.exists():
        out["patcher"] = {"path": str(PTY) if False else str(pty), "sha256": hashlib.sha256(pty.read_bytes()).hexdigest()}
    last = read_json(RELEASES_DIR / "acceptance_last.json")
    if last:
        out["acceptance"] = last
    return out


def run_acceptance():
    if not ACCEPTANCE_SCRIPT.exists():
        return {"error": f"acceptance script not found: {ACCEPTANCE_SCRIPT}"}
    proc = subprocess.run(
        [sys.executable, str(ACCEPTANCE_SCRIPT)], cwd=str(WS_ROOT),
        capture_output=True, text=True, timeout=600,
        encoding="utf-8", errors="replace")
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    log_path = RELEASES_DIR / f"acceptance_{ts}.log"
    with open(log_path, "w", encoding="utf-8") as f:
        f.write(proc.stdout or "")
        if proc.stderr:
            f.write("\n--- stderr ---\n" + proc.stderr)
    tail = (proc.stdout or "").strip().splitlines()[-25:]
    result = {"ts": now_iso(), "exit_code": proc.returncode, "tail": tail,
              "log": str(log_path)}
    atomic_write_json(RELEASES_DIR / "acceptance_last.json", result)
    return result


# --------------------------------------------------------------------------- http

def promote_lint_finding(store, finding_id, actor, description="", severity=""):
    """§15.7: promote an open lint finding into a tracked issue (one-way)."""
    f = store.lint_findings["findings"].get(finding_id)
    if not f:
        return {"error": "finding not found"}
    if f.get("promoted_issue"):
        return {"status": "already_promoted", "issue": f["promoted_issue"]}
    r = role_for(store, actor)
    if r not in ("owner", "qc"):
        return {"error": f"forbidden: role '{r}' cannot promote lint findings (needs qc/owner)",
                "forbidden": True}
    sev_map = {"block": "Major", "high": "Major", "warning": "Minor", "advisory": "Minor"}
    desc = description or f"Lint {finding_id} ({f['rule']}): {f.get('detail', '')}"
    iid, _uid = create_issue_record(
        store, desc=desc,
        severity=severity or sev_map.get(f["severity"], "Minor"),
        line_id=f.get("line_id"), reported_by=actor,
        source_ref=f"lint:{finding_id}")
    f["promoted_issue"] = iid
    store.save_lint_findings()
    store.emit_event("LINT_PROMOTED", actor=actor, line_id=f.get("line_id"),
                     details={"finding": finding_id, "issue": iid})
    return {"status": "promoted", "issue": iid, "finding": finding_id}


def create_issue_record(store, desc, severity="", line_id=None,
                        reported_by="", source_ref=""):
    no = store.issues["next_issue_no"]
    iid = f"ISS-{no:03d}"
    uid = (store.line_index[line_id][0] if line_id in store.line_index else None)
    store.issues["issues"][iid] = {
        "id": iid, "description": desc, "severity": severity,
        "status": "reported", "line_id": line_id, "unit_id": uid,
        "reported_by": reported_by, "created_at": now_iso(), "updated_at": now_iso(),
        "history": [{"ts": now_iso(), "action": "reported", "note": source_ref,
                     "by": reported_by}],
        "resolution_ref": "",
    }
    store.issues["next_issue_no"] = no + 1
    store.save_issues()
    return iid, uid


# --------------------------------------------------------------------------- export (§15.9 / §17.3)

def _esc(s):
    return (s or "").replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n")


def _unesc(s):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            if n == "n":
                out.append("\n"); i += 2; continue
            if n == "r":
                out.append("\r"); i += 2; continue
            if n == "\\":
                out.append("\\"); i += 2; continue
        out.append(c)
        i += 1
    return "".join(out)


def parity_report(store):
    """G5 (advisory): store final values vs SoT master, matched on RAW text.
    Heuristic by design — a raw with several lines/finals can flag; nonzero is
    a yellow signal to investigate, never an automated block."""
    rows, err = read_master_rows()
    if err:
        return {"available": False, "reason": err}
    master = {}
    for r in rows:
        raw = _unesc(r.get("RAW_JP") or "").strip()
        fin = _unesc(r.get("FINAL_EN") or "").strip()
        if raw and fin:
            master.setdefault(raw, fin)
    checked = divergent = 0
    for _lid, (_uid, line) in store.line_index.items():
        raw = (line.get("raw") or "").strip()
        fin = (line.get("ed") or line.get("tr") or "").strip()
        if not raw or not fin or raw not in master:
            continue
        checked += 1
        if master[raw] != fin:
            divergent += 1
    return {"available": True, "checked": checked, "divergent": divergent}


def read_master_rows():
    if not MASTER_TSV.exists():
        return None, f"master lines.tsv not on disk: {MASTER_TSV}"
    import csv as _csv
    with open(MASTER_TSV, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(_csv.DictReader(f, delimiter="\t"))
    return rows, None


def build_dict_from_rows(rows):
    """§17.3 dict semantics: flat {JP: EN}; empty/identity excluded; a key with
    multiple finals resolves by majority vote (tie → first register order)."""
    from collections import OrderedDict
    key_vals = OrderedDict()  # raw -> final -> [count, first_index]
    excluded_empty = excluded_identity = 0
    for idx, row in enumerate(rows):
        raw = _unesc(row.get("RAW_JP") or "").strip()
        final = _unesc(row.get("FINAL_EN") or "").strip()
        if not raw or not final:
            excluded_empty += 1
            continue
        if final == raw:
            excluded_identity += 1
            continue
        slot = key_vals.setdefault(raw, {})
        v = slot.setdefault(final, [0, idx])
        v[0] += 1
    d = OrderedDict()
    multi = 0
    for raw, vals in key_vals.items():
        if len(vals) > 1:
            multi += 1
        best = max(vals.items(), key=lambda kv: (kv[1][0], -kv[1][1]))[0]
        d[raw] = best
    return d, excluded_empty, excluded_identity, multi


def export_preview():
    rows, err = read_master_rows()
    if err:
        return {"error": err}
    d, ee, ei, multi = build_dict_from_rows(rows)
    return {"master_lines": len(rows), "dict_keys": len(d),
            "excluded_empty": ee, "excluded_identity": ei,
            "multi_value_keys": multi,
            "sample": [[k, v] for k, v in list(d.items())[:5]]}


def generate_export(store, actor="dashboard-user", fmt="dict"):
    rows, err = read_master_rows()
    if err:
        return {"error": err}
    op_id = "OP-" + uuid.uuid4().hex[:8].upper()
    store.journal_begin(op_id, f"export_{fmt}")
    ts_tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    if fmt == "dict":
        d, ee, ei, multi = build_dict_from_rows(rows)
        path = EXPORTS_DIR / f"dict_{ts_tag}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
            f.write("\n")
        summary = {"format": "dict", "keys": len(d), "excluded_empty": ee,
                   "excluded_identity": ei, "multi_value_keys": multi}
    elif fmt == "catalog":
        path = EXPORTS_DIR / f"catalog_{ts_tag}.tsv"
        lines_out = ["LINE_ID\tUNIT_ID\tRAW_JP\tFINAL_EN\tQC_STATE\tRELEASE_STATUS"]
        for lid, (uid, line) in store.line_index.items():
            final = line.get("ed") or line.get("tr") or ""
            lines_out.append("\t".join([
                lid, uid,
                _esc(line.get("raw") or ""), _esc(final),
                line.get("qc", {}).get("state", ""),
                line.get("release_status", "")]))
        path.write_text("\n".join(lines_out) + "\n", encoding="utf-8")
        summary = {"format": "catalog", "lines": len(lines_out) - 1}
    else:
        return {"error": f"unknown format {fmt!r} (dict|catalog)"}
    store.journal_done(op_id, f"export_{fmt}", True, {"path": str(path)})
    store.emit_event("EXPORT_GENERATED", actor=actor,
                     details={"format": fmt, "path": str(path), **summary})
    return {"status": "generated", "path": str(path.relative_to(WS_ROOT)),
            "sha256": _file_sha256(path), **summary}


class Handler(BaseHTTPRequestHandler):
    server_version = "ikusei-dash/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path, ctype):
        if not path.exists():
            self.send_error(404)
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw.decode("utf-8")) if raw else {}
        except json.JSONDecodeError:
            return {"__error__": "invalid JSON body"}

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", ""):
            return self._send_file(FRONTEND_DIR / "index.html", "text/html; charset=utf-8")
        if path in ("/styles.css", "/app.js"):
            return self._send_file(FRONTEND_DIR / path.lstrip("/"),
                                   "text/css" if path.endswith(".css") else "application/javascript; charset=utf-8")
        if not path.startswith("/api/"):
            self.send_error(404)
            return
        try:
            self.route_get(path)
        except Exception as e:
            import traceback
            self._send_json({"error": str(e), "trace": traceback.format_exc()[-800:]}, 500)

    def route_get(self, path):
        path = unquote(path)
        if path == "/api/health":
            return self._send_json({
                "ok": not STORE_INCONSISTENT, "ts": now_iso(),
                "units": len(STORE.units), "lines": len(STORE.line_index),
                "submissions": len(STORE.submissions),
                "interrupted_ops": len(STORE.interrupted_ops),
                "state_rev": STORE.state_revision(),
                "store_inconsistent": STORE_INCONSISTENT,
                "parity": parity_report(STORE),
            })
        if path == "/api/project":
            return self._send_json(self.project_overview())
        if path == "/api/units":
            return self._send_json(self.units_list())
        if path == "/api/lines":
            qs = parse_qs(urlparse(self.path).query)
            cat = (qs.get("cat") or [""])[0]
            unit = (qs.get("unit") or [""])[0]
            rows = []
            for uid, meta in sorted(STORE.project["units"].items(), key=lambda kv: kv[1]["order"]):
                u = STORE.units.get(uid)
                if not u:
                    continue
                if unit and uid != unit:
                    continue
                for lid in u["line_order"]:
                    line = u["lines"][lid]
                    c, detail = derived_state(line)
                    if cat and c != cat:
                        continue
                    rows.append({
                        "line_id": lid, "unit_id": uid, "unit_name": u["name"],
                        "state_cat": c, "detail": detail,
                        "raw": (line.get("raw") or "")[:100],
                        "ed": ((line.get("ed") or line.get("tr")) or "")[:100],
                    })
            return self._send_json({"lines": rows})
        m = re.match(r"^/api/unit/([^/]+)$", path)
        if m:
            uid = m.group(1)
            u = STORE.units.get(uid)
            if not u:
                return self._send_json({"error": "unit not found"}, 404)
            slim = {
                "unit_id": uid, "surface": u["surface"], "name": u["name"],
                "lines": [
                    {
                        "line_id": lid, "raw": l.get("raw"), "mtl": l.get("mtl"),
                        "tr": l.get("tr"), "ed": l.get("ed"), "status": l.get("status"),
                        "release_status": l.get("release_status"), "stages": l.get("stages"),
                        "stale": l.get("stale", []), "rev": l.get("rev"),
                        "qc_state": l.get("qc", {}).get("state"),
                        "open_findings": len(l.get("qc", {}).get("open_findings", [])),
                        "state_cat": derived_state(l)[0],
                    } for lid, l in ((x, u["lines"][x]) for x in u["line_order"])
                ],
            }
            return self._send_json(slim)
        m = re.match(r"^/api/line/([^/]+)$", path)
        if m:
            return self.line_detail(m.group(1))
        if path == "/api/search":
            q = parse_qs(urlparse(self.path).query).get("q", [""])[0]
            limit = int(parse_qs(urlparse(self.path).query).get("limit", ["25"])[0])
            return self._send_json(self.search(q, limit))
        if path == "/api/issues":
            return self._send_json({"issues": list(STORE.issues["issues"].values())})
        m = re.match(r"^/api/issues/([^/]+)$", path)
        if m:
            iss = STORE.issues["issues"].get(m.group(1))
            return self._send_json(iss or {"error": "not found"}, 200 if iss else 404)
        if path == "/api/imports":
            return self._send_json({"imports": list(STORE.imports["imports"].values())})
        m = re.match(r"^/api/imports/([^/]+)/preview$", path)
        if m:
            with LOCK:
                return self._send_json(import_preview(STORE, m.group(1)))
        if path == "/api/releases":
            return self._send_json(releases_view())
        if path == "/api/transactions":
            return self._send_json({"transactions": STORE.recent_transactions()})
        if path == "/api/events":
            q = parse_qs(urlparse(self.path).query)
            limit = int((q.get("limit") or ["50"])[0])
            return self._send_json({"events": STORE.recent_events(limit)})

        # --- lint (§10) ---
        if path == "/api/lint":
            q = parse_qs(urlparse(self.path).query)
            status = (q.get("status") or ["open"])[0]
            limit = 500
            for v in q.get("limit", []):
                try:
                    limit = max(1, min(int(v), 20000))
                except ValueError:
                    pass
            items = [f for f in STORE.lint_findings["findings"].values()
                     if status == "all" or f["status"] == status]
            return self._send_json({
                "summary": _lint_summary(STORE),
                "findings": enrich_lint_findings(
                    STORE,
                    sorted(items,
                           key=lambda f: (f.get("created_at") or ""))[:limit]),
            })
        if path == "/api/lint/rules":
            return self._send_json({"rules": STORE.lint_rules})

        # --- registries (§6) ---
        if path == "/api/registry":
            return self._send_json(STORE.registries)

        # --- git integration (§5) ---
        if path == "/api/git/status":
            return self._send_json(git_adapter.get_repository_status())
        if path == "/api/git/commit":
            return self._send_json(git_adapter.get_current_commit())
        if path == "/api/git/history":
            q = parse_qs(urlparse(self.path).query)
            p = (q.get("path") or [""])[0]
            limit = int((q.get("limit") or ["20"])[0])
            try:
                return self._send_json(git_adapter.get_file_history(p, limit))
            except git_adapter.GitError as e:
                return self._send_json({"error": str(e)}, 400)
        if path == "/api/git/diff":
            q = parse_qs(urlparse(self.path).query)
            ref_a = (q.get("ref_a") or [None])[0]
            ref_b = (q.get("ref_b") or [None])[0]
            p = (q.get("path") or [None])[0] or None
            try:
                return self._send_json(git_adapter.get_file_diff(ref_a, ref_b, p))
            except git_adapter.GitError as e:
                return self._send_json({"error": str(e)}, 400)
        if path == "/api/git/verify":
            q = parse_qs(urlparse(self.path).query)
            sha = (q.get("sha") or [""])[0]
            return self._send_json(git_adapter.verify_commit(sha))
        if path == "/api/git/submission_commit":
            q = parse_qs(urlparse(self.path).query)
            sub = (q.get("sub") or [""])[0]
            return self._send_json(git_adapter.find_submission_commit(sub))
        if path == "/api/submissions":
            q = parse_qs(urlparse(self.path).query)
            limit = int((q.get("limit") or ["100"])[0])
            st = (q.get("status") or [""])[0]
            subs = sorted(STORE.submissions.values(), key=lambda r: r.get("ts", ""), reverse=True)
            if st:
                subs = [s for s in subs if s.get("status") == st]
            return self._send_json({"submissions": subs[:limit], "total": len(subs)})
        m = re.match(r"^/api/submissions/([^/]+)$", path)
        if m:
            rec = STORE.submissions.get(m.group(1))
            return self._send_json(rec or {"error": "not found"}, 200 if rec else 404)
        m = re.match(r"^/api/research/([^/]+)$", path)
        if m:
            kind = m.group(1)
            p = RESEARCH_DOCS.get(kind)
            if p is None:
                return self._send_json(
                    {"error": f"unknown research kind (known: {sorted(RESEARCH_DOCS)})"}, 400)
            if not p.exists():
                return self._send_json({"kind": kind, "path": str(p.relative_to(WS_ROOT)),
                                         "exists": False, "content": None,
                                         "note": "absent from disk (harness-first state); nothing fabricated"})
            data = p.read_text(encoding="utf-8")
            return self._send_json({"kind": kind, "path": str(p.relative_to(WS_ROOT)),
                                     "exists": True, "size": len(data),
                                     "sha256": hashlib.sha256(data.encode()).hexdigest(),
                                     "content": data if len(data) <= 128 * 1024 else None})
        if path == "/api/store/verify":
            res = verify_store(STORE)
            STORE.emit_event("STORE_VERIFY", actor="dashboard-user",
                             details={"ok": res["ok"],
                                      "changed": [u["unit_id"] for u in res["units"] if u["status"] != "ok"]})
            return self._send_json(res)
        if path == "/api/git/branch":
            return self._send_json(git_adapter.get_current_branch())
        if path == "/api/releases/export/preview":
            res = export_preview()
            return self._send_json(res, 200 if "error" not in res else 404)
        self._send_json({"error": "unknown endpoint"}, 404)

    def line_detail(self, lid):
        hit = STORE.line_index.get(lid)
        if not hit:
            return self._send_json({"error": "line not found"}, 404)
        uid, line = hit
        unit = STORE.units[uid]
        # revisions: seed block (positional, from stored counts) + post-seed entries (by line_id)
        revs = []
        path = unit_revisions_path(uid)
        if path.exists():
            with open(path, "r", encoding="utf-8-sig") as f:
                allrevs = [json.loads(l) for l in f if l.strip()]
            pos = 0
            for other_lid in unit["line_order"]:
                if other_lid == lid:
                    break
                pos += unit["lines"][other_lid].get("seed_rev_count", _count_seed_revisions_for(unit, other_lid))
            mine_n = line.get("seed_rev_count", _count_seed_revisions_for(unit, lid))
            if len(allrevs) >= pos + mine_n:
                revs = allrevs[pos:pos + mine_n]
            revs += [e for e in allrevs if e.get("line_id") == lid]
        # context lines
        idx = unit["line_order"].index(lid)
        prev_lid = unit["line_order"][idx - 1] if idx > 0 else None
        next_lid = unit["line_order"][idx + 1] if idx + 1 < len(unit["line_order"]) else None
        issues = [i for i in STORE.issues["issues"].values() if i.get("line_id") == lid]
        self._send_json({
            "unit_id": uid, "unit_name": unit["name"], "surface": unit["surface"],
            "line": line, "state_cat": derived_state(line), 
            "revisions": revs, "issues": issues,
            "context": {"prev": unit["lines"][prev_lid] if prev_lid else None,
                        "next": unit["lines"][next_lid] if next_lid else None},
        })

    def do_POST(self):
        path = unquote(self.path.split("?")[0])
        body = self._body()
        if "__error__" in body:
            return self._send_json({"error": body["__error__"]}, 400)
        try:
            with LOCK:
                self.route_post(path, body)
        except Exception as e:
            import traceback
            self._send_json({"error": str(e), "trace": traceback.format_exc()[-800:]}, 500)

    def route_post(self, path, body):
        if STORE_INCONSISTENT:
            return self._send_json(
                {"error": "store inconsistent (unit/index mismatch) — mutations blocked "
                          "(G4); reconcile the store and restart the server"}, 409)
        # G6 drift gate: lint/build/export/reconcile consume the audit trail as truth;
        # if it has uncommitted/untracked changes, something moved out-of-band and the
        # result would be built on unprovenanced state. Refuse until committed
        # (harness_check.py --commit) or the change is explained.
        if path in ("/api/lint/run", "/api/releases/manifest", "/api/releases/export") \
                or re.match(r"^/api/line/[^/]+/reconcile$", path):
            dirty = trail_dirty()
            if dirty:
                return self._send_json(
                    {"error": "drift gate (G6): audit trail has uncommitted/untracked "
                              "changes — reconcile (commit via harness_check.py --commit, "
                              "or route the change through the API) before this operation",
                     "dirty": dirty[:20]}, 409)
        m = re.match(r"^/api/line/([^/]+)$", path)
        if m:
            lid = m.group(1)
            actor = body.get("actor", "dashboard-user")
            res = apply_line_change(STORE, lid, body, actor=actor,
                                    note=body.get("note", ""), base_rev=body.get("base_rev"))
            if res["status"] == "applied":
                STORE.record_transaction({
                    "kind": "edit", "actor": actor, "line_count": 1,
                    "unit_ids": [STORE.line_index[lid][0]],
                    "effects_summary": "; ".join(res.get("effects", [])),
                    "submission_id": body.get("note"),
                })
            return self._send_json(res, 200 if res["status"] != "conflict" else 409)
        if path == "/api/qc":
            res = qc_action(STORE, body.get("line_id", ""), body.get("verdict", ""),
                            actor=body.get("actor", "dashboard-user"), note=body.get("note", ""))
            return self._send_json(res, 200 if res["status"] == "applied" else 400)
        if path == "/api/agent/submit":
            lines = body.get("lines", [])
            actor = body.get("actor", "agent")
            out = {"applied": [], "noop": [], "conflicts": [], "not_found": []}
            stage_bits = {f.upper() for item in lines
                          for f in ("raw", "mtl", "tr", "ed") if item.get(f) is not None}
            sub = create_submission(STORE, stage="+".join(sorted(stage_bits)) or "TR",
                                    actor=actor, note=body.get("note", ""))
            for item in lines:
                lid = item.get("line_id")
                fields = {k: item.get(k) for k in ("raw", "mtl", "tr", "ed") if k in item}
                res = apply_line_change(STORE, lid, fields, actor=actor,
                                        note=body.get("note", ""), base_rev=item.get("base_rev"),
                                        submission_id=sub["submission_id"])
                out[{"applied": "applied", "noop": "noop", "conflict": "conflicts",
                     "not_found": "not_found"}[res["status"]] if res["status"] in ("applied", "noop", "conflict", "not_found") else "noop"].append(
                    lid if isinstance(res.get("line_id"), str) and not res.get("changes") else {**{k: v for k, v in res.items()}})
            applied_ids = [x if isinstance(x, str) else x.get("line_id") for x in out["applied"]]
            if applied_ids:
                STORE.record_transaction({
                    "kind": "agent", "actor": actor, "line_count": len(applied_ids),
                    "submission_id": sub["submission_id"],
                    "unit_ids": sorted({STORE.line_index[l][0] for l in applied_ids if l}),
                    "effects_summary": f"agent submission: {len(applied_ids)} lines",
                })
            return self._send_json(out)
        if path == "/api/issues":
            desc = (body.get("description") or "").strip()
            if not desc:
                return self._send_json({"error": "description required"}, 400)
            iid, _uid = create_issue_record(
                STORE, desc=desc, severity=body.get("severity", ""),
                line_id=body.get("line_id"),
                reported_by=body.get("actor", "dashboard-user"))
            return self._send_json({"id": iid}, 201)
        m = re.match(r"^/api/issues/([^/]+)/status$", path)
        if m:
            iss = STORE.issues["issues"].get(m.group(1))
            if not iss:
                return self._send_json({"error": "not found"}, 404)
            new_status = body.get("status", "")
            allowed = {"reported", "triaged", "assigned", "correction_required",
                       "verification", "resolved", "closed_invalid", "closed_duplicate",
                       "closed_accepted"}
            if new_status not in allowed:
                return self._send_json({"error": f"bad status (allowed: {sorted(allowed)})"}, 400)
            iss["status"] = new_status
            iss["updated_at"] = now_iso()
            iss["history"].append({"ts": now_iso(), "action": f"status→{new_status}",
                                   "note": body.get("reason", ""), "by": body.get("actor", "dashboard-user")})
            STORE.save_issues()
            return self._send_json({"ok": True})
        m = re.match(r"^/api/issues/([^/]+)/link$", path)
        if m:
            iss = STORE.issues["issues"].get(m.group(1))
            if not iss:
                return self._send_json({"error": "not found"}, 404)
            lid = body.get("line_id")
            if lid and lid in STORE.line_index:
                iss["line_id"] = lid
                iss["unit_id"] = STORE.line_index[lid][0]
                iss["history"].append({"ts": now_iso(), "action": f"linked→{lid}", "note": "", "by": body.get("actor", "")})
                STORE.save_issues()
                return self._send_json({"ok": True})
            return self._send_json({"error": "line not found"}, 400)
        if path == "/api/imports/scan":
            found = scan_incoming(STORE)
            return self._send_json({"found": found})
        m = re.match(r"^/api/imports/([^/]+)/apply$", path)
        if m:
            res = import_apply(STORE, m.group(1), actor=body.get("actor", "dashboard-user"))
            return self._send_json(res, 200 if res.get("status") == "applied" else 400)
        m = re.match(r"^/api/imports/([^/]+)/reject$", path)
        if m:
            res = import_reject(STORE, m.group(1), note=body.get("note", ""))
            return self._send_json(res)
        if path == "/api/releases/run_acceptance":
            res = run_acceptance()
            return self._send_json(res, 200 if "error" not in res else 500)

        # --- lint (§10) ---
        if path == "/api/lint/run":
            data = body
            res = lint_run(STORE,
                           scope=data.get("scope") or "project",
                           line_id=data.get("line_id"), unit_id=data.get("unit_id"))
            STORE.emit_event("LINT_RUN", actor=data.get("actor", "dashboard-user"),
                             details={"scope": data.get("scope") or "project",
                                      "new": len(res.get("new", [])),
                                      "open_after": res.get("open_after")})
            return self._send_json(res, 200 if "error" not in res else 400)
        m = re.match(r"^/api/lint/(LF-\d+)/dismiss$", path)
        if m:
            data = body
            reason = (data.get("reason") or "").strip()
            f = STORE.lint_findings["findings"].get(m.group(1))
            if not f:
                return self._send_json({"error": "finding not found"}, 404)
            if f["status"] != "open":
                return self._send_json(
                    {"error": f"finding is {f['status']}, only open findings can be dismissed"})
            if not reason:
                return self._send_json({"error": "dismissal requires a reason (§10.8)"}, 400)
            f["status"] = "dismissed"
            f["dismiss_reason"] = reason
            STORE.save_lint_findings()
            STORE.emit_event("LINT_DISMISSED", actor=data.get("actor", "dashboard-user"),
                             line_id=f.get("line_id"), details={"finding": m.group(1),
                                                                 "reason": reason})
            return self._send_json({"status": "dismissed", "id": m.group(1)})
        m = re.match(r"^/api/lint/(LF-\d+)/resolve$", path)
        if m:
            data = body
            f = STORE.lint_findings["findings"].get(m.group(1))
            if not f:
                return self._send_json({"error": "finding not found"}, 404)
            f["status"] = "resolved"
            f["resolution_note"] = data.get("note", "manually resolved")
            STORE.save_lint_findings()
            STORE.emit_event("LINT_RESOLVED", actor=data.get("actor", "dashboard-user"),
                             line_id=f.get("line_id"), details={"finding": m.group(1)})
            return self._send_json({"status": "resolved", "id": m.group(1)})
        if path == "/api/lint/rules":
            data = body
            rules = data.get("rules") or {}
            for key in ("length_checks", "checks"):
                if key in rules:
                    STORE.lint_rules[key] = {**STORE.lint_rules.get(key, {}),
                                             **rules[key]}
            atomic_write_json(LINT_RULES_FILE, STORE.lint_rules)
            return self._send_json({"status": "saved", "rules": STORE.lint_rules})

        # --- reconciliation (§8.4) ---
        m = re.match(r"^/api/line/(LN-[A-Za-z0-9._-]+)/reconcile$", path)
        if m:
            data = body
            res = reconcile_edit(STORE, m.group(1),
                                actor=data.get("actor", "dashboard-user"),
                                note=data.get("note", ""))
            return self._send_json(res, 200 if res["status"] != "not_found" else 404)

        m = re.match(r"^/api/line/(LN-[A-Za-z0-9._-]+)/reaffirm$", path)
        if m:
            data = body
            res = reaffirm_line(STORE, m.group(1), data.get("stages", []),
                                actor=data.get("actor", "dashboard-user"),
                                note=data.get("note", ""))
            code = {"applied": 200, "noop": 200, "not_found": 404}.get(
                res["status"], 400)
            return self._send_json(res, code)

        # --- registries (§6) ---
        if path == "/api/registry/source":
            data = body
            res = register_source(STORE, data)
            return self._send_json(res, 200 if "error" not in res else 400)
        if path == "/api/registry/extraction":
            data = body
            res = register_extraction(STORE, data)
            return self._send_json(res, 200 if "error" not in res else 400)

        # --- release manifest (§17) ---
        if path == "/api/releases/manifest":
            data = body
            res = generate_manifest(STORE, actor=data.get("actor", "dashboard-user"))
            return self._send_json(res)
        m = re.match(r"^/api/line/(LN-[A-Za-z0-9._-]+)/preview$", path)
        if m:
            data = body
            res = preview_line_change(STORE, m.group(1), data, base_rev=data.get("base_rev"))
            return self._send_json(res, 200 if res["status"] != "not_found" else 404)
        m = re.match(r"^/api/lint/(LF-\d+)/promote$", path)
        if m:
            res = promote_lint_finding(STORE, m.group(1),
                                       actor=body.get("actor", "dashboard-user"),
                                       description=body.get("description", ""),
                                       severity=body.get("severity", ""))
            code = 404 if res.get("error") else (403 if res.get("forbidden") else 200)
            return self._send_json(res, code)
        if path == "/api/releases/export":
            data = body
            res = generate_export(STORE, actor=data.get("actor", "dashboard-user"),
                                  fmt=data.get("format") or "dict")
            return self._send_json(res, 200 if "error" not in res else 400)
        self._send_json({"error": "unknown endpoint"}, 404)

    # ---- computed views -----------------------------------------------------

    def project_overview(self):
        cats = {c: [] for c in ATTENTION_ORDER}
        cats["final"], cats["empty"], cats["out_of_scope"] = [], [], []
        reasons = {c: {} for c in ATTENTION_ORDER}
        units_summary = {}
        total_lines = 0
        content_lines = 0
        stage_counts = {"RAW": 0, "MTL": 0, "TR": 0, "ED": 0, "QC": 0, "FN": 0}
        scope = {"in_scope": 0, "oos": 0, "dead_excluded": 0}
        oos_by_status = {}
        stage_counts_in_scope = dict(stage_counts)
        for uid, u in STORE.units.items():
            ucats = {c: 0 for c in ATTENTION_ORDER + ["final", "empty", "out_of_scope"]}
            open_issues_u = 0
            last_upd = ""
            for lid, line in u["lines"].items():
                cat, detail = derived_state(line)
                ucats[cat] = ucats.get(cat, 0) + 1
                cats.setdefault(cat, []).append({"line_id": lid, "unit_id": uid, "detail": detail})
                rel = line.get("release_status", "")
                if (line.get("raw") or "").strip():
                    content_lines += 1
                    if rel == "included":
                        scope["in_scope"] += 1
                    elif rel == "excluded_dead":
                        scope["dead_excluded"] += 1
                    else:
                        scope["oos"] += 1
                        oos_by_status[rel or "unknown"] = oos_by_status.get(rel or "unknown", 0) + 1
                if cat == "needs_revision":
                    if line.get("stale"):
                        k = "stale:" + "+".join(line["stale"])
                        reasons[cat][k] = reasons[cat].get(k, 0) + 1
                    if line.get("qc", {}).get("open_findings"):
                        reasons[cat]["open findings"] = reasons[cat].get("open findings", 0) + 1
                if line.get("updated_at", "") > last_upd:
                    last_upd = line["updated_at"]
            for i in STORE.issues["issues"].values():
                if i.get("unit_id") == uid and i["status"] not in ("resolved", "closed_invalid", "closed_duplicate", "closed_accepted"):
                    open_issues_u += 1
            units_summary[uid] = {"cats": ucats, "open_issues": open_issues_u, "last_updated": last_upd}
            total_lines += len(u["lines"])
        for uid, u in STORE.units.items():
            for line in u["lines"].values():
                in_scope = line.get("release_status") == "included" and bool((line.get("raw") or "").strip())
                for s in STAGES:
                    if line["stages"].get(s) in ("done", "scene", "final", "passed"):
                        stage_counts[s] += 1
                        if in_scope:
                            stage_counts_in_scope[s] += 1
        open_issues = [i for i in STORE.issues["issues"].values()
                       if i["status"] not in ("resolved", "closed_invalid", "closed_duplicate", "closed_accepted")]
        return {
            "project": STORE.project,
            "total_units": len(STORE.units),
            "total_lines": total_lines,
            "total_content_lines": content_lines,
            "stage_counts": stage_counts,
            "scope": scope,
            "oos_by_status": oos_by_status,
            "stage_counts_in_scope": stage_counts_in_scope,
            "attention_reasons": {c: sorted(v.items(), key=lambda kv: (-kv[1], kv[0])) for c, v in reasons.items()},
            "attention": {k: v[:200] for k, v in cats.items()},
            "attention_counts": {k: len(v) for k, v in cats.items()},
            "open_issues": open_issues,
            "recent_transactions": STORE.recent_transactions(),
            "lint": _lint_summary(STORE),
        }

    def units_list(self):
        out = []
        for uid, meta in STORE.project["units"].items():
            u = STORE.units[uid]
            ucats = {c: 0 for c in ATTENTION_ORDER + ["final", "empty", "out_of_scope"]}
            open_issues = 0
            last_upd = ""
            for line in u["lines"].values():
                cat, _ = derived_state(line)
                ucats[cat] = ucats.get(cat, 0) + 1
                if line.get("updated_at", "") > last_upd:
                    last_upd = line["updated_at"]
            for i in STORE.issues["issues"].values():
                if i.get("unit_id") == uid and i["status"] not in ("resolved", "closed_invalid", "closed_duplicate", "closed_accepted"):
                    open_issues += 1
            out.append({
                "unit_id": uid, "name": meta["name"], "surface": meta["surface"],
                "order": meta["order"], "lines": len(u["lines"]),
                "cats": ucats, "open_issues": open_issues, "last_updated": last_upd,
            })
        out.sort(key=lambda x: x["order"])
        return {"units": out}

    def search(self, q, limit=25):
        nq = norm_text(q)
        if not nq:
            return []
        results = []
        for lid, (uid, line) in STORE.line_index.items():
            hit_fields = []
            for field in ("raw", "tr", "ed", "mtl"):
                v = line.get(field) or ""
                if nq in norm_text(v):
                    hit_fields.append(field)
            if hit_fields:
                results.append({
                    "line_id": lid, "unit_id": uid,
                    "unit_name": STORE.units[uid]["name"],
                    "matched_fields": hit_fields,
                    "raw": (line.get("raw") or "")[:80],
                    "tr": (line.get("tr") or "")[:80],
                    "ed": (line.get("ed") or "")[:80],
                })
            if len(results) >= limit * 4:
                break
        # rank: raw hits first, then tr, ed
        rank = {"raw": 0, "tr": 1, "ed": 2, "mtl": 3}
        results.sort(key=lambda r: min(rank[f] for f in r["matched_fields"]))
        return results[:limit]


def _count_seed_revisions_for(unit, lid):
    """Number of seed revision entries a line contributes (must mirror seed logic)."""
    n = 1  # RAW
    line = unit["lines"][lid]
    if (line.get("mtl") or ""):
        n += 1
    if line["stages"]["TR"] in ("done", "scene"):
        n += 1
    # ED rows: per-line ED rows are not stored on the line; seed wrote one entry
    # per stage-map row plus none for scene-era. We stored ed_rev count proxy:
    # use rev arithmetic: total rev - RAW - MTL - TR - FN(included)
    fn = 1 if line.get("release_status") == "included" and (line.get("ed") or "") else 0
    tr_part = 1 if line["stages"]["TR"] in ("done", "scene") else 0
    mtl_part = 1 if (line.get("mtl") or "") else 0
    ed_count = max(0, line["rev"] - 1 - mtl_part - tr_part - fn)
    return n + ed_count


def start_watcher(store, interval=None):
    """Background thread hot-reloading external disk changes (§5.6 live).
    A watch pass never kills the server; errors are printed and ignored."""
    if interval is None:
        interval = WATCH_INTERVAL

    def loop():
        while True:
            try:
                with LOCK:
                    changes = store.scan_external_changes()
                if changes:
                    print("watcher: " + ", ".join(
                        (c["kind"] + (":" + str(c["unit_id"]) if c.get("unit_id") else ""))
                        for c in changes))
            except Exception as e:  # noqa: BLE001 — watch pass must not die
                print(f"watcher error (ignored): {e!r}")
            time.sleep(interval)

    t = threading.Thread(target=loop, name="store-watcher", daemon=True)
    t.start()
    return t


def main():
    global STORE, STORE_INCONSISTENT
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=PORT_DEFAULT)
    ap.add_argument("--seed", action="store_true")
    ap.add_argument("--reseed", action="store_true")
    ap.add_argument("--reseed-force", action="store_true",
                    help="wipe the store even if project//history/ have uncommitted changes "
                         "(an automatic snapshot is still written to exports/ first)")
    ap.add_argument("--force", action="store_true",
                    help="take over a live lockfile / shadow a serving port")
    args = ap.parse_args()

    if args.seed or args.reseed:
        # never seed/reseed under a live server (split-brain on the store)
        if LOCK_FILE.exists():
            try:
                holder = json.loads(LOCK_FILE.read_text(encoding="utf-8"))
            except ValueError:
                holder = {}
            if _pid_alive(holder.get("pid")):
                print(f"ERROR: a harness server is live (lock: {holder}). Stop it first.")
                return 2
        if args.reseed and PROJECT_FILE.exists():
            # G3: uncommitted store state must not be wiped silently
            dirty = git_porcelain([PROJECT_DIR, HISTORY_DIR])
            if dirty and not args.reseed_force:
                print(f"ERROR: --reseed refused (G3): {len(dirty)} uncommitted/untracked "
                      "path(s) under project/ or history/:")
                for ln in dirty[:20]:
                    print("  ", ln)
                print("Commit (or run harness_check.py --commit) first; "
                      "--reseed-force wipes anyway after auto-snapshotting.")
                return 3
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            snap = snapshot_store(EXPORTS_DIR / f"pre_reseed_{ts}")
            n_units = len(list(UNITS_DIR.glob("*.json")))
            n_rev = len(list(REVISIONS_DIR.glob("*.jsonl")))
            print(f"G3 auto-snapshot: {snap}  (wiping {n_units} unit file(s), {n_rev} revision log(s))")
            for p in UNITS_DIR.glob("*.json"):
                p.unlink()
            for p in REVISIONS_DIR.glob("*.jsonl"):
                p.unlink()
            for name in (PROJECT_FILE, ISSUES_FILE, IMPORTS_META_FILE):
                if name.exists():
                    name.unlink()
        return (seed_project() or 0)

    STORE = Store().load()
    # integrity: verify project.units keys == unit files; mismatch blocks mutations (G4)
    files = {p.name for p in UNITS_DIR.glob("*.json")}
    want = {unit_filename(u) for u in STORE.project.get("units", {})}
    if files != want:
        print(f"WARNING: unit file mismatch: missing={want - files}, extra={files - want}")
        print("G4: mutations are BLOCKED until this is reconciled (restart after fixing).")
        STORE_INCONSISTENT = True
    start_watcher(STORE)
    print(f"watcher: external-change auto-reload on ({WATCH_INTERVAL:g}s)")
    if not args.force:
        import urllib.request as _ur
        import urllib.error as _ue
        try:
            with _ur.urlopen(f"http://{HOST}:{args.port}/api/health", timeout=1.0) as r:
                probe = r.getcode()
        except _ue.HTTPError:
            probe = True  # an HTTP server answered, just not /api/health
        except Exception:
            probe = None
        if probe is not None:
            print(f"ERROR: port {args.port} already serving. "
                  f"Kill the stale process or pass --force to shadow it.")
            return 2
    ok, holder = acquire_lock(args.port, force=args.force)
    if not ok:
        print(f"ERROR: store lock held by a live process: {holder}. "
              "Kill it, or --force to take over.")
        return 2
    httpd = ThreadingHTTPServer((HOST, args.port), Handler)
    print(f"dashboard: http://{HOST}:{args.port}  ({len(STORE.line_index)} lines / {len(STORE.units)} units)")
    print("Ctrl+C to stop. Loopback-only; no auth.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        release_lock()


if __name__ == "__main__":
    raise SystemExit(main())

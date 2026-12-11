"""Translation Harness tests (pytest coverage for retrieval, lifecycle, lint,
and the hardening gates: seed preflight, lockfile, reseed guard, mutation gate,
closeout check).

All hermetic: store tests run against a tmp workspace; git tests build a tmp repo.
"""

import json
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))

import server  # noqa: E402
import git_adapter  # noqa: E402


def mk_line(lid, raw="テスト", tr=None, ed=None, rev=1, release_status="included",
            qc_state="none", stale=None):
    return {
        "line_id": lid, "raw": raw, "mtl": None, "tr": tr, "ed": ed,
        "provenance_note": "", "speaker": None, "status": "",
        "release_status": release_status, "release_note": "",
        "rev": rev, "tr_rev": 1 if tr else None, "ed_rev": 1 if ed else None,
        "stages": {"RAW": "done", "MTL": "none",
                   "TR": "done" if tr else "pending",
                   "ED": "done" if ed else "pending",
                   "QC": qc_state, "FN": "final"},
        "qc": {"state": qc_state, "pinned_ed_rev": None, "open_findings": []},
        "stale": list(stale or []),
        "ed_reviewed_tr_rev": None,
        "updated_at": "2026-11-24T00:00:00Z", "order": 0, "source": {},
    }


@pytest.fixture
def tmpstore(tmp_path, monkeypatch):
    for name in ("UNITS_DIR", "REVISIONS_DIR", "SUBMISSIONS_DIR", "MANIFESTS_DIR",
                 "EXPORTS_DIR"):
        d = tmp_path / name.lower()
        d.mkdir(exist_ok=True)
        monkeypatch.setattr(server, name, d)
    for name, p in {
        "PROJECT_FILE": tmp_path / "project.json",
        "ISSUES_FILE": tmp_path / "issues.json",
        "IMPORTS_META_FILE": tmp_path / "imports.json",
        "LINT_RULES_FILE": tmp_path / "lint_rules.json",
        "LINT_FINDINGS_FILE": tmp_path / "lint_findings.json",
        "REGISTRIES_FILE": tmp_path / "registries.json",
        "EVENTS_LOG": tmp_path / "events.jsonl",
        "TRANSACTIONS_LOG": tmp_path / "transactions.jsonl",
        "JOURNAL_LOG": tmp_path / "journal.jsonl",
    }.items():
        monkeypatch.setattr(server, name, p)
    for name in ("INCOMING_DIR", "PROCESSED_DIR"):
        d = tmp_path / name.lower()
        d.mkdir(exist_ok=True)
        monkeypatch.setattr(server, name, d)
    monkeypatch.setattr(server, "WS_ROOT", tmp_path)  # no CSV seeding

    uid = "U-TEST"
    lines = {
        # placeholder mismatch (fires lint until fixed via workflow engine)
        "LN-T-A": mk_line("LN-T-A", raw="こんにちは {0}", tr="Hello"),
        # shared RAW with divergent finals (L0073-class hazard)
        "LN-T-B": mk_line("LN-T-B", raw="同じ", tr="Tr B", ed="First value."),
        "LN-T-C": mk_line("LN-T-C", raw="同じ", tr="Tr C", ed="Second value.",
                          rev=2, qc_state="passed"),
    }
    unit = {"unit_id": uid, "name": "Test", "surface": "test",
            "line_order": list(lines), "lines": lines}
    server.atomic_write_json(server.UNITS_DIR / server.unit_filename(uid), unit)
    server.atomic_write_json(server.PROJECT_FILE, {
        "version": "TEST", "project": "harness-test",
        "units": {uid: {"order": 1, "name": "Test", "surface": "test"}},
    })
    return server.Store().load()


# ---------------------------------------------------------------- retrieval

def test_retrieve_line_current_state(tmpstore):
    uid, line = tmpstore.line_index["LN-T-A"]
    assert uid == "U-TEST"
    assert line["raw"] == "こんにちは {0}"
    assert line["tr"] == "Hello"
    cat, _ = server.derived_state(line)
    assert cat == "awaiting_edit"  # TR present, no ED yet


# ---------------------------------------------------------------- lint lifecycle

def test_lint_line_open_then_resolved_after_fix(tmpstore):
    server.lint_run(tmpstore, scope="line", line_id="LN-T-A")
    ph = [f for f in tmpstore.lint_findings["findings"].values()
          if f["rule"] == "placeholder_mismatch"]
    assert len(ph) == 1 and ph[0]["status"] == "open"

    # fix through the workflow engine — the apply hook re-lints automatically
    r = server.apply_line_change(tmpstore, "LN-T-A", {"tr": "Hello {0}"}, actor="t")
    assert r["status"] == "applied"
    ph2 = [f for f in tmpstore.lint_findings["findings"].values()
           if f["rule"] == "placeholder_mismatch"]
    assert len(ph2) == 1 and ph2[0]["status"] == "resolved"


def test_lint_project_idempotent(tmpstore):
    r1 = server.lint_run(tmpstore, scope="project")
    n1 = len(r1["new"])
    assert n1 > 0
    r2 = server.lint_run(tmpstore, scope="project")
    assert r2["new"] == []
    assert r2["open_after"] == sum(
        1 for f in tmpstore.lint_findings["findings"].values() if f["status"] == "open")


def test_shared_raw_conflict_fires(tmpstore):
    server.lint_run(tmpstore, scope="project")
    f = next(x for x in tmpstore.lint_findings["findings"].values()
             if x["rule"] == "shared_raw_conflict" and x["status"] == "open")
    assert f["line_id"] is None
    assert len(f["values"]) == 2


def test_dismissal_suppresses_identical_state(tmpstore):
    server.lint_run(tmpstore, scope="line", line_id="LN-T-A")
    f = next(x for x in tmpstore.lint_findings["findings"].values()
             if x["rule"] == "placeholder_mismatch" and x["status"] == "open")
    f["status"] = "dismissed"
    f["dismiss_reason"] = "placeholder intentionally dropped"
    res = server.lint_run(tmpstore, scope="line", line_id="LN-T-A")
    assert res["suppressed_by_dismissal"] >= 1
    assert not [x for x in tmpstore.lint_findings["findings"].values()
                if x["rule"] == "placeholder_mismatch" and x["status"] == "open"]


def test_lint_findings_persist_across_reload(tmpstore):
    server.lint_run(tmpstore, scope="line", line_id="LN-T-A")
    tmpstore.save_lint_findings()
    store2 = server.Store().load()
    assert len(store2.lint_findings["findings"]) == 1


def test_enrich_lint_findings_joins_live_text_and_ratio(tmpstore):
    uid, line_b = tmpstore.line_index["LN-T-B"]
    f = {"id": "LF-9001", "rule": "length_raw_to_tr", "severity": "warning",
         "line_id": "LN-T-B",
         "detail": "RAW→TL char ratio 2.0 ≥ 3.0", "unit_id": uid,
         "status": "open"}
    out = server.enrich_lint_findings(tmpstore, [f])[0]
    # live line text joined in
    assert out["raw"] == line_b["raw"] and out["tr"] == line_b["tr"]
    # ratio computed from LIVE values (same here as recorded)
    assert out["ratio"] == round(len(line_b["tr"]) / len(line_b["raw"]), 2)
    # read-only: original finding dict untouched
    assert "ratio" not in f and "raw" not in f
    # no line_id → text None; ratio falls back to the recorded number
    f2 = {"id": "LF-9003", "rule": "length_raw_to_tr",
          "detail": "RAW→TL char ratio 4.25 ≥ 3.0"}
    out2 = server.enrich_lint_findings(tmpstore, [f2])[0]
    assert out2["raw"] is None and out2["ratio"] == 4.25
    # non-ratio rule gets no ratio field value
    f3 = {"id": "LF-9004", "rule": "whitespace_edges", "line_id": "LN-T-B",
          "detail": "trailing space"}
    out3 = server.enrich_lint_findings(tmpstore, [f3])[0]
    assert out3["ratio"] is None and out3["raw"] == line_b["raw"]


def test_em_dash_not_in_raw_flag_justified_and_toggle(tmpstore):
    le = server.lint_engine
    rules = tmpstore.lint_rules

    # em dash in TR, no dash-like char in RAW -> warning finding
    flagged = mk_line("LN-X", raw="静かに言った", tr="Quietly, he said— calm.")
    f = [x for x in le.lint_line(flagged, rules)
         if x["rule"] == "em_dash_not_in_raw"]
    assert len(f) == 1 and f[0]["severity"] == "warning"

    # RAW contains ー -> dash is justified, no finding
    ok = mk_line("LN-Y", raw="おーい", tr="Hey— over there.")
    assert not [x for x in le.lint_line(ok, rules)
                if x["rule"] == "em_dash_not_in_raw"]

    # en dash also caught; check can be disabled via config
    ok2 = mk_line("LN-Z", raw="ためらい", tr="She hesitated – then spoke.")
    assert [x for x in le.lint_line(ok2, rules) if x["rule"] == "em_dash_not_in_raw"]
    off = json.loads(json.dumps(rules))
    off["checks"]["em_dash_not_in_raw"] = False
    assert not [x for x in le.lint_line(flagged, off)
                if x["rule"] == "em_dash_not_in_raw"]


# ---------------------------------------------------------------- workflow engine

def test_apply_tr_marks_stale_and_emits_event(tmpstore):
    lid = "LN-T-C"
    rev_before = tmpstore.line_index[lid][1]["rev"]
    r = server.apply_line_change(tmpstore, lid, {"tr": "New tr text"}, actor="t")
    assert r["status"] == "applied"
    line = tmpstore.line_index[lid][1]
    assert line["stale"] == ["ED", "QC"]
    assert line["rev"] == rev_before + 1
    evts = [json.loads(l) for l in open(server.EVENTS_LOG, encoding="utf-8") if l.strip()]
    assert any(e["event_type"] == "LINE_CHANGED" and e["line_id"] == lid for e in evts)


def test_reconcile_edit_creates_no_text_revision(tmpstore):
    lid = "LN-T-C"
    uid, line = tmpstore.line_index[lid]
    line["stale"] = ["ED", "QC"]
    rev_before = line["rev"]
    res = server.reconcile_edit(tmpstore, lid, actor="editor")
    assert res["status"] == "applied"
    line2 = tmpstore.line_index[lid][1]
    assert line2["rev"] == rev_before  # no text revision (§8.4)
    assert line2["ed_reviewed_tr_rev"] == line["tr_rev"]
    assert line2["stale"] == ["QC"]  # QC approval never transfers (§9.3)
    revs = list(server.REVISIONS_DIR.glob("*.jsonl"))
    assert len(revs) == 1
    entries = [json.loads(l) for l in open(revs[0], encoding="utf-8") if l.strip()]
    assert entries[-1]["stage"] == "ED" and entries[-1]["field"] is None


def test_reaffirm_clears_only_requested_stale_without_text_revision(tmpstore):
    lid = "LN-T-C"
    uid, line = tmpstore.line_index[lid]
    line["stale"] = ["TR", "ED", "QC", "FN"]
    rev_before = line["rev"]
    raw_tr_ed = (line["raw"], line["tr"], line["ed"])
    res = server.reaffirm_line(tmpstore, lid, ["TR", "FN"], actor="owner",
                               note="RAW fixed; current values re-certified")
    assert res["status"] == "applied"
    assert res["cleared"] == ["TR", "FN"]
    line2 = tmpstore.line_index[lid][1]
    assert line2["rev"] == rev_before  # no text revision created
    assert line2["stale"] == ["ED", "QC"]  # only requested stages cleared
    assert (line2["raw"], line2["tr"], line2["ed"]) == raw_tr_ed
    revs = list(server.REVISIONS_DIR.glob("*.jsonl"))
    entries = [json.loads(l) for l in open(revs[0], encoding="utf-8") if l.strip()]
    assert entries[-1]["stage"] == "REAFFIRM" and entries[-1]["field"] is None
    evts = [json.loads(l) for l in open(server.EVENTS_LOG, encoding="utf-8")
           if l.strip()]
    assert any(e["event_type"] == "LINE_REAFFIRMED" and e["line_id"] == lid
               for e in evts)


def test_reaffirm_requires_note_and_stages_must_be_stale(tmpstore):
    lid = "LN-T-C"
    uid, line = tmpstore.line_index[lid]
    line["stale"] = ["TR", "FN"]
    tmpstore.project["roles"] = {"dave": "intake", "eve": "viewer"}
    # note is mandatory (certification must be explicit)
    assert server.reaffirm_line(tmpstore, lid, ["TR"], actor="owner",
                                note="   ")["status"] == "bad_request"
    # role gate: intake cannot re-certify
    assert server.reaffirm_line(tmpstore, lid, ["TR"], actor="dave",
                                note="x")["status"] == "forbidden"
    # only stages currently stale are cleared; others -> noop
    line["stale"] = []
    assert server.reaffirm_line(tmpstore, lid, ["TR", "ED"], actor="owner",
                               note="x")["status"] == "noop"
    assert tmpstore.line_index[lid][1]["stale"] == []


def test_registry_register_and_reject(tmpstore):
    r = server.register_source(tmpstore, {"filename": "sharedassets2.assets",
                                          "size_bytes": 10})
    assert r["source_id"] == "SRC-0001"
    assert "error" in server.register_source(
        tmpstore, {"source_id": "SRC-0001", "filename": "dup"})
    assert "error" in server.register_extraction(tmpstore, {"source_id": "NOPE"})
    ok = server.register_extraction(tmpstore, {"source_id": "SRC-0001",
                                               "tool": "herai_ext"})
    assert ok["extraction_id"] == "EXT-0001"


def test_manifest_generation_and_validation(tmpstore):
    res = server.generate_manifest(tmpstore, actor="t")
    man_path = Path(res["path"])
    assert man_path.exists()
    man = json.loads(man_path.read_text(encoding="utf-8"))
    assert man["line_count"] == 3
    assert any("LN-T-A" in e for e in res["validation"]["errors"])  # QC not passed
    assert res["release_id"].startswith("REL-")


# ---------------------------------------------------------------- git adapter

def test_git_adapter_rejects_paths_outside_repo(tmp_path):
    with pytest.raises(git_adapter.GitError):
        git_adapter._require_inside_repo(tmp_path / "x.json")


def test_git_verify_and_status(tmp_path, monkeypatch):
    """Hermetic git repo: verify_commit + status against a known HEAD."""
    import subprocess
    repo = tmp_path / "repo"
    repo.mkdir()
    for cmd in (["git", "init", "-q"],
                ["git", "config", "user.email", "t@t"],
                ["git", "config", "user.name", "t"],
                ["git", "config", "commit.gpgsign", "false"]):
        subprocess.run(cmd, cwd=repo, check=True, capture_output=True)
    (repo / "f.txt").write_text("x")
    subprocess.run(["git", "add", "f.txt"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=repo, check=True, capture_output=True)
    monkeypatch.setattr(git_adapter, "REPO_ROOT", repo)
    head = git_adapter.get_current_commit()["sha"]
    assert len(head) == 40
    assert git_adapter.verify_commit(head)["exists"] is True
    assert git_adapter.verify_commit("deadbeef")["exists"] is False
    st = git_adapter.get_repository_status()
    assert st["head_sha"] == head
    assert st["branch"]


# ---------------------------------------------------------------- submissions (§3.7)

def test_submission_created_on_apply_and_persisted(tmpstore):
    lid = "LN-T-C"
    r = server.apply_line_change(tmpstore, lid, {"tr": "Sub tr text"}, actor="alice")
    assert r["status"] == "applied"
    sub_id = r["submission_id"]
    assert sub_id.startswith("SUB-H-")
    # persisted as a file in the submissions dir
    p = server.SUBMISSIONS_DIR / f"{sub_id}.json"
    assert p.exists()
    rec = json.loads(p.read_text(encoding="utf-8"))
    assert rec["submission_id"] == sub_id
    assert rec["status"] == "accepted"
    assert rec["stage"] == "TR"
    assert rec["affected_lines"] == [lid]
    assert lid in rec["line_effects"]
    # listed in the store and survives reload
    assert sub_id in tmpstore.submissions
    store2 = server.Store().load()
    assert sub_id in store2.submissions
    assert store2.submissions[sub_id]["affected_lines"] == [lid]


def test_conflict_creates_rejected_submission(tmpstore):
    lid = "LN-T-C"
    rev = tmpstore.line_index[lid][1]["rev"]
    r = server.apply_line_change(tmpstore, lid, {"tr": "x"}, actor="a",
                                 base_rev=rev + 5)
    assert r["status"] == "conflict"
    sub_id = r["submission_id"]
    rec = tmpstore.submissions[sub_id]
    assert rec["status"] == "rejected"
    assert rec["validation_status"] == "base_rev_conflict"
    # line untouched
    assert tmpstore.line_index[lid][1]["rev"] == rev
    # explicit force bypasses the conflict but is recorded as an override
    r2 = server.apply_line_change(tmpstore, lid, {"tr": "forced tr"},
                                  actor="a", base_rev=rev + 5, force=True)
    assert r2["status"] == "applied"
    assert any(e.startswith("FORCED override") for e in r2["effects"])
    line = tmpstore.line_index[lid][1]
    assert line["tr"] == "forced tr"


def test_bulk_submission_shares_one_record(tmpstore):
    sub = server.create_submission(tmpstore, stage="TR", actor="agent")
    sid = sub["submission_id"]
    r1 = server.apply_line_change(tmpstore, "LN-T-A",
                                  {"tr": "bulk a"}, actor="agent",
                                  submission_id=sid)
    r2 = server.apply_line_change(tmpstore, "LN-T-B",
                                  {"ed": "bulk b"}, actor="agent",
                                  submission_id=sid)
    assert r1["submission_id"] == sid and r2["submission_id"] == sid
    rec = tmpstore.submissions[sid]
    assert sorted(rec["affected_lines"]) == ["LN-T-A", "LN-T-B"]


# ---------------------------------------------------------------- preview (§15.3)

def test_preview_dry_run_makes_no_mutation(tmpstore):
    lid = "LN-T-C"
    uid, line = tmpstore.line_index[lid]
    rev_before = line["rev"]
    subs_before = set(tmpstore.submissions)
    r = server.preview_line_change(tmpstore, lid, {"tr": "preview tr"})
    assert r["status"] == "preview"
    assert r["changes"] == ["tr"]
    assert r["rev_after"] == rev_before + 1
    assert any("TR changed" in e for e in r["effects"])
    # nothing mutated, no submission created
    assert line["rev"] == rev_before
    assert line["tr"] != "preview tr"
    assert set(tmpstore.submissions) == subs_before
    assert not list(server.REVISIONS_DIR.glob("*.jsonl"))


def test_preview_noop_and_conflict(tmpstore):
    lid = "LN-T-C"
    uid, line = tmpstore.line_index[lid]
    r1 = server.preview_line_change(tmpstore, lid, {"tr": line["tr"]})
    assert r1["status"] == "noop"
    r2 = server.preview_line_change(tmpstore, lid, {"tr": "x"},
                                    base_rev=line["rev"] + 9)
    assert r2["status"] == "conflict"


# ---------------------------------------------------------------- roles (§14)

def test_roles_forbid_field_by_stage(tmpstore):
    tmpstore.project["roles"] = {"alice": "translator", "bob": "editor",
                                 "carol": "qc", "dave": "intake"}
    # translator may submit TR, not ED
    r = server.apply_line_change(tmpstore, "LN-T-A", {"tr": "role tr"},
                                 actor="alice")
    assert r["status"] == "applied"
    r2 = server.apply_line_change(tmpstore, "LN-T-B", {"ed": "nope"},
                                  actor="alice")
    assert r2["status"] == "forbidden"
    assert "ed" in r2["fields"]
    # editor may submit ED
    r3 = server.apply_line_change(tmpstore, "LN-T-B", {"ed": "role ed"},
                                  actor="bob")
    assert r3["status"] == "applied"
    # qc cannot edit text; unknown actors default to owner (full access)
    assert server.role_for(tmpstore, "mystery-agent") == "owner"


def test_roles_gate_qc_reconcile_and_registry(tmpstore):
    tmpstore.project["roles"] = {"carol": "qc", "bob": "editor",
                                 "dave": "intake", "eve": "viewer"}
    assert server.qc_action(tmpstore, "LN-T-C", "pass", actor="bob")["status"] == "forbidden"
    ok = server.qc_action(tmpstore, "LN-T-C", "pass", actor="carol")
    assert ok["status"] == "applied" and ok["submission_id"].startswith("SUB-H-")
    tmpstore.line_index["LN-T-A"][1]["stale"] = ["ED", "QC"]
    assert server.reconcile_edit(tmpstore, "LN-T-A", actor="dave")["status"] == "forbidden"
    assert server.reconcile_edit(tmpstore, "LN-T-A", actor="bob")["status"] == "applied"
    assert "error" in server.register_source(
        tmpstore, {"filename": "x.assets", "actor": "eve"})
    ok2 = server.register_source(tmpstore, {"filename": "x2.assets",
                                            "actor": "dave"})
    assert ok2["source_id"] == "SRC-0001"


# ---------------------------------------------------------------- journal + integrity (§13.5 / §5.6)

def test_journal_written_and_clean_reload(tmpstore):
    server.apply_line_change(tmpstore, "LN-T-A", {"tr": "j tr"}, actor="t")
    entries = [json.loads(l) for l in open(server.JOURNAL_LOG, encoding="utf-8") if l.strip()]
    ops = {}
    for e in entries:
        ops.setdefault(e["op_id"], []).append(e["status"])
    assert len(ops) == 1
    assert list(ops.values())[0] == ["started", "done"]
    store2 = server.Store().load()
    assert store2.interrupted_ops == []


def test_interrupted_op_detected_on_reload(tmpstore):
    # simulate a crashed op: started but never finished
    with open(server.JOURNAL_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"op_id": "OP-CRASH1", "ts": "2026-11-24T00:00:00Z",
                            "kind": "line_change", "status": "started",
                            "details": {"line_id": "LN-T-A"}}) + "\n")
    store2 = server.Store().load()
    assert len(store2.interrupted_ops) == 1
    assert store2.interrupted_ops[0]["op_id"] == "OP-CRASH1"


def test_store_verify_detects_external_change(tmpstore):
    res = server.verify_store(tmpstore)
    assert res["ok"] is True
    p = server.UNITS_DIR / server.unit_filename("U-TEST")
    data = json.loads(p.read_text(encoding="utf-8"))
    data["lines"]["LN-T-A"]["tr"] = "externally edited"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    res2 = server.verify_store(tmpstore)
    assert res2["ok"] is False
    assert res2["units"][0]["status"] == "changed_on_disk"


# ---------------------------------------------------------------- import flow (dashboard family)

def test_import_full_flow_creates_dash_submission(tmpstore, tmp_path):
    f = server.INCOMING_DIR / "test_import.tsv"
    f.write_text(
        "line_id\ttr\ted\nLN-T-A\tImported tr.\tImported ed.\n",
        encoding="utf-8")
    found = server.scan_incoming(tmpstore)
    assert found == ["IMP-001"]
    prev = server.import_preview(tmpstore, "IMP-001")
    assert prev["results"]
    r = server.import_apply(tmpstore, "IMP-001", actor="importer")
    assert r["status"] == "applied"
    sub_id = r["submission_id"]
    assert sub_id.startswith("SUB-DASH-")
    rec = tmpstore.submissions[sub_id]
    assert rec["based_on"] == "IMP-001"
    assert rec["affected_lines"] == ["LN-T-A"]
    assert (server.PROCESSED_DIR / "test_import.tsv").exists()
    uid, line = tmpstore.line_index["LN-T-A"]
    assert line["tr"] == "Imported tr."


# ---------------------------------------------------------------- lint §10.5 + promote §15.7

def test_duplicate_translation_rule_fires(tmpstore):
    # two distinct RAWs sharing one final (LN-T-B's final is its ED value)
    uid, _ = tmpstore.line_index["LN-T-A"]
    unit = tmpstore.units[uid]
    extra = mk_line("LN-T-D", raw="別のテキスト", tr="Tr D", ed="First value.")
    unit["lines"]["LN-T-D"] = extra
    unit["line_order"].append("LN-T-D")
    tmpstore.line_index["LN-T-D"] = (uid, extra)
    server.lint_run(tmpstore, scope="project")
    dups = [f for f in tmpstore.lint_findings["findings"].values()
            if f["rule"] == "duplicate_translation" and f["status"] == "open"]
    assert len(dups) == 1
    assert dups[0]["severity"] == "advisory"
    assert len(dups[0]["values"]) == 2


def test_lint_promote_creates_issue_and_is_one_way(tmpstore):
    server.lint_run(tmpstore, scope="line", line_id="LN-T-A")
    f = next(x for x in tmpstore.lint_findings["findings"].values()
             if x["status"] == "open")
    fid = f["id"]
    # viewer role cannot promote
    tmpstore.project["roles"] = {"eve": "viewer", "carol": "qc"}
    r0 = server.promote_lint_finding(tmpstore, fid, actor="eve")
    assert r0.get("forbidden") is True
    r = server.promote_lint_finding(tmpstore, fid, actor="carol")
    assert r["status"] == "promoted"
    iid = r["issue"]
    iss = tmpstore.issues["issues"][iid]
    assert iss["line_id"] == "LN-T-A"
    assert f"lint:{fid}" in json.dumps(iss["history"])
    # one-way: second promote returns the same issue, no duplicate
    r2 = server.promote_lint_finding(tmpstore, fid, actor="carol")
    assert r2 == {"status": "already_promoted", "issue": iid}
    assert len(tmpstore.issues["issues"]) == 1


# ---------------------------------------------------------------- export (§15.9 / §17.3)

def test_export_preview_and_generation(tmpstore, tmp_path, monkeypatch):
    master = tmp_path / "master_lines.tsv"
    rows = [
        ("こんにちは", "Hello."),
        ("ありがとう", "Thank you."),
        ("", "Orphan final without RAW"),          # excluded: empty RAW
        ("そのまま", "そのまま"),                     # excluded: identity
        ("ありがとう", "Thanks."),                 # second value for same RAW
    ]
    with open(master, "w", encoding="utf-8") as f:
        f.write("RAW_JP\tFINAL_EN\n")
        for a, b in rows:
            f.write(f"{a}\t{b}\n")
    monkeypatch.setattr(server, "MASTER_TSV", master)
    prev = server.export_preview()
    assert prev["master_lines"] == 5
    assert prev["dict_keys"] == 2          # こんにちは, ありがとう (empty/identity excluded)
    assert prev["excluded_empty"] == 1
    assert prev["excluded_identity"] == 1
    assert prev["multi_value_keys"] == 1   # ありがとう has two finals
    res = server.generate_export(tmpstore, actor="t", fmt="dict")
    assert res["status"] == "generated"
    p = server.EXPORTS_DIR / Path(res["path"]).name
    assert p.exists()
    d = json.loads(p.read_text(encoding="utf-8"))
    assert d["こんにちは"] == "Hello."
    # majority vote: ありがとう → "Thank you." (2) beats "Thanks." (1)
    assert d["ありがとう"] == "Thank you."
    # catalog format writes one row per line
    res2 = server.generate_export(tmpstore, actor="t", fmt="catalog")
    cat = (server.EXPORTS_DIR / Path(res2["path"]).name).read_text(
        encoding="utf-8").strip().splitlines()
    assert len(cat) == 4  # header + 3 lines


def test_export_missing_master_is_graceful(tmpstore, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "MASTER_TSV", tmp_path / "nope.tsv")
    prev = server.export_preview()
    assert "error" in prev
    res = server.generate_export(tmpstore, fmt="dict")
    assert "error" in res


# ---------------------------------------------------- live reload (§5.6 watcher)

def _unit_file(tmpstore):
    return server.UNITS_DIR / server.unit_filename("U-TEST")


def test_external_unit_edit_hot_reloaded(tmpstore):
    """Out-of-band disk edit is hot-reloaded by a watcher pass — no restart."""
    tmpstore.scan_external_changes()  # baseline pass (first sight)
    p = _unit_file(tmpstore)
    unit = json.loads(p.read_text(encoding="utf-8"))
    unit["lines"]["LN-T-A"]["raw"] = "改めた {0}"      # external writer, bypasses memory
    server.atomic_write_json(p, unit)
    changes = tmpstore.scan_external_changes()
    assert [c["kind"] for c in changes] == ["unit_reloaded"]
    assert changes[0]["unit_id"] == "U-TEST"
    uid, line = tmpstore.line_index["LN-T-A"]
    assert uid == "U-TEST" and line["raw"] == "改めた {0}"
    assert tmpstore.scan_external_changes() == []      # stable after sync


def test_our_own_writes_are_silent_to_watcher(tmpstore):
    """Store writes already match disk → watcher pass is a no-op (no events)."""
    tmpstore.scan_external_changes()  # baseline
    p = _unit_file(tmpstore)
    unit = json.loads(p.read_text(encoding="utf-8"))
    server.atomic_write_json(p, unit)          # identical bytes, fresh mtime
    assert tmpstore.scan_external_changes() == []


def test_external_issues_and_submissions_reload(tmpstore):
    tmpstore.scan_external_changes()  # baseline (neither file exists yet)
    p = server.ISSUES_FILE
    server.atomic_write_json(p, {"next_issue_no": 2,
                                 "issues": {"ISS-EXT-1": {"issue_id": "ISS-EXT-1"}}})
    rec = {"submission_id": "SUB-EXT-001", "actor": "external", "note": "x"}
    server.atomic_write_json(server.SUBMISSIONS_DIR / "SUB-EXT-001.json", rec)
    changes = tmpstore.scan_external_changes()
    kinds = {c["kind"] for c in changes}
    assert {"issues_reloaded", "submissions_reloaded"} <= kinds
    assert tmpstore.issues["issues"]["ISS-EXT-1"]["issue_id"] == "ISS-EXT-1"
    assert "SUB-EXT-001" in tmpstore.submissions


# ---------------------------------------------------- hardening gates (2026-12-11)

def test_seed_preflight_missing_and_complete(tmp_path, monkeypatch):
    regs = tmp_path / "regs"
    monkeypatch.setattr(server, "REGISTERS_DIR", regs)
    assert len(server.preflight_seed()) == len(server.REQUIRED_SEED_FILES)
    regs.mkdir()
    for n in server.REQUIRED_SEED_FILES:
        (regs / n).write_text("", encoding="utf-8")
    assert server.preflight_seed() == []


def test_fallback_raw_sub_from_registers():
    subs = {"SUB-RAW-002": {"STAGE": "RAW"}, "SUB-RAW-001": {"STAGE": "RAW"},
            "SUB-ED-009": {"STAGE": "ED"}}
    assert server._fallback_raw_sub(subs) == "SUB-RAW-001"
    assert server._fallback_raw_sub({}) == "SUB-RAW-SEED"
    assert server._fallback_raw_sub(None) == "SUB-RAW-SEED"


def test_lockfile_live_pid_refuses_stale_takes_over(tmp_path, monkeypatch):
    import os
    lock = tmp_path / "harness.lock"
    monkeypatch.setattr(server, "LOCK_FILE", lock)
    lock.write_text(json.dumps({"pid": os.getpid(), "port": 1}), encoding="utf-8")
    ok, holder = server.acquire_lock(8377)
    assert not ok and holder["pid"] == os.getpid()
    lock.write_text(json.dumps({"pid": 0x7FFFFFF0, "port": 1}), encoding="utf-8")  # dead pid
    ok, holder = server.acquire_lock(8377)
    assert ok and holder is None
    assert json.loads(lock.read_text())["pid"] == os.getpid()
    server.release_lock()
    assert not lock.exists()


def test_pid_alive_sanity():
    import os
    assert server._pid_alive(os.getpid()) is True
    assert server._pid_alive("nonsense") is False
    assert server._pid_alive(-1) is False


def test_parity_report_graceful_and_counts(tmpstore, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "MASTER_TSV", tmp_path / "nope.tsv")
    assert server.parity_report(tmpstore)["available"] is False
    master = tmp_path / "m.tsv"
    master.write_text("RAW_JP\tFINAL_EN\nこんにちは {0}\tHello\n同じ\tWrong\n",
                      encoding="utf-8")
    monkeypatch.setattr(server, "MASTER_TSV", master)
    rep = server.parity_report(tmpstore)
    # LN-T-A matches; LN-T-B and LN-T-C (raw=同じ) diverge from master
    assert rep == {"available": True, "checked": 3, "divergent": 2}


def test_harness_check_c3_and_c4(tmp_path, monkeypatch):
    hc_dir = Path(__file__).resolve().parents[1]
    import sys as _sys
    if str(hc_dir) not in _sys.path:
        _sys.path.insert(0, str(hc_dir))
    import harness_check

    journal = tmp_path / "journal.jsonl"
    journal.write_text(
        json.dumps({"op_id": "op1", "status": "started"}) + "\n" +
        json.dumps({"op_id": "op2", "status": "started"}) + "\n" +
        json.dumps({"op_id": "op2", "status": "done"}) + "\n", encoding="utf-8")
    monkeypatch.setattr(harness_check, "JOURNAL", journal)
    r = harness_check.check_c3()
    assert not r["ok"] and [e["op_id"] for e in r["pending"]] == ["op1"]

    proj = tmp_path / "project"
    units = proj / "units"
    units.mkdir(parents=True)
    (proj / "project.json").write_text(json.dumps({"units": {"U:A": {}}}), encoding="utf-8")
    (units / "U_A.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(harness_check, "PROJECT_FILE", proj / "project.json")
    monkeypatch.setattr(harness_check, "UNITS_DIR", units)
    assert harness_check.check_c4()["ok"] is True
    (units / "U_A.json").rename(units / "U_B.json")
    r = harness_check.check_c4()
    assert not r["ok"] and r["missing"] == ["U_A.json"] and r["extra"] == ["U_B.json"]


def test_drift_gate_helper(tmpstore, monkeypatch):
    monkeypatch.setattr(server, "DRIFT_GATE", False)
    assert server.trail_dirty() == []
    monkeypatch.setattr(server, "DRIFT_GATE", True)
    monkeypatch.setattr(server, "git_porcelain", lambda paths: [" M project/project.json"])
    assert server.trail_dirty() == [" M project/project.json"]
    monkeypatch.setattr(server, "git_porcelain", lambda paths: None)  # not a repo → advisory only
    assert server.trail_dirty() == []


def test_scope_write_contract(tmp_path, monkeypatch):
    hc_dir = Path(__file__).resolve().parents[1]
    import sys as _sys
    if str(hc_dir) not in _sys.path:
        _sys.path.insert(0, str(hc_dir))
    import harness_check
    monkeypatch.setattr(harness_check, "in_repo", lambda: True)
    monkeypatch.setattr(harness_check, "_git", lambda args: (0, (
        " M work/retrans/scene1/values.txt\n"
        "?? exports/pre_reseed_x/project.json\n"
        " M 04. translations/master/lines.tsv\n"
        "R  old.txt -> work/scratch/moved.txt\n"), ""))
    r = harness_check.check_scope(["work/**", "exports/**"])
    assert not r["ok"]
    assert r["outside_scope"] == ["04. translations/master/lines.tsv"]
    r2 = harness_check.check_scope(["work/**", "exports/**", "04. translations/**"])
    assert r2["ok"]


def test_stage_order_g7_ed_requires_tr(tmpstore, monkeypatch):
    """G7: ED on a line with no TR value is refused loudly + recorded as rejected."""
    monkeypatch.setattr(server, "STAGE_ORDER", True)
    unit = tmpstore.units["U-TEST"]
    line = mk_line("LN-T-D", raw="未翻訳", tr=None, ed=None)
    unit["lines"]["LN-T-D"] = line
    unit["line_order"].append("LN-T-D")
    tmpstore.line_index["LN-T-D"] = ("U-TEST", line)
    res = server.apply_line_change(tmpstore, "LN-T-D", {"ed": "Too early."}, actor="t")
    assert res["status"] == "rejected" and "TR" in res["error"]
    assert line.get("ed") is None  # nothing mutated
    assert res.get("submission_id")  # rejection is auditable (§3.7)
    # TR first, then ED goes through
    res2 = server.apply_line_change(tmpstore, "LN-T-D", {"tr": " untranslated "}, actor="t")
    assert res2["status"] == "applied"
    res3 = server.apply_line_change(tmpstore, "LN-T-D", {"ed": "Fine."}, actor="t")
    assert res3["status"] == "applied"
    # config off → old behavior
    monkeypatch.setattr(server, "STAGE_ORDER", False)
    line2 = mk_line("LN-T-E", raw="x", tr=None, ed=None)
    unit["lines"]["LN-T-E"] = line2
    unit["line_order"].append("LN-T-E")
    tmpstore.line_index["LN-T-E"] = ("U-TEST", line2)
    res4 = server.apply_line_change(tmpstore, "LN-T-E", {"ed": "ok"}, actor="t")
    assert res4["status"] == "applied"

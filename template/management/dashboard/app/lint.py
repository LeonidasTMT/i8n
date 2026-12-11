"""Translation lint engine (spec §10).

Mechanical checks over canonical line content. A lint finding is NOT an issue
and never blocks a submission by default; block-severity findings gate release
manifest generation (§17.1), not editing.

Finding lifecycle (§10.8): OPEN, DISMISSED, RESOLVED, SUPERSEDED.
Findings identify the exact content state checked via content_hash (§10.6);
a later re-fire on changed content supersedes the old finding.

Rules:
  per-line:   missing_translation, untranslated_content, length_raw_to_tr,
              omission_suspect, expansion_tr_to_ed, placeholder_mismatch,
              tag_count_mismatch, whitespace_edges, line_breaks, encoding,
              terminology, em_dash_not_in_raw
  project:    shared_raw_conflict   (one flat key, many finals — the L0073 lesson)
              duplicate_translation (many RAWs, one final — §10.5 over-translation guard)

Config: project/lint_rules.json (thresholds are starting values, not law).
"""

import hashlib
import json
import re
import unicodedata
from pathlib import Path

DEFAULT_RULES = {
    "version": 1,
    "length_checks": {
        "enabled": True,
        "raw_to_tr": {"warning_ratio": 3.0, "high_warning_ratio": 4.0},
        "tr_to_ed": {"warning_ratio": 1.5},
        "omission_low_ratio": 0.15,
        "ignore_markup": True,
        "ignore_placeholders": True,
    },
    "checks": {
        "missing_translation": True,
        "untranslated_content": True,
        "placeholder_mismatch": True,
        "tag_count_mismatch": True,
        "whitespace_edges": True,
        "line_breaks": True,
        "encoding": True,
        "terminology": True,
        "shared_raw_conflict": True,
        "duplicate_translation": True,
        "em_dash_not_in_raw": True,
    },
}

PH_RE = re.compile(r"\{(\d+)\}")
TAG_RE = re.compile(r"\[[^\]\n]{1,12}\]")
DASH_RE = re.compile(r"[\u2014\u2013]")   # em dash — / en dash –
RAW_DASH_CHARS = "\u2014\u2013\u2015\u30fc"  # — – ― ー (dash-like in Japanese source)


def _norm(s):
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)
    return re.sub(r"\s+", " ", s).strip().casefold()


def _measure(s, rules):
    """Length after optional markup/placeholder removal."""
    lc = rules.get("length_checks", {})
    if lc.get("ignore_placeholders", True):
        s = PH_RE.sub("", s or "")
    if lc.get("ignore_markup", True):
        s = TAG_RE.sub("", s)
    return len(re.sub(r"\s+", "", s))


def _placeholders(s):
    return sorted(set(PH_RE.findall(s or "")))


def line_content_hash(line):
    """Stable hash of the exact content state a finding applies to (§10.6)."""
    state = {
        "raw": line.get("raw") or "",
        "tr": line.get("tr") or "",
        "ed": line.get("ed") or "",
        "release_status": line.get("release_status") or "",
    }
    blob = json.dumps(state, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def lint_line(line, rules):
    """Run per-line mechanical checks. Returns list of finding dicts (no id/status)."""
    out = []
    checks = rules.get("checks", {})
    raw = line.get("raw") or ""
    tr = line.get("tr") or ""
    ed = line.get("ed") or ""
    lid = line.get("line_id")
    in_scope = line.get("release_status") == "included" and bool(raw.strip())
    final = ed if (ed or "").strip() else tr

    def add(rule, severity, detail):
        out.append({"rule": rule, "severity": severity, "line_id": lid,
                    "detail": detail})

    if not raw.strip():
        return out  # empty line: nothing to lint

    # --- encoding (corrupt content) ---
    if checks.get("encoding", True):
        for field, v in (("raw", raw), ("tr", tr), ("ed", ed)):
            if "\ufffd" in v or any(ord(c) < 32 and c not in "\n\r\t" for c in v):
                add("encoding", "block", f"replacement/control character in {field}")

    # --- missing translation (only meaningful for release-included lines) ---
    if checks.get("missing_translation", True) and in_scope and not final.strip():
        add("missing_translation", "high", "release-included line has no TR/ED value")

    # --- untranslated content ---
    if checks.get("untranslated_content", True) and final:
        nr, nf = _norm(raw), _norm(final)
        if nr and nf == nr:
            add("untranslated_content", "warning", "translation identical to RAW")

    lc = rules.get("length_checks", {})
    if checks.get("missing_translation", True) and in_scope and final:
        rr = lc.get("raw_to_tr", {})
        warn_r = rr.get("warning_ratio", 3.0)
        high_r = rr.get("high_warning_ratio", 4.0)
        low_r = lc.get("omission_low_ratio", 0.15)
        lr_ = _measure(raw, rules)
        lt = _measure(final, rules)
        if lr_ > 0 and lt > 0:
            ratio = lt / lr_
            if ratio >= high_r:
                add("length_raw_to_tr", "warning",
                    f"RAW→TL char ratio {ratio:.1f} ≥ {high_r}")
            elif ratio >= warn_r:
                add("length_raw_to_tr", "advisory",
                    f"RAW→TL char ratio {ratio:.1f} ≥ {warn_r}")
            elif ratio < low_r:
                add("omission_suspect", "warning",
                    f"RAW→TL char ratio {ratio:.2f} < {low_r} (possible omission)")

        # TL→ED expansion (only when both exist and differ)
        if tr.strip() and ed.strip() and _norm(tr) != _norm(ed):
            warn_e = lc.get("tr_to_ed", {}).get("warning_ratio", 1.5)
            ltr, led = _measure(tr, rules), _measure(ed, rules)
            if ltr > 0:
                ratio_e = led / ltr
                if ratio_e >= warn_e:
                    add("expansion_tr_to_ed", "advisory",
                        f"TL→ED char ratio {ratio_e:.1f} ≥ {warn_e}")

    # --- placeholders ---
    if checks.get("placeholder_mismatch", True) and in_scope and final:
        pr, pt = _placeholders(raw), _placeholders(final)
        if set(pr) != set(pt):
            add("placeholder_mismatch", "high",
                f"placeholder mismatch RAW {pr} vs TL/ED {pt}")

    # --- tag counts (markup changed) ---
    if checks.get("tag_count_mismatch", True) and in_scope and final:
        tr_tags, fin_tags = len(TAG_RE.findall(raw)), len(TAG_RE.findall(final))
        if tr_tags != fin_tags:
            add("tag_count_mismatch", "warning",
                f"tag count changed RAW {tr_tags} vs TL/ED {fin_tags}")

    # --- whitespace / line breaks (advisory: some shipped values keep spaces) ---
    if checks.get("whitespace_edges", True):
        for field, v in (("tr", tr), ("ed", ed)):
            if v and (v[0].isspace() or v[-1].isspace()):
                add("whitespace_edges", "advisory",
                    f"leading/trailing whitespace in {field}")
    if checks.get("line_breaks", True):
        for field, v in (("tr", tr), ("ed", ed)):
            if v and "\n" in v:
                add("line_breaks", "advisory", f"line break inside {field}")

    # --- em/en dash not present in RAW (editorial creep) ---
    # Japanese source has no em dash; a '—' in TR/ED with no dash-like char
    # anywhere in RAW is an editorial addition and must be a conscious choice.
    if checks.get("em_dash_not_in_raw", True):
        dash_fields = [f for f, v in (("tr", tr), ("ed", ed))
                       if DASH_RE.search(v)]
        if dash_fields and not any(c in raw for c in RAW_DASH_CHARS):
            add("em_dash_not_in_raw", "warning",
                f"em/en dash '—' in {', '.join(dash_fields)} but absent from RAW "
                f"(no —/–/―/ー)")

    # --- terminology (glossary optional) ---
    gloss = rules.get("glossary") or []
    if checks.get("terminology", True) and gloss and final:
        for entry in gloss:
            tj, te = entry.get("term_jp"), entry.get("term_en")
            if tj and te and tj in raw and te not in final:
                add("terminology", "warning",
                    f"glossary term '{tj}' → expected '{te}' not in TL/ED")

    return out


def lint_shared_raw(store, rules):
    """Project-level: one RAW string with several distinct finals.

    This is the rule that catches flat-dict/shared-key collapse (L0073 lesson):
    a single runtime key can only carry one value, so divergent finals on the
    same RAW are a release hazard and must be adjudicated explicitly.
    """
    out = []
    if not rules.get("checks", {}).get("shared_raw_conflict", True):
        return out
    groups = {}
    for lid, (uid, line) in store.line_index.items():
        raw = (line.get("raw") or "").strip()
        final = ((line.get("ed") or line.get("tr")) or "").strip()
        if not raw or not final:
            continue
        key = _norm(raw)
        groups.setdefault(key, {}).setdefault(final, []).append(lid)
    for key, vals in sorted(groups.items()):
        if len(vals) < 2:
            continue
        sample = []
        for v, lids in sorted(vals.items(), key=lambda kv: -len(kv[1]))[:5]:
            sample.append({"value": v[:60], "lines": lids[:4], "count": len(lids)})
        out.append({
            "rule": "shared_raw_conflict", "severity": "warning",
            "line_id": None, "dedup_key": key[:48],
            "detail": (f"RAW shared by {sum(len(l) for l in vals.values())} lines has "
                       f"{len(vals)} distinct finals; a flat runtime key can carry only one — "
                       f"adjudicate explicitly before release"),
            "unit_id": None, "values": sample,
        })
    return out


def lint_duplicate_translation(store, rules):
    """Project-level: identical final text used for several distinct RAWs (§10.5).

    Reuse across RAWs is often legitimate (shared UI labels), so severity is
    advisory — but the over-translation passes show it must be a visible,
    reviewable list, not an invisible coincidence.
    """
    out = []
    if not rules.get("checks", {}).get("duplicate_translation", True):
        return out
    groups = {}  # norm(final) -> norm(raw) -> [line_ids]
    for lid, (uid, line) in store.line_index.items():
        raw = (line.get("raw") or "").strip()
        final = ((line.get("ed") or line.get("tr")) or "").strip()
        if not raw or not final:
            continue
        groups.setdefault(_norm(final), {}).setdefault(_norm(raw), []).append(lid)
    for key, raws in sorted(groups.items()):
        if len(raws) < 2:
            continue
        sample = []
        for r, lids in sorted(raws.items(), key=lambda kv: -len(kv[1]))[:5]:
            sample.append({"raw": r[:48], "lines": lids[:4], "count": len(lids)})
        out.append({
            "rule": "duplicate_translation", "severity": "advisory",
            "line_id": None, "dedup_key": key[:48],
            "detail": (f"final text shared by {sum(len(l) for l in raws.values())} lines across "
                       f"{len(raws)} distinct RAWs; verify intentional reuse before release"),
            "unit_id": None, "values": sample,
        })
    return out


def lint_project(store, rules):
    findings = []
    for lid, (uid, line) in store.line_index.items():
        for f in lint_line(line, rules):
            f["unit_id"] = uid
            f["content_hash"] = line_content_hash(line)
            findings.append(f)
    for f in lint_shared_raw(store, rules):
        f["content_hash"] = None
        findings.append(f)
    for f in lint_duplicate_translation(store, rules):
        f["content_hash"] = None
        findings.append(f)
    return findings

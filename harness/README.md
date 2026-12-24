# Translation Harness — generic JP→EN project dashboard + record backend

Local, single-user HTML dashboard for the translation project operating standard:
per-line **RAW → MTL → TR → ED → QC → FN** state, submission records, revision
history, lint lifecycle, git association, and release traceability. Stdlib-only
Python backend, vanilla JS frontend, no build step, loopback-only, no auth.

Projects **without an MTL engine** simply skip that slot: an agent authors TR
directly (G7 gates ED-on-TR, not MTL-on-TR), so the RAW → **TR** → ED → QC → FN
chain still holds.

**Provenance:** forked from `ikusei_i18n/management/dashboard` (Translation
Harness v2.0, 35 tests) on 2026-12-11 and generalized + hardened per
[`../archive/plans/2026-12-11_harness_hardening.md`](../archive/plans/2026-12-11_harness_hardening.md).
This folder is the **canonical copy**; `../template/management/dashboard/` is a
synced distribution copy (workspace repos must be self-contained). When upgrading
one, upgrade the other and re-run the tests in both places. `VERSION` holds the
stamp.

## Install into a workspace

```
copy i8n\harness\  →  <workspace>\management\harness\     (app/, tests/, harness_check.py, …)
```

`harness.config.json` is optional — defaults follow the workspace-template
standard tree (`management/project_registers/`, `04. translations/master/lines.tsv`, …).
Copy `harness.config.example.json` → `harness.config.json` and override anything
that differs (project name, catalog/state/patcher paths, research docs, port,
seed heuristics). Paths are absolute, or relative to `workspace_root`.

## Quickstart

```bat
cd management\harness
python app\server.py --seed        :: one-time seed from the registers (G2 preflight)
python app\server.py               :: serve at http://127.0.0.1:8377
python harness_check.py            :: closeout gate (run before every commit/closeout)
python -m pytest tests\test_harness.py -q
```

## Seed contract

`--seed` builds the store from six CSVs in `registers_dir` (config-overridable):
`line_register.csv`, `file_register.csv`, `release_line_register.csv`,
`submission_register.csv`, `submission_line_register.csv`, `qc_findings_register.csv`.
The column contract is whatever `seed_project()` in `app/server.py` reads; a
worked example of populated registers lives in ikusei_i18n git history
(`management/project_registers/` at commit `8457c88`). Missing inputs are
refused with a clear list (gate **G2**) — never a traceback.

After seed, the store is canonical for *workflow state*; translation **values**
stay canonical in the SoT master (`master_tsv`). `parity_report` (in
`/api/health`) is the advisory store-vs-master divergence count (gate **G5**).

**Store built by project tools instead of `--seed`** (extraction tooling writing
`project/units/*.json` directly): materialize `project/project.json` — the
loader only needs a `units` map of `{surface, name, order}` per unit file — and
set `release_status: "included"` on every in-scope line. `derived_state()`
gates the whole workflow on that field; anything else renders the entire store
as `out_of_scope` (proven on Akiba Idol, 2026-12-13).

## Hardening gates (the reason this fork exists)

| Gate | What it enforces | Where |
|---|---|---|
| **G1** | Audit trail is committed: nothing uncommitted/untracked under `project/`, `history/`, `imports/`; every `SUB-*.json` tracked | `harness_check.py` C1/C2 — run at closeout / as pre-commit |
| **G2** | Seed refuses with an explicit list when register inputs are missing | `server.preflight_seed()` |
| **G3** | `--reseed` refuses when the store has uncommitted changes; always auto-snapshots `project/`+`history/` to `exports/pre_reseed_<ts>/` before wiping (`--reseed-force` overrides) | `server.main()` |
| **G4** | Unit-file/index mismatch at boot blocks all POST mutations (409) until reconciled + restart | `server.STORE_INCONSISTENT` |
| **G5** | Store-vs-SoT-master parity reported on `/api/health` (advisory, never blocks) | `server.parity_report()` |
| **G6** | **Drift gate**: lint-run / release-manifest / release-export / reconcile refuse (409) while the audit trail has uncommitted/untracked changes — those operations consume the trail as truth, so unprovenanced state must be committed or routed through the API first (`drift_gate: false` in config disables) | `server.trail_dirty()` |
| **C5** | **Scoped write contract**: `harness_check.py --scope "work/**,exports/**"` fails listing every changed path outside the agent's lane (post-batch verification that a worker stayed in scope) | `harness_check.check_scope()` |
| **L6/S4** | PID lockfile (`harness.lock`) — one live server per store; stale locks are taken over; seed/reseed refuse under a live lock | `server.acquire_lock()` |

`harness_check.py --commit [-m MSG]` commits the audit trail (project/, history/,
imports/) in one step, then re-checks — submissions should never end up untracked.

## One command for agents — and order that enforces itself

`python harness.py up` is the whole onboarding: seeds if needed, starts the server
in the background, prints the URL. **`python harness.py next` is the anti-skip
oracle**: it prints the ordered list of legal next actions (commit dirty trail →
fix inconsistencies → resolve lint → translate/edit → check), so an agent never
has to remember a pipeline — it asks. `status` / `check` / `commit` / `down` /
`test` wrap the rest.

Skipping or reordering is *structurally* refused, not just discouraged:

- **G7 stage order** — ED on a line with no TR value is rejected loudly and
  recorded as a rejected submission (auditable); the RAW→MTL→TR→ED chain can't
  be punched through (`stage_order: false` in config disables).
- **G6 drift** — builds/lint/export refuse on an uncommitted audit trail.
- **G4 integrity** — mutations blocked on a broken store.
- **G2/G3** — seed refuses without registers; reseed refuses without a snapshot.

## Regenerate-only builds (project-side contract)

The harness gates *consumption* of unprovenanced state (G6) but the build side is
project-owned. Rule for every project build script (e.g. `build_release.py`):
**artifacts are always produced from the ledger/store, never edited in place — and
the build must report drift** ("N direct edits to derived files detected and
overwritten"), never squash silently. A direct edit to a derived artifact is then
provably useless; a direct edit to the ledger is caught by G1/G6 before any build
can consume it.

## What's inherited from v2.0 (keep)

Atomic writes (fsync + `.bak` + replace) · transaction journal with
interrupted-op detection · optimistic concurrency (`base_rev`) · preview dry-run
that commits nothing · submission records for accepted **and** rejected changes ·
lint engine with finding lifecycle (dismiss needs a reason) · reconcile-as-event
without text revision · roles per field/stage · research-context endpoints that
report absence instead of fabricating · release manifest = content hashes + QC
pin + git HEAD · external-change watcher with hot reload · loopback-only.

## Generalized vs ikusei (what changed in the fork)

- All project paths config-driven (`harness.config.json` / `$HARNESS_CONFIG`);
  defaults = template standard tree. No `ver200` literals anywhere.
- Seed heuristics configurable: `raw_submission_by_surface` map and
  `scene_artifact_regex` (default `/retrans/([^/]+)/`); without config, the RAW
  submission is derived from the earliest RAW row in `submission_register`.
- Project name/game/version come from config, not hardcoded.
- Frontend title/brand generic.
- Tests fully hermetic (the two ikusei-repo-touching tests were replaced with a
  tmp-git-repo equivalent); new gate tests added — 40 total.
- `run_server.bat` logs to `logs/server.log` (gitignored), no hardcoded paths.

## QC helper scripts (read-only)

`qc_scan.py [glob]` — doctrine-based mechanical sweep over the unit store
(default `project/units/scn_*.json`): empty TR, JP-kana / fullwidth-bracket
residue in TR, tag mismatch RAW-vs-TR, ellipsis-run parity, em-dash rule,
shared-RAW consistency. `qc_show.py LINE_ID...` — RAW/TR viewer by line id.
Both are read-only projections of the store; run from the dashboard dir.
(Proven on Ura Akiba's 2,565-line story pass.)

## Files

```
harness.py                    ONE-COMMAND entry: up/status/check/commit/down/test
qc_scan.py                    read-only doctrine sweep over the unit store
qc_show.py                    RAW/TR viewer by line_id
harness.config.example.json   config template (copy → harness.config.json)
harness_check.py              G1 closeout gate + C5 scope check + audit-trail auto-commit
run_server.bat                detached-safe launcher
app/server.py                 backend (Store, journal, submissions, lint, gates)
app/git_adapter.py            read-only git interface, path-confined to repo root
app/lint.py                   lint engine (shared_raw_conflict, duplicate_translation, …)
app/import_adapters/          csv/tsv/json → normalized rows
app/frontend/                 index.html, app.js, styles.css
tests/test_harness.py         40 hermetic tests
```
## Traceability pattern (register set)

- **One row per line** in a line register: id, unit, JP source, EN final,
  stage/provenance, status. Everything else (dashboards, reports, release
  manifests) is derived from this.
- **"stage" means "last stage that wrote the field"** — provenance by
  last-writer, not first-seen. Correcting a provenance tag must never change a
  value; if it does, you've edited content, not metadata.
- **Acceptance tests assert only verified facts.** If a claim isn't cheaply
  checkable (e.g., "string X is in file Y"), verify it once forensically, then
  assert exactly what's true — including negative assertions ("not present at
  the live slot"). A test asserting an unverified fact will rot.
- **Dashboard = projection of registers.** Build the UI from register data;
  commit the generated store as provenance so the dashboard is reproducible and
  diffable, not a separate source of truth.
- **Release package = final state + apply tool + acceptance tests.** The
  patcher consumes *state*, not history: clean install + final-state files →
  patched build, gated by content-level re-extract diff (asset side) and
  deterministic hash check (DLL side).

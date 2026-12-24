# Translation Harness — hardening review (2026-12-11)

Focus: gates, streamlining, duplicate work, and **loss vectors** (untracked / uncommitted /
one-command-away-from-gone). Evidence from reading `ikusei_i18n/management/dashboard/app/server.py`
(2,685 lines), its README, `.gitignore`, and the live repo state. The harness concept is good —
this is about making "things can't silently get lost" an enforced property instead of a discipline.

---

## 1. Loss vectors (ranked)

### L1 — `--reseed` is an unguarded nuke  🔴
`main()` → `--reseed` deletes **every** `units/*.json`, `revisions/*.jsonl`, `issues.json`,
`imports.json` and reseeds — with **no check** that the store has uncommitted live edits, no
auto-export, no confirmation. The README warns ("human edits made through the UI … will be
lost on reseed — export first if needed") but nothing enforces it. One typo'd flag = silent
loss of every edit made since the last seed/commit.
**Fix:** reseed must (a) run `git status --porcelain` on `project/` + `history/` and **refuse**
when dirty (override only via `--reseed-i-know` after writing an auto-export snapshot to
`exports/pre_reseed_<ts>/`), and (b) print a summary of what it's about to delete (counts).

### L2 — The store is labeled "safe to delete" but is NOT regenerable  🔴
README layout comment: `project/ — derived store (safe to delete; rebuilt by --reseed)`.
False after any UI edit: units carry live TR/ED values, revision appends, issue states, lint
dispositions. Anyone following that comment (or the "Dashboard = projection of registers"
doctrine from WORKSPACE.md) can delete irreplaceable state. Worse, after ikusei's registers
were slimmed away, `--reseed` can't rebuild at all — the comment is now doubly wrong.
**Fix:** relabel in README *and* in `project.json` metadata: `"regenerable": false` once any
live edit exists (the server can compute this: any revision entry not from the seed block).
Optionally: reseed writes the old store to `exports/` automatically before wiping (see L1).

### L3 — Submission records live untracked  🟠
`history/submissions/SUB-H-0006.json`, `SUB-H-0007.json` (+ two `.bak`s) are untracked.
Submissions are the *audit trail* — the whole point of §3.7 — yet they exist only on this disk
until someone commits. Same class: modified `history/events.jsonl`, `revisions/*.jsonl`,
`journal.jsonl` (7 files dirty right now).
**Fix:** a `harness_check.py` closeout gate (see §3 gate G1) + auto-commit path (§4).

### L4 — Seed fails with a raw traceback when inputs are missing  🟠
`seed_project()` → `_csv_rows("line_register.csv")` opens `management/project_registers/…`
with no existence check. With the registers deleted (current ikusei state), `--seed` dies with
a bare `FileNotFoundError`. Also `CATALOG_PATH`/`STATE_DIR`/`PATCHER_DIR` are hardcoded
absolute-ish workspace paths — a fresh project pointed at the harness hits the same wall.
**Fix:** startup/seed preflight listing every required input path and refusing with a clear
message ("missing seed inputs: …"), not a stack trace deep in CSV parsing.

### L5 — Unit-file mismatch is a warning, not a gate  🟡
Boot prints `WARNING: unit file mismatch: missing=…, extra=…` and then serves — writes
proceed against an inconsistent index. `verify_store()` (§5.6) detects it later but nothing
blocks commits.
**Fix:** mismatch ⇒ refuse all POST mutations until reconciled (reload or repair), surface in
`/api/health` so the frontend shows a red banner.

### L6 — `--force` enables split-brain  🟡
The port probe only catches a *same-port* server. Two servers on different ports (which is
exactly what happened historically — LESSONS L10, two ports in play) share the same on-disk
store with separate in-memory copies ⇒ last-writer-wins clobbering, and each writes `.bak`s
over the other's state.
**Fix:** replace the port probe with a **PID lockfile** (`dashboard.lock` with pid + start ts,
stale-lock detection); `--force` requires deleting the lock explicitly.

### L7 — `.bak` policy = one generation, and untracked  🟡
`atomic_write_json` keeps exactly one `.bak` per file (good for torn-write protection, useless
as history) and `project/*.bak` is gitignored. Not a loss vector by itself (git history is the
real backup) — but it reinforces that **commits are the only durable copy**, which loops back
to L3: make committing part of the harness, not a separate ritual.

### L8 — Log files escape gitignore  🟢 (noise, but it trains ignoring-untracked)
`.gitignore` has `management/dashboard/server_*.log`; the actual files are
`dashboard_server.log` / `dashboard_restart.log` — untracked forever. Pattern should be
`management/dashboard/*.log`.

---

## 2. Duplicate work the harness should absorb

1. **Convergence checking is scattered.** Value truth lives in the SoT master
   (`lines.tsv`); the dashboard store must agree; verification lives in
   `verify_convergence.py` / `qc_master.py` / `final_qc.py` (and in ikusei those files are now
   deleted). The harness should own this: an endpoint/test that diffs store values vs the
   master export and reports N divergences, project-agnostically (path from config). Then
   "dashboard says X, master says Y" becomes a checked invariant, not a LESSONS.md warning
   (L12 was exactly this dual-write gap).
2. **Seed/reseed/build_registers/seed_master is a 4-step manual chain** with ordering rules
   buried in AGENTS.md. One `sync.py` (or `python app/server.py --sync`) that runs the chain,
   one report, fail-closed at each boundary.
3. **Master export (§15.9) vs release manifest (§17) vs `build_release.py`** overlap. Export
   should emit the exact input `build_release.py` consumes, so there's one artifact boundary
   instead of two formats to keep in sync.

## 3. Gates to add (proposed `harness_check.py`, runnable standalone + as pre-commit)

- **G1 closeout gate** — fails if any of:
  - untracked or modified files under `history/` or `project/` (the audit trail must be committed);
  - every `SUB-*.json` on disk is tracked in git (catches exactly the SUB-H-0006/0007 case);
  - store `state_rev` diverges from HEAD without a matching submission record;
  - `journal.jsonl` has started-without-done ops (§13.5 recovery list non-empty).
- **G2 seed preflight** — all register/export inputs exist; clear refusal otherwise (fixes L4).
- **G3 reseed guard** — dirty-tree refusal + auto-export (fixes L1).
- **G4 mutation gate** — unit/index mismatch blocks POSTs (fixes L5).
- **G5 value-parity gate** — store vs SoT master divergence count reported on every seed/sync
  and on `/api/health`; nonzero = yellow banner until explained (absorbs duplicate-work item 1).

## 4. Streamlining

- **S1 auto-commit submissions.** After each submission batch (or on `harness_check --commit`),
  `git add history/ project/ && git commit -m "harness: SUB-… N lines"`. The submission record
  already stores `_git_head_short()` — but that HEAD can never contain the record itself.
  Auto-commit closes the loop and makes the git-association feature honest. (Optional push;
  never force.)
- **S2 "unsaved work" indicator.** Health/frontend shows: dirty file count under history/ +
  project/, age of last commit. The ikusei incident (weeks of work, docs describing a repo
  that no longer exists) is precisely invisible-uncommitted state; make it visible.
- **S3 project-agnostic config.** `project.json` gains a `sources` block (registers dir, SoT
  master path, release dir). The harness is currently welded to one workspace layout; with
  config it drops straight into `i8n/template/` and the three new game workspaces start with
  it instead of retrofitting (this was plan item A3.4 — the loss analysis above is *why* it
  matters: retrofit happens after 8k lines of state exist).
- **S4 lockfile + log hygiene** (L6, L8) — small, do with S3.

## 5. What's already good (keep)

Atomic writes with fsync + `.bak` + `os.replace` · journal with interrupted-op detection ·
optimistic concurrency (`base_rev`) on line edits · preview dry-run that commits nothing ·
loopback-only, no build step · hermetic tests (35 green) · lint dismissal requires a reason ·
reconcile-as-event without text revision · external-change watcher.

## 6. Suggested build order (applies to the template port, so the 3 new games inherit it)

1. G2 + G3 + L8 (small, prevent the two worst losses) — ~half a day.
2. `harness_check.py` with G1/G4, wired as pre-commit — ~half a day.
3. S3 config + template port, then G5 parity gate against the SoT master — 1 day.
4. S1 auto-commit + S2 health indicator — remainder.

For ikusei specifically: don't retrofit until the P0 tree question is settled; the value here
is landing these in the **template** so Ura Akiba / AKIBA Idol / Kakurenbo never reproduce the
failure modes found above.
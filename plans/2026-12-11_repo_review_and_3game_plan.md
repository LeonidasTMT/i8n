# Repo review + three-game translation plan (2026-12-11)

Scope of review: `i8n` (this repo), `ikusei_i18n` (translation repo + Translation
Harness v2.0), `nagisa_i18n`, `jiraichan_i18n`, and the three incoming games:

| Game | Path | Engine | Text format |
|---|---|---|---|
| Ura Akiba (あきば2, 2005) | `Docker_Containers/Ura Akiba_DL/ゲーム` | KiriKiri2 / KAG | `data.xp3`, CP932 `.txt`/`.ks` |
| AKIBA Idol (2012) | `Docker_Containers/akiba_idol_ADV` | KiriKiri2 / KAG | `data.xp3` + existing `patch.xp3`, CP932 |
| Himitsu no Kakurenbo (2015) | `Docker_Containers/Himitsu no Kakurenbo` | **NW.js + Almight engine 4.0** | app **zip embedded in the .exe**, UTF-8 KAG `.ks` |

---

## Part A — Review findings & suggested improvements

### A1. `ikusei_i18n` — P0: working tree diverged from HEAD, docs now describe a repo that no longer exists

`git status` shows **6,183 tracked files deleted, unstaged** (`01. docs/`, `03. extraction/`,
`management/project_registers/`, most of `work/` — retrans, scenarios, backups, qc…),
plus 45 modified and 23 untracked. Last commit `8457c88` (2026-11-26) still contains all of it.

Consequences observed today:

- `management/dashboard` **cannot `--seed`/`--reseed`**: its source `management/project_registers/` is gone.
  (`tests/test_harness.py` still passes — 35/35 — because the tests use a hermetic tmp workspace, which is
  good design but masks the live breakage.)
- `AGENTS.md` routing table points at deleted paths as *the one allowed path* for jobs:
  `work/scenarios/apply_scenario.py`, `management/project_registers/build_registers.py`,
  `work/retrans/registry/`, `03. extraction/bisect/maps/…`. A fresh session following DOX would
  immediately hit missing files.
- Dashboard README quickstart references the missing registers dir.

**Fix (pick one, then make docs match):**
1. If the slimming was intentional (post-SoT pivot: `04. translations/master/` + `dict.json` +
   `07. releases/` survived): **commit the deletions**, then rewrite `AGENTS.md`, `TRACKER.md`,
   dashboard README, and the routing table to the slim reality (SoT master → build_dict →
   build_release is the only live chain; everything else is git history).
2. If not intentional: `git restore .` (nothing is staged; `git checkout -- .` + clean untracked review).

Either way: commit the surviving untracked items (`SUB-H-0006/0007` + `.bak`s, `p3_*` comparison
artifacts) or move them under `work/archive/` per the repo's own append-only rule.

### A2. `ikusei_i18n` — P1: AGENTS.md is unreadable as a contract

149 lines of multi-hundred-word paragraphs; the "Current state" section alone is ~1,500 words.
It violates its own DOX style rules ("keep docs concise… stable contracts, not diary entries")
and makes the P0 above likely (stale docs are what you get when docs are a diary).

Suggested: split into `AGENTS.md` (contract + routing table, ≤80 lines) + child docs:
`docs/STATE.md` (dated current-state paragraphs, newest first), `docs/HARNESS.md`,
`docs/DEPLOY.md`. DOX contract exists ("Child DOX Index: None yet") — actually create the children.

### A3. Translation Harness v2.0 — assessment + improvements

State: spec-complete per AGENTS.md (submissions, git association, lint lifecycle, transaction
journal, roles, preview dry-run, release manifests), loopback-only, no build step, 35 tests green.
Solid. Improvement list, in priority order:

1. **Fail-closed on missing seed inputs.** `--seed` with absent `project_registers/` should error
   loudly with the expected paths (today it would just fail somewhere inside). Same for
   `/api/releases` artifacts whose files were deleted.
2. **`.gitattributes` + LF/CRLF discipline.** `git diff` warns LF→CRLF on ~45 files
   (history jsonl, tools sources). Add `* text=auto` + `*.jsonl text elf=lf` (or explicit
   per-class rules) and renormalize once; the harness stores byte-exact values, so line-ending
   policy must be explicit, not autocrlf-default.
3. **Submission → commit automation.** Submissions are JSON artifacts; the "git association"
   feature maps SUB-id → commit, but the commit itself is manual. Auto-commit (or a
   `harness_fix.py`-style one-command "submit + commit + verify") closes the loop.
4. **Port the harness into `i8n/template/`.** The template predates harness v2. New projects
   (the three below) should start with registers + dashboard + submission journal + lint rules
   already wired, instead of retrofitting after 8k lines exist.
5. Minor: gitignore `dashboard_*.log`; resolve the two `SUB-H-000*.json.bak` duplicates.

### A4. `i8n` (this repo) — improvements

Strengths: engine-family organization, doctrine (`TRANSLATION.md`) that is genuinely good,
krkr tools proven end-to-end. Gaps found during this review:

1. **No inventory command.** `xp3_extract.py` extracts but doesn't answer "what text is in here,
   how much, what encoding" — I hand-rolled that during this review (it's ~30 lines on top of
   `Xp3Archive`). Promote it: `xp3_inventory.py <archive>` → per-top-dir counts/bytes of
   `.txt/.ks/.tjs`, encoding probe per file, story-vs-system split. Needed per game before
   scoping, and reusable forever.
2. **Tools are named `*_example.py`.** For real projects, generalize `build_ui_example.py` /
   `reflow_example.py` into parameterized CLIs (input catalog + pairs file + budget), or at
   minimum document "copy → re-point the PAIRS list" as the intended use. The example scripts
   currently hardcode one game's pairs.
3. **`xp3_extract.py` raises on MZ-prefixed archives.** Fine for the two incoming games (both
   plain-mark), but the failure message should say *why* and point to the fix (strip prefix /
   use proper tooling). Add a zlib index-read test (already supported) to a selftest.
4. **No save-data tooling** despite WORKFLOW §8 documenting the `.ksd` format in detail.
   A small `ksd_inspect.py` (find stream, parse 21-byte header, inflate, list human-readable
   strings) would turn a documented-manual procedure into a checkable one.
5. **No NW.js/Almight engine folder** — see Part B3; it becomes `i8n/nwjs/` once proven.
6. **No self-tests at all.** Add `tools/selftest.py`: extract→pack→re-extract round-trip on a
   generated mini-archive; that guards the packer before any real patch depends on it.

### A5. Other repos

- `nagisa_i18n`: clean (3 untracked), last commit 2026-08-31. No action beyond keeping it as the
  frozen reference stack (its `work/downloads/` still matters as bootstrap source).
- `jiraichan_i18n`: **not a git repo** (no history). Given it holds translation state, init +
  initial commit + remote, same pattern as the others. Low effort, removes a whole class of loss.
- `i8n` itself: clean, sensible. Add this `plans/` area to the README index (done in this commit).

---

## Part B — Translation plan: three games

Shared doctrine: `TRANSLATION.md` (faithful translation, pause structure, honorifics),
`krkr/WORKFLOW.md` for the two xp3 games, `WORKSPACE.md` straggler contract for all three
workspaces, built from `i8n/template/`.

### B0. Order & rationale

1. **Ura Akiba first** — smallest story (6 files), no existing patch (clean `patch.xp3` from
   scratch), 2005 KAG (simplest tag set). Establishes the repeatable krkr recipe.
2. **AKIBA Idol second** — larger story (31 files) and the only wrinkle: it **ships a
   `patch.xp3`** (Config.tjs 26 KB + 3 png). Our patch must be built by *extending that
   archive* (repack its 4 entries + ours into one new `patch.xp3`, backed up first) — a
   second archive name is not guaranteed to be loaded by this 2012 build. Also: its
   `patch.xp3` already shadows `system/Config.tjs`, so window-title changes must merge into
   *that* Config.tjs, not the one in `data.xp3`.
3. **Himitsu no Kakurenbo last / parallel tooling track** — different engine; smallest script
   volume but the only genuine unknowns (exe-embedded zip repack, Almight UI).

### B1. Ura Akiba (xp3, KAG 2005)

Profile (measured today): `data.xp3` 237 MB, 744 entries. Story: 6 CP932 `.txt` under
`scenario/akiba2/` (≈184 KB; largest 50 KB). Scenario `.ks`: 14 files ≈95 KB — **triage
required**: `first/rain/snow/zoom/rclick_tjs/_cgmode/_fename/_gvolume/_hmode/_macro/_name/
_playvoice/_roll/_title` look like KAG-template system/demo scripts; `rclick_tjs.ks` and
`rain/snow/zoom` are likely stock demos (verify whether reachable in play before translating).
`system/`: 21 `.tjs` ≈404 KB (menus/config UI — translate player-facing half only). 547 wav +
147 png (untouched). `extrans.dll` present — legacy text-conversion plugin; confirm it doesn't
transform scenario text at runtime (boot-test will show).

Steps (krkr WORKFLOW §1–§8, workspace `uraakiba_i18n/` from template):
1. Source registry + sha256; workspace skeleton; `01. docs/` pipeline doc.
2. Extract + inventory (new `xp3_inventory.py`) + triage table (story / system-UI / dead demo).
3. Glossary + character bible (2 named leads + cast; story is Cosplay/store-thief/park/no-money
   arc structure — read through before translating anything).
4. MTL: Sugoi Offline_Japan driver (fork from ikusei; key prefix `uraakiba:`), positional join
   with line-count gate.
5. Edit pass in narrative order (6 scenes), QC per `krkr/QC.md`: CP932 round-trip, NO-MATCH
   net, tag/placeholder parity, half-width reflow budget (measure the message box from
   `system/Config.tjs` / message layer, don't assume 48).
6. Pack `patch.xp3` (changed files only, CP932, bare names shadow `system/`), verify:
   entry set, CP932 decode, only-additions vs prior known-good, no JP leftovers in scope.
7. Boot-test: title caption (Config.tjs `System.title`), menus, `*_01|プロローグ` label
   display names in save/load, `savedata/krkr.console.log` clean.
8. Release: `patch.xp3` + install notes in `07. releases/`.

Estimate: ~4–6k prose lines. One of the two straightforward ones.

### B2. AKIBA Idol (xp3, KAG 2012)

Profile: `data.xp3` 180 MB, 822 entries. Story: 31 CP932 `.txt` under `scenario/akiba/`
(≈196 KB, chapter files 0100→1902). Scenario system `.ks`: `_cgmode/_exLoad/_gvolume/
_isExistBM/_macro/_playvoice/_qload/_title` + `first.ks`. `system/`: 21 `.tjs`.
**Existing `patch.xp3`**: `Config.tjs` (26 KB) + 3 png — official patch; must be preserved
and merged (see order rationale). One 157-byte `.txt` entry with a license-warning *name* —
leave untouched. `ゲーム内ＣＧデータ/` at top level = loose jpgs, no text.
`krkr.cf` = engine config (unicode-escaped options; verify font/box settings for reflow).

Same 8-step pipeline as B1 with two deltas:
- **Patch merge step** in §5: back up shipped `patch.xp3` → rebuild it with its 4 original
  entries + our changed files → install → re-verify from disk (entry count = 4 + ours).
- **Config conflict**: title/UI strings live in the *patched* `Config.tjs`; diff
  `patch:Config.tjs` vs `data:system/Config.tjs` first and edit the winner.
- 2012 KAG may use kag3 tag extensions (`set_bg` with `rule=`/`time=` params seen already) —
  tag-parity lint must treat unknown-but-functional attributes as bytes-not-prose.

Estimate: ~6–8k prose lines across 31 chapters.

### B3. Himitsu no Kakurenbo (NW.js + Almight 4.0 — the "pak" one)

**Correction to the working assumption: the text is NOT in `nw.pak`.** `nw.pak` is the stock
Chromium resource pak (untouched). Verified structure:

- The 97 MB exe is NW.js with the **app package as an embedded zip** (central directory ends
  at the final byte; 278 entries: `package.json`, `almight.json` (engine manifest,
  `ID: sage_kakurenbo`), `data/game/*` and `data/lib/*`).
- Story: **UTF-8** KAG-family `.ks` — `af09d1…ks` (88 KB), `f94d…ks` (61 KB),
  `68a850…ks` (595 B, title/meta calls) + one extension-less 14 KB file (almost certainly
  `storage="macro.ks"` target — confirm). ≈155 KB total ≈ maybe 3–5k lines. Smallest of the three.
- UI strings live in the **JS/HTML layer**, not the `.ks`: `data/lib/dest/almight*.js`
  (engine, incl. `almight.js` + `almight.lib.js` + minified), `data/lib/plugin/*.html`
  (title/save/load/setting/scene/history/cgmode/sidebar), `data/lib/config/almight.config.js`,
  `data/i18n/ja/app.json` (window title/author/thumb). The engine ships an `i18n/<lang>/`
  convention — **investigate whether Almight 4.0 supports adding `i18n/en/` as a supported
  language path**; if yes, UI translation may be configuration, not code surgery.
- Save data: `dom_storage_quota` in package.json → **NW.js DOM storage (LevelDB)**, so old
  saves will hold JP strings (same lesson as krkr §8, different mechanics).

Plan (new engine folder `i8n/nwjs/` once proven; workspace `kakurenbo_i18n/`):
1. **Repack feasibility spike (the whole risk, do it first).** Build
   `tools/nwjs_zip_repack.py`: open exe as zip, replace entries, rewrite central directory,
   reassemble `exe-prefix + new-zip`. Test on a copy: byte-identical round-trip with zero
   content changes, then boot the game and confirm it starts and reaches title. If the loader
   validates anything (unlikely, but prove it), fall back to: ship extracted `package.nw` +
   stock NW.js runtime launcher, or 7z-SFX rebuild. Gate: game boots from patched copy.
2. Extract + inventory `.ks` + JS/HTML UI strings (UTF-8, so no CP932 traps — but *do* check
   for BOM and CRLF; KAG tags here are KAG-ex-derived: `[title name=…]`, `[call storage=…]`).
3. Same doctrine pipeline: glossary/character doc → Sugoi MTL (`kakurenbo:` prefix) →
   narrative edit pass → QC (tag parity: `[r]`, `[cm]`, `[current page=…]`, `storage=` names
   are functional bytes).
4. UI translation: prefer the engine's i18n mechanism if present; else patch
   `data/lib/plugin/*.html` + config strings in the zip repack.
5. Window title (app.json TITLE) + `[title name=…]` in the .ks + document DOM-storage save
   caveat (old saves keep JP).
6. Verify = round-trip zip diff (only intended entries changed) + boot test + play-through of
   one scene with history/save/load panels open.

Risks: (a) exe-zip repack format (spike resolves in an hour); (b) Almight's minified JS may
hold UI strings without a clean i18n seam (fall back to translating only the plugin HTML +
config, leave engine-internal strings JP — matches scope discipline); (c) the extension-less
file's role must be confirmed before assuming it's macros-only.

### B4. Shared pipeline mechanics (all three)

- **Workspaces**: `Docker_Containers/<game>_i18n/` from `i8n/template/`; source game trees
  immutable; straggler-deletability contract; nothing game-sized in git.
- **MTL**: reuse the frozen Sugoi Offline_Japan driver pattern (`tools/run_sugoi_offline_translate.py`
  from ikusei — fork, re-point I/O names per game; distinct filenames so no cross-talk with
  ikusei/nagisa).
- **Provenance**: RAW → TRIAGE → MTL → EDITED → FINAL with frozen artifacts per boundary;
  code-owned FIXES maps; positional joins gated on line counts.
- **Harness**: if A3.4 lands first, each workspace gets the dashboard scaffold from day one;
  otherwise run the lighter register-TSV pattern and adopt the dashboard at edit-pass start.
- **Per-game estimate** (script volume): Ura Akiba ≈184 KB, AKIBA Idol ≈196 KB story (+ system
  UI), Kakurenbo ≈155 KB (+ JS/HTML UI). All three are small-to-medium; the xp3 pair can run
  the same tooling concurrently, Kakurenbo serializes on the repack spike.
- **Acceptance per game**: verify gates green (only-additions proof, encoding clean, tag parity)
  + boot test + one-scene play check + release record with hashes.

### B5. Suggested sequencing (unattended → attended)

| # | Task | Blocks on |
|---|---|---|
| 0 | ikusei_i18n P0 decision (commit deletions vs restore) + doc rewrite | user intent — **ask** |
| 1 | `i8n`: inventory tool + packer selftest + ksd_inspect | nothing |
| 2 | Ura Akiba workspace + stages 1–3 (extract/triage/glossary) | 1 |
| 3 | Kakurenbo repack spike | nothing — run early |
| 4 | Ura Akiba MTL + edit pass | 2 |
| 5 | AKIBA Idol workspace, patch.xp3 merge design | 1 |
| 6 | Kakurenbo pipeline (if spike green) | 3 |
| 7 | Harness → template port (A3.4), .gitattributes, jiraichan git init | nothing |

Immediate question for the user (only real decision needed): **A1 — were the ikusei_i18n
deletions intentional?** Everything else in this plan can proceed without input; nothing here
modifies game trees or the ikusei repo until that answer exists.
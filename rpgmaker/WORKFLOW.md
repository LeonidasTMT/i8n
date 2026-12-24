# WORKFLOW — RPG Maker MV

The pipeline proven on a shipped MV bundle. Steps are ordered; each one
leaves an artifact the next one reads.

## 0. Inventory

List the bundle: `www/data/Map*.json` count, `CommonEvents.json` size,
`js/plugins.js` entry count, `www/js/plugins/*.js`. Note the game title from
`System.json` (`gameTitle`) and the circle/author from the store page.

## 1. Engine-order dump (the review unit)

`tools/seq_dump.cjs` (see `tools/README.md`) walks the game the way the engine
runs it, not the way files are ordered:
maps in play order, events in index order, pages in order, called common
events inlined at the call site, flag/variable-gated pages resolved against a
known save state. Emit JP and current EN paired, with a `ctx:` header naming
map, event and common event. One file per map plus `common.txt`, plus a
concatenated `ALL.txt`.

Why engine order: choice branches, gate pages and repeated capture scenes only
make sense in execution order; file order scrambles them and hides dead gates.

## 2. Dedup by unique JP

`tools/dedup_dump.cjs` collapses the dumps to unique JP lines in first-
appearance order, keeping an occurrence count and the ctx of first appearance.
Repeated encounter scenes collapse hard — a map's worth of engine lines can
reduce to a handful of unique strings (measured collapses: the proven run's
case study). **Review and translate unique lines, never per-occurrence lines.**

## 3. Catalog

One row per unique string: hash key, `jp`, `mtl`, `edited`, `status`
(RAW/MTL/EDITED/FINAL), `provenance` (rawKeys pointing back into the source
JSON files), `count`. Manage with `tools/db.cjs get-field / set-field …
--reason "…"`. The catalog is the source of truth; dumps, TSVs and `www/data`
are derived.

## 4. MTL then edit

Batch machine-translate the RAW rows offline, then run the edit pass against
the governing gate (`i8n/prompts/EDITORIAL_PROMPT.md`): structure and
communicative function before English quality; two-pass parse check
(transitivity, を path vs direction, voice, らしい/んだ evidentials, tense
stance, subject/staging, name/self-reference, terminals). The MTL row is only
the floor — pass 1 faithful, pass 2 best-flowing English.

## 5. Apply

Findings arrive as TSV rows `dumpfile, line, jp, en_current, verdict,
en_proposed, reason`. `tools/apply_review.cjs` resolves each row to catalog
keys by JP + current EN (occurrence disambiguation when a string repeats),
writes EDITED rows, and reverse-patches `www/data` in place. `--dry` first.
(Findings rows and their adjudication record live in the project workspace.)

## 6. Reflow and install

MV's message window wraps at display time, so deploy-time rewrap was never
needed in the proven run; if a playtest shows a line clipped or badly
engine-wrapped, rewrap that line by hand. The rewrap core (`reflow_text`) is
KAG-lineage: `krkr/tools/reflow_example.py` in this repo, the live one in the
KAG workspaces' `tools/krkr/make_patch.py`. Install =
copy patched `www/data` and `www/js` into the game bundle. `plugins.js`
changes need a game relaunch; `www/data` changes do not.

## 7. QC

Grep `www/data` for residual JP outside known name fields — and grep the
config-driven surfaces the dump never sees (`System.json` terms,
`plugins.js` params, `js/plugins/*.js` JA header blocks; see QC item 10);
re-run the dedup dumps so they reflect new EN; playtest screenshots for
layout (long EN lines in fixed-width windows); verify every applied row kept
its inline tags.

## Ship

The bundle folder (Game.exe + `www/`) is self-contained: shipping it ships the
translation. The repo workspace (catalog, tools, dumps) is provenance and
reuse, linked from the release post — not part of the runtime.
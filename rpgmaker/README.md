# RPG Maker MV / NW.js — JP→EN workflow

Proven on a shipped RPG Maker MV bundle (NW.js folder): full dialog + UI
translation. Incident record: `archive/case_studies/rpgmaker.md`.

An RPG Maker MV game is not an archive game: everything player-visible lives
as plain JSON and JS under `www/`. That makes this the easiest engine family to
translate — and the trap is that the same plainness lets naive scripts eat
backslashes, tags and array brackets.

## Files

- [`WORKFLOW.md`](WORKFLOW.md) — the pipeline, step by step.
- [`FORMAT.md`](FORMAT.md) — where text lives: `www/data/*.json` event command
  lists, `System.json` terms, `plugins.js` parameters, LZ-compressed saves.
- [`ENCODING.md`](ENCODING.md) — UTF-8 JSON, console codepage traps, rpgsave
  LZ-base64.
- [`QC.md`](QC.md) — lessons learned: eaten tags, eaten backslashes, eaten
  brackets, dead gates, repeated lines.
- [`tools/`](tools/) — `db.cjs` (catalog), `dedup_dump.cjs` (unique-line
  dumps), `apply_review.cjs` (findings TSV → catalog → reverse patch).

## Where the proven copy lives

The proven project workspace keeps engine-order dumps, the catalog and the
apply pipeline; the shipped bundle is a self-contained NW.js folder, and
shipping it ships the translation because every change lands in `www/data`
and `www/js`. See the case study for the concrete paths of the proven run.
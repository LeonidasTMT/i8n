# RPG Maker MV / NW.js — JP→EN workflow

Proven on RJ316854 (見習い魔女と魔物退治, かんてら屋): full dialog + UI
translation of an RPG Maker MV bundle shipped as an NW.js folder.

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

Project workspace `RJ316854_i8n`: engine-order dumps under
`work/editorial/seq/`, catalog under `catalog/`, apply pipeline
`work/apply_review.cjs`, forum draft `work/rj316854_forum_post.md`. The
shipped bundle is the twin runtime folder `RJ316854/` (Game.exe + `www/`);
shipping that folder ships the translation, because every change lands in
`www/data` and `www/js`.
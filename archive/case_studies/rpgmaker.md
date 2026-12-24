# Case study — RPG Maker MV pass (RJ316854, 見習い魔女と魔物退治, かんてら屋)

Historical record. Not onboarding; load only when troubleshooting a similar
technical problem.

## Repeated-scene collapse

Map007's 372 engine lines were the same 11 strings repeated per encounter;
Map008 and Map006 behaved the same. Reviewing per-occurrence lines burned
compute for nothing. Fix: dedup dumps by unique JP before review; the collapse
ratios (372→11, 312→11, 336→11) are the measured evidence.

## Eaten backslashes in GetInformation templates

17 GetInformation parameter templates lost their backslashes when a rewrite
script passed them through a JS string literal (`\I[_icon]_num` became a real
newline). Fix: build backslashes with `String.fromCharCode(92)`; verify with a
raw grep for `\\I[` / `\\C[` afterwards.

## plugins.js opening bracket

Two rewrites of `plugins.js` dropped the array's opening `[`. Fix: re-parse
from `src.indexOf('[{')`, count entries, confirm the file parses before
shipping.

## Dead gate: Franz's conversation

Franz's village dialog sits on page 1 of his event, gated on variable 122 == 5;
nothing in the shipped game ever sets 5 (only his page 3 sets 9, and page 3
needs 8). Unreachable in normal play. Translated anyway and noted in the
release post so players don't read the missing lines as a bug.

## Review TSV ate a tag

A findings row lost its `\n<Bell>` name tag and left a stray trailing quote;
the EDITED never landed because the catalog row's `edited` was null. Fix:
verify tags and quotes on every applied row and confirm the catalog field
actually changed.

## Proven workspace paths

Workspace `RJ316854_i8n` (engine-order dumps under `work/editorial/seq/`,
catalog under `catalog/`, apply pipeline `work/apply_review.cjs`, forum draft
`work/rj316854_forum_post.md`); shipped bundle `RJ316854/` (Game.exe + `www/`).
# QC — lessons learned (RJ316854)

Mistakes actually made, in the order they were made. Each one cost a round
trip; all are now checked.

1. **Review TSV rows eat inline tags.** A findings row lost its `\n<Bell>`
   tag and left a stray trailing quote; the EDITED never landed because the
   catalog row's `edited` was null. Verify tags and quotes on every applied
   row, and confirm the catalog field actually changed (`db.cjs get-field`).
2. **Naive rewrites eat backslashes.** 17 GetInformation parameter templates
   lost their backslashes when a script rewrote them through a JS string
   literal. Build backslashes with `String.fromCharCode(92)` and verify with
   a raw grep for `\\I[` / `\\C[` afterwards.
3. **plugins.js rewrites drop the opening bracket.** Twice the generated array
   lost its leading `[`. Re-parse from `src.indexOf('[{')`, count entries,
   and confirm the file parses before shipping.
4. **Dead gates are real content.** Franz's village conversation is gated on
   variable 122 == 5, which no event ever sets (only his own page 3 sets 9,
   and page 3 needs 8). Unreachable in normal play — translate anyway and
   note it in the release post, or players will think lines are missing.
5. **Review unique lines, not occurrences.** Map007/008 are the same 11
   strings repeated per encounter; per-occurrence review burns compute for
   nothing. Dedup first (`tools/dedup_dump.cjs`), review the uniques.
6. **Plugin surfaces are player-visible.** Option-menu labels, trigger-button
   names, toggle labels and JA header hint blocks all render in game; grep
   `plugins.js` and `js/plugins/*.js` for residual JP after the data pass.
7. **plugins.js needs a relaunch.** Data changes apply on next map load;
   plugin changes apply on next game launch. Playtest accordingly.
8. **Fixed-width windows break on long EN.** Rewrap message lines (≤51 chars)
   at deploy time and check playtest screenshots for overflow in name boxes
   and choice windows.
9. **Saves are LZ, not text.** Gate resolution and test states go through
   `lz-string`; editing an rpgsave as text corrupts it silently.
10. **The first pass walks event lists only.** Settings/options UI never
    appears in the Map/CommonEvents dump because it is config-driven: it is
    rendered straight from `System.json` `terms.messages.*` (e.g.
    `commandRemember` = コマンド記憶), from `plugins.js` parameter values
    (option labels, `triggerButton` names), and from JA header comment blocks
    in `js/plugins/*.js` that plugins echo as control hints. The engine-order
    dump is blind to all three by construction — grep those surfaces
    separately or they ship untranslated.
# Case study — KiriKiri passes (Ura Akiba, AKIBA Idol, Kakurenbo, tenshi-chijo)

Historical record. Not onboarding; load only when troubleshooting a similar
technical problem.

## Coverage lie: "100%" while 282 lines never extracted (Ura Akiba)

The dashboard read 2326/2326 (100%) while ~282 player-visible lines had never
been extracted: 274 inline `[emb exp="sf.name"] は…` prose lines, 5 choice
options (`１．…`), 3 `[big]` lines. The extractor skipped "tag lines" and so
missed tag+prose hybrids. Fix: coverage measured by JP-leftover scan of the
rendered patch, not unit counts; scanner keeps `*`-prefixed label lines in
scope and strips `//` comments.

## Stale review dump

Review dumps generated from the `tr` field missed 23 lines whose `ed` overrides
were already in the store — the dump silently reviewed text that was no longer
shipping. Fix: generate dumps from the authoritative field (`ed` if set, else
`tr`).

## Quote-count gate exception (AKIBA Idol 0602-L0515)

Raw thought-paren `（…）」` maps to English `( … )`; no speech quote involved,
so a raw `」` with zero ED `"` is a KEEP when ED uses parentheses. Adjudicated
exception to the per-line quote-count gate.

## Protagonist macros and anatomy terms (AKIBA Idol / Ura Akiba)

`[Name]`/`[emb]` macros carry the protagonist; never hardcode romanization in
prose. Girl anatomy uses a clit-skin base term; "foreskin" only where the
glossary says male. Game-specific; recorded here, applied in the workspace.

## Reflow space join

The re-flow wrapper rejoined `[emb …]` tags and prose with `' '.join`, so all
116 `[emb …]'s` shipped as `] 's`. Fix: after any reflow change, diff rendered
output against store values for whitespace, not just tag presence.

## Baked-in save state

Label display names, `System.title`, menu captions serialize into bookmark/save
files at save time, so old saves show pre-patch strings after loading even when
every source file is translated. Fix: check the save file before re-translating;
rewrite the exact strings in the save's UTF-16LE TJS stream or document that
old saves keep old names until re-saved.

## Corrupted save rewrite (tenshi-chijo)

`datasc.ksd` has a 21-byte header declaring compressed and decompressed sizes;
keeping the old header with a new stream made the engine read past EOF →
startup exception 「システム変数データが壊れています」. Fix: dump pre-stream
bytes, update every declared length/checksum, verify by parsing the way the
loader does, boot-test.

## Hand-typed RAW drift

Word-level swaps survive careful typing: 戻り typed as 戻し; a label RAW
truncated from `*_05|公園にて` to `*_05|公園` matched as a prefix and shipped
half-JP ("Parkにて"). Fix: extract RAW from source bytes; hand-type only the
English; assert every RAW present before building.

## Codepoint misreads

Eyeballing CJK in the shell misread U+623B 戻 as も and U+308A ら as ど. Fix:
dump exact codepoints and use `\u` escapes; never eyeball CJK in a terminal.

## Missing UI shadows

Diffing a sibling fully-translated game's `patch.xp3` entry list caught
Config/HistoryLayer/MainWindow/YesNoDialog missing from the shadow set.
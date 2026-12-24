# QC & lessons learned (JP → EN)

The checklists to run, and the mistakes actually made on this project so they
don't repeat. "Look out for" items are general JP→EN traps.

> Meta-level QC first: **faithful translation** — the author's script is ground
> truth; no silent edits, no register changes to names/terms, line structure
> preserved. Full doctrine: [../TRANSLATION.md](../TRANSLATION.md). The checks below
> catch the mechanical drift that doctrine prevents.

## Per-file QC checklist (run before shipping)

> Mechanical checks only — necessary, not sufficient. The editorial fidelity
> review (every line RAW-vs-TR, per [../TRANSLATION.md](../TRANSLATION.md))
> must also pass before sign-off; "0 lint issues" is not QC.

- [ ] **Byte/line diff vs the original:** only intended lines changed; zero
      line-count drift (no accidental added/removed lines).
- [ ] **Only-additions proof:** files you did *not* touch are byte-identical to
      your previous known-good patch. (Stronger than any string-presence check.)
- [ ] **Every entry decodes as CP932** in the built archive.
- [ ] **No JP leftovers** on the player-visible strings you targeted (scan target
      literals for non-ASCII; e.g. a fully-translated ribbon → 0 non-ASCII).
- [ ] **Functional syntax preserved:** hotkeys `(&S)` unique & consistent, tabs
      `\t`, file filters `(*.bmp)|*.bmp`, KAG tags `[r]/[e1]/[e2]`, `[link]`,
      format placeholders (`%s`, `{0}`).
- [ ] **Quote and terminator counts per line:** raw 「+」 count vs ED `"` count
      after stripping `[...]` tags (span-dialogue distributed by message
      state); terminal punctuation inside closing quotes before any end tag.
- [ ] **CP932 encode** every touched string; fabrication/repetition scan
      adjudicated line by line.
- [ ] **Width budget respected:** no rendered story line exceeds the half-width
      cap; speaker labels still on their own line.
- [ ] **Re-extract what you built** and verify from disk after copying to the
      game dir (not just the build output).
- [ ] **Coverage measured against rendered output, not unit count.** "N/N
      lines translated" only proves the *extracted* lines were applied. After
      building, scan the rendered files for JP leftovers and assert the only
      remainder is deliberate (debug/comments) — extractors silently skip whole
      line types (see Lessons 12-13).
- [ ] **JP-leftover scan runs on the installed patch and avoids two blind
      spots:** strip trailing `//` comments (JP there isn't player-visible), and
      never skip `*`-prefixed lines — KAG label display names (`*label|Name`)
      start with `*` but are player-visible. Scan story `.txt` too, not just
      `.tjs`/`.ks`.

## Build/verification discipline

- [ ] **Idempotent re-flow:** source from a clean pre-reflow backup, apply
      editorial fixes *before* wrapping. Never re-wrap already-wrapped text.
- [ ] **Review-stage fixes go in as data.** User-proposed line edits get verified
      one-by-one against the JP source before applying, then recorded in the build
      script's `FIXES` list (JP source line commented) — never hand-edit re-flowed
      output, so fixes survive rebuilds.
- [ ] **NO-MATCH safety net** on every string-replacement pass (abort on miss).
- [ ] **One named backup per stage** before each repack (`..._before_ks.xp3`,
      `..._before_tjs.xp3`). Cheap, and it's your rollback + diff baseline.
- [ ] **Assert counts** you expect (e.g. exactly 14 story files; entry set ==
      expected names) so a silent drop is caught.

## Lessons learned (things that cost time here)

1. **Encoding is the whole game.** KiriKiri text is CP932, not UTF-8, and the
   terminal mangles it. I misread codepoints by eye (thought U+623B `戻` was `も`,
   U+308A `ら` was `ど`) and only got clean matches after dumping exact codepoints
   and using `\u` escapes. *Never eyeball CJK in a shell; dump codepoints.*

2. **Match the full quoted literal, with a safety net.** Replacing fragments can
   hit unintended spots. Match `"…"` whole, assert `count>0`, and confirm the count
   is what you expect when a string legitimately repeats (Yes/No appear once each).

3. **Scope discipline saves features.** Engine files mix player-facing text with
   error/debug/internal strings. I translated only the former (ribbon, save/load
   prompts, confirms) and left debug/error text in Japanese. Over-translating risks
   breaking internal logic and wastes effort. When unsure, leave it and note why.

4. **Functional syntax is not decoration.** File-dialog filter specs
   (`(*.bmp)|*.bmp`), menu hotkeys, tabs, and KAG tags are *parsed*, not shown.
   I kept `(*.bmp)|*.bmp` / `(*.kdt)|*.kdt` and every `(&X)` byte-exact while
   translating only the human words around them.

5. **Verify by round-trip + only-additions, not by eye.** The decisive check was:
   re-extract the built archive and assert the untouched 14 `.txt` + 6 `.ks` are
   byte-identical to the previously-shipped patch. That proved "I only added the 4
   `.tjs`" in one line. Ad-hoc string-presence checks are weak (see mistake #2).

6. **Half-width budget drives wrapping.** JP counts half-width units (kanji = 2);
   English must wrap to the same cap so it fits the original box. Measure the
   rstrip'd raw width for the wrap trigger; assert prose segments ≤ cap while
   *skipping* bracket/special-syntax lines when checking.

7. **Bracket/punctuation normalization is a judgment call — document it.** I turned
   decorative CJK corner brackets `「」` into ASCII `[ ]` in save/load prompts
   (English readers don't expect them) but left functional parts alone. Any such
   decision should be a conscious, noted choice, not an accident.

8. **Longer English than Japanese → UI overflow.** Ribbon/menu labels grow; expect
   Windows overflow arrows on narrow windows. It's cosmetic and menus stay usable,
   but shorten top-level labels (e.g. "Return to Title" → "Title") if it clips.
   Flag this to the user rather than silently shipping a clipped ribbon.

9. **Don't vendor engine source into a workflow repo.** The C++ trees
   (`krkr2`/`krkrz`) are third-party GPL and huge. Reference them by pointer for
   internals (e.g. `XP3Archive.cpp`); keep the i8n repo to small tools + docs.

10. **Story fidelity is its own QC pass (two passes minimum).** Speaker labels/attribution, character
    names staying consistent, voice, and ellipsis convention each need a dedicated
    read-through — separate from the byte-level checks above. Expect at least two
    passes: a full story-QC pass, then a user-review pass that catches what the
    first missed (deictic errors, implicit-subject calques, register). Every such
    fix gets verified against its JP source line and recorded as data in the build
    script's `FIXES` list, not hand-applied to output.
11. **Display names and save state outlive your patch.** Label display-name lines
    (`*label|Name`), `System.title`, and menu captions get serialized into
    bookmark/save files at save time, so old saves show pre-patch strings *after
    loading*, even when every source file is translated. When a reported
    untranslated string only appears after loading a save, check whether it comes
    from serialized state (the save file) before re-translating anything — then
    either rewrite the exact strings in the save's UTF-16LE TJS stream (see
    WORKFLOW §8) or document that old saves keep old names until re-saved.

12. **"100% translated" was true of the units, not the files.** Units built by
   extraction translate the lines you extracted; line types the extractor skipped
   stay JP with no error. In one pass the dashboard read 100% while hundreds of
   player-visible lines had never been extracted: inline `[emb]` prose lines,
   choice options and `[big]` lines (case study: `archive/case_studies/krkr.md`).
   Rule: never trust a line count — measure coverage with a JP-leftover scan of
   the **rendered** patch. An extractor that skips "tag lines" misses
   tag+prose hybrids (`[emb …]` + prose on one line): a line starting with `[`
   is not automatically non-prose.

13. **Hand-typed JP RAW drifts even when you think you have the characters.**
   Word-level swaps survive careful typing and unicode escapes: 戻り typed as
   戻し, and a label RAW truncated from `*_05|公園にて` to `*_05|公園`. The
   truncated one is worse than a NO-MATCH — it's a *prefix* of the source line,
   so the replace matches and emits half-JP ("Parkにて"). Rule: never hand-type
   RAW. Extract the exact source bytes (by line index or pattern match), hand-
   type only the ASCII English TR, and assert every RAW is present in its source
   before building.

14. **Prove a file is reachable before translating it.** Grep for load references
   (`[call storage=`, `[jump storage=`, `KAGLoadScript`, `useArchive`). Dead
   files exist — scenario scripts that reference storage absent from the game, or
   whose only caller is commented out (`;//[call storage="…"]`). Translating them
   is wasted effort; confirm reachability during inventory (WORKFLOW §1). If a
   sibling fully-translated game's `patch.xp3` exists, diff its entry list to
   spot `system/*.tjs` UI files you forgot to shadow.

## Mistakes actually made (and the fix that stuck)

- **Misread codepoints by eye** → fixed by dumping exact codepoints + `\u` escapes.
  Rule: dump, don't guess; re-dump if a dump is truncated in the terminal.
- **Over-strict spot-check gave a false alarm** (looked for "Onlookers" in the
  wrong scene). The byte-identical-to-prior-patch check was the real proof. Rule:
  verify against the known-good prior build, not ad-hoc string presence.
- **Truncated codepoint dump** on a long line → re-dumped the full line before
  finalizing that replacement.
- **CJK can arrive corrupted through the editing path, not just the terminal.**
  A doc edit containing Japanese came back with silently substituted characters.
  Rule: after any edit that introduces CJK, verify by codepoint dump of the file
  on disk (compare against \uXXXX expectations), never by re-reading what you
  think you wrote.
- **Rewrote a save file's zlib payload without mapping the whole container.**
  `datasc.ksd` has a 21-byte header that *declares* the compressed and
  decompressed sizes; keeping the old header with a new stream made the engine
  read past EOF → startup exception 「システム変数データが壊れています」.
  Rule: before rewriting any binary save, dump the pre-stream bytes and identify
  every declared length/checksum, update them all, verify by parsing exactly the
  way the loader does, and boot-test the game (startup exceptions land in
  `savedata/krkr.console.log`).

- **Hand-typed a JP RAW and it drifted despite codepoint care** — a verb okurigana
  came out as a near-homograph (modori→modoshi), and a truncated label RAW matched
  as a prefix and shipped half-JP output. Rule: extract RAW from source bytes;
  hand-type only the English (Lessons 12-13).
- **Reported "100% translated" from a unit line count** while ~282 player-visible
  lines had never been extracted. Rule: coverage = JP-leftover scan of the
  rendered output, not a count of unit lines (Lesson 12).
- **JP-leftover scanner had blind spots** — it skipped `*` lines (missing
  untranslated label display names) and flagged JP inside `//` comments (false
  positives). Rule: scan the installed patch, strip comments, keep `*` label
  lines in scope.
- **QC reported clean while translations drifted.** Mechanical lint passed every
  line, yet a real editorial review found mistranslations (`今までの` → "the
  old way"), a dropped `[emb]` tag, a 9-vs-10 オラ count, and a split glossary
  (犯す = "rape" in one unit, "ravage" in others). Rule: QC is not the linter —
  run the editorial pass in [../TRANSLATION.md](../TRANSLATION.md) §"The editorial
  pass is QC": read every line RAW-vs-TR, sweep glossaries from the RAW verb
  inventory, and record every adjudication.
- **Reviewed a stale dump.** Review dumps generated from the `tr` field missed
  23 lines whose `ed` overrides were already in the store — the dump silently
  reviewed text that was no longer shipping. Rule: generate review dumps from
  the authoritative field (`ed` if set, else `tr`), and re-verify anything the
  dump can't show.
- **Tool re-join introduced a space.** The re-flow wrapper rejoined `[emb …]`
  tags and prose with `' '.join`, so all 116 `[emb …]'s` shipped as `] 's`.
  Rule: after any reflow change, diff *rendered* output against the store
  values for whitespace, not just tag presence.
- **"Done" in the store ≠ done on the dashboard.** A finished review that only
  writes changed lines leaves thousands of lines in "awaiting edit"/"awaiting
  QC". Rule: certify unchanged-but-reviewed lines (ED = TR text; QC pass
  verdict with a provenance note) so workflow state reaches `final`.

## General JP→EN "look out for" traps

- **Fullwidth vs halfwidth punctuation:** `？！。、－（）」』` vs their ASCII
  forms. Get the codepoints exact (see [ENCODING.md](ENCODING.md)).
- **Hotkey letters** in menus must stay unique and consistent across items.
- **Ellipsis convention:** JP `…` (single) vs EN `...`. Pick one and be consistent.
- **Speaker/name consistency:** same character = same English name throughout;
  keep "Me"/"Girl"-style speaker labels intact on their own line.
- **Placeholders/format strings:** never translate `%s`, `{0}`, `\t`, tags, or
  numeric/ID tokens.
- **Width budgets:** keep lines within the engine's text box or it clips/wraps
  badly; re-flow after translation, not before.
- **Deictic pronouns need the scene, not the word.** こちら = "this side" = usually
  *me* (the speaker); 俺たち/私たち = *us*. The same file can hold a wrong "us" and a
  right one; decide per line who is actually present and what person the narrator
  uses — dictionary meaning alone is not enough.
- **Subject-dropping feeling words are calques.** Japanese leaves the subject
  implicit and feels intransitive (うれしかたです, 好き, 夢中になって): make the
  subject explicit in EN — "I was really happy", not "it was happy"; and test the
  result for natural register ("completely absorbed", not "with total absorption").
- **Baked-in state:** anything displayed from save data (scene/label names, window
  caption, restored menu captions) must be checked against the *save file*, not
  just source files — old saves outlive your patch.
- **Don't translate what isn't shown:** error/debug/internal strings stay as-is
  unless the user asks.

## KAG block mechanics (full-corpus pass, archived as archive/QC_PASS_uraakiba_2026-12-14.md)

- **Read at BLOCK level, never line level.** `make_patch.reconstruct` swaps each
  source line for the unit's ed line and `reflow_text` concatenates all
  `[r]`-joined lines of an `[e2]` block into ONE word stream. Every seam where a
  line ends mid-clause must be grammatical when concatenated: stranded
  prepositional phrases, word-order wrecks, dangling relatives, subject-verb
  disagreement all hide there. Join the ed lines (strip `[r]`) and read the
  block as one paragraph before approving any line inside it.
- **`[emb]` macros** may be dropped or relocated ONLY when the subject is
  carried by an earlier line in the same block; never drop one on a line that
  begins a new `[e2]` message (subjectless message = real bug).
- **`[link]` regions are atomic** — never reflow between `[link]` and
  `[endlink]`; `[eN]` end tags exactly as raw.
- **Message-initial capitalization:** a line following an `[e1]`/`[e2]`-ended
  line starts a NEW KAG message and must begin capitalized; lines inside an
  `[r]` block keep lowercase continuation. Sweep: any ed starting lowercase
  whose predecessor ends `[e1]`/`[e2]` is a bug.
- **Deploy verification, every pass:** `python tools/krkr/make_patch.py`
  (MAXSEG=54) → patch.xp3 beside the exe; byte-verify representative fixed
  strings present/absent in patch.xp3; restart the dashboard harness
  (`server.py --port 8391`) and confirm `/api/lines` serves the new ed text.

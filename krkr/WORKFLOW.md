# KiriKiri translation workflow (extract → translate → verify → repack → ship)

Proven end-to-end on a shipped KAG patch (historical validation; incident
record in `archive/case_studies/krkr.md`). Every step has a tool in
[`tools/`](tools/) and a verification gate. The invariant throughout: **only the
bytes you intended change, and you can prove it.**

Paths below assume the game is at `GAME/<game>/` with `data.xp3` inside, and your
working tree under `analysis/`. Adjust freely.

---

## 1. Extract & inventory

```
python tools/xp3_extract.py GAME/data.xp3 analysis/out
```

- Lists every entry with org/arc size. Then find the **text** files (CP932):
  usually `*.txt` (story), `*.ks` (scenario), and a handful of `system/*.tjs`
  (engine UI). Everything else (images, audio, `.dll`, etc.) is left alone.

Inventory questions to answer before translating anything:
- Which files are **player-visible in normal play** vs error/debug/internal?
- Which story files exist (count them — you'll assert the count later)?
- Are there scenario `.ks` that show visible UI (title, menus, CG mode…)?
- Is there a `system/` tree whose files we'd shadow at root level?
- Is each candidate file actually **reachable**? Grep for load references
  (`[call storage=`, `[jump storage=`, `KAGLoadScript`, `useArchive`) — dead
  scenario scripts exist (they reference storage absent from the game, or their
  only caller is commented out `;//[call storage="…"]`). Don't translate
  unreachable files.
- If a sibling fully-translated game's `patch.xp3` exists, **diff its entry list**
  against yours — a ready-made model for which `system/*.tjs` UI files a complete
  patch must shadow (this is how missing UI shadows were caught in an earlier
  pass; case study: `archive/case_studies/krkr.md`).
- **Read any patch archive the game already ships.** A `patch.xp3` (or
  `patch2.xp3`, …) sitting next to `data.xp3` is usually an official update — bug
  fixes, a corrected title/`Config.tjs`, extra images. Extract and read it, and
  treat its copy of a file as the **effective version** when you translate, so
  shipping your file never reverts an official fix. Install your build as the next
  free archive (§7) and the existing patch stays in place.
- **Translate against [COVERAGE.md](COVERAGE.md)** — the full list of
  player-visible strings to cover (engine UI files, title & load screen, name/
  input prompts, label display names, every story line type), with the
  translate-and-patch procedure for each.

Where player-visible strings live in a KAG game (check all of these, not just story files):
- `system/Menus.tjs` — every menu-bar caption (`KAGMenuItem(this, "…(&X)", …)`),
  including second-level items (e.g. Clear Text Window) that only appear under a
  dropdown.
- Scenario `.ks` — `[button … hint="…"]` tooltips, `[link]…[endlink]` text, and any
  custom toolbar/ribbon built from tags.
- **Runtime overrides:** tags can rename UI at runtime — e.g. `[rclick name="…"]`
  re-captions the right-click menu item. Grep `.txt`/`.ks` for tag attributes that
  carry display text before concluding where a string lives.
- **Label display-name markers in story `.txt`:** KAG2 label definition lines can
  carry a display name (`*label|Display Name`). These feed save/load menus and
  bookmark captions, and get baked into saves at save time — untranslated marker
  lines show up as JP scene names even when every prose line is translated.
- **`system/Config.tjs`:** `System.title = "…"` sets the always-visible window
  caption; it also gets baked into every save (and into `data999.ksd`, which the
  engine rewrites on clean exit — so the live title there is a free runtime check
  that your Config.tjs patch actually took effect). Trap: lines like
  `;System.title = "…";` are **active TJS** (semicolon = statement terminator),
  not comments — only `//` and `/* */` are comments. Don't skip a string because
  the line starts with `;`. Config files that look mostly commented-out are
  usually full of live one-line statements.

## 2. Classify (scope)

Translate **only** player-visible normal-play strings. Deliberately leave in
Japanese:
- error messages, debug menus, console/controller toggles, internal layer names,
  stack-trace-ish text, dev-only prompts.

A single engine file (e.g. `MainWindow.tjs`) often *mixes* both — translate the
player-facing half and leave the rest. When in doubt, leave it and note why.

## 3. Translate with byte-exact CP932 matching

The core pattern (see `tools/build_ui_example.py`): a list of `(old, new)` string
pairs per file, applied to the CP932-decoded text, with a **NO-MATCH safety net**:

```python
for old, new in PAIRS:
    n = text.count(old)
    if n == 0:
        raise SystemExit('NO MATCH: %r' % old)   # aborts before corrupting anything
    text = text.replace(old, new)
```

Rules that make this safe:
- **Extract UI literals with a tokenizer, not a regex.** When you auto-harvest
  string literals from `.tjs`, walk the file with a small tokenizer that skips
  `//` and `/* */` comments and honors `\` escapes. A `"[^"]*"`-style regex also
  matches quote-like runs inside comments and code, so it invents phantom strings
  and misses real ones whenever a comment contains a quote.
- **Never eyeball CJK in the terminal** — it mangles. Dump exact codepoints for
  any ambiguous punctuation (corner brackets `「」`, fullwidth `？ 。 －`, etc.)
  and build the `old` string from those, using `\uXXXX` escapes where you can't
  type it reliably. See [ENCODING.md](ENCODING.md).
- **Extract the `old` string from the source — don't type it.** Even unicode
  escapes drift at the word level (an okurigana swapped for a homograph), and a
  truncated RAW is worse: a label RAW cut to a *prefix* of the source line still
  matches and emits half-JP output. Read the exact bytes by line index or pattern;
  hand-type only the ASCII English `new`; assert every `old` is present in its
  target before building. A unit applied to several files (e.g. name-entry shared
  by `_name.ks`+`_fename.ks`) will NO-MATCH the *other* file's lines — classify
  each NO-MATCH as expected (cross-file / label-only) vs real drift, and review
  every one so expected misses never mask a real one.
- Match on the **full quoted literal** (`"…"`), not a fragment, so you don't hit
  the same text in an unintended place. If a short string legitimately repeats
  (e.g. `はい`/Yes), confirm the count is what you expect and that every hit is
  intended.
- **Preserve functional syntax inside strings:** menu hotkeys `(&S)`, tabs `\t`,
  file-dialog filter specs `(*.bmp)|*.bmp`, KAG tags, format placeholders.
  Change only the human words around them.
- Encode back to CP932 and write bytes; assert it's encodable (it will be if you
  only introduced ASCII/CP932 chars).

## 4. Re-flow story `.txt` to the half-width budget

Japanese is measured in **half-width** units (a kanji = 2). The engine renders a
fixed-width box; English must wrap so no rendered line exceeds that budget (here
≤ 51 half-width chars per segment — the measured engine cap; see
`tools/reflow_example.py` MAXSEG).

The re-flower:
- sources from the **clean pre-reflow backup** (original long lines), never from
  an already-wrapped file → idempotent, no double-wrap;
- applies editorial/translation fixes *before* wrapping;
- collects a block's words in order and greedily wraps at word boundaries to ≤N;
- emits each segment on its own line ending `[r]`, the final one with the block's
  original final tag (`r`/`e1`/`e2`);
- **leaves byte-identical:** embedded-bracket blocks (`[link]`, inline commands)
  and short lines already ≤N (e.g. a lone speaker label), which it keeps on its
  own line.

Get the budget right per game: measure the original box, then assert every prose
segment ≤ budget while *skipping* special-syntax/bracket lines when checking.

## 5. Repack `patch.xp3` (root-level entries shadow originals)

Build an XP3 containing **only** the changed files, at their in-archive path:
bare name for root-level shadowing of `system/*`. See `tools/xp3_pack.py`:

```python
files = [(name, local_path), ...]   # e.g. ('Menus.tjs', '.../Menus.tjs'), ('01.txt', ...)
build_xp3(files, 'patch.xp3')
```

- Story `.txt` and scenario `.ks` go in at their original names (root or the same
  subpath they had, if not shadowing a `system/` file).
- Engine UI `.tjs` go in **bare** (`Menus.tjs`, not `system/Menus.tjs`) so they
  shadow `system/Menus.tjs`.

## 6. Verify (round-trip + only-additions proof)

Re-extract the built archive and check, at least:
- **Entry set** is exactly what you expect (count + names).
- **Every entry decodes as CP932.**
- **Byte/line diff vs the `data.xp3` original:** only intended lines changed, zero
  line-count drift.
- **Only-additions proof:** files you did *not* touch are byte-identical to your
  previous known-good patch (this is the strongest "I didn't break anything"
  check — don't rely on ad-hoc string-presence checks).
- **No JP leftovers** on the player-visible strings you targeted (e.g. scan the
  ribbon `.tjs` for non-ASCII literals → expect 0).
- **No JP leftovers — scanned on the *rendered/installed* patch, not the source.**
  Two blind spots: strip trailing `//` comments (JP there isn't player-visible →
  false positive), and never skip `*`-prefixed lines (KAG label display names
  `*label|Name` are player-visible). Scan story `.txt` too, not just `.tjs`/`.ks`.
- **Coverage is a rendered-output assertion, not a line count.** "N/N unit lines
  applied" does not mean the file is fully translated — extractors skip whole line
  types (inline `[emb …]`+prose, choice options, `[big]`). The JP-leftover scan
  above is what proves completeness; a nonzero result means more lines to
  translate or a documented deliberate keep.

See `tools/verify_example.py` for the concrete version of all four.

## 7. Ship

Ship the translation in its own patch slot. Which action applies depends on whose
patch you are touching:

- **Adding on top of a patch the game already ships** (official `patch.xp3`, or
  `patch2/3/…` — check `Initialize.tjs`): install as the next free archive and
  leave the game's in place.
- **Updating this translation's own earlier version (v1 → v2):** overwrite the
  translation's own patch file in place — same name, a complete archive. It keeps
  exactly one slot; never leave v1 on disk and stack v2 under a new number.

```
cp analysis/patch_new.xp3 GAME/patch2.xp3   # first release; a v2+ overwrites this slot
```

With no existing patch at all, the first archive is `patch.xp3`. Then **re-verify
from disk** the file you actually installed (entry count, CP932, spot-checks).
Never trust a build you didn't re-read after copying.

## 8. Save data & bookmarks: serialized state outlives your patch

All KAG2 save containers share one layout: **[optional BMP thumbnail] + a
21-byte header + a zlib stream of UTF-16LE TJS text**. The header sits
*immediately before* the stream:

  ```
  offset 0-3:   magic fe fe 02 ff
  offset 4:    0xfe
  offset 5-8:   int32 LE = compressed stream size
  offset 9-12:  zero
  offset 13-16: int32 LE = decompressed payload size
  offset 17-20: zero
  ```

Two file families differ only in what precedes the header:

- **Bookmark files** (`dataN.bmp`, `data999.ksd`): a BMP thumbnail (the loader
  reads it at a fixed offset declared by the header, its `o<offset>` mode),
  then header + stream. Serialized at save time: current
  page/label display name, window caption, right-click menu captions.
- **System variable files** (`datasu.ksd`, `datasc.ksd`): header + stream from
  byte 0 (no thumbnail).

The engine reads exactly the declared byte counts, so **any payload rewrite
must update both size fields in the header right before the new stream** —
otherwise startup dies with
  「システム変数データが壊れています」(system variable data corrupted). `datasc.ksd`
  persists `bookMarkNames`/`bookMarkDates` (the load-screen scene names); the
  engine rewrites both system files on clean exit, which also self-heals
  `bookMarkNames` from each bookmark's current display name.

Consequences:

- **Old saves keep old strings.** Saves made before the patch show JP scene names,
  captions, or menu items *after loading*, even when every source file is
  translated. This is state, not a missing translation — check the save file
  before re-translating anything.
- **Fix in place if needed:** back up `savedata/` first. Find the stream
  (`0x789c`; can false-positive inside image data), check that the 21 bytes
  *before* it are the header (magic + sizes matching the actual stream), inflate,
  replace exact UTF-16LE strings, `zlib.compress`, and write back **prefix +
  rebuilt header (new compressed/decompressed sizes) + new stream** — keeping
  any trailing bytes after the original stream if there were any. Verify by
  parsing the way the loader does — magic, both declared sizes vs actual,
  inflate from disk, assert zero CJK left — then boot-test the game (a startup
  exception writes to `savedata/krkr.console.log`).
- **Or just document it:** old saves keep old names until re-saved; new saves pick
  up current display names automatically.
- Don't touch functional values inside saves (font face names, IDs, flags) — only
  human-readable strings.

## Backups: one per stage

Keep a named backup before each repack (`..._before_ks.xp3`,
`..._before_tjs.xp3`, …). They're cheap and let you diff/regress at any step.

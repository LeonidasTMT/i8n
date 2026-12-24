# QC — KiriKiri / KAG

The checks to run before shipping, and the rules they enforce. Incident
narratives (which game, which line, what went wrong) live in
`archive/case_studies/krkr.md`; this file is the operating document.

> Meta-level QC first: **faithful translation** — the author's script is ground
> truth; no silent edits, no register changes to names/terms, line structure
> preserved. Full doctrine: [../TRANSLATION.md](../TRANSLATION.md). The checks
> below catch the mechanical drift that doctrine prevents.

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
      line types, including tag+prose hybrids (`[emb …]` + prose on one line).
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
- [ ] **NO-MATCH safety net** on every string-replacement pass (abort on miss);
      match the full quoted literal, assert `count>0`, and confirm the count is
      what you expect when a string legitimately repeats.
- [ ] **One named backup per stage** before each repack (`..._before_ks.xp3`,
      `..._before_tjs.xp3`). Cheap, and it's your rollback + diff baseline.
- [ ] **Assert counts** you expect (e.g. exactly N story files; entry set ==
      expected names) so a silent drop is caught.
- [ ] **Prove a file is reachable before translating it.** Grep for load
      references (`[call storage=`, `[jump storage=`, `KAGLoadScript`,
      `useArchive`). Dead files exist; confirm reachability during inventory.
- [ ] **Read any patch archive the game already ships** and translate from the
      highest-priority copy of each file.
- [ ] **Verify by round-trip + only-additions, not by eye:** re-extract the built
      archive and assert untouched files are byte-identical to the known-good
      patch.

## Rules (from verified incidents)

- **Never eyeball CJK in a shell;** dump exact codepoints and use `\u` escapes.
  Re-dump if a dump is truncated.
- **Never hand-type JP RAW.** Extract source bytes by line index or pattern;
  hand-type only the English; assert every RAW is present before building. A
  truncated RAW matches as a prefix and ships half-JP output.
- **After any edit that introduces CJK, verify by codepoint dump of the file on
  disk**, never by re-reading what you think you wrote.
- **Scope discipline:** translate player-facing text only; error/debug/internal
  strings stay Japanese unless asked.
- **Bracket/punctuation normalization is a conscious, noted choice**, not an
  accident.
- **Longer English than Japanese overflows narrow UI;** shorten top-level
  labels if it clips, and flag rather than silently ship clipped text.
- **Don't vendor engine source into a workflow repo;** reference third-party
  trees by pointer.
- **Display names and save state outlive your patch:** label display names,
  `System.title` and menu captions serialize into saves at save time, so old
  saves show pre-patch strings after loading. Check the save file before
  re-translating; rewrite the save's strings or document that old saves keep
  old names until re-saved.
- **Before rewriting any binary save, map the whole container:** declared
  lengths/checksums in the header must be updated with the new stream, verified
  by parsing the way the loader does, and boot-tested.
- **Generate review dumps from the authoritative field** (`ed` if set, else
  `tr`); a stale dump silently reviews text that is no longer shipping.
- **After any reflow change, diff rendered output against store values for
  whitespace**, not just tag presence.
- **Certify unchanged-but-reviewed lines** so workflow state reaches `final`,
  not a permanent "awaiting edit".
- **Spot-check against the known-good build, not ad-hoc string presence;** an
  over-strict wrong-scene check gives false alarms.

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
  *me* (the speaker); 俺たち/私たち = *us*. Decide per line who is actually
  present and what person the narrator uses.
- **Subject-dropping feeling words are calques.** Japanese leaves the subject
  implicit and feels intransitive (うれしかたです, 好き, 夢中になって): make the
  subject explicit in EN — "I was really happy", not "it was happy"; and test the
  result for natural register.
- **Baked-in state:** anything displayed from save data must be checked against
  the *save file*, not just source files.
- **Don't translate what isn't shown:** error/debug/internal strings stay as-is
  unless the user asks.

## KAG block mechanics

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
- **Deploy verification, every pass:** run the project's patch builder
  (workspace `tools/krkr/make_patch.py`, MAXSEG = the measured engine cap,
  51 half-width chars per segment) → patch.xp3 beside the exe; byte-verify
  representative fixed strings present/absent in patch.xp3; restart the
  dashboard harness and confirm its line API serves the new ed text.
- Incident record for this engine: `archive/case_studies/krkr.md`.
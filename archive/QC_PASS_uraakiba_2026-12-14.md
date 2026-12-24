# Edit / QC Pass Expectations

Distilled from the full-corpus QC pass on Ura Akiba (2026-12-14). Every rule
below corresponds to a mistake class actually found in a shipped pass. Run the
mechanical sweep (0) before any human read; a human read that skips (0) wastes
its budget on what a script catches for free.

## 0. Mechanical sweep first (script, not eyes)

Per line, RAW vs **ed** (ed wins over tr at build time — audit `ed`, not `tr`):

- **Tag multiset must match raw.** Boundary tags `[r]/[e1]/[e2]` change KAG
  paging: an `[e2]` where raw has `[r]` forces a click-to-advance the author
  did not write (found: 03-L0032). `[emb exp="sf.name|fename"]` macros may be
  dropped or relocated ONLY when the subject is carried by an earlier line in
  the same block; never drop a macro on a line that begins a new `[e2]`
  message (subjectless message = real bug).
- **Terminal punctuation** inside closing quotes before any end tag.
- **Banned register words** ("cummed", "cumin", "Org", double spaces).
- **Stray brackets**: literal `[...]` in EN that is not a known KIRIKIRI tag
  gets parsed as a tag — never emit editorial brackets.
- **UI string length** vs actual box width.

## 1. Read at BLOCK level, never line level

`make_patch.reconstruct` swaps each source line for the unit's ed line, and
`reflow_text` concatenates all `[r]`-joined lines of an `[e2]` block into ONE
word stream (the unit's `[r]` markers are advisory; wrap positions are the
reflow's). Therefore every seam where a line ends mid-clause must be
grammatical **when concatenated**. Found in pass:

- stranded prepositional phrase: "Into X's head, ... / strikes a shock" (02-L0026/27)
- word-order wreck across a seam: "body's secretions to ease the pain" (03-L1268)
- dangling relative: "a size beyond what can / dominates" (05-L0853)
- subject-verb disagreement: "A kid's allowance, however much she saves, is..." (06-L0073)

Method: for each `[e2]` block, join the ed lines (strip `[r]`) and read as one
paragraph before approving any line inside it.

## 2. Dropped-subject audit

Raw drops subjects constantly. For every subjectless raw clause, trace the
antecedent from the previous actor (who moved last, who is speaking). Watch:

- **Predicate-first inversion**: 上手なんだぜ。俺は… = "[I'm] good at this. As
  for me..." — one person, not "you" + "me". Do not invent a second person.
- **She/he and his/her** after name-tag switches (SF/FE lines) and after
  `[emb]` insertions (found: 05-L1162 she→he; 05-L0278 her→his).
- Trailing topics (俺は…) must render as natural speech trailing
  ("... (in eroge)"), not a standalone "Me...".

## 3. Echo chains

A word the raw repeats across adjacent lines must repeat in EN with the same
word: 遊ぼう→遊び required "play at something good" echoed in the next line
(fixed 05-L0090/L0103). Scan te-form chains, replications, and set phrases.

## 4. Idiom / inversion scan

- Rhetorical negatives render positive: 悪い取り引きじゃねー = "strike you as
  a good deal" (06-L0531).
- Comforters and slurs keep their register ( まぁまぁ = "now now").
- Parenthetical asides (エロゲでは) stay parenthetical — they are the joke.

## 4a. Nominalizer referent resolution

When the raw carries a nominalizer (のが / の / こと) standing in for an
unspoken noun, resolve what it refers to in the scene first, then translate
the referent — not the noun phrase. 05-L0691 `今までのが気持ちよかったのか`:
literal "was the one from before good" produced stiff English plus an
invented comparative; the referent is the heroine's prior state →
"Could it be that you felt good earlier?" If the referent stays vague, the
line reads as translation-ese no matter how clean the grammar is.

## 5. Register & voice consistency

Per character (MC crude, heroine child-like, adults casual-polite) and per
game register (Ura Akiba 肉棒 = "cock"; "willy" is Kakurenbo-child-only).
No invented flavor in titles or UI: 少女の道草～裏秋葉編～ →
"A Girl's Dawdling ~Back-Alley Akihabara Arc~" (道草 = dawdling; 裏 =
back-alley; 編 = arc; tilde preserved). "Tempting"/"Wayside Wanderings" were
rejected as additions/preciousness.

## 6. Punctuation & tag safety

Terminal punctuation inside quotes; `[eN]` end tag exactly as raw; `[link]`
regions atomic (never reflow between `[link]` and `[endlink]`); no literal
editorial brackets.

## 6a. Prose quality (read it as published English)

After grammar/context, read each joined block aloud as published erotic
fiction. A line that reads like a translation stitch (clinical verbs, literal
resultative comps) is a defect even when grammatical: replace with the idiomatic
register equivalent carrying the raw's semantic components. Found: 揉み解す
→ "work them loose" (clinical) → "melt them in his hands" (erotic, keeps 解す
dissolve sense); さすがに → "Surely," (calque) → "Even after...".

## 6b. Message-initial capitalization

A line following an `[e1]`/`[e2]`-ended line starts a NEW KAG message and must
begin capitalized; lines inside a `[r]` block keep lowercase continuation.
Sweep: any ed starting lowercase whose predecessor ends `[e1]`/`[e2]` is a bug
(found: 01-L0101, 03-L0036/1609, 04-L1530/0912, 05-L0205).

## 7. Deploy verification (every pass, no exceptions)

1. `python tools/krkr/make_patch.py` (MAXSEG=54) → patch.xp3 beside the exe.
2. Byte-verify representative fixed strings present/absent in patch.xp3.
3. Restart the dashboard harness (`server.py --port 8391`); confirm
   `/api/lines` parses and serves the new ed text.
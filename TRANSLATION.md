# Translation doctrine (applies to every engine)

Faithful localization is the whole job. These principles outrank any
engine-specific note in this repo and apply to translating *any* script —
KiriKiri, Ren'Py, Tyrano, MML, Unity/Mono, whatever. When an engine doc and this
file disagree, this file wins: **faithful transfer beats "better" writing.**

## The rule that outranks everything else

**The author's original script is ground truth.** Your job is to translate it
faithfully; it is *not* your job to edit for the author. If something in the
source looks like a mistake, awkward, or badly paced, assume it is intentional
until proven otherwise — and even then, **flag it**, don't silently change it.

## Before you translate: character pass

- Do a **high-level read-through of the whole script first**, before translating
  line-by-line. Understand each character before you render their voice.
- Build an **internal character doc** (a "character bible") per project: how each
  speaks — formality level, word choices, tone, rhythm — and any **quirks or
  catchphrases**.
- Decide in advance **how each quirk maps to English.**
- **Only render a quirk if it actually appears in the source JP.** You are
  documenting and carrying over what's there, not inventing voice. If a character
  has no quirk in the source, don't add one; if they have several, carry all of
  them where they occur.

## Don't assume source mistakes

- Suspected typos, odd spacing (double spaces), missing/extra punctuation,
  unusual capitalization, repeated words — often deliberate (voice, emphasis,
  pacing). Preserve meaning-bearing quirks; don't normalize them away.
- If you can't tell intent from error: note it in a changelog/note. Never
  silently "fix" source text.

## You are not the editor

- Don't tighten prose, reword for clarity, deduplicate, or "make it flow."
  Equivalence to the source is the goal; enhancement is out of scope.
- **Pacing is craft.** Line length, where lines break, run-on vs. choppy
  phrasing — all part of the author's intent. A short line stays short; a long
  one stays long. Don't re-flow or re-break lines to look nicer.

## Names / terms / labels: match register, don't embellish

- Translate the *meaning*, not the *register*. Do **not** add articles ("The"),
  possessives, honorifics, or capitalization the source lacks.
- Example: a bare label 「観客」 → **"Onlookers"**, not *"The Onlookers"* — it's
  unlikely to be a formal title, so don't promote it to one.
- If the source uses a bare noun, use a bare noun. If it's a full formal title,
  render it as a title.

## Consistency over cleverness

- Same source term → same translation, every occurrence. Keep a glossary; never
  vary a name/term for "variety."
- Per-character voice: preserve the *relative* register differences between
  speakers even when one reads oddly in isolation (see the character pass).

## Ambiguity: resolve structural, preserve intentional

- Japanese structure (pro-drop, topic-comment order, omitted subjects) often makes
  a line ambiguous **by construction**. If the next line / surrounding context
  makes it clear, you **may** resolve it for clarity — that's faithful, because
  you're surfacing what the source already implies, not changing its meaning.
- Do **not** resolve **intentional** ambiguity: deliberate cutoffs (trailing off),
  censored/redacted text (`■■■`, `▓▓`), ellipses-as-silence, withheld words.
  Preserve those exactly — they're an authorial device, not a gap to fill.
- The test: is the ambiguity **Japanese economy** (safe to resolve from context) or
  an **authorial device** (preserve)? Cutoffs, censor blocks, silence → leave them.

## Verb form is meaning (imperative continuity)

Japanese verb forms carry meaning that the English verb alone won't show:

- **Bare imperative** (見て / 聞いて / 待って): a one-shot command —
  "Look at me."
- **Continuative te-form imperative** (見てて / 見えてて / 聞いてて): asks that the
  action be *kept up* — "Keep looking... only at me." or "I want you to see only
  me."

Render the form, not just the verb. If the source uses the continuative te-form,
don't flatten it to a one-shot command; if the source is bare, don't add
continuity. The exact English shape is flexible ("keep + -ing", an explicit
desire clause) — what must match is whether the action is ongoing or one-shot.

## Pause structure is meaning (spoken lines)

"Pacing is craft" and "you are not the editor" apply to prose; this is the same
law applied to *speech* — and it is where edit passes silently fail, because a
smoothed line reads better while losing source content. The failure mode:
a trailing-off utterance gets merged into one fluent sentence.

- **Count pause points.** Every ellipsis cluster (`……` / `...`) and every internal
  comma (、) between fragments is a pause point. Before a spoken line is final,
  align source and target and verify the target has the same number of pause
  points at corresponding positions. If the source trails off in four fragments,
  the target must trail off in four — never fewer. Demoting a pause (ellipsis →
  coordinating comma) is a deletion, not a style choice.
- **Flatness is meaning.** The verb-form rule's mirror image: if the source has
  no emphasis, no softener, no discourse connector, the target must not gain
  one. できた ("did it") is not "really did"; ここで ("with this") is not "so".
  Adding *really / just / so / simply* to make a line land is editing.
- **Function words keep their function.** Instrumental/terminative/directional
  words (ここで, ～まで, ～ように) must keep that function in English — do not
  flatten them into generic connectors or plain comparatives.
- **It still has to be speakable.** Faithful means faithful to *meaning and
  register*, not word-for-word. If the literal rendering is clinical — something
  no person says in that moment — find the natural phrasing that carries the
  same meaning, function, and pause structure. Naturalness is the floor;
  faithfulness is the ceiling. When they collide, keep meaning and pauses,
  reword around them.

Worked case (neutral illustration):

- Source: `……これで……最後まで、できた……ね……` — four pause points.
- Bad final: `"...So I really did make it all the way through, hey..."`
  — "So" flattens ここで's instrumental function, "really" adds emphasis the
  source lacks, and two of the four pauses are gone (one deleted, one demoted
  to a coordinating comma).
- Fixed: `"...With this... I did it all the way... right..."`
  — same four pause points at corresponding positions, plain past, no additions.

The check is mechanical: align source/target, count pause points, verify each
function word has a function in the target. If you cannot do that alignment for
a line, the line is not done.

## Pronouns & references (the "you're" vs "it's" problem)

- Japanese drops pronouns and leans on context; English forces you to name the
  referent. This is where silent errors hide — a wrong pronoun changes who/what
  the line is about.
- Determine the antecedent from **context**: surrounding lines, who is speaking,
  what was just mentioned, and scene logic. Don't guess.
- Watch the **"you" trap**: a line that *reads* like it's addressing "you" is often
  actually about *it / he / she*, or an inanimate/abstract thing. A line rendered
  as *"you're coming out"* may in fact be about a substance or event — "it's
  coming out" — not a person. The surrounding scene makes it unambiguous; the
  error comes from translating the line in isolation.
- If the reference stays genuinely undecidable, prefer the reading consistent with
  scene logic and flag it; keep it as neutral/correct as possible.
- Record resolved references in the character doc so they stay **consistent**
  across the script (same antecedent → same pronoun every time).

## Preserve structure and markers

- Speaker labels, brackets, special syntax, line breaks, spacing — author intent.
  Translate text *within* the structure; don't restructure or rewrap beyond what
  the engine/encoding strictly requires (and if you must, say why).

## Rendering decisions (engine-independent)

- **Terminal punctuation mirrors the raw:** a raw dialogue ending in a complete
  particle (よ/ね/です/ですか) gets an English terminal mark; a raw line trailing
  off (…/と/けど/なんて/もう/て) keeps the trailing form. Mirror, don't invent.
- **Span dialogue quotes:** opening quote on the line the raw opens on, closing
  quote on the line the raw closes on; never reopen mid-span.
- **Elongation** (drawn vowels ぅぅ/ー/やぁ etc.): English elongates by repeating
  the word's own final vowel letters (pleeease, nooooo, goooood, haaaah). Never
  hyphen + new vowel, never a consonant/w-tail unless the raw itself is a
  consonant or w-sound. Mirror the raw's vowel, not its mora count.
- **Multi-word evaluations** (評価 compounds and similar) parse as ONE English
  sense, not per-character glosses.

## Hold conventions steady (incl. honorifics)

- Numbers, dates, units, punctuation: pick one convention per project and keep it.
  Don't modernize or over-localize beyond the stated target.
- **Honorifics:** keep `-san` / `-kun` / `-chan` / `-sama` / `-senpai` romanized; do
  **not** localize them to English titles (Mr./Ms./Sir/Ma'am). Keep the same
  honorific for the same person throughout — and if it *changes* in-source, that's
  meaningful (a relationship shift), so preserve the change.

## Anti-patterns (the mistakes this doctrine prevents)

- "The Onlookers" instead of "Onlookers" — adding register/article the source lacks.
- "You're coming out" when the source has no human subject — it's "it's coming out."
- Inventing a character quirk/catchphrase that isn't in the source.
- Localizing -san/-chan to Mr./Sir instead of keeping the honorific.
- Re-flowing/re-wrapping lines to look nicer when the original breaks carry pacing intent.
- Silently fixing a suspected typo; varying a repeated term for variety; rewriting awkward prose.
- "Clarifying" an intentional cutoff/censor by filling in the withheld word.
- Flattening 見てて ("keep looking") to a one-shot "Look at me." — or adding
  continuity the source doesn't have.
- Smoothing a trailing-off spoken line into one fluent sentence — deleting or
  demoting internal pauses, or gaining emphasis ("really did") the source lacks.

## Review hand-offs: show verbatim, complete lines

When you present source lines for human review (tables, dumps), quote them **complete
and verbatim** — no trimming leading/trailing fragments to fit a cell. The reviewer
works from *your* extraction and usually has no independent access to the source;
a truncated JP cell reads as missing content. Trimmed interjections and
leading fragments have both been read as "not in the JP" — false flags on lines
that were actually fine. If a line is too long for the medium, say what was cut
or split it — never silently elide.

## When you disagree with the source

Render it faithfully; don't be righter than the author. If a choice feels wrong,
note it — don't override the author silently.

## The editorial pass is QC — not a mechanical sweep

"QC" means a **true editorial review of every translation against the RAW**,
not running linters. Mechanical checks (coverage, encoding, tag counts,
JP-leftover scans) catch drift; they cannot catch a faithful-looking sentence
that mistranslates the source. The editorial pass is therefore mandatory
before sign-off and must:

1. **Read every line RAW-vs-TR.** Dump RAW/TR pairs per unit and actually read
   them; check for omissions, additions, speaker/tense errors, register,
   marker fidelity (the project's inline markers, per the engine doc),
   ellipsis and pause structure. "Better writing" never outranks faithful
   transfer.
2. **Sweep glossaries from the RAW inventory,** not memory: grep the source for
   each recurring key term and verify one gloss corpus-wide.
3. **Verify structural oddities against the source,** never from the dump
   alone: continuation folds must trace to the adjacent RAW line; review dumps
   must be regenerated from the authoritative field (the edited field when
   present, else the translation field) — a stale dump silently reviews text
   that is no longer shipping.
4. **Adjudicate, don't accumulate.** Every lint finding ends in fix or
   dismissal-with-reason; every ambiguity gets a recorded verdict (keep/fix +
   why). A pass with "open items" is not finished.
5. **Record corrections as editorial overrides** (a separate editorial field
   beside the translation field, with actor + submission note) so the original
   translation and the review
   both survive for audit; unchanged-but-reviewed lines are still certified so
   workflow state reaches `final`, not a permanent "awaiting edit".

A mechanical-only QC that reports "0 issues" while a `今までの` renders as
"the old way" has not QC'd anything.

Mode definitions and checklists: `TASK_MODES.md`. Engine-specific QC
mechanics live in the engine's QC doc.

# Per-scene editorial workflow

The scene-level gate for editorial work. One scene at a time, in this order.

1. **Load the editorial prompt core** (`prompts/EDITORIAL_PROMPT.md`) and the
   per-line checklist (`prompts/EDITORIAL_CHECKLIST.md`) for the scene at hand.
2. **Read the raws fresh** — a tool dump, never memory.
3. **Produce your own translation** of the raw, line by line, before looking at
   the existing English.
4. **Compare yours against the existing translation.** Every difference is
   adjudicated: yours wins only if it answers every checklist question better;
   the existing wins if it does; ties keep the existing.
5. **Answer every applicable checklist question for each line.** Unanswered =
   not done, regardless of how good the line looks.
6. **Mechanical QC gates** (per the engine's QC doc): punctuation and tag
   multisets vs raw, terminator counts, encoding, fabrication/repetition scan
   adjudicated, engine build + verify tools.
7. **Commit** unit fixes with a message naming the lines and the parse reason.

## Standing decisions (do not relitigate without new evidence)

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
- **Flow floor:** if your line is stiffer than the existing one and the raw
  grammar doesn't force the stiffness, the idiomatic baseline wins.
- **Adversarial separation:** review and fix are different tasks. The reviewer
   challenges every line (referent/subject mapping, transitivity and agency,
   voice and evidentials, staging and line-split mapping, register tier,
   terminal and punctuation mirroring, dropped modifiers, added material,
   compound-evaluation splitting) and outputs a challenge list, not fixes. The
   fixer adjudicates each challenge against the raw parse; a dismissal needs a
   stated parse reason; a KEEP with no challenge attempted is a failed review.
   The burden is on the existing translation to survive the attack.

## Boundaries

- Engine-specific procedures (build, verify, encoding) live in the engine's
  docs; visual-QC capture procedures in `harness/QC_CAPTURE.md`.
- Game-specific decisions (macros, anatomy terminology, scene exceptions) live
  in that game's workspace, not here. Historical records:
  `archive/case_studies/`.
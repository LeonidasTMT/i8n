# Per-scene workflow (mandated by Leonidas, supersedes ad-hoc passes)

For every scene, in order:

1. **Re-read EDITORIAL_PROMPT.md** (`i8n/prompts/EDITORIAL_PROMPT.md`). The binding
   question set per line/passage:
   - §2 structure: grammar, clause relations, subject/object/predicate, omitted
     elements, particle function, relative-clause scope, tense/aspect/modality,
     self-corrections/interruptions/hesitations, alternative interpretations.
   - §3 context: what prompted the line, what speaker implies, is following dialogue
     reinterpreting it; would this character say this at this moment.
   - §4 scene intent/emotion: what author conveys, speaker's state, atmosphere,
     intended reader effect; emotional delivery (rhythm, repetition, fragments).
   - §5 voice: deliberate abnormalities preserved? normalized by accident?
   - §6 vocabulary: contextual meaning, not dictionary default (口 ≠ mouth etc.).
   - §7 English quality: read as originally-written English; fragments, dangling
     modifiers, clause joins, register, rhythm, spoken-aloud test.
   - §10 verification: investigate anything uncertain with tools; flag, never guess.
   - §12.1-12.4: understand → intent → natural faithful English → challenge existing.
   - §12.5 two independent final checks (JP-fidelity pass; native-English pass).
   - §14 QC: accuracy / English quality / contextual coherence / emotional fidelity /
     character voice / technical integrity.
2. **Read the raws** (fresh dump, tool call — never memory).
3. **Produce my own translation** of the raw, line by line, before looking at `tr`.
4. **Compare mine against current `tr`.** Every difference is adjudicated: mine wins
   only if it answers every §-question better; `tr` wins if it does; ties → keep `tr`.
5. **Answer every question of the editorial requirement for each line** — a line is
   not "checked" until each applicable question has a parse-grounded answer.
   Unanswered = not done, regardless of how good the line looks.
6. QC gates (mechanical): per-line quote-count match (raw 「+」 vs ED `"` after
   stripping `[...]` tags; span-dialogue distributed by message state), terminator
   counts, cp932 encode, fabrication/repetition scan adjudicated, `make_patch.py` +
   `verify_patch.py`.
   - Gate exception (adjudicated, idol 0602-L0515): raw thought-paren `（…）」`
     maps to English `( … )`; no speech quote is involved, so a raw `」` with zero
     ED `"` is a KEEP when ED uses parentheses.
   - Terminal-punctuation policy: raw dialogue ending in a complete particle
     (よ/ね/です/ですか) gets an English terminal mark; raw lines trailing off
     (…/と/けど/なんて/もう/て) keep the trailing form. Mirror, don't invent.
7. Commit unit fixes with a message naming the lines and the parse reason.

Standing decisions (do not relitigate without new evidence):
- `[Name]`/`[emb]` macros for protagonist; never hardcoded romanization in prose.
- Girl anatomy: clit-skin base term; "foreskin" only where glossary says male.
- 評価 compounds and similar multi-word evaluations parse as ONE English sense.
- GT-grade flow is the floor: if my line is stiffer and raw grammar doesn't force
  it, the idiomatic baseline wins.
- Span-dialogue quotes: opening `"` on the line raw opens on, closing `"` on the
  line raw closes on; never reopen mid-span.
- Elongation (drawn vowels ぅぅ/ー/やぁ等): English elongates by REPEATING the word's
  OWN final vowel letters (pleeease, nooooo, goooood, haaaah). Never hyphen+new
  vowel ("-oooo" after "pwease"), never a consonant/w-tail unless the raw itself
  is a consonant or w-sound. Mirror the raw's vowel, not its mora count.
## Playtest screenshots on Windows (DPI virtualization)

General rule for any visual QC capture of a game or app under test:

- Windows display scaling (e.g. 125%) virtualizes the surface handed to
  DPI-unaware processes. A PowerShell `CopyFromScreen` capture then returns
  physical / scale (1920x1080 @125% -> 1536x864), and window-rect APIs
  (GetWindowRect, WorkingArea) report virtualized pixels in the same space.
  That space is self-consistent, so captures taken WITHIN it compare fine
  against each other - but anything measured there must never be compared
  against physical-pixel assumptions or another session's view.
- Symptoms of a virtualized capture: capture size != panel resolution;
  a "full screen" shot with NO taskbar in it; window bottoms appearing cut
  off when the owner sees them whole. 1536x864 == 1920x1080 / 1.25 is the
  tell for 125% scaling.
- Fix in the capture script, first line after Add-Type:
      Add-Type -Namespace W -Name Dpi -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr value);'
      [W.Dpi]::SetProcessDpiAwarenessContext([IntPtr]-4) | Out-Null   # PER_MONITOR_AWARE_V2
  After this, VirtualScreen/CopyFromScreen return true physical pixels.
- Hierarchy of evidence: the owner's eyes on the live monitor outrank every
  capture. Use captures for structural facts (window title text, whether a
  line/namebox renders at all, process state); do NOT adjudicate pixel
  geometry (scrolling, clipping, letterbox size) from a capture unless the
  capture script is DPI-aware AND the capture size equals the panel
  resolution.

## Adversarial review pass (two-task separation)

Review and fix are DIFFERENT tasks with different outputs:

- REVIEWER challenges every line (never edits). For each line, at least one
  attack from the taxonomy must be attempted: referent/subject mapping,
  transitivity & agency, voice & evidential, staging & line-split mapping,
  register/voice tier, terminal & punctuation mirroring, DROPPED modifier
  (adverb/degree like 結構/なんとかして), ADDED material not in raw, and
  compound-evaluation splitting. Output = challenge list, not fixes.
- FIXER adjudicates each challenge against the raw parse, then applies or
  dismisses. A dismissal requires a stated parse reason; a KEEP with no
  challenge attempted is a failed review.
- The reviewer's stance is guilty-until-proven-innocent: the burden is on the
  tr to survive the attack, not on the reviewer to find it broken.

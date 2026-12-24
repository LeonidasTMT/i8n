# Task modes — translation, editorial, QC

Three operating modes. Pick one before opening a file; an instruction written
for one mode does not authorize the others. Technical engine requirements
(wrapping, encoding, repacking) are documented per engine and are mode-
independent.

## Translation

Purpose: render the Japanese source into English.

- Japanese is the source of truth; preserve meaning, intent, nuance, voice.
- Preserve deliberate repetition, hesitation, unusual phrasing, pause
  structure (see `TRANSLATION.md`).
- Do not rewrite dialogue to sound more conventional; do not invent context.
- Resolve structural ambiguity from surrounding dialogue; preserve
  authorial ambiguity (cutoffs, censor blocks, silence).
- Flag uncertainty in the project workspace; never silently invent a
  definitive reading.
- Output: translated lines plus per-line notes for anything flagged.

## Editorial

Purpose: review an existing English translation against the Japanese and
improve it.

- Compare every line EN-vs-JP; find mistranslations, omissions, additions,
  unnatural constructions, inconsistent terminology.
- Improve English readability without changing intended meaning; preserve
  deliberate authorial choices; do not mistake unusual Japanese for an error.
- Read at block level where the engine joins lines (engine docs say which);
  audit dropped subjects, echo chains, nominalizer referents.
- Explain material changes; adjudicate every finding (fix or dismiss-with-
  reason). A pass with open items is not finished.
- Scene-level methodology and the two-pass parse check: `prompts/EDITORIAL_PROMPT.md`
  + `prompts/EDITORIAL_CHECKLIST.md` (the canonical scene gate).
- Full editorial gate for whole-script passes: same prompt, applied per scene
  in order.

## QC

Purpose: verify a translation is ready for integration or release.

- Fidelity against source; omissions and additions; names and terminology;
  character-voice consistency; formatting and structural integrity.
- Mechanical sweep first (script, not eyes), qualified by engine: tag
  multisets vs raw, terminal punctuation, banned register words, stray
  brackets, UI string length — apply the checks the engine's own QC doc
  defines (inline-control-tag engines get tag/bracket checks; engines without
  inline tags skip them).
- Deploy verification: rebuild the patch, byte-verify representative fixed
  strings, restart the harness and confirm it serves the new text.
- Report unresolved issues separately from confirmed errors.
- QC does not modify source content; it reports. Fixes go through editorial.

## Mode boundaries

- Editorial instructions do not authorize rewriting during translation.
- QC instructions do not authorize modifying the Japanese source.
- A mode's checks are its own: don't run editorial's judgment calls inside a
  QC sweep, and don't skip QC's mechanical sweep inside an editorial pass.
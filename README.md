# i8n — JP→EN game translation knowledge base

A curated reference library for **localizing Japanese games to English**,
organized by engine. It exists so a fresh translation job can cross-reference
a proven pipeline instead of re-deriving it. Agents: start at
[`AGENTS.md`](AGENTS.md); this page is the human index.

## Engines

| Folder | Engine | Status |
|--------|--------|--------|
| [`krkr/`](krkr/) | **KiriKiri / KAG** (`.tjs` engine UI, `.ks` scenario, `.txt` story, `data.xp3`) | proven on a shipped patch |
| [`unity/`](unity/) | **Unity / Mono** (managed DLL `#US` heap, `.assets` incl. scenario TextAsset CSVs, baked images) | proven on a shipped native build |
| [`rpgmaker/`](rpgmaker/) | **RPG Maker MV / NW.js** (plain JSON `www/data` event lists, `System.json` terms, `plugins.js` params, LZ saves) | proven on a shipped bundle patch (RJ316854) |

## Global policy

- [`TRANSLATION.md`](TRANSLATION.md) — translation doctrine: source of truth,
  voice, ambiguity, pause structure, names, honorifics.
- [`WORKSPACE.md`](WORKSPACE.md) — workspace contract: straggler-deletability,
  scratch hygiene, traceability.
- [`TASK_MODES.md`](TASK_MODES.md) — translation / editorial / QC modes and
  their checklists; the boundaries between them.
- [`SCENE_WORKFLOW.md`](SCENE_WORKFLOW.md) — per-scene editorial gate.
- [`prompts/EDITORIAL_PROMPT.md`](prompts/EDITORIAL_PROMPT.md) — the
  editorial review core (load only for editorial tasks), with
  [`EDITORIAL_CHECKLIST.md`](prompts/EDITORIAL_CHECKLIST.md) (per-line and
  per-scene questions) and [`EDITORIAL_REFERENCE.md`](prompts/EDITORIAL_REFERENCE.md)
  (optional linguistic and defensibility material).

## Tooling and template

- [`harness/`](harness/) — translation dashboard + record backend with
  hardening gates; seed once per project, check at closeout.
- [`template/`](template/) — empty new-project workspace: `PROJECT.md`,
  `STATUS.md`, `GLOSSARY.md`, `STYLE_GUIDE.md`, `DECISIONS.md`,
  `CHARACTERS.md` plus the standard numbered areas. Starts empty on purpose.

## Archive

[`archive/`](archive/) holds completed plans and one-off pass reports
(dated repo reviews, harness-hardening plan, the Ura Akiba QC pass).
Historical material; not part of onboarding.
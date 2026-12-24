# AGENTS.md — i8n localization knowledge base

This repo is a **curated knowledge base for JP→EN game localization**, not a
diary of past projects. Its job: make translating an unfamiliar game easier,
faster and more reliable. If a document does not help an agent do the work,
understand a technical requirement, maintain project continuity, or avoid a
demonstrable recurring error, it does not belong here.

## What lives where

- **Reusable knowledge (this repo):** translation doctrine (`TRANSLATION.md`),
  workspace contract (`WORKSPACE.md`), task-mode definitions and checklists
  (`TASK_MODES.md`), the editorial prompt and checklist
  (`prompts/EDITORIAL_PROMPT.md`, `prompts/EDITORIAL_CHECKLIST.md`), per-engine folders (`krkr/`,
  `unity/`, `rpgmaker/`), shared tooling (`harness/`), the empty project
  template (`template/`).
- **Project knowledge (the game's workspace, never here):** names, glossary,
  style, decisions, characters, plot, progress, QC findings.
- **History (`archive/`):** completed plans, dated reviews, one-off pass
  reports. Never mandatory reading.

## Starting a new game

1. Identify the engine from the bundle (archive formats, script extensions,
   data layout). Read only that engine's folder: `README.md` then
   `WORKFLOW.md`; `FORMAT.md` / `ENCODING.md` when touching files; `QC.md`
   before shipping.
2. Copy `template/` as the new project's repo root, named `<GAME>_i8n`, as a
   sibling of this library. Then: fill `PROJECT.md` and `STATUS.md`; fill the
   copied `AGENTS.md` placeholders (source/target install paths, engine,
   current state); copy `TRANSLATION.md` + `WORKSPACE.md` into its
   `01. docs/`. `GLOSSARY.md`, `STYLE_GUIDE.md`, `DECISIONS.md` and
   `CHARACTERS.md` stay empty until the character pass establishes them.
   Initialization is not a task mode — it precedes all three.
3. Read `TASK_MODES.md` and pick the mode for the task at hand. Translation
   follows `TRANSLATION.md`; editorial loads `prompts/EDITORIAL_PROMPT.md`
   (core) and `prompts/EDITORIAL_CHECKLIST.md` (per-line questions), and
   `prompts/EDITORIAL_REFERENCE.md` only when a difficult decision requires
   it; QC runs the applicable engine's QC doc and modifies nothing.
4. Extract, translate, apply, verify with the engine's tools and the harness.
5. Close out: update the project's `STATUS.md`; run the engine's QC doc.

## Loading order (progressive)

Entry (this file + project `AGENTS.md` if present) → project context
(`PROJECT.md`, `STATUS.md`, glossary/style/characters as established) →
engine docs for the identified engine only → the one prompt the task needs →
execute. Do not read other engines, other projects, or `archive/`.

## Admission rule for new knowledge

Default is **exclusion**. Promote a discovery into this repo only when it is
applicable across unrelated games, actionable, verified, missing from current
docs, and materially improves the work. Game-specific observations go to the
project workspace. Never append "lessons learned" sections to existing docs
without passing that filter; never create a doc merely because a folder exists.

## Tools

`harness/` — translation dashboard + record backend. Seed once per project
from the project's `management/dashboard/`: `python app/server.py --seed`;
run `python harness_check.py` at every closeout. Engine tools live in each
engine's `tools/`.
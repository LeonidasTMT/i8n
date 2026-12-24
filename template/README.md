# Project template — new translation workspace

Instantiation of the standard workspace for a new JP→EN project. Copy this
folder as the **repo root** of the new project, rename, and fill in. The
template starts **empty on purpose**: every placeholder says "to be
established". Do not carry knowledge from previous games into a new project —
a populated template is accidental bias.

The two governing doctrines live one level up in this library:
`../TRANSLATION.md` (content) and `../WORKSPACE.md` (structure). **Copy both
into `01. docs/` of the new project** — a project repo must not depend on
anything outside itself (straggler-deletability).

## Root files (fill these first)

| File | Purpose |
|---|---|
| `PROJECT.md` | title, languages, engine, objective, source location, constraints |
| `STATUS.md` | phase, done / in progress / blockers, next action |
| `GLOSSARY.md` | approved names, places, terms, translations |
| `STYLE_GUIDE.md` | project-specific English style and exceptions |
| `DECISIONS.md` | dated translation decisions and their rationale |
| `CHARACTERS.md` | names, pronouns, speech patterns, voice distinctions |
| `AGENTS.md` | workspace contract for agents operating here |

A fresh agent entering an existing project reads `PROJECT.md` + `STATUS.md`
and knows what the project is, what happened, and what to do next. Nothing
else may be required for handoff.

## Layout (standard order; numbered for sort)

| Area | Role |
|---|---|
| `01. docs/` | Project docs: pipeline doc, build runbook, doctrine copies |
| `02. research/` | Research facts + source registry (SHA256 of untouched originals) |
| `03. extraction/` | Extraction workbench: per-stage apply reports, pre/post extracts |
| `04. translations/` | Catalog (per-entry JP→EN with stage provenance), glossary, mapping docs |
| `05. patcher/` | Patcher tooling: clean install + final state → patched build |
| `06. testing/` | `test_cases.csv` + `known_issues.md` + acceptance report |
| `07. releases/` | Release records (one file per release + checksum manifest) |
| `state/` | Final-state files — the single apply input (see its README) |
| `management/` | Registers (CSVs), validation, dashboard projection |
| `tools/` | Tool sources + pinned binaries (sha256 when there's no version number) |
| `work/` | Scratch: backups, QC runs, per-run workdirs. Deletable by definition |

Game-specific knowledge (plot, characters, decisions, progress) lives in the
root files and `04. translations/` above — never in the i8n library.
## Documentation discipline

Only the essential project documents above are created by default. Additional
documents (trackers, lessons files, handoff notes) require a specific
operational purpose before they exist; a discovery does not justify a new
file. Project-specific knowledge goes into the six root files and
`04. translations/`, never into a new markdown document by habit.

# AGENTS.md — <GAME> i18n workspace

## Contract

This workspace follows the standard tree and the straggler-deletability
contract and the translation doctrine. Their copies land in `01. docs/`
at instantiation (from the i8n library's `WORKSPACE.md` and `TRANSLATION.md`);
until then those paths do not exist here.

- Required files live in designated folders only; every directory outside the
  standard tree must be deletable.
- **Untouched source build is immutable ground truth:** `<SOURCE INSTALL PATH>`
  (no git, never modify).
- **Target build (shipped artifact):** `<TARGET INSTALL PATH>` (no git).
- Engine / version: `<e.g. Unity/Mono ver2.00>` — see `01. docs/` pipeline doc.

## Areas

Standard tree — see `README.md` (this workspace's template README, copied
with the tree) for the area table; each area has its own README here.

`management/dashboard/` carries the Translation Harness (canonical copy:
`i8n/harness/`). Seed once (`python app/server.py --seed` — G2 preflight checks
the registers), and run `python harness_check.py` at every closeout: it fails on
uncommitted/untracked audit-trail files under `project/`, `history/`, `imports/`
(G1) and can commit them (`--commit`). Never wipe the store with `--reseed`
without it passing (G3 guard is built into the server).

## Current state

<one line: what stage, last verified date, acceptance result>

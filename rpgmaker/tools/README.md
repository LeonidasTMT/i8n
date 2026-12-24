# rpgmaker tools — the correct way, runnable

All four are Node scripts meant to run **from the project workspace**, not
from this library: copy the ones you need into `<workspace>/tools/` and run
them there. They expect the workspace layout: a raw-data backup directory and
`catalog/provenance.jsonl` at the workspace root.

| Step (WORKFLOW.md) | Tool | Invocation |
|---|---|---|
| 1 engine-order dump | `seq_dump.cjs` | `node tools/seq_dump.cjs [backupDir] [outDir]` — walks Map*.json + CommonEvents.json in execution order, inlines common events, resolves page gates, emits one dump per map + `common.txt` with JP and current EN paired. Defaults: `work/data_backup_*` → `work/editorial/seq`. |
| 2 dedup | `dedup_dump.cjs` | `node tools/dedup_dump.cjs [seqDir] [outDir]` — collapses dumps to unique JP lines in first-appearance order with occurrence counts; writes `dedup/*.txt` + `ALL.txt`. |
| 3 catalog | `db.cjs` | `node tools/db.cjs get-field catalog <key> <field>` / `set-field catalog <key> <field> '<value>' --reason "…"`. |
| 5 apply | `apply_review.cjs` | `node tools/apply_review.cjs <findings.tsv> [--dry]` — resolves rows by JP + current EN, writes EDITED rows, reverse-patches `www/data`. |

No reflow tool ships here on purpose: MV's message window wraps at display
time, so deploy-time rewrap was never needed in the proven run. The rewrap
core (`reflow_text`) belongs to the KAG-lineage builders — see
`krkr/tools/reflow_example.py`. If a playtest shows an MV line clipped or
engine-wrapped badly, rewrap that line by hand at deploy time.
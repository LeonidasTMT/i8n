# Case study — Unity / Mono passes (V_ikusei and successors)

Historical record. Not onboarding; load only when troubleshooting a similar
technical problem.

## The black-screen identifier pass

A bulk pass EN-ified 1,179 ID/key reference fields; one H-scene went black
because the engine matches those fields against its scenario tables. Fix:
classify every diff pattern KEEP_EN (display) vs REVERT_JP (ID/key reference)
by decompiled call-site context, revert exactly the identifier fields to
pristine JP, keep display fields EN, re-verify, playtest green. General rule
lives in `unity/WORKFLOW.md` §2.

## The herai executable straggler

`herai-extractinject-unity.exe` lived for weeks in a scratch sandbox and two
live scripts pointed at it by absolute path; deleting the sandbox per contract
would have broken the pipeline. Fix: moved exe + pdb + patched source into
`tools/herai/`, build runbook into docs, rewrote both references, regression-
tested from the new path; sandbox then deleted safely. General rules (sha256
pinning, in-repo references, move-not-done-until-live-invocation) live in
`WORKSPACE.md`.

## The 20 GB scratch accumulation

Three verify runs each copied the full game `Data` tree (6.4 GB × 3 ≈ 19 GB)
into the workspace as working dirs; the verifies were GREEN and their reports
committed, but the copies were pure regenerable scratch and the folder grew
larger than the game itself. Fix: verify-run workdirs cleaned after GREEN —
keep report + log, delete the copied tree. General rule in `WORKSPACE.md`.

## Register architecture

The line-register / submission-register / qc-findings-register set and the
dashboard-as-projection pattern were first built here; the generalized pattern
now lives in `harness/README.md`.
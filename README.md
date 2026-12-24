# i8n — JP→EN game translation workflows (cross-reference)

A reference library for **localizing Japanese games to English**, organized by
**engine**. It exists so that future translation jobs can cross-reference an
already-proven pipeline instead of re-deriving it.

Each subfolder is one engine family and contains:
- the reusable **tools** (extract / pack / verify) actually used,
- a **workflow** doc (extract → translate → verify → repack → ship),
- the **format** notes specific to that engine's archives/scripts,
- an **encoding** doc (the #1 trap in JP games), and
- a **QC / lessons-learned** doc (mistakes made, things to look out for).

## Engines

| Folder | Engine | Status |
|--------|--------|--------|
| [`krkr/`](krkr/) | **KiriKiri / KAG** (`.tjs` engine UI, `.ks` scenario, `.txt` story, `data.xp3`) | proven on a shipped patch |
| [`unity/`](unity/) | **Unity / Mono** (managed DLL `#US` heap, `.assets` incl. scenario TextAsset CSVs, baked images) | proven on a shipped native build (full JP→EN; no mod in final build) |
| [`rpgmaker/`](rpgmaker/) | **RPG Maker MV / NW.js** (plain JSON `www/data` event lists, `System.json` terms, `plugins.js` params, LZ saves) | proven on a shipped bundle patch (RJ316854) |

Engine-independent:

| Folder | What | Status |
|--------|------|--------|
| [`harness/`](harness/) | **Translation Harness** — generic project dashboard + record backend (RAW→…→FN line state, submissions, lint lifecycle, git association) with hardening gates G1–G5 (seed preflight, reseed guard, mutation gate, closeout check, PID lockfile). Canonical copy; distributed via `template/management/dashboard/`. | generalized fork of the ikusei v2.0 harness, 40 hermetic tests |

> More engines will be added as they're tackled (e.g. Ren'Py, Tyrano, MML).
> The top level stays an index; each engine is self-contained.

`plans/` holds dated project plans and repo reviews:
[`2026-12-11_harness_hardening.md`](plans/2026-12-11_harness_hardening.md)
(loss-vector analysis that produced `harness/`) and
[`2026-12-11_repo_review_and_3game_plan.md`](plans/2026-12-11_repo_review_and_3game_plan.md)
(review of ikusei_i18n/harness + plan for the Ura Akiba / AKIBA Idol / Kakurenbo batch).

## What this repo is / isn't

- **Is:** workflow docs + small reusable Python tools + hard-won QC lessons.
  Small enough to read in one sitting per engine.
- **Isn't:** game content, assets, or the engines' C++ source. No `data.xp3`
  or media is committed here (copyright + size). For engine internals, see
  the upstream sources noted in each folder's README — don't vendor them.

## Ground rules that apply to every engine

> **Above all: translate faithfully.** The author's script is ground truth and
> you are not their editor — see [TRANSLATION.md](TRANSLATION.md) for the full
> doctrine. Everything below assumes it.

1. **Match the original byte-for-byte.** Change only what you intend to change;
   prove it with a diff, not by eye.
2. **Respect the source encoding** (for JP games, almost always CP932/Shift-JIS,
   *not* UTF-8). Round-trip through it and assert it's encodable.
3. **Translate only what the player sees in normal play.** Leave error/debug/
   internal strings alone unless asked.
4. **Preserve functional syntax** (hotkeys, file filters, tags, format
   placeholders) — those are parsed by the engine, not displayed.
5. **Verify by round-trip:** re-extract what you built and diff it against the
   original and against your previous known-good build.
6. **Keep the workspace self-contained.** Any file the project requires lives in
   the designated folders only; every scratch straggler must be deletable,
   verify-run workdirs cleaned after GREEN, no game data or build artifacts in
   git — see [WORKSPACE.md](WORKSPACE.md).

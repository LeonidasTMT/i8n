# KiriKiri / KAG (`.tjs` / `.ks` / `.txt`, `data.xp3`)

**KiriKiri** ("kag") is a visual-novel engine. Its scripts use the `KAG*` class
family (`KAGMenu`, `KAGMenuItem`, …), which is why the code reads as KAG even
when files carry `.tjs` extensions. Everything below was proven on a real
shipped patch (story scenes plus scenario and engine UI scripts in one
`patch.xp3`; historical validation record in `archive/case_studies/krkr.md`).

## Where text lives in a KiriKiri game

| Path (inside `data.xp3`) | What it is | Text? |
|---|---|---|
| `system/*.tjs` | **Engine** UI: ribbon/menus, main window, save/load, history, dialogs | yes — player-visible menus & prompts |
| `scenario/*.ks`, `*.ks` | **Scenario** scripts the author wrote (title, CG mode, volume, macros, first scene…) | yes — visible scenario UI strings |
| root / subfolder `*.txt` | **Story** scenes (narration + dialogue) with KAG line tags | yes — the actual story |
| `*.tjs` under `system/` only for engine code; story is `.txt` in this layout | | |

> Layouts vary per game. Always extract and *inventory* first (see
> [WORKFLOW.md](WORKFLOW.md)) before assuming where text lives.

### Story line tags (`.txt`)

- `[r]` — end of a rendered line (line break).
- `[e1]` / `[e2]` — block-end markers; the **last** tag in a run is preserved.
- A "block" = consecutive lines each ending in one of those tags.
- Speaker labels sit on their own short line at the start of a block.
- `[link]…[/link]` and inline commands must stay **byte-identical**.

## The patch / override mechanism (how we ship without touching `data.xp3`)

KiriKiri resolves files by searching its archive path list, **most-recently-added
first**. The engine startup calls:

```
useArchiveIfExists("patch.xp3")
```

which appends `patch.xp3>` to the search path *after* `system/`. Because the
most recent path wins, a **root-level** entry in `patch.xp3` shadows any file of
the same name under `system/` (or anywhere else on the path). That's the whole
trick:

- Put a translated `Menus.tjs` at the **root** of `patch.xp3` → it shadows
  `system/Menus.tjs`.
- Story `.txt` and scenario `.ks` are shadowed the same way (bare name = root).
  ⚠️ This is **mandatory**, not just conventional, when the game registers the
  story folder via `Storages.addAutoPath("…")` and references files by bare
  name — a full-path patch entry then matches no lookup and the patch silently
  does nothing. Verify entry naming against `system/Initialize.tjs` first
  ([FORMAT.md](FORMAT.md)).
- Non-text assets are simply *not* included, so the originals are used.

So a patch is just an XP3 archive of **only the files we changed**, at their
original in-archive path (bare name for root-level shadowing). See
[FORMAT.md](FORMAT.md) for the binary layout and why root-level shadows work.

### Ship the translation in one patch slot — add above the game's patches, update your own in place

KiriKiri's full search order is `data-folder < data.xp3 < patch.xp3 <
patch2.xp3 < patch3.xp3 < …` (most-recently-added wins), and games routinely
mount extra patch archives — e.g. a `system/Initialize.tjs` that runs
`for(var i=2;;i++)` and mounts `patch2.xp3`, `patch3.xp3`, … whenever they
exist. So:

- **Read `system/Initialize.tjs` first.** It lists every mounted archive and how
  files are referenced (the bare-name rule above), so you pick entry names and a
  free patch-archive number correctly.
- **Match the action to whose patch you are touching.** A `patch.xp3` already
  present when you started — official bug fixes, a corrected title/`Config.tjs`,
  extra images — belongs to the game: leave it untouched and ship the translation
  as the next free archive (`patch2.xp3`); its assets keep resolving and there is
  nothing to merge. A patch holding this translation's own earlier release (v1) is
  yours: update it by overwriting that same file with the complete v2 archive. The
  translation owns exactly one slot, so a version bump replaces it in place — never
  leave v1 on disk and stack v2 as `patch3.xp3`.
- **Translate from each file's effective version** — the highest-priority copy
  across `data.xp3` and every mounted patch — so your patch never reverts an
  official fix (a one-character title correction in a shipped `Config.tjs` is the
  kind of detail that silently regresses otherwise).

## Quick start

1. Extract `data.xp3` → inventory text files.  [WORKFLOW.md §1](WORKFLOW.md)
2. Classify player-visible vs internal.                                  §2
3. Translate with byte-exact CP932 matching (NO-MATCH safety net).     §3
4. Re-flow story `.txt` to the half-width budget.                      §4
5. Repack `patch.xp3` (root-level entries shadow originals).           §5
6. Verify (round-trip + only-additions proof).                        §6
7. Ship: install as patch2.xp3 (leave any existing patch in place), re-verify from disk.          §7

The full list of player-visible strings to translate — engine UI files
(Config/title/history/dialogs), the title & load screen, name/input prompts,
label display names, and every story line type — with the translate-and-patch
procedure for each, is in [COVERAGE.md](COVERAGE.md). Work through it during
inventory (step 1) and verify against it before shipping (step 6).

Tools in [`tools/`](tools/):
- `xp3_extract.py` — read any `.xp3` (list / extract files).
- `xp3_pack.py` — build a raw XP3 byte-compatible with the game's reader.
- `reflow_example.py` — story re-wrap to ≤N half-width chars (per-game constants at top).
- `build_ui_example.py` — string-replacement harness for `.tjs`/`.ks` UI (pairs are game-specific).
- `verify_example.py` — round-trip + only-additions verification.

## Encoding

KiriKiri text is **CP932 / Shift-JIS**, not UTF-8. This is the #1 source of
breakage. See [ENCODING.md](ENCODING.md).

## Engine internals (don't vendor, just reference)

- `krkr2` (original KiriKiri 2, C++) — e.g. `core/base/XP3Archive.cpp` for the
  archive format this repo's tools mirror.
- `krkrz` (a maintained variant) — `base/`, `tjs2/` (the TJS engine).
Keep these as local reference only; they're third-party GPL and large.

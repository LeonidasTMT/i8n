# Player-visible strings the first scan misses — catalog + resolution

The first "translate the story + ribbon" pass on a KiriKiri game systematically
misses certain string classes. Every entry below is a gap that actually shipped
half-done on *Ura Akiba* (KiriKiri2 / KAG), with **where it lives, why the
original scan missed it, how it was caught, and the exact translate-and-patch
resolution**. Use it as a pre-ship checklist: after building a patch, run a
rendered-output JP scan ([WORKFLOW §6](WORKFLOW.md)) — anything it flags is a
gap here (or a new one).

The abstract rules live in [QC.md](QC.md) (lessons 12–14); this is the concrete
casebook. Two meta-rules prevent most of these:

1. **Coverage = a JP scan of the *rendered* patch, never a unit-line count.**
   "2326/2326 lines translated" only proves the lines you *extracted* were
   applied — it says nothing about lines the extractor never picked up.
2. **Extract RAW from source bytes; never hand-type Japanese.** Hand-typed RAW
   drifts (homograph okurigana) or truncates (a prefix match silently yields
   half-JP output).

---

## Gap A — Whole engine UI files missing from the patch

**Symptom.** Story + ribbon are translated, but the window title, save/load,
history, and confirm dialogs are still Japanese.

**Where (Ura Akiba).**

| File | Player-visible strings |
|---|---|
| `system/Config.tjs` | `System.title = "…"` — the window caption (always visible; also baked into every save) |
| `system/HistoryLayer.tjs` | backlog nav buttons `≪ 次ページ` / `前ページ ≫` |
| `system/MainWindow.tjs` | save/load slot prompts (`スロット …`), confirms (`終了しますか？`, `…を上書きしますか？`), error informs (`ファイルに保存できません…`), `--未使用--` |
| `system/YesNoDialog.tjs` | button captions `はい` / `いいえ`, dialog caption `確認` |
| `scenario/_gvolume.ks` | volume-ribbon item `コンフィグ(&C)` |

**Why missed.** The inventory only covered story `.txt` + the ribbon
`Menus.tjs`; the other `system/*.tjs` UI files were never listed.

**How caught.** Diffed our `patch.xp3` entry list against a **sibling fully-
translated game's patch** — it shadowed Config / HistoryLayer / MainWindow /
Menus / YesNoDialog; ours had only Menus. *A reference patch is the fastest way
to find whole files you forgot.*

**Resolution.**
1. One unit per file (`ui:config`, `ui:history`, `ui:mainwindow`, `ui:yesno`,
   `ui:gvolume`); extract RAW from source, hand-type only English.
2. Map each in the builder's `UI_TARGETS` (unit → source path).
3. Rebuild: each lands as a **root-level bare entry** (`Config.tjs`, not
   `system/Config.tjs`) so it shadows `system/` ([FORMAT.md](FORMAT.md)).
4. Verify: the rendered scan shows 0 player-visible JP in those files.

---

## Gap B — Partial translation inside a file that IS in the patch

**Symptom.** The file is patched and *looks* done, but some strings are still
Japanese. The worst class, because nothing flags the file as "missing."

**Where (Ura Akiba).**
- `Menus.tjs` — the first pass left `前にBack(&B)` / `タイトルにBack(&R)`
  (residual `前に`), the skip item `次の選択肢まで進む`, the whole Already-Read
  submenu, and `ノーウェイト` in JP.
- Name entry (`_name.ks` + `_fename.ks`) — 3 lines **silently NO-MATCHed** from
  codepoint drift (`名前が長すぎます。`, `…でいいですか？`, `入力し直す`) plus the
  `はい` link, so the confirm screen stayed half-JP.
- Label `*_05|公園にて` truncated to `*_05|公園` — a *prefix* of the source line,
  so it matched and rendered as half-JP **"Parkにて"**.

**Why missed.** Hand-typed RAW drifted or truncated → silent NO-MATCH or prefix
match; no rendered-output scan to catch the residue.

**Resolution.**
1. Never hand-type RAW — extract the exact source bytes (QC.md #13).
2. Rebuild the unit with an extraction script: read the line by index/pattern,
   assert `raw in source`, emit `{raw, tr}` (only the English is typed by hand).
3. Rebuild + run the rendered scan; the partial lines surface as leftover JP.

---

## Gap C — Title & load screen

**Symptom.** Title menu / load-slot screen still Japanese.

**Where.** `scenario/_title.ks`: menu links `はじめる` / `つづける` / `ＣＧ鑑賞` /
`終了する`, the load prompt `ロードするスロットを選んでください。`, the
`■タイトルに戻る■` link, and the `*start|タイトル` label display name.

**Why missed.** The title `.ks` wasn't in the initial inventory; and the
`*start` label needs `ui:title` specifically — the story label pass only reaches
story `.txt` + `first.ks`, not `_title.ks`.

**Resolution.** One `ui:title` unit covering every visible line **including**
`*start|タイトル`; shadow `_title.ks` as a bare root entry (it resolves through
the `scenario/` auto-path, so a full-path entry would no-op).

---

## Gap D — Story line types the extractor skipped

**Symptom.** Story reads "100% translated" but JP prose / choices pop up
mid-scene.

**Where.** `scenario/akiba2/*.txt`: inline `[emb exp="sf.name"] は…` prose lines
(274), choice-option lines `１．…` (5), `[big] 「…」` lines (3). The unit count
(2326) read as 100% but was only the *extracted* subset.

**Why missed.** The extractor that built the units skipped "tag lines"; these are
tag+prose hybrids and choice lines. **A line starting with `[` is not
automatically non-prose.**

**How caught.** Rendered-patch JP scan (QC.md #12) — 282 leftover prose lines.

**Resolution (the pending Ura Akiba pass).**
1. Extract the leftover lines from source into `scn:akiba2-XX` units (or a
   supplementary unit), driven by the scan's file+line hits.
2. Translate — preserve `[emb]` / `[link]` / `[big]` tags and line structure;
   re-flow to the half-width budget (WORKFLOW §4).
3. Rebuild + re-scan; assert 0 leftover player-visible prose.

---

## Gap E — Label display names (baked into saves)

**Symptom.** Save/load slots or history show JP scene names even when the prose
is translated.

**Where.** `*label|Name` lines in story `.txt` and `_title.ks`
(`*start|タイトル`).

**Why missed.** Label lines start with `*`, so a scan that skips `*`-prefixed
lines (or an extractor treating them as non-prose) misses them.

**Resolution.** Include `*label|Name` lines in the unit; translate the `Name`,
keep the `*label` target byte-identical. Old saves keep the old names until
re-saved (WORKFLOW §8); new saves pick up the new names automatically.

---

## Translate-and-patch procedure (any gap above)

1. **Locate** the string (file + exact line). **Extract RAW from source bytes** —
   never hand-type it (QC.md #13).
2. **Add/extend the unit** `{raw, tr}`. Hand-type only the English `tr`; preserve
   tags, hotkeys `(&X)`, placeholders, and fullwidth punctuation
   ([ENCODING.md](ENCODING.md)).
3. **Map** the unit to its target (`UI_TARGETS` for `.tjs`/`.ks`, the story unit
   list for `.txt`).
4. **Rebuild** `patch.xp3` — bare root entries for `system/` and auto-path files
   ([FORMAT.md](FORMAT.md)).
5. **Verify**: entry set == expected, every entry decodes as CP932, rendered-patch
   JP scan == 0 player-visible, only-additions proof vs the prior patch.
6. **Install** + re-verify from disk (WORKFLOW §7).

## Pre-ship checklist (commonly-missed strings)

- [ ] Every engine UI file shadowed: `Config` (window title), `HistoryLayer`,
      `MainWindow`, `Menus`, `YesNoDialog` + any game-specific ribbon `.ks`.
- [ ] Title + load screen (`_title.ks`) translated, **including `*start` label**.
- [ ] Name/input prompts translated (all variants if shared across files).
- [ ] No partial strings inside patched files — confirmed by rendered scan, not
      by eye.
- [ ] Label display names (`*label|Name`) translated.
- [ ] Story scanned for skipped line types: inline `[emb]` prose, choice options,
      `[big]`.
- [ ] Disclaimer / content-warning block (`first.ks`) translated.
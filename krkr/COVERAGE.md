# Player-visible string coverage — what to translate and how to patch each

A KiriKiri game's player-visible strings live in more places than "story +
ribbon." This is the **mandatory coverage list**: every place player-visible text
appears, what to translate there, and the exact patch procedure. Work through it
during inventory (WORKFLOW §1), translate against it, and verify the rendered
patch against it before shipping (WORKFLOW §6). Skipping any item here is what
makes a patch look "half translated."

Two rules make this safe (details in QC.md, checklist and rules sections):

1. **Coverage = a JP scan of the *rendered* patch, never a unit-line count.**
2. **Extract RAW from source bytes; never hand-type Japanese.**

---

## 1. Engine UI files — translate all of them, shadow each at root

Inventory the `system/` tree first (paths vary per game), then translate every
player-visible string in these:

| File | Translate |
|---|---|
| `system/Menus.tjs` | every `KAGMenuItem` caption, **including second-level / dropdown items** |
| `system/Config.tjs` | `System.title` — the always-visible window caption (also baked into saves) |
| `system/MainWindow.tjs` | save/load slot prompts (`スロット …`), confirms (`終了しますか？`, `…を上書きしますか？`), error informs, `--未使用--` |
| `system/HistoryLayer.tjs` | backlog page-nav buttons (`≪ 次ページ` / `前ページ ≫`) |
| `system/YesNoDialog.tjs` | `はい` / `いいえ` button captions, `確認` dialog caption |
| `scenario/_gvolume.ks` (or the game's ribbon `.ks`) | Config / volume menu items (`コンフィグ(&C)`) |

**Patch each one:** extract its literals into a unit (RAW from source, English
hand-typed) → map unit → path in the builder's `UI_TARGETS` → rebuild so it lands
as a **root-level bare entry** (`Config.tjs`, not `system/Config.tjs`) shadowing
`system/` ([FORMAT.md](FORMAT.md)) → verify the rendered scan shows 0 JP in it.

Leave error / debug / internal strings in Japanese (WORKFLOW §2).

## 2. Title & load screen — translate `_title.ks` completely

Translate the menu links (`はじめる` / `つづける` / `ＣＧ鑑賞` / `終了する` or
equivalents), the load-slot prompt (`ロードするスロットを選んでください。`), the
`■タイトルに戻る■` link, **and** the `*start|タイトル` label display name.

**Patch:** one `ui:title` unit covering every visible line including `*start`;
shadow `_title.ks` as a bare root entry (it resolves via the `scenario/` auto-path,
so a full-path entry would no-op).

## 3. Name / input prompts — translate every variant

If the player can type a name, translate the `[input]` prompt + title, the
length-error (`名前が長すぎます。`), the confirm line (`…でいいですか？`), and the
`はい` / `入力し直す` links — **in every file that carries them** (e.g. `_name.ks`
and `_fename.ks`).

**Patch:** one unit mapped to both files. Each file will NO-MATCH the *other's*
lines — confirm every NO-MATCH is cross-file (expected), not codepoint drift.

## 4. Label display names — translate every `*label|Name`

Label definition lines in story `.txt` and `_title.ks` carry display names
(`*label|Name`) that feed save/load slots + history and are **baked into saves at
save time**.

**Patch:** include the line in the unit; translate the `Name`, keep the `*label`
target byte-identical. Old saves keep the old names until re-saved (WORKFLOW §8).

## 5. Story prose — translate every line type, hybrids included

Do not let the extractor skip line types. These are all player-visible prose:

- inline `[emb exp="sf.name"] は…` lines (name placeholder + prose on one line);
- choice options (`１．…`, inside `[link]…[endlink]`);
- `[big]` / `[small]` emphasis lines.

**A line starting with `[` is not automatically non-prose.**

**Patch:** drive extraction from a rendered-scan hit list, translate preserving
tags + line structure, re-flow to the half-width budget (WORKFLOW §4).

---

## Translate-and-patch procedure (every item above)

1. **Locate** the string (file + exact line); **extract RAW from source bytes** —
   never hand-type it.
2. **Add/extend the unit** `{raw, tr}`; hand-type only the English; preserve tags,
   hotkeys `(&X)`, placeholders, fullwidth punctuation ([ENCODING.md](ENCODING.md)).
3. **Map** the unit to its target (`UI_TARGETS` for `.tjs`/`.ks`; story unit list
   for `.txt`).
4. **Rebuild** `patch.xp3` — bare root entries for `system/` + auto-path files.
5. **Verify**: entry set == expected, CP932 round-trip, rendered-patch JP scan
   == 0 player-visible, only-additions proof vs the prior patch.
6. **Install** + re-verify from disk (WORKFLOW §7).

## Pre-ship checklist

- [ ] Every engine UI file translated + shadowed (Menus, Config, MainWindow,
      HistoryLayer, YesNoDialog, ribbon `.ks`).
- [ ] Title + load screen translated, **including the `*start` label**.
- [ ] Name/input prompts translated in **every** variant file.
- [ ] No partial strings inside patched files — confirmed by rendered scan, not eye.
- [ ] Every `*label|Name` display name translated.
- [ ] Story scanned for skipped line types (inline `[emb]` prose, choice options,
      `[big]`).
- [ ] Disclaimer / content-warning block (`first.ks`) translated.
- [ ] Rendered-patch JP scan == 0 player-visible — the only real coverage proof.
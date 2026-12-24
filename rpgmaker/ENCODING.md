# ENCODING — RPG Maker MV

- All `www/data/*.json` are **UTF-8**, compact JSON. Never round-trip them
  through a tool that re-escapes or pretty-prints unless you diff afterwards;
  the backslashes in message codes (`\\n`, `\\C`, `\\V`) are the first casualty.
- **Console codepage:** Windows consoles garble JP on stdout. Run scripts with
  `PYTHONIOENCODING=utf-8` (or `chcp 65001`) and pass JP cells through
  untouched; verify with a UTF-8 read, not the console.
- **Saves:** `*.rpgsave` is LZ-base64 of the save JSON (bundle ships
  `js/libs/lz-string.js`; `LZ.compressToBase64` / `LZ.decompressFromBase64`).
  Decode, mutate, re-encode; never edit the file as text.
- **JSON escapes vs message codes:** a message line storing `\n<Bell>` holds
  the two characters `\` + `n` in the string value, which the JSON file writes
  as `\\n`. When scripting replacements, build backslashes with
  `String.fromCharCode(92)` (JS) or explicit `\\\\` in the JSON literal —
  a literal `\n` in a JS source string becomes a real newline and corrupts
  the line.
- **No BOM surprises:** MV writes plain UTF-8 without BOM; keep it that way.
'use strict';
// dedup_dump.cjs — collapse each engine-order dump to its unique JP lines (first-appearance order),
// keeping occurrence count and the current EN, so review works on unique strings not repetitions.
const fs = require('fs');
const path = require('path');
const SRC = path.join(__dirname, '..', 'work', 'editorial', 'seq');
const OUT = path.join(SRC, 'dedup');
fs.mkdirSync(OUT, { recursive: true });
for (const fn of fs.readdirSync(SRC)) {
  if (!fn.endsWith('.txt') || fn.startsWith('dedup')) continue;
  const lines = fs.readFileSync(path.join(SRC, fn), 'utf8').split('\n');
  const seen = new Map();
  const order = [];
  let ctx = '';
  for (const l of lines) {
    const m = l.match(/^\s*(EV \d+ .*|PAGE \d+ .*|-> COMMON .*)$/);
    if (m) { ctx = m[1].trim(); continue; }
    const j = l.match(/^\s*JP\[[^\]]*\]: (.*)$/);
    if (j) {
      const jp = j[1];
      if (!seen.has(jp)) { seen.set(jp, { jp, en: '', n: 0, ctx }); order.push(jp); }
      seen.get(jp).n++;
      continue;
    }
    const e = l.match(/^\s*EN: (.*)$/);
    if (e) {
      // attach to last JP seen without EN yet
      for (let i = order.length - 1; i >= 0; i--) {
        const rec = seen.get(order[i]);
        if (rec.en === '') { rec.en = e[1]; break; }
      }
    }
  }
  const out = ['# ' + fn + ' — unique JP lines in first-appearance order (engine order)', ''];
  for (const jp of order) {
    const r = seen.get(jp);
    out.push('[' + r.n + 'x] ctx: ' + r.ctx);
    out.push('JP: ' + r.jp);
    out.push('EN: ' + r.en);
    out.push('');
  }
  fs.writeFileSync(path.join(OUT, fn), out.join('\n'));
  console.log(fn, 'unique', order.length, 'of', order.reduce((a, k) => a + seen.get(k).n, 0));
}
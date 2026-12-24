'use strict';
// apply_review.cjs — turn reviewer findings TSVs into catalog EDITED rows + www/data reverse-patch.
// usage: node work/apply_review.cjs work/editorial/review_*.tsv [--dry]
const fs = require('fs');
const path = require('path');
const ROOT = path.resolve(__dirname, '..');
const DATA = path.join(ROOT, '..', 'RJ316854', 'www', 'data');
const files = process.argv.slice(2).filter((a) => !a.startsWith('--'));
const DRY = process.argv.includes('--dry');

const cat = JSON.parse(fs.readFileSync(path.join(ROOT, 'catalog', 'catalog.json'), 'utf8'));
const byJp = new Map();
for (const e of cat.entries) {
  if (!byJp.has(e.jp)) byJp.set(e.jp, []);
  byJp.get(e.jp).push(e);
}
const curEn = (e) => (e.edited != null && e.edited !== '' ? e.edited : e.mtl);

const seen = new Map(); // jp+curEn -> occurrence counter
const findings = [];
for (const f of files) {
  const lines = fs.readFileSync(f, 'utf8').split('\n').filter((l) => l.trim());
  for (const l of lines.slice(1)) {
    const c = l.split('\t');
    if (c.length < 5) continue;
    const [dumpfile, line, jp, en, verdict, prop, reason] = c;
    if (verdict !== 'fix') continue;
    findings.push({ dumpfile, line: +line, jp, en, prop, reason });
  }
}
let applied = 0, unresolved = 0;
const pairs = []; // [oldEn, newEn]
for (const f of findings) {
  const key = f.jp + '\u0000' + f.en;
  const occ = seen.get(key) || 0;
  seen.set(key, occ + 1);
  const cands = (byJp.get(f.jp) || []).filter((e) => curEn(e) === f.en);
  const e = cands[occ] || cands[0];
  if (!e) { unresolved++; console.log('UNRESOLVED', f.dumpfile, f.line, JSON.stringify(f.jp).slice(0, 60)); continue; }
  if (!DRY) {
    e.edited = f.prop; e.status = 'EDITED'; e.reason = f.reason;
    pairs.push([f.en, f.prop]);
  }
  applied++;
  console.log((DRY ? 'DRY ' : 'FIX ') + e.key, '|', JSON.stringify(f.en).slice(0, 50), '->', JSON.stringify(f.prop).slice(0, 50));
}
if (!DRY) {
  fs.writeFileSync(path.join(ROOT, 'catalog', 'catalog.json'), JSON.stringify(cat, null, 1));
  let n = 0;
  for (const fn of fs.readdirSync(DATA)) {
    if (!fn.endsWith('.json')) continue;
    const p = path.join(DATA, fn);
    let s = fs.readFileSync(p, 'utf8');
    let hit = false;
    for (const [old, neu] of pairs) {
      const escOld = JSON.stringify(old).slice(1, -1);
      const escNew = JSON.stringify(neu).slice(1, -1);
      if (s.includes(escOld)) { s = s.split(escOld).join(escNew); hit = true; n++; }
    }
    if (hit) fs.writeFileSync(p, s);
  }
  console.log('catalog written; data patches applied:', n);
}
console.log('applied', applied, 'unresolved', unresolved);
#!/usr/bin/env node
// Reconstruct dialog in ENGINE EXECUTION ORDER for review.
// Walks Map*.json + CommonEvents.json (JP backup = source of truth), emits one
// script dump per map plus common.txt, with: event name/coords, page conditions,
// branch/loop nesting, choice stems + WHEN arms, inlined common events, and the
// current EN for every text line (via catalog provenance rawKeys reverse index).
// Usage: node tools/seq_dump.cjs [backupDir] [outDir]
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const BAK = process.argv[2] || path.join(ROOT, 'work/data_backup_20261220.bak');
const OUT = process.argv[3] || path.join(ROOT, 'work/editorial/seq');
const CAT = path.join(ROOT, 'catalog/provenance.jsonl');

// --- catalog reverse index: "MapXXX.json/events/E/pages/P/list/L/parameters/..." -> key
const rev = new Map();
for (const line of fs.readFileSync(CAT, 'utf8').trim().split('\n')) {
  const r = JSON.parse(line);
  for (const p of r.rawKeys || []) rev.set(p, r);
}
// fallback index: JP text -> row (rawKeys lists are truncated for high-count strings)
const jpIdx = new Map();
for (const line of fs.readFileSync(CAT, 'utf8').trim().split('\n')) {
  const r = JSON.parse(line);
  if (!jpIdx.has(r.jp)) jpIdx.set(r.jp, r);
}
const enOf = (p, jp) => {
  const r = rev.get(p) || (jp !== undefined ? jpIdx.get(jp) : undefined);
  return r ? (r.edited || r.mtl || '') : '';
};

// --- load data
const readJson = (f) => JSON.parse(fs.readFileSync(path.join(BAK, f), 'utf8'));
const maps = fs.readdirSync(BAK).filter((f) => /^Map\d+\.json$/.test(f)).sort();
const common = readJson('CommonEvents.json');
const commonById = new Map(common.map((c, i) => [i, c]));

// --- condition rendering
function condStr(cond) {
  if (!cond) return '-';
  const parts = [];
  if (cond.switch1Valid) parts.push('sw' + cond.switch1Id + ' ON');
  if (cond.switch2Valid) parts.push('sw' + cond.switch2Id + ' ON');
  if (cond.variableValid) parts.push('var' + cond.variableId + ' >= ' + cond.variableValue); // MV page cond: value >= variableValue
  if (cond.itemValid) parts.push('item' + cond.itemId);
  if (cond.actorValid) parts.push('actor' + cond.actorId + ' in party');
  if (cond.selfSwitchValid) parts.push('self=' + cond.selfSwitchCh);
  return parts.length ? parts.join(' & ') : '-';
}

// --- command walk
// codes that matter for dialog order; everything else is a stage direction one-liner.
function dumpList(list, base, indent, out, depth, commonStack, evName) {
  const pad = '  '.repeat(indent);
  let i = 0;
  while (i < list.length) {
    const cmd = list[i];
    const code = cmd.code;
    const p = cmd.parameters || [];
    const idx = i;
    const at = (sub) => `${base}/list/${idx}/parameters${sub}`;
    i++;
    switch (code) {
      case 0: break; // end
      case 101: { // text header: speaker param0 (empty => narration box)
        const spk = p[0] || '';
        // attribution: <tag> in first 401 line, or "名前：" prefix; else untagged
        let firstTxt = '';
        for (let j = i; j < list.length && list[j].code === 401; j++) { firstTxt = list[j].parameters[0]; break; }
        const tag = firstTxt.match(/<([^>]+)>/);
        const pre = firstTxt.match(/^([^<\n]{1,8})：/);
        const spkName = spk || (tag ? tag[1] : pre ? pre[1] : (evName && !/^EV\d+$/.test(evName) ? evName : ''));
        out.push(`${pad}BOX${spkName ? ' SPK:' + spkName : ' SPK:? (untagged — decide from staging above)'}:`);
        // following 401 lines = pages of this box; speaker inherits within the box
        // (the <tag>/prefix is a new-line tag, not a break to the next dialog)
        let cur = spkName;
        while (i < list.length && list[i].code === 401) {
          const txt = list[i].parameters[0];
          const t2 = txt.match(/<([^>]+)>/);
          const p2 = txt.match(/^([^<\n]{1,8})：/);
          if (t2) cur = t2[1]; else if (p2) cur = p2[1];
          out.push(`${pad}  JP${cur ? '[' + cur + ']' : '[?]'}: ${txt.replace(/\n/g, ' / ')}`);
          const en = enOf(`${base}/list/${i}/parameters/0`, txt);
          if (en) out.push(`${pad}  EN: ${en.replace(/\n/g, ' / ')}`);
          i++;
        }
        break;
      }
      case 102: { // show choices: p[0] = [[text,...],...]
        out.push(`${pad}CHOICES:`);
        (p[0] || []).forEach((c, k) => {
          const t = typeof c === 'string' ? c : (c[0] || '');
          out.push(`${pad}  [${k}] JP: ${t}`);
          const en = enOf(at('/0') + '/' + k, t); // choice text lives at parameters/0/<k>
          if (en) out.push(`${pad}      EN: ${en}`);
        });
        break;
      }
      case 402: out.push(`${pad}WHEN choice ${p[0]} "${p[1] || ''}":`); break;
      case 403: out.push(`${pad}WHEN cancel:`); break;
      case 108: out.push(`${pad}// ${p[0]}`); break;
      case 111: out.push(p[0] === 0 ? `${pad}IF switch${p[1]} ${p[2] ? 'ON' : 'OFF'}`
        : p[0] === 1 ? `${pad}IF var${p[1]} ${p[3] === 0 ? '==' : p[3] === 1 ? '>=' : '<='} ${p[2]}`
        : `${pad}IF script: ${String(p[1]).slice(0, 70)}`); break;
      case 201: out.push(`${pad}TRANSFER -> map ${p[0] === 0 ? p[1] : 'var' + p[1]} @${p[2]},${p[3]} dir${p[4]}`); break;
      case 117: { // call common event
        const ce = commonById.get(p[0]);
        out.push(`${pad}-> COMMON ${p[0]} "${ce ? ce.name : '?'}" (inlined)`);
        if (ce && depth < 2) dumpList(ce.list, `CommonEvents.json/${p[0]}`, indent + 1, out, depth + 1, commonStack.concat([p[0]]));
        else if (ce) out.push(`${pad}   (depth cap: body not inlined)`);
        break;
      }
      case 205: { // loop / break-loop; with-list form carries its body
        out.push(`${pad}LOOP break=${p[0]}`);
        if (p[1] && p[1].list) dumpList(p[1].list, base + '@loop', indent + 1, out, depth, commonStack);
        break;
      }
      case 221: out.push(`${pad}LABEL ${p[0] === undefined ? '' : p[0]}`); break;
      case 121: out.push(`${pad}set switch ${p[0]}=${p[1] ? 'ON' : 'OFF'}`); break;
      case 122: out.push(`${pad}set var ${p[0]} ${p[1]}=${p[2]}`); break;
      case 123: out.push(`${pad}set self ${p[0]}=${p[1] ? 'ON' : 'OFF'}`); break;
      case 125: out.push(`${pad}var-op ${p[0]} ${p[1]}`); break;
      case 230: out.push(`${pad}gold ${p[0]}`); break;
      case 231: out.push(`${pad}erase event`); break;
      case 232: out.push(`${pad}shake`); break;
      case 235: out.push(`${pad}wait ${p[0]}`); break;
      case 250: out.push(`${pad}wait`); break;
      case 212: out.push(`${pad}anim`); break;
      case 213: out.push(`${pad}balloon`); break;
      case 222: out.push(`${pad}fadein`); break;
      case 223: out.push(`${pad}tint`); break;
      case 224: out.push(`${pad}flash`); break;
      case 241: out.push(`${pad}bgm ${p[0] && p[0].name ? p[0].name : ''}`); break;
      case 311: out.push(`${pad}picture`); break;
      case 356: out.push(`${pad}plugin ${String(p[0]).slice(0, 40)}`); break;
      case 355: out.push(`${pad}script ${String(p[0]).slice(0, 60)}`); break;
      case 404: case 411: case 412: case 505: break; // editor sentinels, engine skips
      default: out.push(`${pad}<code ${code}>`); break;
    }
  }
}

fs.mkdirSync(OUT, { recursive: true });
const callSites = new Map(); // commonId -> ["MapXXX evN", ...]
for (const f of maps) {
  const d = readJson(f);
  const lines = [`# ${f} — dialog sequence in engine order (JP backup + current EN)`];
  for (const ev of d.events) {
    if (!ev) continue;
    const hasText = ev.pages.some((pg) => pg.list.some((c) => c.code === 101 || c.code === 102 || c.code === 108 || c.code === 117));
    if (!hasText) continue;
    lines.push('');
    lines.push(`EV ${ev.id} "${ev.name}" @${ev.x},${ev.y} pages=${ev.pages.length}`);
    ev.pages.forEach((pg, pi) => {
      lines.push(`  PAGE ${pi} cond: ${condStr(pg.conditions)}`);
      dumpList(pg.list, `${f}/events/${ev.id}/pages/${pi}`, 2, lines, 0, [], ev.name);
    });
    // record common-event call sites
    const walk = (list) => list.forEach((c) => { if (c.code === 117) { const k = c.parameters[0]; if (!callSites.has(k)) callSites.set(k, []); callSites.get(k).push(`${f} ev${ev.id}`); } else if (c.code === 205 && c.parameters[1] && c.parameters[1].list) walk(c.parameters[1].list); });
    ev.pages.forEach((pg) => walk(pg.list));
  }
  fs.writeFileSync(path.join(OUT, f.replace('.json', '.txt')), lines.join('\n') + '\n');
}
// common events with call-site backrefs
const cl = ['# CommonEvents — bodies inlined at call sites above; call sites listed here'];
common.forEach((ce, i) => {
  if (!ce || !ce.list) return;
  cl.push('');
  cl.push(`COMMON ${i} "${ce.name}"  trigger=${ce.trigger}  called from: ${(callSites.get(i) || []).join(', ') || '(none found)'}`);
  dumpList(ce.list, `CommonEvents.json/${i}`, 1, cl, 1, [i]);
});
fs.writeFileSync(path.join(OUT, 'common.txt'), cl.join('\n') + '\n');
console.log('wrote', maps.length, 'map dumps + common.txt ->', OUT);
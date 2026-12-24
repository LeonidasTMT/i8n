#!/usr/bin/env node
// Provenance database manager — the single source of truth for RJ316854 translation.
//
// Storage: catalog/provenance.jsonl — one record per unique JP string:
//   { key, jp, count, rawKeys[], triage, mtl, edited, editReason, status }
// status lifecycle: RAW -> TRIAGE -> MTL -> EDITED -> FINAL
//
// Rules:
//   - rawStrings (upstream) stays frozen; the DB is built once by `init` then only mutated forward.
//   - Every mtl/edited write carries its provenance (batch id / reason).
//   - All game-side artifacts (plugin tables etc.) are DERIVED via `export` — never hand-edited.
//
// Usage:
//   node db.cjs init <catalogDir>                     # build DB from raw_strings.jsonl (refuses if exists)
//   node db.cjs triage <catalogDir> [--apply]         # auto-classify by source path; report buckets
//   node db.cjs set-field <catalogDir> <key> <field> <value> [--reason ...]
//   node db.cjs report <catalogDir>                   # status counts per bucket
//   node db.cjs export <catalogDir> <outFile>         # derive runtime table from FINAL/EDITED rows
//   node db.cjs get <catalogDir> <jpSubstring>        # lookup rows

'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const DB_NAME = 'provenance.jsonl';

function load(catalogDir) {
  const p = path.join(catalogDir, DB_NAME);
  if (!fs.existsSync(p)) throw new Error(`no DB at ${p} — run init first`);
  const rows = [];
  for (const line of fs.readFileSync(p, 'utf8').trim().split('\n')) {
    if (line.trim()) rows.push(JSON.parse(line));
  }
  return rows;
}

function save(catalogDir, rows) {
  const p = path.join(catalogDir, DB_NAME);
  const tmp = p + '.tmp';
  fs.writeFileSync(tmp, rows.map(r => JSON.stringify(r)).join('\n') + '\n', 'utf8');
  fs.renameSync(tmp, p);
}

const keyOf = (jp) => 's' + crypto.createHash('sha1').update(jp, 'utf8').digest('hex').slice(0, 8);

// ---- triage classification by de-referenced call-site evidence ----
// MV event commands store {code, parameters:[...]} WITHOUT the code in the path, so path-only
// matching is impossible — resolve each rawKey back into the actual JSON and read the command code.
const DATA_DIR = process.env.I8N_DATA_DIR
  || 'C:/Users/User/Desktop/Docker_Containers/RJ316854/www/data';

function resolveKey(root, keyPath) {
  let node = root;
  for (const seg of keyPath.split('/')) {
    if (seg === '' || node == null) return undefined;
    node = node[/^\d+$/.test(seg) ? Number(seg) : seg];
  }
  return node;
}

const MV_CODE = {
  101: 'dialogue',        // Show Text (message window) — legacy/parallel
  401: 'dialogue',        // Show Text — the code MV actually writes
  102: 'dialogue-choice', // Show Choices — legacy/parallel
  402: 'dialogue-choice', // Show Choices — the code MV actually writes
  201: 'dialogue',        // Show Text continuing
  202: 'dialogue-choice', // Show Choices continuing
  356: 'runtime-text',    // (custom) picture/DText text
  108: 'runtime-text',    // Comment — editor-only, not player-visible
  408: 'debug-names',     // Change Items — string params become item names (debug menus only)
};

function classify(row, jsonCache) {
  const firstKey = row.rawKeys[0];
  const [file, ...pathSegs] = firstKey.split('/');
  const pathStr = pathSegs.join('/');

  if (/System\.json/.test(file)) return 'ui-system';        // TextManager + command names
  if (/MapInfos\.json/.test(file)) return 'map-names';

  if (/Map\d+\.json|CommonEvents\.json/.test(file)) {
    if (/(^|\/)name$/.test(pathStr)) return 'debug-names'; // event titles: editor-only
    if (!jsonCache[file]) jsonCache[file] = JSON.parse(fs.readFileSync(require('path').join(DATA_DIR, file), 'utf8'));
    // key may point at parameters[i] or parameters[i][j] — walk back to the command entry
    let cmdPath = pathStr.replace(/\/parameters\/\d+(\/\d+)?$/, '');
    const cmd = resolveKey(jsonCache[file], cmdPath);
    if (cmd && typeof cmd.code === 'number') {
      const bucket = MV_CODE[cmd.code];
      if (bucket) return bucket;
      return 'dialogue-other'; // other string-bearing commands
    }
    return 'unclassified';
  }

  if (/(Actors|Classes|Skills|Items|Weapons|Armors|States|Enemies|Troops|Animations|Tilesets)\.json/.test(file)) {
    if (/(^|\/)name$/.test(pathStr)) return 'database-name';
    if (/(^|\/)description$/.test(pathStr)) return 'database-desc';
    return 'database';
  }
  return 'unclassified';
}

// refresh triage in place for existing rows (re-triage is forward-only: sets triage, bumps status TRIAGE)
function triageRows(rows) {
  const jsonCache = {};
  const buckets = {};
  let unclassified = 0;
  for (const r of rows) {
    const t = classify(r, jsonCache);
    r.triage = t;
    r.status = 'TRIAGE';
    buckets[t] = (buckets[t] || 0) + 1;
    if (t === 'unclassified') unclassified += 1;
  }
  return { buckets, unclassified };
}

function main() {
  const [, , cmd, catalogDir, ...rest] = process.argv;
  if (!catalogDir) throw new Error('usage: node db.cjs <cmd> <catalogDir> ...');

  if (cmd === 'init') {
    const dbPath = path.join(catalogDir, DB_NAME);
    if (fs.existsSync(dbPath)) throw new Error('DB already exists — refusing to re-init (provenance).');
    const raw = fs.readFileSync(path.join(catalogDir, 'raw_strings.jsonl'), 'utf8')
      .trim().split('\n').map(JSON.parse);
    const rows = raw.map(e => ({
      key: keyOf(e.value),
      jp: e.value,
      count: e.count,
      rawKeys: e.keys,
      triage: null,
      mtl: null,
      mtlBatch: null,
      edited: null,
      editReason: null,
      status: 'RAW',
    }));
    // uniqueness gate: key collisions impossible by construction check anyway
    const seen = new Set();
    for (const r of rows) {
      if (seen.has(r.key)) throw new Error('key collision');
      seen.add(r.key);
    }
    save(catalogDir, rows);
    console.log(`DB initialized: ${rows.length} rows (status RAW).`);
    return;
  }

  const rows = load(catalogDir);

  if (cmd === 'triage') {
    const apply = rest.includes('--apply');
    const { buckets, unclassified } = triageRows(rows);
    if (apply) save(catalogDir, rows);
    const sum = Object.values(buckets).reduce((a, b) => a + b, 0);
    console.log(`triage ${apply ? 'APPLIED' : 'dry-run'}: ${rows.length} rows, bucket sum ${sum} (must equal rows)`);
    for (const [t, c] of Object.entries(buckets).sort((a, b) => b[1] - a[1])) console.log(`  ${t}: ${c}`);
    if (unclassified > 0) { console.error(`!! ${unclassified} UNCLASSIFIED — inspect before apply`); process.exitCode = 1; }
    return;
  }

  if (cmd === 'set-field') {
    const [key, field, value] = rest;
    const reasonIdx = rest.indexOf('--reason');
    const reason = reasonIdx >= 0 ? rest[reasonIdx + 1] : null;
    const row = rows.find(r => r.key === key || r.jp === key);
    if (!row) throw new Error('key not found: ' + key);
    row[field] = value;
    if (reason !== null) row.editReason = (row.editReason ? row.editReason + '; ' : '') + reason;
    if (field === 'mtl' && value) row.status = row.status === 'RAW' || row.status === 'TRIAGE' ? 'MTL' : row.status;
    if (field === 'edited' && value) { row.status = 'EDITED'; }
    if (field === 'status') { /* explicit */ }
    save(catalogDir, rows);
    console.log(`${row.key} ${field}=${JSON.stringify(value).slice(0, 80)} status=${row.status}`);
    return;
  }

  if (cmd === 'report') {
    const byStatus = {}, byTriage = {};
    for (const r of rows) {
      byStatus[r.status] = (byStatus[r.status] || 0) + 1;
      const bk = (r.triage || 'unclassified');
      byTriage[bk] = byTriage[bk] || {};
      byTriage[bk][r.status] = (byTriage[bk][r.status] || 0) + 1;
    }
    console.log('status:', JSON.stringify(byStatus));
    for (const [t, s] of Object.entries(byTriage)) console.log(`  ${t}: ${JSON.stringify(s)}`);
    return;
  }

  if (cmd === 'export') {
    // Derive the runtime table. Only EDITED/FINAL rows with an English side export.
    // Output: TSV "jp\t en\t key\ttriage\tstatus" — consumed by the injection plugin builder.
    const outFile = rest[0];
    if (!outFile) throw new Error('usage: db.cjs export <catalogDir> <outFile>');
    const done = rows.filter(r => (r.edited || r.mtl) && ['MTL', 'EDITED', 'FINAL'].includes(r.status));
    const lines = done.map(r => [r.jp, r.edited || r.mtl, r.key, r.triage, r.status].join('\t'));
    fs.writeFileSync(outFile, '# derived from provenance.jsonl — DO NOT EDIT (regenerate: db.cjs export)\n' + lines.join('\n') + '\n', 'utf8');
    const missing = rows.filter(r => r.triage !== 'unclassified' && !r.edited && !r.mtl).length;
    console.log(`exported ${lines.length} rows -> ${outFile} | untranslated remaining: ${missing}`);
    return;
  }

  if (cmd === 'get') {
    const q = rest[0];
    for (const r of rows) {
      if (r.jp.includes(q)) console.log(JSON.stringify(r));
    }
    return;
  }

  throw new Error('unknown cmd: ' + cmd);
}

main();

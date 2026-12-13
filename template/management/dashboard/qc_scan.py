# QA/QC mechanical scan — doctrine-based checks over harness unit store (read-only)
# Usage: python qc_scan.py [glob]    (default: project/units/scn_*.json)
# Run from the dashboard dir. Proven on Ura Akiba's 2,565-line story pass.
import json, glob, re, collections, os, sys

TAG_RE = re.compile(r'\[[a-zA-Z0-9]+(?:\s+[^\]]*)?\]|＜[^＞]*＞')
JP_KANA = re.compile(r'[\u3040-\u30ff]')
FW_BRACKET = re.compile(r'[「」『』（）]')
FW_DOT = '…'

def pause_points(raw):
    # ellipsis clusters: count each run of … / ... as ONE pause point
    ell = len(re.findall(r'(?:……|\.{3,})', raw))
    # internal fullwidth commas (、) as fragment separators
    commas = raw.count('、')
    return ell, commas

def tr_ellipsis(tr):
    return len(re.findall(r'(?:\.{3,}|…)', tr))

pattern = sys.argv[1] if len(sys.argv) > 1 else 'project/units/scn_*.json'
rows = []
for f in sorted(glob.glob(pattern)):
    d = json.load(open(f, encoding='utf-8'))
    for l in d['lines'].values():
        rows.append((os.path.basename(f), l))

print("TOTAL:", len(rows))
print("TR stage:", collections.Counter(l['stages'].get('TR') for _, l in rows))
print("status:", collections.Counter(l['status'] for _, l in rows))

empty = [l['line_id'] for _, l in rows if not (l.get('tr') or '').strip()]
print("EMPTY TR:", len(empty), empty[:10])

jp_res = [(l['line_id'], (l.get('tr') or '')[:60]) for _, l in rows
          if l.get('tr') and JP_KANA.search(l['tr'])]
print("JP KANA RESIDUE IN TR:", len(jp_res))
for x in jp_res[:10]:
    print("  ", x)

fw_res = [(l['line_id'], (l.get('tr') or '')[:60]) for _, l in rows
          if l.get('tr') and FW_BRACKET.search(l['tr'])]
print("FULLWIDTH BRACKETS IN TR:", len(fw_res))
for x in fw_res[:10]:
    print("  ", x)

tag_mm = []
for _, l in rows:
    raw, tr = l['raw'], l.get('tr') or ''
    rt, tt = sorted(TAG_RE.findall(raw)), sorted(TAG_RE.findall(tr))
    if rt != tt:
        tag_mm.append((l['line_id'], rt, tt))
print("TAG MISMATCH:", len(tag_mm))
for x in tag_mm[:20]:
    print("  ", x)

# pause structure: source ellipsis clusters vs TR ellipsis runs; flag TR having FEWER
fewer, more = [], []
for _, l in rows:
    raw, tr = l['raw'], l.get('tr') or ''
    if not tr:
        continue
    # count all ellipsis char runs
    src_runs = len(re.findall(r'…+|\.{3,}', raw))
    tr_runs = len(re.findall(r'…+|\.{3,}', tr))
    # per glossary: ……/……… -> ... so runs should be equal
    if tr_runs < src_runs:
        fewer.append((l['line_id'], src_runs, tr_runs))
    elif tr_runs > src_runs:
        more.append((l['line_id'], src_runs, tr_runs))
print("ELLIPSIS RUNS FEWER IN TR:", len(fewer))
for x in fewer[:25]:
    print("  ", x)
print("ELLIPSIS RUNS MORE IN TR:", len(more))
for x in more[:15]:
    print("  ", x)

# em dash rule
em = [l['line_id'] for _, l in rows if l.get('tr') and ('—' in l['tr']) and ('—' not in l['raw'])]
print("EM DASH NOT IN RAW:", len(em), em[:10])

# shared-RAW consistency: same raw -> differing tr
byraw = collections.defaultdict(set)
for _, l in rows:
    if (l.get('tr') or '').strip():
        byraw[l['raw']].add(l['tr'].strip())
incons = {r: v for r, v in byraw.items() if len(v) > 1}
print("SHARED-RAW INCONSISTENT:", len(incons))
for r, v in list(incons.items())[:10]:
    print("  RAW:", r[:50])
    for x in v:
        print("    ->", x[:70])
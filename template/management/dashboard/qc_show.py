# Print RAW/TR for specific lines (read-only).
# Usage: python qc_show.py LINE_ID [LINE_ID ...]    (run from the dashboard dir)
import json, glob, os, re, sys

ids = sys.argv[1:]
for f in sorted(glob.glob('project/units/*.json')):
    d = json.load(open(f, encoding='utf-8'))
    for l in d['lines'].values():
        if l['line_id'] in ids:
            print(l['line_id'])
            print("  RAW:", l['raw'])
            print("  TR :", l['tr'])
            print()
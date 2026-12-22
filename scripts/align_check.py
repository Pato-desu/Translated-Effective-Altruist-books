"""Flag likely line shifts in PDF-line batches: numbers/capitalised tokens in a unit's output that belong to a neighbour's source.
usage: python scripts/align_check.py <slug>...   prints slug batch n flagged-unit-count"""
import json, re, sys
from pathlib import Path
NUM = re.compile(r'\d+(?:[.,]\d+)?')
def nums(t):
    return set(x.replace(',', '.') for x in NUM.findall(t)) - {'1', '2', '3'}
def names(t):
    return set(re.findall(r'\b[A-Z][a-zA-Z]{3,}\b', t))
for slug in sys.argv[1:]:
    w = Path(f'work/{slug}/es')
    for bf in sorted(w.glob('batch-[0-9][0-9][0-9][0-9].json')):
        of = bf.with_name(bf.stem + '.out.json')
        if not of.exists(): continue
        su = json.loads(bf.read_text())['units']
        o = {u['id']: u['text'] for u in json.loads(of.read_text())['units']}
        flags = []
        for k, u in enumerate(su):
            t, out = u['text'], o.get(u['id'], '')
            extra_n = nums(out) - nums(t)
            extra_w = names(out) - names(t)
            nb = ' '.join(x['text'] for x in su[max(0, k-2):k] + su[k+1:k+3])
            shifted = (extra_n and extra_n <= nums(nb)) or (len(extra_w) >= 2 and extra_w <= names(nb))
            if shifted:
                flags.append(u['id'])
        if len(flags) >= 2:
            print(slug, int(bf.stem[6:]), len(flags), flags[:4])

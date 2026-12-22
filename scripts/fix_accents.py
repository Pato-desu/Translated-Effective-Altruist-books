"""Repair Gemini accent leaks where a non-ASCII letter became '3' (mill3n) or a bare \\u escape (u00f3).
usage: python scripts/fix_accents.py [--apply] <file>...   (txt or .out.json); vocabulary from clean Español/ texts."""
import sys, re, json, itertools, collections
from pathlib import Path
apply = '--apply' in sys.argv
files = [Path(a) for a in sys.argv[1:] if a != '--apply']
TOK = re.compile(r"[A-Za-zÁÉÍÓÚÑÜáéíóúñü3]+")
BAD = re.compile(r"(?<=[a-zA-ZáéíóúñÁÉÍÓÚÑ])3|3(?=[a-záéíóúñ])")
vocab = collections.Counter()
for p in Path('Español').rglob('*.txt'):
    t = p.read_text(encoding='utf-8', errors='replace')
    if len(re.findall(r'[a-z]3[a-z]', t)) > 3:
        continue
    vocab.update(w.lower() for w in re.findall(r"[a-záéíóúñü]+", t, re.I))
SUBS = 'áéíóúñü'
UESC = re.compile(r'(?<![\\\w])u00([ef][0-9a-f])')

def fix_word(w):
    if '3' not in w or not re.search(r'[A-Za-z]', w):
        return w, True
    if re.fullmatch(r'[A-Za-z]*\d', w) or not BAD.search(w):
        return w, True
    L = lambda c: c.isalpha()
    idx = [i for i, c in enumerate(w) if c == '3' and i > 0 and L(w[i-1]) and
           ((i + 1 < len(w) and L(w[i+1])) or (i == len(w) - 1 and i >= 3 and w[:i].isalpha()))]
    if not idx:
        return w, True
    best = None
    for combo in itertools.product(SUBS, repeat=len(idx)):
        cand = list(w)
        for i, c in zip(idx, combo):
            cand[i] = c.upper() if (i > 0 and w[i-1].isupper() and (i + 1 >= len(w) or w[i+1].isupper())) else c
        cand = ''.join(cand)
        f = vocab.get(cand.lower(), 0)
        if f and (best is None or f > best[0]):
            best = (f, cand)
    return (best[1], True) if best else (w, False)

def fix_text(t, unresolved):
    t = UESC.sub(lambda m: chr(int('00' + m.group(1), 16)), t)
    def rep(m):
        w = m.group(0)
        nw, ok = fix_word(w)
        if not ok:
            unresolved.append(w)
        return nw
    return TOK.sub(rep, t)

for p in files:
    un = []
    if p.suffix == '.json':
        d = json.loads(p.read_text(encoding='utf-8'))
        ch = 0
        for u in d['units']:
            nt = fix_text(u['text'], un)
            ch += nt != u['text']; u['text'] = nt
        if apply and ch:
            p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    else:
        t = p.read_text(encoding='utf-8')
        nt = fix_text(t, un)
        ch = sum(a != b for a, b in zip(t.splitlines(), nt.splitlines()))
        if apply and nt != t:
            p.write_text(nt, encoding='utf-8')
    print(f'{p}: changed {ch} lines/units, unresolved {len(un)} {sorted(set(un))[:12]}')

"""Re-run one failed batch through Gemini in small chunks (default 25 units), retrying each chunk up to 4 times
across the pinned flash-lite and flash models; writes work/<slug>/es/pilot-gemini/batch-NNNN.out.json for review.
Use on PDF-line text where Gemini shifts lines around footnotes. Run from the repo root:
    python scripts/gemini_chunked.py <slug> <batch number> [chunk size]
Then compare per-unit length ratios, move the output over batch-NNNN.out.json, and `epub.py collect`."""
import sys, json
from pathlib import Path
sys.path.insert(0, 'scripts')
import config, dispatch, qa as qamod, batches as batchmod
import translate_gemini as tg

slug, n = sys.argv[1], int(sys.argv[2])
size = int(sys.argv[3]) if len(sys.argv) > 3 else 40
w = Path('work') / slug / 'es'
batch = json.loads((w / batchmod.batch_name(n)).read_text(encoding='utf-8'))
gl = qamod.load_glossary(config.ROOT / config.lang_cfg('es')['glossary'])
acc = dispatch.load_accept(w)
client = tg._client()
tr = tg.make_translator(client, 'es')
models = [tg.resolve_model(m, client) for m in ('flash-lite', 'flash')]
units = batch['units']
outs = []
for i in range(0, len(units), size):
    sub = dict(batch); sub['units'] = units[i:i + size]
    best = None
    for k in range(4):
        try:
            o = tr(sub, models[k % 2])
        except Exception as e:
            print('chunk', i, 'exc', type(e).__name__, flush=True); continue
        r = qamod.check_batch(sub, o, 'es', gl, acc)
        print('chunk', i, k, r.ok, r.errors[:2], flush=True)
        if best is None or len(r.errors) < best[0]:
            best = (len(r.errors), o)
        if r.ok:
            break
    if best is None:
        sys.exit('chunk failed entirely')
    o = best[1]
    outs.extend(o['units'] if isinstance(o, dict) else o)
out = {'units': outs}
res = qamod.check_batch(batch, out, 'es', gl, acc)
print('WHOLE', res.ok, res.errors[:6], flush=True)
(w / 'pilot-gemini').mkdir(exist_ok=True)
dispatch.write_out(w / 'pilot-gemini' / batchmod.batch_name(n, 'out'), out)

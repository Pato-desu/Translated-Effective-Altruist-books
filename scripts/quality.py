"""Quality sample and batch ranking for an existing translation (M3.4).

    python scripts/quality.py <book> <lang> [--frac 0.03] [--seed N] [--dump F] [--scores F]

Splits the original into the project's batches (work/<book>/<lang>/index.json must exist: run `epub.py split`),
lines up every original unit with the unit of the existing translation (same order, `links.align` when the
counts differ) and scores EVERY batch with the QA gate run on the aligned text. Placeholder numbering of an
existing EPUB is not comparable, so those two checks are counted apart. Then it picks a deterministic sample
(`--frac` of the batches, evenly spread, at least 3) for a reader to review and writes the aligned pairs of
the sample to --dump (Markdown, one block per batch). --scores writes the per-batch scores as JSON.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit  # noqa: E402
import batches  # noqa: E402
import config  # noqa: E402
import epubcore  # noqa: E402
import links  # noqa: E402
import qa  # noqa: E402
import segment  # noqa: E402

NA = "\x00n/a"   # unit of a file that is not compared (OPF, NCX)
NONE_TXT = "(NO ALIGNED UNIT)"
PH = ("placeholders differ", "unbalanced", "nest", "closing", "opening")


def aligned_text(src_path: Path, tr_path: Path) -> dict[str, str | None]:
    """Source unit id -> plain text of the aligned translated unit (None when nothing lines up)."""
    sd = batches.Source(src_path)
    tr = epubcore.Epub.open(tr_path)
    mapping = audit.match_files(sd.epub, tr)
    out: dict[str, str | None] = {}
    for path, doc in sd.docs.docs.items():
        if path not in mapping:      # OPF and NCX labels are not content files: not scored here
            for u in doc.units:
                out[u.id] = NA
            continue
        s_units = [u for u in doc.units if segment.has_letters(u.src)]
        for u in doc.units:
            out[u.id] = None
        tpaths = mapping.get(path) or []
        if not tpaths:
            continue
        t_units = [u for p in tpaths for u in segment.open_markup(tr.entries[p], "t").units if segment.has_letters(u.src)]
        if len(s_units) == len(t_units):
            pairs = list(zip(range(len(s_units)), range(len(t_units))))
        else:
            pairs = links.align(s_units, t_units)
        for i, j in pairs:
            out[s_units[i].id] = t_units[j].src
    return out


def score(book: str, lang: str):
    src_path, tr_path = audit.find_pair(book, lang)
    slug = config.slugify(src_path.name)
    wdir = config.ROOT / "work" / slug / lang
    index = batches.load_index(wdir)
    tmap = aligned_text(src_path, tr_path)
    gl = qa.load_glossary(config.ROOT / config.lang_cfg(lang)["glossary"])
    accept_f = wdir / "qa-accept.txt"
    accept = accept_f.read_text(encoding="utf-8").split() if accept_f.is_file() else []
    rows = []
    for b in index["batches"]:
        batch = json.loads((wdir / b["file"]).read_text(encoding="utf-8"))
        units = batch["units"]
        got = {u["id"]: tmap.get(u["id"]) for u in units}
        units = [u for u in units if got[u["id"]] != NA]
        aligned = {k: v for k, v in got.items() if v and v != NA}
        missing = len(units) - len(aligned)
        sub = {"units": [u for u in units if u["id"] in aligned]}
        res = qa.check_batch(sub, {"units": [{"id": k, "text": v} for k, v in aligned.items()]}, lang, gl, accept)
        content = [e for e in res.errors if not any(k in e for k in PH)]
        phs = len(res.errors) - len(content)
        eng = sum(1 for e in content if "English" in e or "identical" in e or "source language" in e)
        gls = sum(1 for e in content if "glossary" in e)
        ratio = sum(1 for e in content if "length ratio" in e)
        if not units:
            continue
        n = max(1, len(units))
        # weighted issues per unit: untranslated text and length anomalies weigh most
        pts = 3 * eng + 3 * ratio + 1 * gls + 2 * missing + 0.25 * phs
        rows.append({"n": b["n"], "units": len(units), "chars": b["chars"], "missing": missing,
                     "english": eng, "length": ratio, "glossary": gls, "placeholder": phs,
                     "points": round(pts, 2), "density": round(pts / n, 3),
                     "errors": content, "ids": [u["id"] for u in units]})
    return slug, wdir, batches_sample_inputs(index), rows, tmap


def batches_sample_inputs(index):
    return index


def pick_sample(rows, frac: float, seed: int) -> list[int]:
    body = [r for r in rows if r["chars"] >= 1500]
    k = max(3, math.ceil(frac * len(rows)))
    k = min(k, len(body))
    rnd = random.Random(seed)
    step = len(body) / k
    return sorted(body[min(len(body) - 1, int(i * step + rnd.random() * step))]["n"] for i in range(k))


def dump(wdir: Path, rows, tmap, sample, out: Path) -> None:
    by = {r["n"]: r for r in rows}
    lines = []
    for n in sample:
        batch = json.loads((wdir / batches.batch_name(n)).read_text(encoding="utf-8"))
        lines.append(f"\n===== BATCH {n} ({by[n]['units']} units, auto points {by[n]['points']}) =====")
        for u in batch["units"]:
            t = tmap.get(u["id"])
            t = None if t == NA else t
            lines.append(f"[{u['id']}] EN: {u['text']}\n[{u['id']}] ES: {t or NONE_TXT}")
    out.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("book")
    ap.add_argument("lang")
    ap.add_argument("--frac", type=float, default=0.03)
    ap.add_argument("--seed", type=int, default=34)
    ap.add_argument("--dump")
    ap.add_argument("--scores")
    a = ap.parse_args(argv)
    slug, wdir, _, rows, tmap = score(a.book, a.lang)
    sample = pick_sample(rows, a.frac, a.seed)
    print(f"{slug}/{a.lang}: {len(rows)} batches, sample {sample}")
    if a.dump:
        dump(wdir, rows, tmap, sample, Path(a.dump))
    if a.scores:
        Path(a.scores).write_text(json.dumps({"book": slug, "sample": sample, "batches": rows}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

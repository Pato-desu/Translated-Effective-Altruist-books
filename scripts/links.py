"""Restore external links lost in a translated EPUB (M3.2), by text position.

    python scripts/links.py <book> <lang> [--out F] [--dry-run]

For every content file the original's text units are lined up with the translation's units (same order). A
unit that had `<a href="http...">` and lost it gets the link back: on the same words when the anchor text
survives verbatim in the translation (titles, URLs), otherwise on the words at the same relative position
and length. Files whose unit counts differ are skipped and listed. Links inside an existing link are not touched.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit  # noqa: E402
import config  # noqa: E402
import epubcore  # noqa: E402
import segment  # noqa: E402

EXT = audit._EXT
XHTML = "http://www.w3.org/1999/xhtml"


def _local(el) -> str:
    t = el.tag
    return t.rsplit("}", 1)[-1].lower() if isinstance(t, str) else ""


def src_links(unit) -> list[tuple[str, str, int]]:
    """(href, anchor text, start offset in the unit's visible text) for external links of a source unit."""
    d = unit.apply.__defaults__
    mapping = d[3]
    out = []
    plain = segment.visible_text(unit.src)
    for n, (el, kind) in sorted(mapping.items()):
        if _local(el) == "a" and (el.get("href") or "") and EXT.match(el.get("href")):
            text = "".join(el.itertext()).strip()
            if not text:
                continue
            out.append((el.get("href"), re.sub(r"\s+", " ", text), plain.find(re.sub(r"\s+", " ", text))))
    return out


def tr_hrefs(unit) -> Counter:
    d = unit.apply.__defaults__
    c, lead_owner, kids, mapping = d
    cnt = Counter()
    for el, _ in mapping.values():
        for e in el.iter():
            if _local(e) == "a" and EXT.match(e.get("href") or ""):
                cnt[e.get("href")] += 1
    return cnt


def text_nodes(unit):
    """[(element, 'text'|'tail', string)] of the unit's runs of text outside links."""
    c, lead_owner, kids, mapping = unit.apply.__defaults__
    nodes = []
    if lead_owner is None:
        nodes.append((c, "text", c.text or ""))
    else:
        nodes.append((lead_owner, "tail", lead_owner.tail or ""))
    def walk(el):
        if _local(el) == "a":
            return
        if el.text:
            nodes.append((el, "text", el.text))
        for g in el:
            walk(g)
            if g.tail:
                nodes.append((g, "tail", g.tail))
    for k in kids:
        if k.getparent() is None:
            continue
        if _local(k) != "a":
            if k.text:
                nodes.append((k, "text", k.text))
            for g in k:
                walk(g)
                if g.tail:
                    nodes.append((g, "tail", g.tail))
        if k.tail:
            nodes.append((k, "tail", k.tail))
    return [n for n in nodes if n[2]]


def _wrap(node, start: int, end: int, href: str) -> None:
    el, kind, s = node
    a = etree.Element(f"{{{XHTML}}}a" if el.tag.startswith("{") and XHTML in el.tag else "a")
    a.set("href", href)
    a.text = s[start:end]
    a.tail = s[end:] or None
    before = s[:start] or None
    if kind == "text":
        el.text = before
        el.insert(0, a)
    elif el is not None and el.getparent() is not None:
        el.tail = before
        p = el.getparent()
        p.insert(p.index(el) + 1, a)
    else:
        return


def restore_unit(s_unit, t_unit) -> tuple[int, int, int]:
    """Returns (links lost, restored verbatim, restored by position)."""
    need = Counter(h for h, _, _ in src_links(s_unit)) - tr_hrefs(t_unit)
    if not need:
        return 0, 0, 0
    verbatim = pos = 0
    plain_s = segment.visible_text(s_unit.src)
    for href, anchor, at in src_links(s_unit):
        if need[href] <= 0:
            continue
        nodes = text_nodes(t_unit)
        done = False
        for nd in nodes:
            i = nd[2].find(anchor)
            if i >= 0:
                _wrap(nd, i, i + len(anchor), href)
                done = verbatim_done = True
                verbatim += 1
                break
        if not done:
            total = sum(len(n[2]) for n in nodes)
            if not total or not plain_s:
                continue
            tgt = int(max(at, 0) / max(len(plain_s), 1) * total)
            want = max(3, round(len(anchor) * total / max(len(plain_s), 1)))
            acc = 0
            for nd in nodes:
                if acc + len(nd[2]) > tgt or nd is nodes[-1]:
                    st = max(0, min(tgt - acc, len(nd[2]) - 1))
                    while st > 0 and not nd[2][st - 1].isspace():
                        st -= 1
                    en = min(len(nd[2]), st + want)
                    while en < len(nd[2]) and not nd[2][en].isspace():
                        en += 1
                    if nd[2][st:en].strip():
                        _wrap(nd, st, en, href)
                        pos += 1
                        done = True
                    break
                acc += len(nd[2])
        if done:
            need[href] -= 1
    return sum((Counter(h for h, _, _ in src_links(s_unit)) - Counter()).values()), verbatim, pos


def _toks(u) -> set:
    t = segment.visible_text(u.src)
    return set(re.findall(r"\d[\d.,]*|[A-Z][\w'’-]{3,}|https?://\S+", t))


def align(s_units, t_units) -> list[tuple[int, int]]:
    """Monotone alignment of two unit lists with different lengths (units merged or split by the
    translation): dynamic programming on length ratio and shared numbers, names and URLs."""
    import math
    n, m = len(s_units), len(t_units)
    ls = [len(segment.visible_text(u.src)) for u in s_units]
    lt = [len(segment.visible_text(u.src)) for u in t_units]
    ts, tt = [_toks(u) for u in s_units], [_toks(u) for u in t_units]
    SKIP = 1.2
    INF = 1e18
    D = [[INF] * (m + 1) for _ in range(n + 1)]
    B = [[None] * (m + 1) for _ in range(n + 1)]
    D[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            if D[i][j] >= INF:
                continue
            if i < n and D[i][j] + SKIP < D[i + 1][j]:
                D[i + 1][j], B[i + 1][j] = D[i][j] + SKIP, (i, j, 0)
            if j < m and D[i][j] + SKIP < D[i][j + 1]:
                D[i][j + 1], B[i][j + 1] = D[i][j] + SKIP, (i, j, 0)
            if i < n and j < m:
                sh = len(ts[i] & tt[j]) / max(1, min(len(ts[i]), len(tt[j])))
                c = abs(math.log((lt[j] + 8) / (ls[i] + 8) / 1.1)) - 0.8 * sh
                if D[i][j] + c < D[i + 1][j + 1]:
                    D[i + 1][j + 1], B[i + 1][j + 1] = D[i][j] + c, (i, j, 1)
    pairs, i, j = [], n, m
    while (i, j) != (0, 0):
        pi, pj, mt = B[i][j]
        if mt:
            sh = len(ts[pi] & tt[pj]) / max(1, min(len(ts[pi]), len(tt[pj])))
            ratio = (lt[pj] + 8) / (ls[pi] + 8)
            if 0.45 < ratio < 2.2 or sh > 0.5:
                pairs.append((pi, pj))
        i, j = pi, pj
    return pairs[::-1]


def run(book: str, lang: str, out: Path | None = None, dry: bool = False) -> dict:
    src_path, tr_path = audit.find_pair(book, lang)
    src, tr = epubcore.Epub.open(src_path), epubcore.Epub.open(tr_path)
    mapping = audit.match_files(src, tr)
    entries = dict(tr.entries)
    stats = {"files": 0, "lost": 0, "verbatim": 0, "position": 0, "skipped": []}
    for spath, tpaths in mapping.items():
        if not tpaths:
            continue
        s_doc = segment.open_markup(src.entries[spath], "s")
        s_units = [u for u in s_doc.units if segment.has_letters(u.src)]
        if not any(src_links(u) for u in s_units):
            continue
        t_docs = [segment.open_markup(tr.entries[p], "t") for p in tpaths]
        t_units = [(d, u) for d in t_docs for u in d.units if segment.has_letters(u.src)]
        if len(t_units) != len(s_units):
            pairs = align(s_units, [u for _, u in t_units])
            stats["aligned_by_dp"] = stats.get("aligned_by_dp", 0) + 1
            stats["unaligned_link_units"] = stats.get("unaligned_link_units", 0) + sum(
                1 for i, u in enumerate(s_units) if src_links(u) and i not in {a for a, _ in pairs})
            zipped = [(s_units[i], t_units[j][1]) for i, j in pairs]
        else:
            zipped = [(su, tu) for su, (_, tu) in zip(s_units, t_units)]
        stats["files"] += 1
        for su, tu in zipped:
            n_src = sum(1 for _ in src_links(su))
            if not n_src:
                continue
            before = sum(tr_hrefs(tu).values())
            _, v, p = restore_unit(su, tu)
            stats["lost"] += max(0, n_src - before)
            stats["verbatim"] += v
            stats["position"] += p
        for p, d in zip(tpaths, t_docs):
            entries[p] = d.render({})
    if not dry:
        epubcore.write_zip(entries, out or tr_path)
        stats["check_ok"] = epubcore.check(out or tr_path, lenient_xml=True).ok
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("book")
    ap.add_argument("lang", choices=sorted(config.LANGS))
    ap.add_argument("--out")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    st = run(a.book, a.lang, Path(a.out) if a.out else None, a.dry_run)
    sk = st.pop("skipped")
    print(st)
    for s in sk[:20]:
        print("  skipped:", s)
    if len(sk) > 20:
        print(f"  ... and {len(sk) - 20} more skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

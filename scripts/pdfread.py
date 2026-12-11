"""PDF reader (M2.1): text PDF -> one Markdown file with chapters and numbered notes.

    python scripts/pdfread.py <file.pdf> [--out work/<slug>/<slug>.md] [--sample N]

Output Markdown: front matter (title), `# Chapter title` per chapter (from the outline, else from
"Chapter N" headings), paragraphs, `[^cK-N]` note markers and `[^cK-N]: text` note definitions
(K = chapter number, N = note number in that chapter). Running headers/footers and page numbers are
dropped, hyphenated line breaks are joined. Scanned PDFs (no text layer) are refused.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402


class PdfError(Exception):
    pass


_LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}


def fix_ligatures(text: str) -> str:
    """Some PDFs hold each ligature twice (glyph plus fallback text): ﬁﬁ -> fi, ﬃﬃﬃ -> ffi."""
    text = re.sub(r"([ﬀ-ﬆ])\1+", r"\1", text)
    return re.sub(r"[ﬀ-ﬆ]", lambda m: _LIGATURES[m.group(0)], text)


# Fonts embedded without a ToUnicode map come out of pdfplumber as "(cid:N)". In the PDFs seen so far
# (Most important century) the glyph ids are the standard TrueType Mac order: printable ASCII at N + 29,
# and a few ligatures and quotes at fixed ids.
_CID = re.compile(r"\(cid:(\d+)\)")
_CID_SPECIAL = {120: "—", 171: "—", 179: "“", 180: "”", 181: "‘", 182: "’",
                191: "fi", 192: "fl", 314: "→", 611: "ff", 612: "ffi", 3445: "ff", 3446: "ffi"}


def decode_cid(text: str) -> str:
    """Map "(cid:N)" glyph codes to text; unknown codes are dropped."""
    def one(m):
        n = int(m.group(1))
        if 3 <= n <= 97:
            return chr(n + 29)
        return _CID_SPECIAL.get(n, "")
    return _CID.sub(one, text)


def _norm(s: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", s.strip().lower()))


def _fix_nul(chars: list[dict]) -> list[dict]:
    """Some PDFs emit a raw NUL for a glyph with no Unicode mapping, which clashed with our note sentinel.
    Between two lower-case letters it is the "tt" ligature (ma_ers, a_ention, h_ps); elsewhere (unmapped
    small caps) the glyph cannot be recovered and is dropped."""
    out = []
    for i, c in enumerate(chars):
        if c["text"] != "\x00":
            out.append(c)
            continue
        prev = chars[i - 1]["text"] if i else ""
        nxt = chars[i + 1]["text"] if i + 1 < len(chars) else ""
        if prev.isalpha() and prev.islower() and nxt.isalpha() and nxt.islower():
            out.append(dict(c, text="tt"))
    return out


def page_lines(page) -> list[dict]:
    """Lines of a page: text (with [^m] markers for superscript digits), x0, top, size."""
    out = []
    for ln in page.extract_text_lines(layout=False, strip=True, return_chars=True):
        # pdfplumber lists a char once per character of its text, so "(cid:72)" shows up 8 times in a row
        chars = [c for i, c in enumerate(ln["chars"]) if i == 0 or c is not ln["chars"][i - 1]]
        chars = _fix_nul(chars)
        sizes = sorted(c.get("size", 0) for c in chars if c["text"].strip())
        if not sizes:
            continue
        body = sizes[len(sizes) // 2]
        parts, sup, prev = [], "", None
        for c in chars:
            if "(cid:" in c["text"]:
                c = dict(c, text=decode_cid(c["text"]))
            if not c["text"].strip():
                continue
            gap = prev is not None and c["x0"] - prev["x1"] > 0.18 * body
            small = c["text"].isdigit() and c.get("size", body) < body * 0.8
            if small:
                sup += c["text"]
                prev = c
                continue
            if sup:
                parts.append(f"\x00{sup}\x01")
                sup = ""
            if gap:
                parts.append(" ")
            parts.append(c["text"])
            prev = c
        if sup:
            parts.append(f"\x00{sup}\x01")
        out.append({"text": "".join(parts).strip(), "x0": ln["x0"], "top": ln["top"], "size": body})
    return out


def strip_running(pages: list[list[dict]]) -> list[list[dict]]:
    """Drop page numbers and headers/footers repeated on many pages (first/last 2 lines)."""
    n = len(pages)
    cnt = Counter()
    for lines in pages:
        for ln in lines[:2] + lines[-2:]:
            cnt[_norm(ln["text"])] += 1
    common = {k for k, v in cnt.items() if v >= max(3, 0.25 * n) and k}
    res = []
    for lines in pages:
        keep = []
        for i, ln in enumerate(lines):
            edge = i < 2 or i >= len(lines) - 2
            t = ln["text"]
            if edge and (_norm(t) in common or re.fullmatch(r"\W*(\d{1,4}|[ivxlc]{1,7})\W*", t, re.I)):
                continue
            keep.append(ln)
        res.append(keep)
    return res


def _para_join(prev: str, nxt: str) -> str:
    if re.search(r"[A-Za-z]{2}-$", prev) and nxt[:1].islower():
        return prev[:-1] + nxt
    return prev + " " + nxt


def lines_to_paragraphs(pages: list[list[dict]]) -> list[str]:
    paras: list[str] = []
    cur = ""
    for lines in pages:
        if not lines:
            continue
        left = Counter(round(l["x0"]) for l in lines).most_common(1)[0][0]
        longest = max(len(l["text"]) for l in lines)
        for ln in lines:
            t = ln["text"]
            indent = ln["x0"] > left + 6
            if cur and (indent or _ends_para(cur, longest)):
                paras.append(cur)
                cur = ""
            cur = _para_join(cur, t) if cur else t
        # a page break does not end a paragraph unless the last line is short and ends a sentence
        if cur and re.search(r"[.!?:”\"')\]]$", cur) and len(lines[-1]["text"]) < 0.6 * longest:
            paras.append(cur)
            cur = ""
    if cur:
        paras.append(cur)
    return paras


def _ends_para(cur: str, longest: int) -> bool:
    return False


def _chapters_from_outline(reader) -> list[tuple[str, int, int, bool]]:
    """Outline entries as (title, page, depth, has_children), in outline order (stable for equal pages)."""
    res = []

    def walk(items, depth):
        last = None
        for it in items:
            if isinstance(it, list):
                if last is not None:
                    res[last] = res[last][:3] + (True,)
                walk(it, depth + 1)
            else:
                try:
                    res.append((str(it.title).strip(), reader.get_destination_page_number(it), depth, False))
                    last = len(res) - 1
                except Exception:
                    last = None
    try:
        walk(reader.outline, 0)
    except Exception:
        pass
    seen, out = set(), []
    for r in res:
        if (r[0], r[1]) not in seen:
            seen.add((r[0], r[1]))
            out.append(r)
    return sorted(out, key=lambda x: x[1])  # sorted() is stable: outline order kept per page


_SKIP_TITLES = re.compile(r"^(cover|title page|copyright|contents|table of contents|dedication|also by|about the author)$", re.I)
_NOTES_TITLE = re.compile(r"^(notes|endnotes)$", re.I)


def _md_esc(t: str) -> str:
    return t.replace("\x00", "[^").replace("\x01", "]")


def convert(pdf_path: Path, title: str | None = None) -> tuple[str, dict]:
    import pdfplumber
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    npages = len(reader.pages)
    with pdfplumber.open(str(pdf_path)) as pdf:
        raw = [page_lines(p) for p in pdf.pages]
    chars = sum(len(l["text"]) for p in raw for l in p)
    if npages == 0 or chars / npages < 200:
        raise PdfError("no usable text layer (scanned PDF?); skipped")
    pages = strip_running(raw)

    outline = _chapters_from_outline(reader)
    if len(outline) < 2:  # fall back to "Chapter N" headings at the top of a page
        outline = []
        for i, lines in enumerate(pages):
            if lines and re.match(r"^(chapter|part)\s+(\d+|[ivxl]+|one|two|three|four|five|six|seven|eight|nine|ten)\b", lines[0]["text"], re.I):
                outline.append((lines[0]["text"] + (" " + lines[1]["text"] if len(lines) > 1 and lines[1]["size"] >= lines[0]["size"] * 0.9 else ""), i, 0, False))
    if not outline:
        outline = [(title or pdf_path.stem, 0, 0, False)]
    # entries: (title, start, end, depth, is_unit). A unit is a chapter: a depth-1 entry, or a
    # depth-0 entry without children; Parts (depth 0 with children) and sections are headings only.
    # Entries sharing a start page get an empty span (heading only); the last one takes the text.
    entries = []
    for k, (t, s, d, kids) in enumerate(outline):
        e = outline[k + 1][1] if k + 1 < len(outline) else npages
        if _SKIP_TITLES.match(t) or (e <= s and k + 1 >= len(outline)):
            continue
        entries.append((t, s, max(e, s), d, d == 1 or (d == 0 and not kids)))
    body, notes_spans = [], []
    for ent in entries:
        (notes_spans if _NOTES_TITLE.match(ent[0]) else body).append(ent)
    md = ["---", f"title: {title or pdf_path.stem}", "---", ""]
    stats = {"pages": npages, "chapters": 0, "notes": 0, "markers": 0, "paragraphs": 0}
    # chapter number K = order among units that carry note markers, so it matches the notes section
    prepared = []
    for t, s, e, d, unit in body:
        pg = pages[s:e]
        # drop the title line and small-caps/all-caps decoration from the top of the first page
        while pg and pg[0] and pg[0][0]["text"] and (
                _norm(pg[0][0]["text"]) in _norm(t) or
                (len(pg[0][0]["text"]) < 45 and not re.search(r"[a-z]", pg[0][0]["text"]) and re.search(r"[A-Z]", pg[0][0]["text"]))):
            pg[0] = pg[0][1:]
        prepared.append([t, d, unit, lines_to_paragraphs(pg)])
    # group = a unit and the headings/sections after it; K counts the groups that carry markers
    group_of, g = [], -1
    for t, d, unit, paras in prepared:
        if unit or g < 0:
            g += 1
        group_of.append(g)
    has = {}
    for (t, d, unit, paras), gi in zip(prepared, group_of):
        has[gi] = has.get(gi, False) or any("\x00" in p for p in paras)
    knum, c = {}, 0
    for gi in sorted(has):
        if has[gi]:
            c += 1
            knum[gi] = c
    for (t, d, unit, paras), gi in zip(prepared, group_of):
        k = knum.get(gi, 0)
        md += ["#" * min(d + 1, 3) + f" {t}", ""]
        for p in paras:
            md += [_md_esc(re.sub(r"\[\^(\d+)\]", rf"[^c{k}-\1]", _md_esc(p))), ""]
        stats["paragraphs"] += len(paras)
        stats["markers"] += "\n".join(paras).count("\x00")
        stats["chapters"] += 1 if unit else 0
    # notes: numbering restarts at 1 in each chapter; a chapter header line (all caps) or a restart
    # moves to the next chapter number
    note_lines = [ln for t, s, e, d, u in notes_spans for pg in pages[s:e] for ln in pg]
    if note_lines:
        md += ["# Notes", ""]
        nk, cur, buf = 1, None, ""
        entries_n: list[tuple[int, int, str]] = []

        def flush():
            nonlocal buf
            if cur is not None and buf:
                entries_n.append((nk, cur, buf.strip()))
            buf = ""

        for ln in note_lines:
            t = ln["text"].replace("\x00", "").replace("\x01", "")
            head = re.fullmatch(r"(\d{1,2}\s+)?([A-Z][A-Z0-9 ,&:'’\-]{5,})", t.strip())
            if head and not re.search(r"[a-z]", t):
                flush()
                if cur is not None:
                    nk += 1
                cur = None
                continue
            m = re.match(r"^(\d{1,3})[.\s]\s*(.+)$", t)
            if m and (cur is None and int(m.group(1)) == 1 or cur is not None and int(m.group(1)) == cur + 1):
                flush()
                cur, buf = int(m.group(1)), m.group(2)
            elif m and cur is not None and int(m.group(1)) == 1 and cur > 1 and ln["x0"] < 100:
                flush()  # numbering restarted without a header line
                nk += 1
                cur, buf = 1, m.group(2)
            elif cur is not None:
                buf = _para_join(buf, t)
        flush()
        for kk, nn, text in entries_n:
            md += [f"[^c{kk}-{nn}]: {text}", ""]
        stats["notes"] = len(entries_n)
    return fix_ligatures("\n".join(md).rstrip() + "\n"), stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pdf")
    ap.add_argument("--out")
    ap.add_argument("--title")
    ap.add_argument("--sample", type=int, default=0, help="print the first N characters of the result")
    a = ap.parse_args(argv)
    pdf = Path(a.pdf)
    try:
        text, stats = convert(pdf, a.title)
    except PdfError as e:
        print("skipped:", e, file=sys.stderr)
        return 2
    slug = config.slugify(pdf.name)
    out = Path(a.out) if a.out else config.ROOT / "work" / slug / f"{slug}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}: {stats}")
    if a.sample:
        print(text[: a.sample])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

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


def _norm(s: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", s.strip().lower()))


def page_lines(page) -> list[dict]:
    """Lines of a page: text (with [^m] markers for superscript digits), x0, top, size."""
    out = []
    for ln in page.extract_text_lines(layout=False, strip=True, return_chars=True):
        chars = ln["chars"]
        sizes = sorted(c.get("size", 0) for c in chars if c["text"].strip())
        if not sizes:
            continue
        body = sizes[len(sizes) // 2]
        parts, sup, prev = [], "", None
        for c in chars:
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


def _chapters_from_outline(reader) -> list[tuple[str, int]]:
    res = []

    def walk(items):
        for it in items:
            if isinstance(it, list):
                walk(it)
            else:
                try:
                    res.append((str(it.title).strip(), reader.get_destination_page_number(it)))
                except Exception:
                    pass
    try:
        walk(reader.outline)
    except Exception:
        pass
    return sorted(set(res), key=lambda x: x[1])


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

    outline = [(t, p) for t, p in _chapters_from_outline(reader)]
    if len(outline) < 2:  # fall back to "Chapter N" headings at the top of a page
        outline = []
        for i, lines in enumerate(pages):
            if lines and re.match(r"^(chapter|part)\s+(\d+|[ivxl]+|one|two|three|four|five|six|seven|eight|nine|ten)\b", lines[0]["text"], re.I):
                outline.append((lines[0]["text"] + (" " + lines[1]["text"] if len(lines) > 1 and lines[1]["size"] >= lines[0]["size"] * 0.9 else ""), i))
    if not outline:
        outline = [(title or pdf_path.stem, 0)]
    # chapters: (title, start, end)
    spans = []
    for k, (t, s) in enumerate(outline):
        e = outline[k + 1][1] if k + 1 < len(outline) else npages
        if e > s:
            spans.append((t, s, e))
    body, notes_spans = [], []
    for t, s, e in spans:
        if _SKIP_TITLES.match(t):
            continue
        (notes_spans if _NOTES_TITLE.match(t) else body).append((t, s, e))
    md = ["---", f"title: {title or pdf_path.stem}", "---", ""]
    stats = {"pages": npages, "chapters": 0, "notes": 0, "markers": 0, "paragraphs": 0}
    chapter_titles = []
    for k, (t, s, e) in enumerate(body, 1):
        pg = pages[s:e]
        # drop the chapter title line from the first page if it repeats the outline title
        if pg and pg[0] and _norm(pg[0][0]["text"]) in _norm(t):
            pg[0] = pg[0][1:]
        paras = lines_to_paragraphs(pg)
        md += [f"# {t}", ""]
        for p in paras:
            md += [_md_esc(re.sub(r"\[\^(\d+)\]", rf"[^c{k}-\1]", _md_esc(p))), ""]
        stats["paragraphs"] += len(paras)
        stats["markers"] += "\n".join(paras).count("\x00")
        chapter_titles.append(t)
        stats["chapters"] += 1
    # notes
    note_lines = [ln for t, s, e in notes_spans for pg in pages[s:e] for ln in pg]
    if note_lines:
        md += ["# Notes", ""]
        k, cur, buf = 0, None, ""
        entries: list[tuple[int, int, str]] = []

        def flush():
            nonlocal buf
            if cur is not None and buf:
                entries.append((k, cur, buf.strip()))
            buf = ""

        for ln in note_lines:
            t = ln["text"].replace("\x00", "").replace("\x01", "")
            hit = next((i for i, ct in enumerate(chapter_titles, 1) if _norm(t) == _norm(ct)), None)
            if hit:
                flush()
                k, cur = hit, None
                continue
            m = re.match(r"^(\d{1,3})[.\s]\s*(.+)$", t)
            if m and k and (cur is None and int(m.group(1)) == 1 or cur is not None and int(m.group(1)) == cur + 1):
                flush()
                cur, buf = int(m.group(1)), m.group(2)
            elif cur is not None:
                buf = _para_join(buf, t)
        flush()
        for kk, nn, text in entries:
            md += [f"[^c{kk}-{nn}]: {text}", ""]
        stats["notes"] = len(entries)
    return "\n".join(md).rstrip() + "\n", stats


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

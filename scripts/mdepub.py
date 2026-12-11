"""Single-file EPUB builder (M2.4b): Markdown chapters -> one EPUB 3 (with NCX for old readers).

    python scripts/mdepub.py <book.md> --out Chinese/<title>.epub [--lang zh-Hans] [--title T] [--author A]

Markdown subset (what pdfread.py writes and the translators keep): optional front matter (title, author),
`# ` chapter headings (`## ` sections nest in the table of contents), paragraphs, `- `/`1. ` lists, `> ` quotes,
`*em*`, `**strong**`, `[text](url)`, `[^id]` note markers and `[^id]: text` note definitions. Notes go to a
notes page; each marker links to its note and each note links back.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import epubcore  # noqa: E402

CSS_CJK = """body{margin:0 4%;line-height:1.8;font-family:"Noto Serif CJK SC","Source Han Serif SC","Songti SC",serif}
h1,h2,h3{font-weight:bold;line-height:1.4;page-break-after:avoid}h1{font-size:1.5em;margin:1.2em 0 .8em}
p{margin:0 0 .8em;text-indent:2em;text-align:justify}blockquote{margin:1em 1.5em;font-size:.95em}
li{margin:.3em 0}.note{text-indent:0;font-size:.9em}sup a,a.back{text-decoration:none}"""
CSS_LATIN = """body{margin:0 5%;line-height:1.5;font-family:serif}h1,h2,h3{line-height:1.3;page-break-after:avoid}
p{margin:0 0 .7em;text-align:justify}blockquote{margin:1em 1.5em}.note{font-size:.9em}sup a,a.back{text-decoration:none}"""


def _inline(t: str, notes_used: list[str]) -> str:
    t = html.escape(t, quote=False)
    t = re.sub(r"\[\^([^\]\s]+)\]", lambda m: _marker(m.group(1), notes_used), t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", lambda m: f'<a href="{html.escape(m.group(2), quote=True)}">{m.group(1)}</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    return t


def _marker(nid: str, used: list[str]) -> str:
    used.append(nid)
    return f'<sup><a id="ref-{_id(nid)}" href="notes.xhtml#note-{_id(nid)}" epub:type="noteref">[{_label(nid)}]</a></sup>'


def _id(nid: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", nid)


def _label(nid: str) -> str:
    m = re.search(r"(\d+)$", nid)
    return m.group(1) if m else nid


def parse(md: str) -> dict:
    meta, lines = {}, md.split("\n")
    if lines and lines[0].strip() == "---":
        j = next((k for k in range(1, len(lines)) if lines[k].strip() == "---"), None)
        if j:
            for ln in lines[1:j]:
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    meta[k.strip()] = v.strip()
            lines = lines[j + 1:]
    chapters, notes, cur = [], {}, None
    block: list[str] = []

    def flush():
        nonlocal block
        if block and cur is not None:
            cur["blocks"].append(block)
        block = []

    for ln in lines:
        m = re.match(r"^\[\^([^\]\s]+)\]:\s*(.*)$", ln)
        if m:
            flush()
            notes[m.group(1)] = m.group(2)
            continue
        h = re.match(r"^(#{1,3})\s+(.+?)\s*#*\s*$", ln)
        if h:
            flush()
            lvl = len(h.group(1))
            if lvl == 1:
                cur = {"title": h.group(2), "blocks": [], "subs": []}
                chapters.append(cur)
            else:
                if cur is None:
                    cur = {"title": meta.get("title", "Book"), "blocks": [], "subs": []}
                    chapters.append(cur)
                cur["blocks"].append([f"{'#' * lvl} {h.group(2)}"])
                if lvl == 2:
                    cur["subs"].append(h.group(2))
            continue
        if not ln.strip():
            flush()
            continue
        if cur is None:
            cur = {"title": meta.get("title", "Book"), "blocks": [], "subs": []}
            chapters.append(cur)
        block.append(ln)
    flush()
    # a "Notes" chapter that only held definitions is dropped (the notes page replaces it)
    chapters = [c for c in chapters if c["blocks"] or not notes]
    return {"meta": meta, "chapters": chapters, "notes": notes}


def _blocks_html(blocks: list[list[str]], used: list[str], sub_ids: list[str]) -> str:
    out = []
    for b in blocks:
        first = b[0]
        hm = re.match(r"^(#{2,3}) (.+)$", first)
        if hm and len(b) == 1:
            n = len(hm.group(1))
            hid = f"s{len(sub_ids) + 1}"
            if n == 2:
                sub_ids.append(hid)
            out.append(f'<h{n} id="{hid}">{_inline(hm.group(2), used)}</h{n}>')
        elif re.match(r"^\s*([-*+]|\d+[.)])\s+", first):
            ordered = bool(re.match(r"^\s*\d+[.)]", first))
            items, cur = [], None
            for ln in b:
                m = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$", ln)
                if m:
                    cur = [m.group(1)]
                    items.append(cur)
                elif cur is not None:
                    cur.append(ln.strip())
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{_inline(' '.join(i), used)}</li>" for i in items) + f"</{tag}>")
        elif first.startswith(">"):
            txt = " ".join(re.sub(r"^>\s?", "", ln) for ln in b)
            out.append(f"<blockquote><p>{_inline(txt, used)}</p></blockquote>")
        elif re.match(r"^(-{3,}|\*{3,})$", first.strip()):
            out.append("<hr/>")
        else:
            out.append(f"<p>{_inline(' '.join(x.strip() for x in b), used)}</p>")
    return "\n".join(out)


def _page(title: str, body: str, lang: str) -> bytes:
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{lang}" xml:lang="{lang}">\n'
            f'<head><meta charset="utf-8"/><title>{html.escape(title)}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
            f'<body>\n{body}\n</body>\n</html>\n').encode("utf-8")


def build(md: str, out: Path, lang: str = "en", title: str | None = None, author: str | None = None,
          subtitle: str | None = None) -> dict:
    d = parse(md)
    title = title or d["meta"].get("title", "Untitled")
    author = author or d["meta"].get("author", "")
    entries: dict[str, bytes] = {"mimetype": epubcore.MIMETYPE}
    entries["META-INF/container.xml"] = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>\n').encode()
    cjk = lang.startswith("zh") or lang.startswith("ja")
    entries["OEBPS/style.css"] = (CSS_CJK if cjk else CSS_LATIN).encode()
    title_body = f'<h1 style="text-align:center;margin-top:30%">{html.escape(title)}</h1>'
    if subtitle:
        title_body += f'<p style="text-align:center;text-indent:0">{html.escape(subtitle)}</p>'
    if author:
        title_body += f'<p style="text-align:center;text-indent:0">{html.escape(author)}</p>'
    entries["OEBPS/title.xhtml"] = _page(title, title_body, lang)
    nav_items, ncx_items, manifest, spine = [], [], [], []
    manifest.append(("title", "title.xhtml", "application/xhtml+xml", ""))
    spine.append("title")
    used_all: list[str] = []
    chap_files = []
    for k, ch in enumerate(d["chapters"], 1):
        fn = f"ch{k:03d}.xhtml"
        used, subs = [], []
        body = f'<h1 id="top">{_inline(ch["title"], used)}</h1>\n' + _blocks_html(ch["blocks"], used, subs)
        entries[f"OEBPS/{fn}"] = _page(ch["title"], body, lang)
        used_all += used
        chap_files.append((fn, ch, subs))
        manifest.append((f"ch{k:03d}", fn, "application/xhtml+xml", ""))
        spine.append(f"ch{k:03d}")
    defined = [n for n in d["notes"] if n in set(used_all)]
    unused = [n for n in d["notes"] if n not in set(used_all)]
    missing_defs = sorted(set(used_all) - set(d["notes"]))
    note_pages = {n: None for n in used_all}
    if d["notes"]:
        # backlink target: first chapter that references the note
        where = {}
        for fn, ch, _ in chap_files:
            txt = (entries[f"OEBPS/{fn}"]).decode("utf-8")
            for n in d["notes"]:
                if n not in where and f'id="ref-{_id(n)}"' in txt:
                    where[n] = fn
        items = []
        for n, text in d["notes"].items():
            back = f'<a class="back" href="{where[n]}#ref-{_id(n)}">↩</a>' if n in where else ""
            items.append(f'<p class="note" id="note-{_id(n)}" epub:type="footnote">[{_label(n)}] {_inline(text, [])} {back}</p>')
        notes_title = "注释" if lang.startswith("zh") else ("Notas" if lang.startswith("es") else "Notes")
        entries["OEBPS/notes.xhtml"] = _page(notes_title, f"<h1>{notes_title}</h1>\n" + "\n".join(items), lang)
        manifest.append(("notes", "notes.xhtml", "application/xhtml+xml", ""))
        spine.append("notes")
    # navigation
    nav_li = [f'<li><a href="title.xhtml">{html.escape(title)}</a></li>']
    ncx_pts = [("title.xhtml", title, [])]
    for fn, ch, subs in chap_files:
        sub_titles = [h for h in ch["subs"]]
        li = f'<li><a href="{fn}">{_inline(ch["title"], [])}</a>'
        if sub_titles:
            li += "<ol>" + "".join(f'<li><a href="{fn}#s{i}">{html.escape(t)}</a></li>' for i, t in enumerate(sub_titles, 1)) + "</ol>"
        nav_li.append(li + "</li>")
        ncx_pts.append((fn, re.sub(r"<[^>]+>", "", ch["title"]), [(f"{fn}#s{i}", t) for i, t in enumerate(sub_titles, 1)]))
    if d["notes"]:
        nl = "注释" if lang.startswith("zh") else ("Notas" if lang.startswith("es") else "Notes")
        nav_li.append(f'<li><a href="notes.xhtml">{nl}</a></li>')
        ncx_pts.append(("notes.xhtml", nl, []))
    nav = (f'<nav epub:type="toc" id="toc"><h1>{"目录" if cjk else "Contents"}</h1><ol>' + "".join(nav_li) + "</ol></nav>")
    entries["OEBPS/nav.xhtml"] = _page("Contents", nav, lang)
    manifest.append(("nav", "nav.xhtml", "application/xhtml+xml", "nav"))
    uid = "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, title + lang))
    order = [0]

    def pt(fn, label, subs):
        order[0] += 1
        s = f'<navPoint id="np{order[0]}" playOrder="{order[0]}"><navLabel><text>{html.escape(label)}</text></navLabel><content src="{fn}"/>'
        for sf, st in subs:
            order[0] += 1
            s += f'<navPoint id="np{order[0]}" playOrder="{order[0]}"><navLabel><text>{html.escape(st)}</text></navLabel><content src="{sf}"/></navPoint>'
        return s + "</navPoint>"
    entries["OEBPS/toc.ncx"] = (
        f'<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="{epubcore.NS_NCX}" version="2005-1"><head><meta name="dtb:uid" content="{uid}"/></head>'
        f'<docTitle><text>{html.escape(title)}</text></docTitle><navMap>' + "".join(pt(*p) for p in ncx_pts) + "</navMap></ncx>\n").encode()
    man = "".join(f'<item id="{i}" href="{h}" media-type="{t}"{" properties=%s" % chr(34) + p + chr(34) if p else ""}/>' for i, h, t, p in manifest)
    man += '<item id="css" href="style.css" media-type="text/css"/><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
    sp = "".join(f'<itemref idref="{i}"/>' for i in spine)
    entries["OEBPS/content.opf"] = (
        f'<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="{epubcore.NS_OPF}" version="3.0" unique-identifier="uid">'
        f'<metadata xmlns:dc="{epubcore.NS_DC}"><dc:identifier id="uid">{uid}</dc:identifier><dc:title>{html.escape(title)}</dc:title>'
        f'<dc:language>{lang}</dc:language>' + (f"<dc:creator>{html.escape(author)}</dc:creator>" if author else "") +
        '<meta property="dcterms:modified">2026-01-01T00:00:00Z</meta></metadata>'
        f'<manifest>{man}</manifest><spine toc="ncx">{sp}</spine></package>\n').encode()
    epubcore.write_zip(entries, out)
    return {"chapters": len(d["chapters"]), "notes": len(d["notes"]), "markers": len(used_all),
            "missing_note_definitions": missing_defs, "unreferenced_notes": unused, "out": str(out)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("md")
    ap.add_argument("--out", required=True)
    ap.add_argument("--lang", default="en")
    ap.add_argument("--title")
    ap.add_argument("--author")
    ap.add_argument("--subtitle")
    a = ap.parse_args(argv)
    r = build(Path(a.md).read_text(encoding="utf-8"), Path(a.out), a.lang, a.title, a.author, a.subtitle)
    rep = epubcore.check(a.out)
    print(r, "check:", "OK" if rep.ok else rep.errors)
    return 0 if rep.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

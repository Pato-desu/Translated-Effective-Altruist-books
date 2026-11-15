"""Segmenter: turn a document into translatable units and put translations back.

A unit is one run of inline content (a paragraph, heading, list item, table cell, footnote body...).
Inline tags are replaced by numbered placeholders so the translation cannot damage links, ids or
images [D8]:

    <1>pair</1>   an inline element with content (a, em, span...): its attributes stay on the element
    <2/>          an empty element (img, br, anchor target) or an opaque one (code, math, comment)

Text is escaped only where it could be confused with markup: `<` `>` and the literal sequences
&lt; &gt; &amp;. Whitespace at the ends of a run is not part of the unit; it is restored on merge.

Every document class offers `units` (list of Unit) and `render(translations) -> bytes`.
`render` mutates the parsed tree, so segment again for every merge."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable

from lxml import etree
from lxml import html as lhtml

import epubcore

# ---------------------------------------------------------------- text helpers
TOKEN = re.compile(r"<(/?)(\d+)(/?)>")
_ESC_NEEDED = re.compile(r"&(?=(?:amp|lt|gt);)")
_UNESC = re.compile(r"&(amp|lt|gt);")
LETTER = re.compile(r"[^\W\d_]")


class MergeError(Exception):
    pass


def esc(t: str) -> str:
    return _ESC_NEEDED.sub("&amp;", t).replace("<", "&lt;").replace(">", "&gt;")


def unesc(t: str) -> str:
    return _UNESC.sub(lambda m: {"amp": "&", "lt": "<", "gt": ">"}[m.group(1)], t)


def tokenize(s: str) -> list[tuple[str, object]]:
    """Split a unit text into ('text', str) and ('open'|'close'|'empty', n) tokens."""
    out: list[tuple[str, object]] = []
    pos = 0
    for m in TOKEN.finditer(s):
        if m.start() > pos:
            out.append(("text", s[pos:m.start()]))
        close, n, selfclose = m.group(1), int(m.group(2)), m.group(3)
        if close and selfclose:
            out.append(("text", m.group(0)))
        else:
            out.append(("close" if close else "empty" if selfclose else "open", n))
        pos = m.end()
    if pos < len(s):
        out.append(("text", s[pos:]))
    return out


def placeholder_multiset(s: str) -> Counter:
    return Counter((k, v) for k, v in tokenize(s) if k != "text")


def visible_text(s: str) -> str:
    return unesc(TOKEN.sub("", s))


def has_letters(s: str) -> bool:
    return bool(LETTER.search(TOKEN.sub("", s)))


@dataclass
class Unit:
    id: str
    src: str
    tag: str = ""
    lead: str = ""      # whitespace before / after the unit text, restored on merge
    trail: str = ""
    apply: Callable[[str], None] | None = field(default=None, repr=False)


class Doc:
    kind = "doc"

    def __init__(self, prefix: str):
        self.prefix = prefix
        self.units: list[Unit] = []

    def _new_unit(self, text: str, tag: str, apply) -> Unit:
        stripped = text.strip()
        i = text.index(stripped) if stripped else 0
        u = Unit(f"{self.prefix}u{len(self.units) + 1:04d}", stripped, tag,
                 text[:i], text[i + len(stripped):], apply)
        self.units.append(u)
        return u

    def _apply_all(self, translations: dict[str, str]) -> None:
        for u in self.units:
            if u.id in translations:
                t = translations[u.id]
                if placeholder_multiset(t) != placeholder_multiset(u.src):
                    raise MergeError(f"{u.id}: placeholders differ from the source")
                try:
                    u.apply(u.lead + t + u.trail)
                except MergeError as e:
                    raise MergeError(f"{u.id}: {e}") from None

    def render(self, translations: dict[str, str]) -> bytes:
        raise NotImplementedError

    def set_language(self, tag: str) -> None:
        pass


# ---------------------------------------------------------------- XML / HTML documents
BLOCK = {
    "html", "body", "div", "p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd",
    "table", "thead", "tbody", "tfoot", "tr", "td", "th", "caption", "colgroup", "col", "blockquote",
    "section", "article", "aside", "nav", "header", "footer", "figure", "figcaption", "pre", "address",
    "hr", "form", "fieldset", "details", "summary", "main", "center", "hgroup", "noscript", "dir", "menu",
}
SKIP_SUBTREE = {"pre", "script", "style", "head", "svg", "math", "colgroup", "col", "hr"}
PROTECTED = {"code", "kbd", "samp", "tt", "math", "svg", "script", "style", "object", "iframe", "canvas"}


def _local(el) -> str | None:
    t = el.tag
    return t.rsplit("}", 1)[-1].lower() if isinstance(t, str) else None


class XmlDoc(Doc):
    """XHTML / HTML content documents (mode 'html') or leaf-selected XML such as NCX and OPF."""
    kind = "xml"

    def __init__(self, tree, original: bytes, prefix: str, mode: str = "html",
                 leaf_selector: Callable | None = None, html_serializer: bool = False):
        super().__init__(prefix)
        self.tree, self.original, self.html_serializer = tree, original, html_serializer
        root = tree.getroot()
        self.root = root
        if mode == "html":
            self._blockish = self._mark_blockish(root)
            for t in root.iter():
                p = t.getparent()
                if _local(t) == "title" and p is not None and _local(p) == "head":
                    self._add_run(t, None, t.text or "", list(t), "title")
            body = next((e for e in root.iter() if _local(e) == "body"), None)
            self._walk(body if body is not None else root)
        else:
            self._blockish = set()
            for el in leaf_selector(root):
                self._add_run(el, None, el.text or "", list(el), _local(el) or "")

    @staticmethod
    def _mark_blockish(root) -> set:
        marked: set = set()
        for el in root.iter():
            if _local(el) in BLOCK:
                for anc in el.iterancestors():
                    if anc in marked:
                        break
                    marked.add(anc)
        return marked

    def _is_container(self, ch) -> bool:
        return _local(ch) in BLOCK or ch in self._blockish

    def _walk(self, c) -> None:
        lead_owner, lead, kids = None, c.text or "", []
        for ch in list(c):
            ln = _local(ch)
            if ln in SKIP_SUBTREE or self._is_container(ch):
                self._add_run(c, lead_owner, lead, kids, _local(c) or "")
                if ln not in SKIP_SUBTREE:
                    self._walk(ch)
                lead_owner, lead, kids = ch, ch.tail or "", []
            else:
                kids.append(ch)
        self._add_run(c, lead_owner, lead, kids, _local(c) or "")

    def _add_run(self, c, lead_owner, lead: str, kids: list, tag: str) -> None:
        mapping: dict[int, tuple] = {}
        counter = [0]

        def ser(el) -> str:
            counter[0] += 1
            n = counter[0]
            ln = _local(el)
            if ln is None or ln in PROTECTED:
                mapping[n] = (el, "opaque")
                return f"<{n}/>"
            if not el.text and len(el) == 0:
                mapping[n] = (el, "empty")
                return f"<{n}/>"
            mapping[n] = (el, "pair")
            s = f"<{n}>" + esc(el.text or "")
            for g in el:
                s += ser(g) + esc(g.tail or "")
            return s + f"</{n}>"

        text = esc(lead) + "".join(ser(k) + esc(k.tail or "") for k in kids)
        if not has_letters(text):
            return
        kids_snapshot = list(kids)

        def apply(new: str, c=c, lead_owner=lead_owner, kids=kids_snapshot, mapping=mapping) -> None:
            self._rebuild(c, lead_owner, kids, mapping, new)

        self._new_unit(text, tag, apply)

    @staticmethod
    def _rebuild(c, lead_owner, kids, mapping, new: str) -> None:
        toks = tokenize(new)
        for el, kind in mapping.values():
            el.tail = None
            if kind == "pair":
                el.text = None
                for g in list(el):
                    el.remove(g)
        for k in kids:
            if k.getparent() is c:
                c.remove(k)
        lead_acc: list[str] = []
        top: list = []
        stack: list = []

        def add_text(s: str) -> None:
            if not s:
                return
            if stack:
                p = stack[-1]
                if len(p):
                    p[-1].tail = (p[-1].tail or "") + s
                else:
                    p.text = (p.text or "") + s
            elif top:
                top[-1].tail = (top[-1].tail or "") + s
            else:
                lead_acc.append(s)

        def attach(el) -> None:
            (stack[-1].append(el) if stack else top.append(el))

        used: set[int] = set()
        for kind, val in toks:
            if kind == "text":
                add_text(unesc(val))
                continue
            if val not in mapping or (kind != "close" and val in used):
                raise MergeError(f"unknown or repeated placeholder {val}")
            el, ekind = mapping[val]
            if kind == "close":
                if not stack or stack[-1] is not el:
                    raise MergeError(f"placeholder {val} closed out of order")
                stack.pop()
                continue
            if (kind == "open") != (ekind == "pair"):
                raise MergeError(f"placeholder {val} has the wrong form")
            used.add(val)
            attach(el)
            if kind == "open":
                stack.append(el)
        if stack:
            raise MergeError("unclosed placeholder")
        lead_text = "".join(lead_acc) or None
        if lead_owner is None:
            c.text = lead_text
            idx = 0
        else:
            lead_owner.tail = lead_text
            idx = c.index(lead_owner) + 1
        for i, el in enumerate(top):
            c.insert(idx + i, el)

    def set_language(self, tag: str) -> None:
        root = self.root
        xml_lang = "{http://www.w3.org/XML/1998/namespace}lang"
        if _local(root) == "html":
            for a in (xml_lang, "lang"):
                if root.get(a) is not None:
                    root.set(a, tag)
        elif _local(root) == "package":
            for el in root.iter(f"{{{epubcore.NS_DC}}}language"):
                el.text = tag
        elif _local(root) == "ncx":
            if root.get(xml_lang) is not None:
                root.set(xml_lang, tag)

    def render(self, translations: dict[str, str]) -> bytes:
        self._apply_all(translations)
        if self.html_serializer:
            return lhtml.tostring(self.tree, encoding="utf-8", method="html", doctype=self.tree.docinfo.doctype or None)
        return epubcore.serialize_xml(self.tree, self.original)


def open_markup(data: bytes, prefix: str, in_epub: bool = True) -> XmlDoc:
    """Content document. Inside an EPUB it is XML (HTML entities fixed, parser may recover).
    A standalone file is XML only if it parses strictly, otherwise it goes through the HTML parser."""
    try:
        return XmlDoc(epubcore.parse_xml(data, lenient=in_epub), data, prefix)
    except etree.XMLSyntaxError:
        pass
    tree = lhtml.document_fromstring(data).getroottree()
    return XmlDoc(tree, data, prefix, html_serializer=True)


def open_ncx(data: bytes, prefix: str) -> XmlDoc:
    tree = epubcore.parse_xml(data, lenient=True)
    return XmlDoc(tree, data, prefix, mode="leaf",
                  leaf_selector=lambda r: [e for e in r.iter(f"{{{epubcore.NS_NCX}}}text")])


def open_opf(data: bytes, prefix: str) -> XmlDoc:
    tree = epubcore.parse_xml(data, lenient=True)
    ns = epubcore.NS_DC
    return XmlDoc(tree, data, prefix, mode="leaf",
                  leaf_selector=lambda r: [e for t in ("title", "description") for e in r.iter(f"{{{ns}}}{t}")])


# ---------------------------------------------------------------- plain text and Markdown
_NL = re.compile(r"\r\n|\r")


class _LineDoc(Doc):
    """Base for line-oriented formats. `chunks` holds literal strings and Units (as index)."""

    def __init__(self, data: bytes, prefix: str):
        super().__init__(prefix)
        text = data.decode("utf-8-sig") if data[:3] == b"\xef\xbb\xbf" else data.decode("utf-8")
        self.bom = data[:3] == b"\xef\xbb\xbf"
        self.crlf = "\r\n" in text
        self.text = _NL.sub("\n", text)
        self.chunks: list = []   # str | (Unit, builder)

    def _literal(self, s: str) -> None:
        if s:
            self.chunks.append(s)

    def render(self, translations: dict[str, str]) -> bytes:
        self._apply_all(translations)
        out = "".join(c if isinstance(c, str) else c[1]() for c in self.chunks)
        if self.crlf:
            out = out.replace("\n", "\r\n")
        return (b"\xef\xbb\xbf" if self.bom else b"") + out.encode("utf-8")


LONG_TEXT_PARA = 2000   # chars; a longer plain-text "paragraph" with line breaks is split by line


class PlainTextDoc(_LineDoc):
    kind = "txt"

    def __init__(self, data: bytes, prefix: str):
        super().__init__(data, prefix)
        parts = re.split(r"(\n[ \t]*\n+)", self.text)   # paragraphs and their separators
        for i, part in enumerate(parts):
            if i % 2 == 1 or not has_letters(part):
                self._literal(part)
                continue
            if len(part) > LONG_TEXT_PARA and "\n" in part:
                # files without blank lines (scraped pages) would be one huge unit: one unit per line
                for j, line in enumerate(part.split("\n")):
                    if j:
                        self._literal("\n")
                    if has_letters(line):
                        self._add(line)
                    else:
                        self._literal(line)
                continue
            self._add(part)

    def _add(self, para: str) -> None:
        holder = {"t": para}
        text = esc(para)
        u = self._new_unit(text, "p", lambda new, h=holder: h.__setitem__("t", unesc(new)))
        self.chunks.append((u, lambda h=holder: h["t"]))


# --- Markdown
_FENCE = re.compile(r"^\s{0,3}(```|~~~)")
_HR = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
_HEADING = re.compile(r"^(\s{0,3}#{1,6}\s+)(.*?)(\s+#+\s*)?$")
_LIST = re.compile(r"^(\s*(?:[-*+]|\d{1,9}[.)])\s+(?:\[[ xX]\]\s+)?)(.*)$")
_QUOTE = re.compile(r"^(\s*>\s?)(.*)$")
_FOOTDEF = re.compile(r"^(\[\^[^\]]+\]:\s+)(.*)$")
_LINKDEF = re.compile(r"^\s{0,3}\[[^\]]+\]:\s+\S+")
_SETEXT = re.compile(r"^\s{0,3}(=+|-+)\s*$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_HTMLBLOCK = re.compile(r"^\s{0,3}</?[A-Za-z][^>]*>\s*$|^\s{0,3}<!--")
_MD_PROTECT = re.compile("|".join([
    r"`[^`\n]+`",                                    # inline code
    r"(?<=\])\((?:[^()\s]|\([^)]*\))+(?:\s+\"[^\"]*\")?\)",   # link / image target
    r"(?<=\])\[[^\]\n]*\]",                          # reference label
    r"<https?://[^>\s]+>",                           # autolink
    r"https?://[^\s)>\]]+",                          # bare URL
    r"\[\^[^\]\n]+\]",                               # footnote reference
    r"</?[A-Za-z][^>\n]*>",                          # inline HTML
]))


_MD_PROTECT_TABLE = re.compile(_MD_PROTECT.pattern + r"|\|")


class MarkdownDoc(_LineDoc):
    kind = "md"

    def __init__(self, data: bytes, prefix: str):
        super().__init__(data, prefix)
        lines = self.text.split("\n")
        i, n = 0, len(lines)
        if lines and lines[0].strip() == "---":      # YAML front matter stays as is
            j = next((k for k in range(1, n) if lines[k].strip() in ("---", "...")), None)
            if j is not None:
                self._literal("\n".join(lines[:j + 1]) + "\n")
                i = j + 1
        prev_blank, in_list = True, False
        while i < n:
            line = lines[i]
            nl = "\n" if i < n - 1 else ""
            if not line.strip():
                self._literal(line + nl)
                prev_blank = True
                i += 1
                continue
            if _FENCE.match(line):
                fence = _FENCE.match(line).group(1)
                j = i + 1
                while j < n and not lines[j].lstrip().startswith(fence):
                    j += 1
                end = min(j, n - 1)
                self._literal("\n".join(lines[i:end + 1]) + ("\n" if end < n - 1 else ""))
                i, prev_blank, in_list = end + 1, False, False
                continue
            if _HR.match(line) or _LINKDEF.match(line) or _HTMLBLOCK.match(line) or _TABLE_SEP.match(line):
                self._literal(line + nl)
                i += 1
                prev_blank = False
                continue
            if prev_blank and not in_list and re.match(r"^( {4}|\t)", line):   # indented code block
                self._literal(line + nl)
                i += 1
                prev_blank = False
                continue
            i = self._block(lines, i, n)
            prev_blank = False
            in_list = bool(_LIST.match(line) or _FOOTDEF.match(line))

    def _starts_block(self, line: str) -> bool:
        return bool(line.lstrip().startswith("|") or _HEADING.match(line) or _LIST.match(line) or _FENCE.match(line) or _HR.match(line)
                    or _FOOTDEF.match(line) or _SETEXT.match(line) or _HTMLBLOCK.match(line))

    def _block(self, lines: list[str], i: int, n: int) -> int:
        line = lines[i]
        pre, body_lines, tag, quote = "", [line], "p", False
        if line.lstrip().startswith("|"):                # table row: cells translate, pipes are protected
            self._unit("", [line], "", "td", i, n, 1, table=True)
            return i + 1
        m = _HEADING.match(line)
        if m:
            pre, body, post = m.group(1), m.group(2), m.group(3) or ""
            self._unit(pre, [body], post, "h", i, n, 1)
            return i + 1
        m = _FOOTDEF.match(line) or _LIST.match(line)
        if m:
            pre, body_lines, tag = m.group(1), [m.group(2)], "li"
        else:
            m = _QUOTE.match(line)
            if m:
                pre, body_lines, tag, quote = m.group(1), [m.group(2)], "blockquote", True
        j = i + 1
        while j < n and lines[j].strip():
            nxt = lines[j]
            if quote:
                q = _QUOTE.match(nxt)
                if not q:
                    break
                body_lines.append(q.group(2))
            else:
                if self._starts_block(nxt) or _QUOTE.match(nxt):
                    break
                body_lines.append(nxt)
            j += 1
        if not quote and j < n and _SETEXT.match(lines[j]) and tag == "p":   # setext heading: keep underline
            self._unit(pre, body_lines, "", "h", i, n, j - i, post_lit=lines[j] + ("\n" if j < n - 1 else ""))
            return j + 1
        self._unit(pre, body_lines, "", tag, i, n, j - i, per_line_prefix=pre if quote else None)
        return j

    def _unit(self, pre: str, body_lines: list[str], post: str, tag: str, i: int, n: int, nlines: int,
              post_lit: str = "", per_line_prefix: str | None = None, table: bool = False) -> None:
        body = "\n".join(body_lines)
        end_nl = "\n" if i + nlines - 1 < n - 1 else ""
        if not has_letters(body):
            self._literal(pre + body + post + end_nl + post_lit)
            return
        # protect inline code, URLs and link targets as opaque placeholders
        protected: dict[int, str] = {}
        out, pos = [], 0
        for m in (_MD_PROTECT_TABLE if table else _MD_PROTECT).finditer(body):
            out.append(esc(body[pos:m.start()]))
            protected[len(protected) + 1] = m.group(0)
            out.append(f"<{len(protected)}/>")
            pos = m.end()
        out.append(esc(body[pos:]))
        text = "".join(out)
        holder = {"t": body}

        def apply(new: str, h=holder, prot=protected) -> None:
            res = []
            for kind, val in tokenize(new):
                if kind == "text":
                    res.append(unesc(val))
                elif kind == "empty" and val in prot:
                    res.append(prot[val])
                else:
                    raise MergeError(f"unexpected placeholder {val}")
            h["t"] = "".join(res)

        u = self._new_unit(text, tag, apply)

        def build(h=holder, pre=pre, post=post, end_nl=end_nl, post_lit=post_lit, plp=per_line_prefix):
            t = h["t"]
            if plp is not None:
                t = "\n".join(plp + ln for ln in t.split("\n"))
                return t + end_nl
            return pre + t + post + end_nl + post_lit

        self.chunks.append((u, build))


# ---------------------------------------------------------------- EPUB as a whole
class EpubDocs:
    """All translatable documents of an EPUB, in manifest order, with stable unit ids."""

    def __init__(self, ep: epubcore.Epub):
        self.ep = ep
        self.docs: dict[str, Doc] = {}      # zip path -> Doc
        self.index: dict[str, str] = {}     # unit-prefix -> zip path
        order = [ep.opf_path] + [m.path for m in ep.manifest.values()]
        seen = set()
        k = 0
        for path in order:
            if path in seen or path not in ep.entries:
                continue
            seen.add(path)
            mt = next((m.media_type for m in ep.manifest.values() if m.path == path), "")
            prefix = f"c{k:03d}"
            if path == ep.opf_path:
                doc = open_opf(ep.entries[path], prefix)
            elif mt == epubcore.NCX_TYPE:
                doc = open_ncx(ep.entries[path], prefix)
            elif mt in epubcore.XHTML_TYPES:
                doc = open_markup(ep.entries[path], prefix)
            else:
                continue
            k += 1
            self.docs[path] = doc
            self.index[prefix] = path

    def units(self):
        for path, doc in self.docs.items():
            for u in doc.units:
                yield path, u


def looks_like_html(data: bytes) -> bool:
    """A web page saved under another extension (the archive has Vox pages saved as .txt)."""
    head = data[:2048].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    return head.startswith((b"<!doctype html", b"<html"))


def open_document(path_name: str, data: bytes, prefix: str = "c000", html_txt: bool = False) -> Doc:
    """Standalone file (not an EPUB): by extension. With html_txt, a .txt that holds a web page is
    segmented as HTML (split records this as index mode "html"; older splits stay plain text)."""
    low = path_name.lower()
    if html_txt and low.endswith((".txt", ".text")):
        return open_markup(data, prefix, in_epub=False)
    if low.endswith((".md", ".markdown")):
        return MarkdownDoc(data, prefix)
    if low.endswith((".html", ".htm", ".xhtml")):
        return open_markup(data, prefix, in_epub=False)
    if low.endswith((".txt", ".text")):
        return PlainTextDoc(data, prefix)
    raise ValueError(f"unsupported format: {path_name}")

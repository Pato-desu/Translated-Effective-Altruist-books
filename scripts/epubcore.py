"""EPUB container handling: read, write, unpack, pack and structural checks. No Calibre.

An EPUB is a ZIP whose first entry is a stored `mimetype`. We keep every file's bytes
exactly, so an untouched round trip reproduces all files."""
from __future__ import annotations

import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urldefrag

from lxml import etree

MIMETYPE = b"application/epub+zip"
NS_CONTAINER = "urn:oasis:names:tc:opendocument:xmlns:container"
NS_OPF = "http://www.idpf.org/2007/opf"
NS_DC = "http://purl.org/dc/elements/1.1/"
NS_NCX = "http://www.daisy.org/z3986/2005/ncx/"
XHTML_TYPES = {"application/xhtml+xml", "text/html", "application/x-dtbook+xml"}
NCX_TYPE = "application/x-dtbncx+xml"
FIXED_DATE = (2000, 1, 1, 0, 0, 0)

_XML_DECL = re.compile(rb"^\s*<\?xml[^>]*\?>\s*")
_ENTITY = re.compile(rb"&([A-Za-z][A-Za-z0-9]*);")
_XML_ENTITIES = {b"amp", b"lt", b"gt", b"quot", b"apos"}


class EpubError(Exception):
    pass


def fix_entities(data: bytes) -> bytes:
    """Replace named HTML entities XML does not know (&nbsp;, &rdquo;...) by numeric references."""
    import html.entities as he

    def rep(m: re.Match) -> bytes:
        name = m.group(1)
        if name in _XML_ENTITIES:
            return m.group(0)
        cp = he.name2codepoint.get(name.decode("ascii"))
        return m.group(0) if cp is None else b"&#%d;" % cp

    return _ENTITY.sub(rep, data)


def parse_xml(data: bytes, lenient: bool = False) -> etree._ElementTree:
    """Strict XML parse. With lenient=True, HTML entities are fixed first and, as a last resort,
    the parser recovers. Raises etree.XMLSyntaxError when strict parsing fails."""
    parser = etree.XMLParser(resolve_entities=False, remove_blank_text=False, huge_tree=True,
                             recover=False, load_dtd=False, no_network=True)
    try:
        return etree.ElementTree(etree.fromstring(data, parser))
    except etree.XMLSyntaxError:
        if not lenient:
            raise
    try:
        return etree.ElementTree(etree.fromstring(fix_entities(data), parser))
    except etree.XMLSyntaxError:
        rec = etree.XMLParser(resolve_entities=False, recover=True, huge_tree=True, no_network=True)
        root = etree.fromstring(fix_entities(data), rec)
        if root is None:
            raise
        return etree.ElementTree(root)


def serialize_xml(tree: etree._ElementTree, original: bytes) -> bytes:
    """Serialize keeping the original XML declaration text and the doctype."""
    m = _XML_DECL.match(original)
    head = m.group(0) if m else b""
    dt = tree.docinfo.doctype
    body = etree.tostring(tree, encoding="utf-8", xml_declaration=False,
                          doctype=dt if dt else None)
    return head + body


def resolve_href(base_dir: str, href: str) -> str | None:
    """Zip path for a relative href found in a file inside `base_dir`; None for external/absolute."""
    href = href.strip()
    if not href or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", href) or href.startswith(("//", "#")):
        return None
    path = unquote(urldefrag(href)[0])
    if not path:
        return None
    if path.startswith("/"):
        return posixpath.normpath(path.lstrip("/"))
    return posixpath.normpath(posixpath.join(base_dir, path))


@dataclass
class ManifestItem:
    id: str
    href: str
    media_type: str
    path: str  # zip path


@dataclass
class Epub:
    entries: dict[str, bytes] = field(default_factory=dict)  # file entries in zip order (no directories)
    opf_path: str = ""
    manifest: dict[str, ManifestItem] = field(default_factory=dict)
    spine: list[str] = field(default_factory=list)
    toc_id: str | None = None

    @classmethod
    def open(cls, path: str | Path) -> "Epub":
        try:
            zf = zipfile.ZipFile(path)
        except zipfile.BadZipFile as e:
            raise EpubError(f"{path}: not a zip file ({e})") from e
        with zf:
            ep = cls()
            for info in zf.infolist():
                if info.is_dir():
                    continue
                ep.entries[info.filename] = zf.read(info)
        ep._load_opf()
        return ep

    def _load_opf(self) -> None:
        cont = self.entries.get("META-INF/container.xml")
        if cont is None:
            raise EpubError("META-INF/container.xml is missing")
        root = etree.fromstring(cont)
        rf = root.find(f".//{{{NS_CONTAINER}}}rootfile")
        if rf is None or not rf.get("full-path"):
            raise EpubError("container.xml has no rootfile")
        self.opf_path = unquote(rf.get("full-path"))
        if self.opf_path not in self.entries:
            raise EpubError(f"OPF {self.opf_path} is missing")
        opf = parse_xml(self.entries[self.opf_path], lenient=True).getroot()
        base = posixpath.dirname(self.opf_path)
        self.manifest = {}
        for it in opf.iterfind(f".//{{{NS_OPF}}}manifest/{{{NS_OPF}}}item"):
            iid, href = it.get("id"), it.get("href")
            if iid is None or href is None:
                continue
            self.manifest[iid] = ManifestItem(iid, href, it.get("media-type", ""),
                                              posixpath.normpath(posixpath.join(base, unquote(href))))
        self.spine = [r.get("idref") for r in opf.iterfind(f".//{{{NS_OPF}}}spine/{{{NS_OPF}}}itemref")]
        sp = opf.find(f".//{{{NS_OPF}}}spine")
        self.toc_id = sp.get("toc") if sp is not None else None

    # --- writing ---
    def write(self, path: str | Path) -> None:
        write_zip(self.entries, path)

    def items_of(self, types: set[str]) -> list[ManifestItem]:
        return [m for m in self.manifest.values() if m.media_type in types]


def write_zip(entries: dict[str, bytes], path: str | Path) -> None:
    """mimetype first and stored; everything else deflated, in the given order, fixed timestamps."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w") as zf:
        zi = zipfile.ZipInfo("mimetype", FIXED_DATE)
        zi.compress_type = zipfile.ZIP_STORED
        zf.writestr(zi, entries.get("mimetype", MIMETYPE))
        for name, data in entries.items():
            if name == "mimetype":
                continue
            zi = zipfile.ZipInfo(name, FIXED_DATE)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, data)
    tmp.replace(path)


def unpack(epub_path: str | Path, out_dir: str | Path) -> list[str]:
    ep = Epub.open(epub_path)
    out = Path(out_dir)
    for name, data in ep.entries.items():
        target = out / name
        if not target.resolve().is_relative_to(out.resolve()):
            raise EpubError(f"unsafe path in archive: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return list(ep.entries)


def pack(src_dir: str | Path, epub_path: str | Path) -> None:
    src = Path(src_dir)
    files = sorted(p.relative_to(src).as_posix() for p in src.rglob("*") if p.is_file())
    files.sort(key=lambda n: (n != "mimetype", n != "META-INF/container.xml", n))
    entries = {n: (src / n).read_bytes() for n in files}
    if "mimetype" not in entries:
        entries = {"mimetype": MIMETYPE, **entries}
    write_zip(entries, epub_path)


# --- structural check ---
@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def check(path: str | Path, lenient_xml: bool = False) -> Report:
    """Structural checks without epubcheck. lenient_xml downgrades 'not well-formed XML' in
    content documents to warnings (some source EPUBs use HTML entities)."""
    rep = Report()
    path = Path(path)
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, FileNotFoundError) as e:
        rep.errors.append(f"cannot open as zip: {e}")
        return rep
    with zf:
        infos = zf.infolist()
        names = [i.filename for i in infos]
        if len(set(names)) != len(names):
            rep.errors.append("duplicate entries in zip")
        if not infos or infos[0].filename != "mimetype":
            rep.errors.append("first zip entry is not 'mimetype'")
        else:
            if infos[0].compress_type != zipfile.ZIP_STORED:
                rep.errors.append("mimetype is compressed (must be stored)")
            if zf.read("mimetype").strip() != MIMETYPE:
                rep.errors.append("mimetype content is not application/epub+zip")
        bad = zf.testzip()
        if bad:
            rep.errors.append(f"corrupt zip entry: {bad}")
    try:
        ep = Epub.open(path)
    except (EpubError, etree.XMLSyntaxError) as e:
        rep.errors.append(str(e))
        return rep
    names = set(ep.entries)
    # XML well-formedness
    content_paths = {m.path for m in ep.manifest.values() if m.media_type in XHTML_TYPES}
    for name, data in ep.entries.items():
        if not name.lower().endswith((".xml", ".opf", ".ncx", ".xhtml", ".html", ".htm")):
            continue
        try:
            parse_xml(data)
        except etree.XMLSyntaxError as e:
            msg = f"{name}: not well-formed XML ({str(e)[:90]})"
            if lenient_xml and name in content_paths:
                rep.warnings.append(msg)
            else:
                rep.errors.append(msg)
    # OPF structure
    try:
        opf = parse_xml(ep.entries[ep.opf_path], lenient=True).getroot()
    except etree.XMLSyntaxError as e:
        rep.errors.append(f"OPF unreadable: {e}")
        return rep
    for tag in ("title", "language", "identifier"):
        if opf.find(f".//{{{NS_DC}}}{tag}") is None:
            rep.warnings.append(f"OPF metadata has no dc:{tag}")
    ids = [it.get("id") for it in opf.iterfind(f".//{{{NS_OPF}}}manifest/{{{NS_OPF}}}item")]
    if len(set(ids)) != len(ids):
        rep.errors.append("duplicate manifest ids")
    if not ep.manifest:
        rep.errors.append("manifest is empty")
    for m in ep.manifest.values():
        if m.path not in names:
            rep.errors.append(f"manifest href does not resolve: {m.href} (id {m.id})")
    if not ep.spine:
        rep.errors.append("spine is empty")
    for idref in ep.spine:
        if idref not in ep.manifest:
            rep.errors.append(f"spine idref not in manifest: {idref}")
    if ep.toc_id and ep.toc_id not in ep.manifest:
        rep.errors.append(f"spine toc={ep.toc_id} not in manifest")
    manifest_paths = {m.path for m in ep.manifest.values()}
    for n in sorted(names):
        if n in manifest_paths or n == "mimetype" or n.startswith("META-INF/") or n == ep.opf_path:
            continue
        rep.warnings.append(f"file not in manifest: {n}")
    # local references from content documents
    missing: dict[str, int] = {}
    for m in ep.manifest.values():
        if m.media_type not in XHTML_TYPES or m.path not in names:
            continue
        try:
            root = parse_xml(ep.entries[m.path], lenient=True).getroot()
        except etree.XMLSyntaxError:
            continue
        base = posixpath.dirname(m.path)
        for el in root.iter():
            if not isinstance(el.tag, str):
                continue
            for attr in ("href", "src"):
                v = el.get(attr)
                if v is None:
                    continue
                target = resolve_href(base, v)
                if target and target not in names:
                    missing[f"{m.path} -> {v}"] = 1
    for k in sorted(missing)[:50]:
        rep.warnings.append(f"reference to a missing file: {k}")
    if len(missing) > 50:
        rep.warnings.append(f"... and {len(missing) - 50} more missing references")
    return rep

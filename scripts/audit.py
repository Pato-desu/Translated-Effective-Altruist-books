"""Audit a translated EPUB against its original (SPEC F5).

Per content file of the original (split files of the translation are grouped back): how much of the
translation is still in the source language, external links that did not survive, ids that vanished,
internal links that no longer resolve, and files that are empty or much shorter than the original.
Writes `reports/audit-<book>-<lang>.md`."""
from __future__ import annotations

import posixpath
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urldefrag

import config
import epubcore
import qa
import segment

_EXT = re.compile(r"^(?:https?:|mailto:|ftp:|//)", re.I)
_SPLIT = re.compile(r"^(?P<stem>.*)_split_\d+(?P<ext>\.[^./]+)$")
ENGLISH_FLAG = 0.10      # a file whose translation is >= 10% source language is flagged
SHORT_FLAG = 0.35        # translated text shorter than this share of the original (es) is flagged
MAX_SPANS = 3


@dataclass
class FileAudit:
    path: str
    translated_paths: list[str]
    title: str = ""
    src_units: int = 0
    tr_units: int = 0
    src_chars: int = 0
    tr_chars: int = 0
    english_units: int = 0
    english_chars: int = 0
    spans: list[str] = field(default_factory=list)
    ext_links_src: int = 0
    ext_links_missing: list[str] = field(default_factory=list)
    ids_missing: list[str] = field(default_factory=list)
    broken_links: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    @property
    def english_share(self) -> float:
        return self.english_chars / self.tr_chars if self.tr_chars else 0.0


def _tree(data: bytes):
    return epubcore.parse_xml(data, lenient=True)


def _local(el) -> str:
    t = el.tag
    return t.rsplit("}", 1)[-1] if isinstance(t, str) else ""


def _links_ids(root):
    hrefs, ids = [], set()
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        h = el.get("href")
        if h is not None and _local(el) in ("a", "area"):
            hrefs.append(h.strip())
        for k in ("id", "name"):
            v = el.get(k)
            if v:
                ids.add(v)
    return hrefs, ids


def _title(root) -> str:
    """First heading (or <title>) of a content file, to make the tables readable."""
    for name in ("h1", "h2", "h3", "title"):
        for el in root.iter():
            if isinstance(el.tag, str) and _local(el) == name:
                t = re.sub(r"\s+", " ", "".join(el.itertext())).strip()
                if t:
                    return t[:50]
    return ""


def is_untranslated(text: str, lang: str) -> bool:
    """True when a translated unit looks like it is still in the source language."""
    clean = qa._clean(text).strip()
    words = qa._WORD.findall(clean)
    if len(words) < 4:
        return False
    if lang == "zh":
        return not qa._CJK.search(clean)
    n, r = qa._en_ratio(text)
    return (n >= 6 and r >= 0.2) or (3 <= n < 6 and r >= 0.34)


def _units(data: bytes, prefix: str):
    return segment.open_markup(data, prefix).units


def match_files(src: epubcore.Epub, tr: epubcore.Epub) -> dict[str, list[str]]:
    """Original content path -> translated paths (a file the translation split in parts maps to all parts)."""
    tr_paths = [m.path for m in tr.manifest.values() if m.media_type in epubcore.XHTML_TYPES]
    parts: dict[str, list[str]] = {}
    for p in tr_paths:
        m = _SPLIT.match(p)
        parts.setdefault(m.group("stem") + m.group("ext") if m else p, []).append(p)
    out = {}
    for m in src.manifest.values():
        if m.media_type in epubcore.XHTML_TYPES:
            out[m.path] = sorted(parts.get(m.path, []))
    return out


def audit_epubs(src_path: Path, tr_path: Path, lang: str) -> dict:
    src, tr = epubcore.Epub.open(src_path), epubcore.Epub.open(tr_path)
    mapping = match_files(src, tr)
    tr_ids: dict[str, set[str]] = {}
    tr_trees: dict[str, tuple[list[str], set[str]]] = {}
    for p in {x for v in mapping.values() for x in v}:
        tr_trees[p] = _links_ids(_tree(tr.entries[p]).getroot())
        tr_ids[p] = tr_trees[p][1]
    all_tr_paths = {m.path for m in tr.manifest.values()}
    files: list[FileAudit] = []
    for path, tpaths in mapping.items():
        fa = FileAudit(path, tpaths)
        sdata = src.entries[path]
        s_units = [u for u in _units(sdata, "s") if segment.has_letters(u.src)]
        fa.src_units = len(s_units)
        fa.src_chars = sum(len(segment.visible_text(u.src)) for u in s_units)
        s_root = _tree(sdata).getroot()
        fa.title = _title(s_root)
        s_hrefs, s_ids = _links_ids(s_root)
        s_ext = Counter(h for h in s_hrefs if _EXT.match(h))
        fa.ext_links_src = sum(s_ext.values())
        t_ext, t_ids, t_units = Counter(), set(), []
        for tp in tpaths:
            t_units += [u for u in _units(tr.entries[tp], "t") if segment.has_letters(u.src)]
            hrefs, ids = tr_trees[tp]
            t_ext.update(h for h in hrefs if _EXT.match(h))
            t_ids |= ids
            base = posixpath.dirname(tp)
            for h in hrefs:
                if _EXT.match(h) or h.lower().startswith(("javascript:", "data:")):
                    continue
                target = tp if h.startswith("#") else epubcore.resolve_href(base, h)
                frag = unquote(urldefrag(h)[1])
                if target is None:
                    continue
                if target not in all_tr_paths:
                    fa.broken_links.append(h)
                elif frag and target in tr_ids and frag not in tr_ids[target]:
                    fa.broken_links.append(h)
                elif frag and target not in tr_ids:
                    ids_t = _links_ids(_tree(tr.entries[target]).getroot())[1] if target in tr.entries else set()
                    tr_ids[target] = ids_t
                    if frag not in ids_t:
                        fa.broken_links.append(h)
        fa.tr_units = len(t_units)
        fa.tr_chars = sum(len(segment.visible_text(u.src)) for u in t_units)
        for u in t_units:
            if is_untranslated(u.src, lang):
                n = len(segment.visible_text(u.src))
                fa.english_units += 1
                fa.english_chars += n
                if len(fa.spans) < MAX_SPANS:
                    fa.spans.append(re.sub(r"\s+", " ", segment.visible_text(u.src)).strip()[:110])
        fa.ext_links_missing = sorted((s_ext - t_ext).elements())
        fa.ids_missing = sorted(s_ids - t_ids) if tpaths else sorted(s_ids)
        fa.broken_links = sorted(set(fa.broken_links))
        # flags
        if not tpaths and fa.src_chars:
            fa.flags.append("no translated file")
        elif fa.src_chars >= 200 and fa.tr_chars < 0.05 * fa.src_chars:
            fa.flags.append("empty in the translation")
        elif lang == "es" and fa.src_chars >= 1500 and fa.tr_chars < SHORT_FLAG * fa.src_chars:
            fa.flags.append(f"much shorter than the original ({fa.tr_chars / fa.src_chars:.0%})")
        if fa.english_share >= ENGLISH_FLAG:
            fa.flags.append(f"{fa.english_share:.0%} still in English")
        if fa.ext_links_missing:
            fa.flags.append(f"{len(fa.ext_links_missing)} of {fa.ext_links_src} external links lost")
        if len(fa.ids_missing) > 0:
            fa.flags.append(f"{len(fa.ids_missing)} ids lost")
        if fa.broken_links:
            fa.flags.append(f"{len(fa.broken_links)} links no longer resolve")
        files.append(fa)
    return {"src": src_path, "tr": tr_path, "lang": lang, "files": files,
            "src_spine": [src.manifest[i].path for i in src.spine if i in src.manifest]}


def totals(res: dict) -> dict:
    fs: list[FileAudit] = res["files"]
    ext = sum(f.ext_links_src for f in fs)
    lost = sum(len(f.ext_links_missing) for f in fs)
    tr_chars = sum(f.tr_chars for f in fs)
    return {
        "files": len(fs), "flagged": sum(1 for f in fs if f.flags),
        "src_chars": sum(f.src_chars for f in fs), "tr_chars": tr_chars,
        "english_units": sum(f.english_units for f in fs),
        "english_chars": sum(f.english_chars for f in fs),
        "english_share": (sum(f.english_chars for f in fs) / tr_chars) if tr_chars else 0.0,
        "ext_links": ext, "ext_lost": lost,
        "ext_kept": (1 - lost / ext) if ext else 1.0,
        "ids_lost": sum(len(f.ids_missing) for f in fs),
        "broken": sum(len(f.broken_links) for f in fs),
        "empty": sum(1 for f in fs if "empty in the translation" in f.flags or "no translated file" in f.flags),
    }


def _md_cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ")


def _t(f: FileAudit) -> str:
    return f" ({_md_cell(f.title)})" if f.title else ""


def render_report(res: dict, title: str) -> str:
    fs: list[FileAudit] = res["files"]
    t = totals(res)
    order = {p: i for i, p in enumerate(res["src_spine"])}
    fs = sorted(fs, key=lambda f: order.get(f.path, 10**6))
    L = [f"# Audit: {title} ({res['lang']})", "",
         f"Original: `{res['src'].name}`  ",
         f"Translation: `{res['tr'].name}`  ",
         "Generated by `python scripts/epub.py audit`. Regenerate it after any change to the translation.", "",
         "## Summary", "",
         f"- Content files compared: {t['files']}; flagged: {t['flagged']}; empty or missing in the translation: {t['empty']}.",
         f"- Text: {t['src_chars']:,} visible characters in the original, {t['tr_chars']:,} in the translation.",
         f"- Still in the source language: {t['english_units']:,} units, {t['english_chars']:,} characters "
         f"({t['english_share']:.1%} of the translation).",
         f"- External links: {t['ext_links'] - t['ext_lost']:,} of {t['ext_links']:,} kept ({t['ext_kept']:.1%}); "
         f"{t['ext_lost']:,} lost.",
         f"- Ids lost: {t['ids_lost']:,}. Links that no longer resolve: {t['broken']:,}.", ""]
    flagged = [f for f in fs if f.flags]
    L += ["## Flagged files", ""]
    if not flagged:
        L += ["None.", ""]
    else:
        L += ["| File | Original chars | Translated chars | English share | Flags |", "|---|---:|---:|---:|---|"]
        for f in flagged:
            L.append(f"| `{_md_cell(f.path)}`{_t(f)} | {f.src_chars:,} | {f.tr_chars:,} | {f.english_share:.0%} | "
                     f"{_md_cell('; '.join(f.flags))} |")
        L.append("")
    eng = sorted((f for f in fs if f.english_units), key=lambda f: -f.english_chars)
    L += ["## Untranslated spans", "",
          "Files with the most source-language text left (up to three examples each; at most 25 files).", ""]
    if not eng:
        L += ["None found.", ""]
    for f in eng[:25]:
        L.append(f"- `{f.path}`{_t(f)}: {f.english_units} units, {f.english_chars:,} characters ({f.english_share:.0%} of the file)")
        for s in f.spans:
            L.append(f"  - \"{s}\"")
    if eng:
        L.append("")
    lost = sorted((f for f in fs if f.ext_links_missing), key=lambda f: -len(f.ext_links_missing))
    L += ["## Lost external links", ""]
    if not lost:
        L += ["None.", ""]
    else:
        L += ["| File | Original links | Lost | Examples |", "|---|---:|---:|---|"]
        for f in lost[:40]:
            ex = ", ".join(f"`{_md_cell(h[:60])}`" for h in f.ext_links_missing[:2])
            L.append(f"| `{_md_cell(f.path)}` | {f.ext_links_src} | {len(f.ext_links_missing)} | {ex} |")
        if len(lost) > 40:
            L.append(f"| ... {len(lost) - 40} more files | | | |")
        L.append("")
    bad = [f for f in fs if f.broken_links or f.ids_missing]
    L += ["## Lost ids and broken internal links", ""]
    if not bad:
        L += ["None.", ""]
    else:
        L += ["| File | Ids lost | Links not resolving | Examples |", "|---|---:|---:|---|"]
        for f in bad[:40]:
            ex = ", ".join(f"`{_md_cell(x[:40])}`" for x in (f.broken_links[:2] or f.ids_missing[:2]))
            L.append(f"| `{_md_cell(f.path)}` | {len(f.ids_missing)} | {len(f.broken_links)} | {ex} |")
        if len(bad) > 40:
            L.append(f"| ... {len(bad) - 40} more files | | | |")
        L.append("")
    L += ["## All files", "", "| File | Units (orig/transl.) | Chars (orig/transl.) | English share | Ext. links lost |",
          "|---|---:|---:|---:|---:|"]
    for f in fs:
        L.append(f"| `{_md_cell(f.path)}` | {f.src_units}/{f.tr_units} | {f.src_chars:,}/{f.tr_chars:,} | "
                 f"{f.english_share:.0%} | {len(f.ext_links_missing)}/{f.ext_links_src} |")
    L.append("")
    return "\n".join(L)


def find_pair(book: str, lang: str, root: Path = config.ROOT) -> tuple[Path, Path]:
    """Original (resolved like the other commands) and the translated EPUB in the language folder."""
    slug, src = config.resolve_book(book, root)
    folder = root / config.lang_cfg(lang)["folder"]
    if not folder.is_dir():
        raise SystemExit(f"no folder {folder.name}/ yet")
    cands = sorted(folder.glob("*.epub"))
    if not cands:
        raise SystemExit(f"no translated EPUB in {folder.name}/")
    # same file name wins; otherwise the file whose author part matches; otherwise the only one
    for c in cands:
        if c.name == src.name:
            return src, c
    author = src.stem.rsplit(" - ", 1)[-1].lower()
    same = [c for c in cands if c.stem.rsplit(" - ", 1)[-1].lower() == author]
    if len(same) == 1:
        return src, same[0]
    if len(cands) == 1:
        return src, cands[0]
    raise SystemExit(f"cannot tell which EPUB in {folder.name}/ translates {src.name}; pass the path with --translated")


def report_path(slug: str, lang: str, root: Path = config.ROOT) -> Path:
    return root / "reports" / f"audit-{slug}-{lang}.md"


def run(book: str, lang: str, translated: str | None = None, out: str | None = None,
        root: Path = config.ROOT) -> tuple[Path, dict]:
    slug, src = config.resolve_book(book, root)
    if translated:
        tr = Path(translated)
    else:
        src, tr = find_pair(book, lang, root)
    res = audit_epubs(src, tr, lang)
    path = Path(out) if out else report_path(slug, lang, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_report(res, src.stem), encoding="utf-8")
    return path, res

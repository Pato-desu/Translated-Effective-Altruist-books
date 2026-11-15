"""Split a source into committed batch files, merge translated batches back (SPEC F3, F2).

Layout under work/<slug>/<lang>/:
  index.json            source hash, file map, list of batches
  batch-0001.json       {"units": [{"id", "text", "tag"?}]}   what a translator receives
  batch-0001.out.json   {"units": [{"id", "text"}]}           what a translator writes
  batch-0001.qa.json    QA result written by `epub.py qa`"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import config
import epubcore
import qa as qamod
import segment

_CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
SUPPORTED_FILES = (".md", ".markdown", ".html", ".htm", ".xhtml", ".txt", ".text")


def weight(text: str) -> int:
    """Batch budget cost of a text: CJK characters weigh more (more tokens per character)."""
    cjk = len(_CJK.findall(text))
    return len(text) - cjk + cjk * config.CJK_WEIGHT


def build_batches(units: list[dict], budget: int = config.BATCH_CHARS) -> list[list[dict]]:
    """Group units in order up to the budget. A unit above the budget gets a batch of its own."""
    batches: list[list[dict]] = []
    cur: list[dict] = []
    used = 0
    for u in units:
        w = weight(u["text"])
        if cur and used + w > budget:
            batches.append(cur)
            cur, used = [], 0
        cur.append(u)
        used += w
    if cur:
        batches.append(cur)
    return batches


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def _write_if_changed(path: Path, text: str) -> bool:
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.write_text(text, encoding="utf-8")
    return True


def batch_name(n: int, kind: str = "") -> str:
    return f"batch-{n:04d}{'.' + kind if kind else ''}.json"


class Source:
    """A source file opened for segmenting: an EPUB or a single supported file."""

    def __init__(self, path: Path, html_txt: bool = False):
        self.path = Path(path)
        self.html_txt = html_txt
        self.data = self.path.read_bytes()
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.is_epub = self.path.suffix.lower() == ".epub"
        if self.is_epub:
            self.epub = epubcore.Epub.open(self.path)
            self.docs = segment.EpubDocs(self.epub)
        else:
            if self.path.suffix.lower() not in SUPPORTED_FILES:
                raise SystemExit(f"unsupported source format: {self.path.name}")
            self.doc = segment.open_document(self.path.name, self.data, html_txt=html_txt)

    def units(self) -> list[segment.Unit]:
        return [u for _, u in self.docs.units()] if self.is_epub else list(self.doc.units)

    def files(self) -> dict[str, str]:
        return dict(self.docs.index) if self.is_epub else {"c000": self.path.name}


def split_source(src_path: Path, slug: str, lang: str, wdir: Path, rel_source: str,
                 budget: int = config.BATCH_CHARS) -> dict:
    config.lang_cfg(lang)
    src_path = Path(src_path)
    html_txt = src_path.suffix.lower() in (".txt", ".text") and segment.looks_like_html(src_path.read_bytes())
    src = Source(src_path, html_txt=html_txt)
    units = src.units()
    wdir.mkdir(parents=True, exist_ok=True)
    flat = []
    for u in units:
        d = {"id": u.id, "text": u.src}
        if u.tag not in ("", "p"):
            d["tag"] = u.tag
        flat.append(d)
    groups = build_batches(flat, budget)
    entries = []
    for n, g in enumerate(groups, 1):
        _write_if_changed(wdir / batch_name(n), _dump({
            "book": slug, "lang": lang, "source_lang": config.SOURCE_LANG, "batch": n, "units": g}))
        entries.append({"n": n, "file": batch_name(n), "units": len(g), "chars": sum(weight(x["text"]) for x in g)})
    index = {
        "version": 1, "book": slug, "lang": lang, "source": rel_source, "source_sha256": src.sha,
        "budget": budget, "unit_count": len(units), "files": src.files(), "batches": entries,
    }
    if html_txt:
        index["mode"] = "html"
    _write_if_changed(wdir / "index.json", _dump(index))
    stale = [p.name for p in wdir.glob("batch-*.json")
             if re.fullmatch(r"batch-(\d+)\.json", p.name) and int(p.name[6:10]) > len(groups)]
    index["stale_batch_files"] = stale   # not written to index.json; reported to the caller
    return index


def load_index(wdir: Path) -> dict:
    p = wdir / "index.json"
    if not p.is_file():
        raise SystemExit(f"no index.json in {wdir}; run split first")
    return json.loads(p.read_text(encoding="utf-8"))


def run_qa(wdir: Path, lang: str, glossary_path: Path | None = None, accept_ids=()) -> dict[int, qamod.Result]:
    """QA every batch that has an .out.json; writes batch-NNNN.qa.json. Returns results by batch number."""
    index = load_index(wdir)
    glossary = qamod.load_glossary(glossary_path)
    results: dict[int, qamod.Result] = {}
    for b in index["batches"]:
        outp = wdir / batch_name(b["n"], "out")
        if not outp.is_file():
            continue
        batch = json.loads((wdir / b["file"]).read_text(encoding="utf-8"))
        try:
            out = json.loads(outp.read_text(encoding="utf-8"))
            res = qamod.check_batch(batch, out, lang, glossary, accept_ids)
        except json.JSONDecodeError as e:
            res = qamod.Result(errors=[f"output is not valid JSON: {e}"])
        results[b["n"]] = res
        _write_if_changed(wdir / batch_name(b["n"], "qa"), _dump(res.to_json()))
    return results


def merge_source(src_path: Path, wdir: Path, lang: str, out_path: Path, *, force: bool = False,
                 use_qa: bool = True, allow_missing: bool = False, identity: bool = False,
                 glossary_path: Path | None = None, accept_ids=()) -> dict:
    """Rebuild the source with the translations applied. Returns a summary dict."""
    index = load_index(wdir)
    src = Source(src_path, html_txt=index.get("mode") == "html")
    if src.sha != index["source_sha256"] and not force:
        raise segment.MergeError("source file changed since split; split again (or use --force)")
    if out_path.exists() and not force:
        raise segment.MergeError(f"{out_path} exists; use --force to overwrite")
    cfg = config.lang_cfg(lang)
    units = src.units()
    src_text = {u.id: u.src for u in units}
    translations: dict[str, str] = {}
    skipped_batches: list[int] = []
    if identity:
        translations = dict(src_text)
    else:
        glossary = qamod.load_glossary(glossary_path)
        for b in index["batches"]:
            outp = wdir / batch_name(b["n"], "out")
            if not outp.is_file():
                continue
            batch = json.loads((wdir / b["file"]).read_text(encoding="utf-8"))
            for u in batch["units"]:
                if src_text.get(u["id"]) != u["text"]:
                    raise segment.MergeError(f"batch {b['n']} is stale: unit {u['id']} no longer matches the source")
            try:
                out = json.loads(outp.read_text(encoding="utf-8"))
                texts, _ = qamod.parse_out(out)
            except (json.JSONDecodeError, ValueError):
                skipped_batches.append(b["n"])
                continue
            if use_qa and not qamod.check_batch(batch, out, lang, glossary, accept_ids).ok:
                skipped_batches.append(b["n"])
                continue
            for u in batch["units"]:
                if isinstance(texts.get(u["id"]), str):
                    translations[u["id"]] = texts[u["id"]]
    missing = [i for i in src_text if i not in translations]
    if missing and not allow_missing:
        raise segment.MergeError(
            f"{len(missing)} of {len(src_text)} units have no passing translation "
            f"(failed QA: batches {skipped_batches or 'none'}; first missing: {', '.join(missing[:5])}); "
            "use --allow-missing to keep the source text there")
    tag = cfg["tag"]
    if src.is_epub:
        entries = dict(src.epub.entries)
        for path, doc in src.docs.docs.items():
            if not identity:
                doc.set_language(tag)
            entries[path] = doc.render(translations)
        epubcore.write_zip(entries, out_path)
        rep = epubcore.check(out_path, lenient_xml=True)
    else:
        if not identity:
            src.doc.set_language(tag)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(src.doc.render(translations))
        rep = None
    return {"units": len(src_text), "translated": len(translations) - len([1 for i in translations if i not in src_text]),
            "missing": len(missing), "skipped_batches": skipped_batches, "out": str(out_path),
            "check": None if rep is None else {"errors": rep.errors, "warnings": rep.warnings[:10]}}

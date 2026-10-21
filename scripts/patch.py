"""Patch an existing translated EPUB: re-translate only its units that are still in the source language.

    python scripts/patch.py split <book> <lang>   # batches of the untranslated units -> work/<slug>/<lang>-patch/
    python scripts/patch.py apply <book> <lang> [--out F]  # apply QA-passed outputs into the translated EPUB

`<book>` is as for epub.py (it names the original; the translated EPUB is found with the audit's finder). The
patch folder is an ordinary work folder (index.json, batch-NNNN.json, .out.json, dispatch.json), so
`epub.py status|next-batches|collect` work on it by pointing them at the patch folder with `--dir`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit  # noqa: E402
import batches  # noqa: E402
import config  # noqa: E402
import epubcore  # noqa: E402
import qa as qamod  # noqa: E402
import segment  # noqa: E402


def patch_dir(slug: str, lang: str, name: str = "patch") -> Path:
    return config.ROOT / "work" / slug / f"{lang}-{name}"


def split(book: str, lang: str, budget: int = config.BATCH_CHARS, ids: list[str] | None = None,
          name: str = "patch") -> dict:
    """Batches of the units of the translated EPUB that are still in the source language, or of the given unit
    ids (`--ids`, folder `<lang>-<name>`): the quality review's way to redo single units."""
    slug, src = config.resolve_book(book)
    _, tr = audit.find_pair(book, lang)
    s = batches.Source(tr)
    if ids is not None:
        want = set(ids)
        units = [u for u in s.units() if u.id in want]
        if len(units) != len(want):
            raise SystemExit(f"unit ids not found in the translated EPUB: {sorted(want - {u.id for u in units})[:5]}")
    else:
        units = [u for u in s.units() if segment.has_letters(u.src) and audit.is_untranslated(u.src, lang)]
    wdir = patch_dir(slug, lang, name)
    wdir.mkdir(parents=True, exist_ok=True)
    flat = [{"id": u.id, "text": u.src, **({"tag": u.tag} if u.tag not in ("", "p") else {})} for u in units]
    groups = batches.build_batches(flat, budget)
    entries = []
    for n, g in enumerate(groups, 1):
        batches._write_if_changed(wdir / batches.batch_name(n), batches._dump(
            {"book": slug, "lang": lang, "source_lang": config.SOURCE_LANG, "batch": n, "units": g}))
        entries.append({"n": n, "file": batches.batch_name(n), "units": len(g), "chars": sum(batches.weight(x["text"]) for x in g)})
    rel = tr.resolve().relative_to(config.ROOT).as_posix()
    index = {"version": 1, "book": slug, "lang": lang, "source": rel, "source_sha256": s.sha, "budget": budget,
             "unit_count": len(units), "files": s.files(), "batches": entries, "patch": True}
    batches._write_if_changed(wdir / "index.json", batches._dump(index))
    return index


def apply(book: str, lang: str, out: Path | None = None, glossary: Path | None = None, name: str = "patch") -> dict:
    slug, _ = config.resolve_book(book)
    _, tr = audit.find_pair(book, lang)
    wdir = patch_dir(slug, lang, name)
    index = batches.load_index(wdir)
    s = batches.Source(tr)
    if s.sha != index["source_sha256"]:
        raise segment.MergeError("translated EPUB changed since the patch split; split again")
    gl = qamod.load_glossary(glossary or config.ROOT / config.lang_cfg(lang)["glossary"])
    accept = batches_accept(wdir)
    src_text = {u.id: u.src for u in s.units()}
    tx, bad = {}, []
    for b in index["batches"]:
        outp = wdir / batches.batch_name(b["n"], "out")
        if not outp.is_file():
            continue
        batch = json.loads((wdir / b["file"]).read_text(encoding="utf-8"))
        o = json.loads(outp.read_text(encoding="utf-8"))
        if not qamod.check_batch(batch, o, lang, gl, accept).ok:
            bad.append(b["n"])
            continue
        texts, _ = qamod.parse_out(o)
        for u in batch["units"]:
            if src_text.get(u["id"]) == u["text"] and isinstance(texts.get(u["id"]), str):
                tx[u["id"]] = texts[u["id"]]
    entries = dict(s.epub.entries)
    for path, doc in s.docs.docs.items():
        entries[path] = doc.render({**src_text, **tx})     # untouched units keep their text
    out = out or tr
    epubcore.write_zip(entries, out)
    rep = epubcore.check(out, lenient_xml=True)
    return {"applied": len(tx), "total": index["unit_count"], "failed_batches": bad, "out": str(out), "ok": rep.ok, "errors": rep.errors[:5]}


def batches_accept(wdir: Path) -> list[str]:
    p = wdir / "qa-accept.txt"
    return [ln.strip() for ln in p.read_text().splitlines() if ln.strip() and not ln.startswith("#")] if p.is_file() else []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("split", "apply"):
        p = sub.add_parser(name)
        p.add_argument("book")
        p.add_argument("lang", choices=sorted(config.LANGS))
    sub.choices["apply"].add_argument("--out")
    for name in ("split", "apply"):
        sub.choices[name].add_argument("--name", default="patch", help="work folder suffix: work/<book>/<lang>-<name>")
    sub.choices["split"].add_argument("--ids", help="file with a JSON list of unit ids to redo (instead of the untranslated ones)")
    a = ap.parse_args(argv)
    if a.cmd == "split":
        ids = json.loads(Path(a.ids).read_text(encoding="utf-8")) if a.ids else None
        i = split(a.book, a.lang, ids=ids, name=a.name)
        print(f"{i['unit_count']} units in {len(i['batches'])} batches -> {patch_dir(i['book'], a.lang, a.name)}")
    else:
        print(apply(a.book, a.lang, Path(a.out) if a.out else None, name=a.name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

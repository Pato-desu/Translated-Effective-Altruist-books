"""Archive path (M4.2): one Drive-archive file (txt, html, md or pdf) into its language folder: a PDF becomes a book
(EPUB at the top of `<language folder>/`), shorter texts keep their format in `<language folder>/posts/` ([D21]).

    python scripts/archive.py prepare <file> <lang>   # prints the file to split (a PDF becomes work/<slug>/<slug>.md)
    python scripts/archive.py finish <file> <lang> [--force] [--allow-missing]

Between the two, translate as for any book: `epub.py split|begin|next-batches|collect|qa <prepared file> <lang>`.
Text, HTML and Markdown stay in their format ([D12]); a PDF is read as text into Markdown chapters and the
published result is one EPUB ([D12], [D15]). Scanned PDFs are refused by pdfread and skipped in QUEUE.md.
`finish` also keeps the English original in `English, Original/` (books) or `English, Original/posts/`, which is published with the translations.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batches  # noqa: E402
import config  # noqa: E402
import mdepub  # noqa: E402
import pdfread  # noqa: E402
import segment  # noqa: E402

SUPPORTED = (".txt", ".text", ".md", ".markdown", ".html", ".htm", ".xhtml", ".pdf")


POSTS = "posts"  # shorter texts live here; books sit at the top of the language folder ([D21])


def is_book(src: Path) -> bool:
    return Path(src).suffix.lower() in (".pdf", ".epub")


def archive_dir(lang: str, root: Path = config.ROOT, src: Path | None = None) -> Path:
    base = root / config.lang_cfg(lang)["folder"]
    return base if src is not None and is_book(src) else base / POSTS


def out_path(src: Path, lang: str, root: Path = config.ROOT) -> Path:
    src = Path(src)
    name = src.with_suffix(".epub").name if src.suffix.lower() == ".pdf" else src.name
    return archive_dir(lang, root, src) / name


def prepared_path(src: Path, root: Path = config.ROOT) -> Path:
    """Where the file to split lives: the source itself, for a PDF its Markdown chapters in work/, and for a
    word-per-line text its reflowed copy in work/ when `prepare` made one."""
    src = Path(src)
    slug = config.slugify(src.name)
    if src.suffix.lower() == ".pdf":
        return root / "work" / slug / f"{slug}.md"
    reflowed = root / "work" / slug / src.name
    return reflowed if reflowed.is_file() else src


def is_word_per_line(text: str) -> bool:
    """A PDF-to-text scrape that wrote one word per line, so a line is not a sentence: most lines and most of the
    text are single tokens (a web page with short menu lines and long paragraphs is not one)."""
    lines = [l for l in text.splitlines() if l.strip()]
    single = [l for l in lines if len(l.split()) <= 1]
    chars = sum(len(l) for l in lines) or 1
    return len(lines) >= 200 and len(single) >= 0.6 * len(lines) and sum(len(l) for l in single) >= 0.5 * chars


def reflow_words(text: str) -> str:
    """Join a word-per-line scrape back into its printed lines. In these scrapes a line that ends with a space closes
    a printed line, a bare line is one word of it, and a blank line stays a paragraph break. A scrape whose words are
    separated by bare carriage returns (`word\\t\\r\\xa0word`) keeps one paragraph per newline."""
    if re.search(r"\r(?!\n)", text):  # an empty word between two separators is a paragraph break
        paras = []
        for line in text.split("\n"):
            cur = []
            for w in re.split(r"[ \t\xa0]*\r(?!\n)[ \t\xa0]*", line):
                if w.strip():
                    cur.append(" ".join(w.replace("\xa0", " ").split()))
                elif cur:
                    paras.append(" ".join(cur))
                    cur = []
            paras.append(" ".join(cur))
        return "\n".join(paras)
    out, cur = [], []
    for line in text.split("\n"):
        if not line.strip():
            if cur:
                out.append(" ".join(cur))
                cur = []
            out.append("")
            continue
        cur.append(line.strip())
        if line.endswith((" ", "\t")):
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return re.sub(r" ([,.;:)])", r"\1", "\n".join(out))


def prepare(src: Path, root: Path = config.ROOT) -> Path:
    src = Path(src)
    if src.suffix.lower() not in SUPPORTED:
        raise SystemExit(f"unsupported archive format: {src.name}")
    md = prepared_path(src, root)
    if src.suffix.lower() == ".pdf":
        text, _ = pdfread.convert(src, src.stem)
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text(text, encoding="utf-8")
    elif src.suffix.lower() in (".txt", ".text"):
        with src.open(encoding="utf-8", errors="replace", newline="") as fh:  # keep bare \r: some scrapes split words with it
            text = fh.read()
        if is_word_per_line(text):  # translate printed lines, not single words; the original is kept as it is
            md = root / "work" / config.slugify(src.name) / src.name
            md.parent.mkdir(parents=True, exist_ok=True)
            md.write_text(reflow_words(text), encoding="utf-8")
    return md


def strip_cid(md: str) -> str:
    """Glyph codes pdfread could not decode, copied through by the translators: (cid:129) is a bullet, the rest go."""
    return re.sub(r"\(cid:\d+\)", "", md.replace("(cid:129)", "•"))


def keep_original(src: Path, root: Path = config.ROOT) -> Path:
    """Copy the English original into `English, Original/` (books) or its `posts/` (published like the translations).
    A file already under `English, Original/` stays where it is."""
    src = Path(src).resolve()
    originals = (root / config.SOURCE_DIR).resolve()
    if originals in src.parents:
        return src
    dst = (originals if is_book(src) else originals / POSTS) / src.name
    if not (dst.is_file() and dst.stat().st_size == src.stat().st_size):
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    return dst


def finish(src: Path, lang: str, root: Path = config.ROOT, *, force: bool = False, allow_missing: bool = False) -> Path:
    """Merge the translated batches of the prepared file and write the final file (an EPUB for a PDF)."""
    src = Path(src)
    prepared = prepared_path(src, root)
    wdir = config.work_dir(config.slugify(src.name), lang, root)
    out = out_path(src, lang, root)
    gl = root / config.lang_cfg(lang)["glossary"]
    ap = wdir / "qa-accept.txt"
    accept = [x.strip() for x in ap.read_text().splitlines() if x.strip() and not x.startswith("#")] if ap.is_file() else []
    if src.suffix.lower() != ".pdf":
        batches.merge_source(prepared, wdir, lang, out, force=force, allow_missing=allow_missing,
                             glossary_path=gl, accept_ids=accept)
        keep_original(src, root)
        return out
    if out.exists() and not force:
        raise segment.MergeError(f"{out} exists; use --force to overwrite")
    translated = wdir / f"{prepared.stem}.{lang}.md"
    batches.merge_source(prepared, wdir, lang, translated, force=True, allow_missing=allow_missing,
                         glossary_path=gl, accept_ids=accept)
    mdepub.build(strip_cid(translated.read_text(encoding="utf-8")), out, config.lang_cfg(lang)["tag"])
    keep_original(src, root)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "finish"):
        p = sub.add_parser(name)
        p.add_argument("file")
        p.add_argument("lang")
        if name == "finish":
            p.add_argument("--force", action="store_true")
            p.add_argument("--allow-missing", action="store_true")
    a = ap.parse_args(argv)
    config.lang_cfg(a.lang)
    try:
        if a.cmd == "prepare":
            print(prepare(Path(a.file)))
        else:
            print(finish(Path(a.file), a.lang, force=a.force, allow_missing=a.allow_missing))
    except (pdfread.PdfError, segment.MergeError) as e:
        print("failed:", e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

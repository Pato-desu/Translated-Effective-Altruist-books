"""Keep only books in the README tables; shorter archive texts live in ARCHIVE*.md (owner request 2026-10-30).

    python scripts/readme_split.py      # move non-book rows out of the READMEs, refresh the archive link line

A row is a book when its translated file is an EPUB and its title is not marked as a post. Everything else
(forum and blog posts, web pages, papers kept as text) goes to ARCHIVE.md / ARCHIVE.es.md / ARCHIVE.zh.md,
same columns, newest last. Idempotent.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# README -> (archive file, archive page header, table header, link line template)
PAGES = {
    "README.md": ("ARCHIVE.md",
                  "# Shorter texts from the EA Archive\n\n**English** · [Español](ARCHIVE.es.md) · [中文](ARCHIVE.zh.md)\n\n"
                  "Articles, forum and blog posts, web pages and papers from the [EA Archive](https://forum.effectivealtruism.org/posts/DndmvDGStD3gTfhXk/announcing-the-ea-archive), "
                  "translated with the same pipeline as the books. The books are in the [README](README.md).",
                  "| Text | Source | Language | Download |",
                  "Besides the books, {n} shorter texts (articles, forum and blog posts, papers) are translated: see [ARCHIVE.md](ARCHIVE.md)."),
    "README.es.md": ("ARCHIVE.es.md",
                     "# Textos breves del EA Archive\n\n[English](ARCHIVE.md) · **Español** · [中文](ARCHIVE.zh.md)\n\n"
                     "Artículos, publicaciones de foros y blogs, páginas web y papers del [EA Archive](https://forum.effectivealtruism.org/posts/DndmvDGStD3gTfhXk/announcing-the-ea-archive), "
                     "traducidos con el mismo proceso que los libros. Los libros están en el [README](README.es.md).",
                     "| Texto | Fuente | Idioma | Descarga |",
                     "Además de los libros, hay {n} textos breves traducidos (artículos, publicaciones de foros y blogs, papers): ver [ARCHIVE.es.md](ARCHIVE.es.md)."),
    "README.zh.md": ("ARCHIVE.zh.md",
                     "# EA Archive 短篇文本\n\n[English](ARCHIVE.md) · [Español](ARCHIVE.es.md) · **中文**\n\n"
                     "来自 [EA Archive](https://forum.effectivealtruism.org/posts/DndmvDGStD3gTfhXk/announcing-the-ea-archive) 的文章、论坛与博客帖子、网页和论文，"
                     "与书籍使用同一流程翻译。书籍见 [README](README.zh.md)。",
                     "| 文本 | 来源 | 语言 | 下载 |",
                     "除书籍外，另有 {n} 篇短篇文本（文章、论坛与博客帖子、论文）已翻译：见 [ARCHIVE.zh.md](ARCHIVE.zh.md)。"),
}
LINK_MARK = "<!-- archive-link -->"
TRANSLATED_EPUB = re.compile(r"\[(?!English|Inglés|英语)[^\]]* EPUB\]")


def is_book(row: str) -> bool:
    title = row.split("|")[1]
    return bool(TRANSLATED_EPUB.search(row)) and not re.search(r"\bpost\)", title, re.I)


def _table(lines: list[str], header_first: tuple[str, ...]) -> tuple[int, int]:
    start = next(i for i, l in enumerate(lines) if l.startswith("| ") and l.split("|")[1].strip() in header_first)
    end = start + 2
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    return start, end


def archive_rows(readme: str, root: Path = ROOT) -> list[str]:
    p = root / PAGES[readme][0]
    if not p.is_file():
        return []
    lines = p.read_text(encoding="utf-8").splitlines()
    s, e = _table(lines, ("Text", "Texto", "文本"))
    return lines[s + 2:e]


def write_archive(readme: str, rows: list[str], root: Path = ROOT) -> None:
    name, intro, header, _ = PAGES[readme]
    body = [intro, "", header, "| :--- | :--- | :--- | :--- |", *rows]
    (root / name).write_text("\n".join(body) + "\n", encoding="utf-8")


def add_archive_row(readme: str, row: str, root: Path = ROOT) -> bool:
    rows = archive_rows(readme, root)
    if row in rows:
        return False
    write_archive(readme, rows + [row], root)
    return True


def split(readme: str, root: Path = ROOT) -> int:
    """Move non-book rows of one README into its archive page and refresh the link line. Returns rows moved."""
    p = root / readme
    lines = p.read_text(encoding="utf-8").splitlines()
    s, e = _table(lines, ("Book", "Libro", "书名"))
    body = lines[s + 2:e]
    books = [r for r in body if is_book(r)]
    moved = [r for r in body if not is_book(r)]
    existing = archive_rows(readme, root)
    archive = existing + [r for r in moved if r not in existing]
    write_archive(readme, archive, root)
    rest = [l for l in lines[e:] if LINK_MARK not in l]
    while rest and not rest[0].strip():
        rest.pop(0)
    link = PAGES[readme][3].format(n=len(archive)) + " " + LINK_MARK
    out = lines[:s + 2] + books + ["", link, ""] + rest
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    return len(moved)


def main() -> int:
    for readme in PAGES:
        n = split(readme)
        print(f"{readme}: moved {n} rows; archive has {len(archive_rows(readme))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

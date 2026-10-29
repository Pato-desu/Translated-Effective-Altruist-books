"""Merge the per-language rows of the README book table into one row per book (owner request 2026-10-29).

    python scripts/readme_table.py            # rewrite README.md, README.es.md, README.zh.md in place

A book appears once: `| **Title** | Author | Spanish, English | [Spanish EPUB](..) · [English PDF](..) |`.
The old Notes column is dropped; the per-file notes go to reports/book-notes.tsv so nothing is lost.
Idempotent: a table that already has four columns is left alone.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADERS = {
    "README.md": ("| Book | Author | Language | Download |", "English"),
    "README.es.md": ("| Libro | Autor | Idioma | Descarga |", "Inglés"),
    "README.zh.md": ("| 书名 | 作者 | 语言 | 下载 |", "英语"),
}
LINK = re.compile(r"^\[(?P<fmt>[^\]]+)\]\((?P<url>.+)\)$")


def split_row(line: str) -> list[str]:
    cells = re.split(r"(?<!\\)\|", line.strip())[1:-1]
    return [c.strip() for c in cells]


def convert(name: str, notes: list[tuple]) -> bool:
    p = ROOT / name
    lines = p.read_text(encoding="utf-8").splitlines()
    head, english = HEADERS[name]
    start = next(i for i, l in enumerate(lines) if l.startswith("| ") and l.count("|") >= 6 and l.split("|")[1].strip() in ("Book", "Libro", "书名"))
    if lines[start].count("|") == 5:  # already four columns
        return False
    end = start + 2
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    groups: list[dict] = []
    index: dict[tuple, dict] = {}
    for l in lines[start + 2:end]:
        c = split_row(l)
        if len(c) != 5:
            raise SystemExit(f"{name}: unexpected row {l[:80]}")
        title, author, lang, dl, note = c
        notes.append((name, title, lang, dl, note))
        g = index.get((title, author))
        if g is None or lang in g["langs"]:
            g = {"title": title, "author": author, "langs": {}}
            groups.append(g)
            index[(title, author)] = g
        g["langs"][lang] = dl
    rows = []
    for g in groups:
        langs = sorted(g["langs"], key=lambda x: x == english)  # translations first, original last
        cell = " · ".join(_label(lang, g["langs"][lang]) for lang in langs)
        rows.append(f"| {g['title']} | {g['author']} | {', '.join(langs)} | {cell} |")
    new = [head, "| :--- | :--- | :--- | :--- |", *rows]
    p.write_text("\n".join(lines[:start] + new + lines[end:]) + "\n", encoding="utf-8")
    return True


def _label(lang: str, dl: str) -> str:
    m = LINK.match(dl)
    return f"[{lang} {m['fmt']}]({m['url']})" if m else dl


def main() -> int:
    notes: list[tuple] = []
    changed = [n for n in HEADERS if convert(n, notes)]
    if notes:
        out = ROOT / "reports" / "book-notes.tsv"
        seen = set()
        with out.open("w", encoding="utf-8") as fh:
            fh.write("readme\ttitle\tlanguage\tdownload\tnote\n")
            for row in notes:
                if row[0] == "README.md":
                    fh.write("\t".join(x.replace("\t", " ") for x in row) + "\n")
    print("rewrote", ", ".join(changed) or "nothing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

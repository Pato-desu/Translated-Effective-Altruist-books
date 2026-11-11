"""The public READMEs must mention every published EPUB (the owner cares most about them)."""
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
README_FILES = ("README.md", "README.es.md", "README.zh.md")


def _published_epubs():
    out = []
    for folder in ("Español", "Chinese"):
        out += sorted((ROOT / folder).rglob("*.epub"))
    # the English originals are a library too: every book file (EPUB, PDF, TXT) needs a README row
    out += sorted(p for p in (ROOT / "English, Original").rglob("*") if p.is_file() and p.suffix.lower() in {".epub", ".pdf", ".txt"})
    return out


def test_every_epub_is_listed_in_all_readmes():
    missing = []
    for name in README_FILES:
        text = (ROOT / name).read_text(encoding="utf-8")
        archive = ROOT / name.replace("README", "ARCHIVE")  # shorter texts are listed on the archive page
        if archive.is_file():
            text += archive.read_text(encoding="utf-8")
        for epub in _published_epubs():
            if quote(epub.relative_to(ROOT).as_posix()) not in text:
                missing.append(f"{name}: {epub.relative_to(ROOT)}")
    assert not missing, "Add these files to the README (books) or ARCHIVE page (shorter texts):\n" + "\n".join(missing)



def test_readme_tables_hold_only_books():
    """Owner request 2026-10-30: the README lists books; shorter texts belong on the ARCHIVE pages."""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import readme_split
    for name in README_FILES:
        lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
        s, e = readme_split._table(lines, ("Book", "Libro", "书名"))
        not_books = [l[:80] for l in lines[s + 2:e] if not readme_split.is_book(l)]
        assert not not_books, f"{name}: move these rows to the ARCHIVE page (python scripts/readme_split.py): {not_books}"


def test_books_together_posts_in_their_own_folder():
    """Owner request 2026-11-10 ([D21]): books at the top of each language folder, shorter texts in posts/."""
    wrong = []
    for folder in ("English, Original", "Español", "Chinese"):
        base = ROOT / folder
        assert not (base / "archive").exists(), f"{folder}/archive/ should be gone (books at the top, posts in posts/)"
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        page = (ROOT / "ARCHIVE.md").read_text(encoding="utf-8")
        for p in base.rglob("*"):
            if not p.is_file():
                continue
            link = quote(p.relative_to(ROOT).as_posix())
            in_posts = p.parent == base / "posts"
            if in_posts and link not in page:
                wrong.append(f"{p.relative_to(ROOT)} is in posts/ but not on ARCHIVE.md")
            if not in_posts and p.parent != base:
                wrong.append(f"{p.relative_to(ROOT)} is in an unexpected subfolder")
            if not in_posts and link not in readme:
                wrong.append(f"{p.relative_to(ROOT)} is a book file but has no README row")
    assert not wrong, "\n".join(wrong[:20])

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
        for epub in _published_epubs():
            if quote(epub.relative_to(ROOT).as_posix()) not in text:
                missing.append(f"{name}: {epub.relative_to(ROOT)}")
    assert not missing, "Add these books to the README (table or archive section):\n" + "\n".join(missing)


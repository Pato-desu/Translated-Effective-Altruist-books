"""Settings of the translation pipeline (SPEC section 5) and book/path helpers."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # the project folder

# --- numbers from SPEC section 5 ---
BATCH_CHARS = 8000          # [D7] character budget of one batch
MAX_BATCHES_PER_RUN = 10**6  # no cap: a run translates until the work is done or the usage limit cuts it off (owner, 2026-10-27)
MODEL = "haiku"             # [D2] first route
EFFORT = "low"
ESCALATE_MODEL = "sonnet"
MAX_BATCHES_SELF = 10**6    # no cap on the self route either (was 15)
GEMINI_MODEL = "flash-lite"          # alias: translate_gemini.py lists the models and picks the newest Flash-Lite (the cheapest)
GEMINI_ESCALATE_MODEL = "flash"      # alias: the newest Flash, for batches Flash-Lite failed twice
SAMPLE_RATE = 0.03
GEMINI_ENV = "GEMINI_API_KEY_TRANSLATIONS"   # name only; the value is never read here
CJK_WEIGHT = 3              # a CJK character counts as 3 characters of batch budget (more tokens per character)

SOURCE_LANG = "en"
SOURCE_DIR = "English, Original"
INBOX_DIR = "inbox"

# Per target language. length_ratio = target visible characters / source visible characters,
# for a whole batch. unit_slack widens it for a single unit (short or odd units vary a lot).
LANGS = {
    "es": {
        "name": "Spanish",
        "folder": "Español",
        "tag": "es",
        "length_ratio": (0.9, 1.5),
        "unit_slack": (0.5, 2.0),
        "glossary": "glossary.es.tsv",
    },
    "zh": {
        "name": "Chinese (Simplified)",
        "folder": "Chinese",
        "tag": "zh-Hans",
        "length_ratio": (0.25, 0.6),
        "unit_slack": (0.45, 2.0),
        "glossary": "glossary.zh.tsv",
    },
}


def lang_cfg(lang: str) -> dict:
    if lang not in LANGS:
        raise SystemExit(f"unknown target language {lang!r}; known: {', '.join(LANGS)}")
    return LANGS[lang]


def slugify(name: str) -> str:
    base = re.split(r"_ | - |: ", Path(name).stem, maxsplit=1)[0]
    s = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")
    return s or "book"


def resolve_book(book: str, root: Path = ROOT) -> tuple[str, Path]:
    """Return (slug, source path). `book` is a path, or part of a file name in
    `English, Original/` or `inbox/`, subfolders included (case-insensitive)."""
    p = Path(book)
    if p.is_file():
        return slugify(p.name), p.resolve()
    if (root / book).is_file():
        return slugify(book), (root / book).resolve()
    needle = book.lower()
    hits = []
    for d in (SOURCE_DIR, INBOX_DIR):
        folder = root / d
        if folder.is_dir():
            hits += [f for f in sorted(folder.rglob("*")) if f.is_file() and needle in f.name.lower()
                     and not f.name.endswith(".part")]
    if len(hits) == 1:
        return slugify(hits[0].name), hits[0].resolve()
    if not hits:
        raise SystemExit(f"no source file matches {book!r} in {SOURCE_DIR}/ or {INBOX_DIR}/")
    raise SystemExit(f"{book!r} is ambiguous: " + "; ".join(h.name for h in hits))


def work_dir(slug: str, lang: str, root: Path = ROOT) -> Path:
    return root / "work" / slug / lang

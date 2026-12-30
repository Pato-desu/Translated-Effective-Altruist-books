#!/usr/bin/env python3
"""Per-language GitHub releases and the README download block of the public repo ([D11], [D16]).

    python scripts/release.py readme            # rewrite the downloads block in README.md and README.es.md
    python scripts/release.py publish [--dry-run]   # one rolling release per language, EPUBs as assets (needs gh)

Each language gets one release with a fixed tag (`en-latest` for the English originals, `es-latest`, `zh-latest`), so its link never changes. Its assets are the
EPUBs of that language folder (every book file for English: EPUB, PDF, TXT); they are re-uploaded only when their content changed (a hash is kept in the release notes).
Never deletes a release, never touches other repositories. Exit 0 also when nothing changed or gh is unavailable."""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from config import LANGS, ROOT, SOURCE_DIR

REPO = "Pato-desu/Translated-Effective-Altruist-books"
START, END = "<!-- downloads:start -->", "<!-- downloads:end -->"
HASH_RX = re.compile(r"content-hash: ([0-9a-f]{16})")
TEXT = {
    "README.md": {"title": "Download everything in one language",
                  "intro": "Each language has one release with all its books as files. To get a single book, use its link in the table below.",
                  "names": {"en": "English (originals)", "es": "Spanish", "zh": "Chinese"}, "one": "book", "many": "books", "link": "download all", "texts": "{b} books and {t} shorter texts"},
    "README.es.md": {"title": "Descargar todo un idioma",
                     "intro": "Cada idioma tiene una release con todos sus libros. Para un solo libro, usa su enlace en la tabla de abajo.",
                     "names": {"en": "Inglés (originales)", "es": "Español", "zh": "Chino"}, "one": "libro", "many": "libros", "link": "descargar todos", "texts": "{b} libros y {t} textos breves"},
    "README.zh.md": {"title": "按语言整体下载",
                     "intro": "每种语言有一个发布版本（release），包含该语言的全部书籍。只想下载一本书，请用下方表格里的链接。",
                     "names": {"en": "英语（原版）", "es": "西班牙语", "zh": "中文"}, "one": "本", "many": "本", "link": "全部下载", "texts": "{b} 本书和 {t} 篇短篇文本"},
}


# The English originals are a library like the translated ones: same folder layout, README rows, release.
LIBRARIES = {"en": {"name": "English (original)", "folder": SOURCE_DIR, "tag": "en", "suffixes": {".epub", ".pdf", ".txt"}},
             **{k: {**v, "suffixes": {".epub"}} for k, v in LANGS.items()}}


def epubs(lang: str, root: Path = ROOT) -> list[Path]:
    """Release assets of a library: EPUBs for a translation, every book file for the English originals."""
    cfg = LIBRARIES[lang]
    d = root / cfg["folder"]
    if not d.is_dir():
        return []
    return sorted(p for p in d.rglob("*") if p.is_file() and p.suffix.lower() in cfg["suffixes"] and not p.name.startswith("."))


def tag(lang: str) -> str:
    return f"{LIBRARIES[lang]['tag'].split('-')[0]}-latest"


def content_hash(files: list[Path]) -> str:
    h = hashlib.sha256()
    for p in files:
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def block(readme: str, root: Path = ROOT) -> str:
    t = TEXT[readme]
    rows = [START, f"### {t['title']}", "", t["intro"], ""]
    for lang in LIBRARIES:
        files = epubs(lang, root)
        if not files:
            continue
        n = len(files)
        books = sum(1 for f in files if f.parent.name != "posts")  # [D21]: shorter texts live in posts/
        count = (t["texts"].format(b=books, t=n - books) if books < n
                 else f"{n} {t['one'] if n == 1 else t['many']}")
        rows.append(f"- **{t['names'][lang]}**: {count}, "
                    f"[{t['link']}](https://github.com/{REPO}/releases/tag/{tag(lang)})")
    rows.append(END)
    return "\n".join(rows)


def update_readmes(root: Path = ROOT) -> list[str]:
    """Insert or refresh the downloads block (right before the first '## ' heading after the intro). Returns changed files."""
    changed = []
    for name in TEXT:
        p = root / name
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8")
        new = block(name, root)
        if START in text and END in text:
            out = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: new, text, flags=re.S)
        else:
            m = re.search(r"^## ", text, flags=re.M)
            i = m.start() if m else len(text)
            out = text[:i] + new + "\n\n" + text[i:]
        if out != text:
            p.write_text(out, encoding="utf-8")
            changed.append(name)
    return changed


def gh(*args: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", check=check)


def sync_releases(root: Path = ROOT, dry_run: bool = False, log=print) -> int:
    if not shutil.which("gh") or gh("auth", "status").returncode != 0:
        log("release: gh missing or not signed in, releases skipped")
        return 0
    rc = 0
    for lang, cfg in LIBRARIES.items():
        files = epubs(lang, root)
        if not files:
            continue
        t, h = tag(lang), content_hash(files)
        view = gh("release", "view", t, "--repo", REPO, "--json", "body", "-q", ".body")
        exists = view.returncode == 0
        if exists and (m := HASH_RX.search(view.stdout or "")) and m.group(1) == h:
            log(f"release {t}: up to date")
            continue
        notes = (f"All {cfg['name']} book files of this repository, {len(files)} file(s). Replaced with the newest versions "
                 f"whenever a translation changes.\n\n" + "\n".join(f"- {p.name}" for p in files) + f"\n\ncontent-hash: {h}")
        if dry_run:
            log(f"release {t}: would {'update' if exists else 'create'} with {len(files)} files")
            continue
        stage = Path(tempfile.mkdtemp())

        def upload_path(p: Path) -> str:  # gh reads "path#label": stage a copy of names containing "#" under GitHub's asset name
            if "#" not in p.name:
                return str(p)
            q = stage / re.sub(r"\.{2,}", ".", re.sub(r"[^A-Za-z0-9._+-]+", ".", p.name)).strip(".")
            shutil.copy(p, q)
            return str(q)

        books, posts = files, []
        if len(files) > 900:  # a release holds at most 1000 assets: the shorter texts in posts/ go in one zip
            posts = [p for p in files if "posts" in p.parts]
            books = [p for p in files if "posts" not in p.parts]
        paths = [upload_path(p) for p in books]
        if posts:
            zp = stage / f"{lang}-posts.zip"
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                for p in posts:
                    z.write(p, p.relative_to(root / cfg["folder"]).as_posix())
            paths.append(str(zp))
        if exists:
            r = gh("release", "upload", t, *paths, "--clobber", "--repo", REPO)
            if r.returncode == 0:
                r = gh("release", "edit", t, "--notes", notes, "--repo", REPO)
        else:
            r = gh("release", "create", t, *paths, "--title", (f"{cfg['name']} books" if lang == "en" else f"{cfg['name']} translations"),
                   "--notes", notes, "--target", "main", "--repo", REPO)
        if r.returncode:
            log(f"release {t}: failed: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else r.returncode}")
            rc = 1
        else:
            log(f"release {t}: {'updated' if exists else 'created'} ({len(files)} files)")
    return rc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["readme", "publish"])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "readme":
        print("updated: " + (", ".join(update_readmes()) or "nothing changed"))
        return 0
    return sync_releases(dry_run=a.dry_run)


if __name__ == "__main__":
    sys.exit(main())

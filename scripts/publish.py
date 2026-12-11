#!/usr/bin/env python3
"""Mirror the public files of this project into the public repository's clone and push to its main (SPEC F15, [D11]).

    python scripts/publish.py <clone> [--branch main] [--remote origin] [--dry-run] [--no-push] [--prune]
    python scripts/publish.py --find        # print the clone of Translated-Effective-Altruist-books found next to this repo

Only the whitelist below is ever copied. Nothing else in the clone is touched (without --prune nothing is deleted).
Commits are normal; there is no force push anywhere. When nothing changed, nothing is committed or pushed.
After the push, release.py keeps one GitHub release per language (es-latest, zh-latest) with that language's EPUBs.
A file that looks like it holds a secret stops the whole publication. Exit codes: 0 done or nothing to do,
1 failed, 2 refused because of a possible secret."""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_REPO_NAME = "Translated-Effective-Altruist-books"
TRAILER = "Co-Authored-By: Claude <noreply@anthropic.com>"

# What is public ([D11], CLAUDE.md "Publishing"). Directory entries take every file below them.
PUBLIC_DIRS = ["English, Original", "Español", "Chinese", "reports"]
PUBLIC_FILES = ["README.md", "README.es.md", "README.zh.md", "ARCHIVE.md", "ARCHIVE.es.md", "ARCHIVE.zh.md", "QUEUE.md"]
PUBLIC_GLOBS = ["glossary.*.tsv", "*.epub"]          # matched at the top level of the project
EXCLUDE_NAMES = {"__pycache__", ".DS_Store", "Thumbs.db"}
EXCLUDE_GLOBS = ["*.tmp", "*.pyc", ".*"]
MAX_BYTES = 95 * 1024 * 1024                        # GitHub refuses files over 100 MB
SECRET_ENV = ["GEMINI_API_KEY_TRANSLATIONS", "GOOGLE_DRIVE_API_KEY", "DRIVE_API_KEY", "BUTLER_API_KEY", "GEMINI_API_KEY_ALIEN_LIES", "GEMINI_API_KEY_DECIMULATIONS"]
SECRET_PATTERNS = [
    re.compile(rb"AIza[0-9A-Za-z_\-]{35}"),                  # Google API key
    re.compile(rb"(?<![A-Za-z0-9])sk-[A-Za-z0-9_\-]{32,}"),                  # generic secret key
    re.compile(rb"gh[pousr]_[A-Za-z0-9]{36,}"),              # GitHub token
    re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(rb"(?i)(?:api[_-]?key|secret|token)\s*[:=]\s*['\"][A-Za-z0-9_\-]{24,}['\"]"),
]
TEXT_SUFFIXES = {".md", ".txt", ".tsv", ".json", ".csv", ".html", ".xhtml", ".htm", ".xml", ".opf", ".ncx", ".css", ".py"}


def _excluded(rel: Path) -> bool:
    for part in rel.parts:
        if part in EXCLUDE_NAMES or any(fnmatch.fnmatch(part, g) for g in EXCLUDE_GLOBS):
            return True
    return False


def public_files(root: Path = ROOT) -> list[Path]:
    """Relative paths of every public file that exists, sorted."""
    found: set[Path] = set()
    for d in PUBLIC_DIRS:
        base = root / d
        if base.is_dir():
            for p in base.rglob("*"):
                if p.is_file() and not p.is_symlink():
                    found.add(p.relative_to(root))
    for f in PUBLIC_FILES:
        if (root / f).is_file():
            found.add(Path(f))
    for p in root.iterdir():
        if p.is_file() and any(fnmatch.fnmatch(p.name, g) for g in PUBLIC_GLOBS):
            found.add(Path(p.name))
    return sorted(r for r in found if not _excluded(r))


def is_public(rel: Path) -> bool:
    """Would this relative path be copied? (used by prune and by the tests)"""
    if _excluded(rel):
        return False
    if len(rel.parts) == 1:
        return rel.name in PUBLIC_FILES or any(fnmatch.fnmatch(rel.name, g) for g in PUBLIC_GLOBS)
    return rel.parts[0] in PUBLIC_DIRS


def find_secrets(files: list[Path], root: Path = ROOT, environ=os.environ) -> list[str]:
    """Names of files that look like they hold a secret (never the secret itself)."""
    values = [v.encode() for k in SECRET_ENV if (v := environ.get(k, "")) and len(v) >= 8]
    bad = []
    for rel in files:
        p = root / rel
        if p.suffix.lower() not in TEXT_SUFFIXES and p.suffix.lower() != ".epub":
            continue
        blobs = [p.read_bytes()]
        if p.suffix.lower() == ".epub":
            import zipfile
            try:
                with zipfile.ZipFile(p) as z:
                    blobs = [z.read(n) for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm", ".opf", ".ncx", ".xml", ".css", ".txt"))]
            except zipfile.BadZipFile:
                blobs = []
        for data in blobs:
            if any(v in data for v in values) or any(rx.search(data) for rx in SECRET_PATTERNS):
                bad.append(rel.as_posix())
                break
    return bad


def git(clone: Path, *args: str, check: bool = True, env_extra: dict | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    env.update(env_extra or {})
    r = subprocess.run(["git", "-C", str(clone), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if check and r.returncode != 0:
        # never echo remote URLs with credentials: only the first line of stderr, scrubbed
        msg = re.sub(r"https?://[^@\s]*@", "https://***@", r.stderr.strip().splitlines()[0] if r.stderr.strip() else "")
        raise RuntimeError(f"git {args[0]} failed: {msg}")
    return r


def find_clone(start: Path = ROOT) -> Path | None:
    """The sibling clone whose origin is Translated-Effective-Altruist-books."""
    here = start.resolve()
    bases = []
    for up in [here, *here.parents][:4]:
        bases.append(up.parent)
    seen = set()
    for base in bases:
        if base in seen or not base.is_dir():
            continue
        seen.add(base)
        for d in sorted(base.iterdir()):
            if d.is_dir() and (d / ".git").exists() and d.resolve() != here:
                r = subprocess.run(["git", "-C", str(d), "remote", "get-url", "origin"], capture_output=True, text=True, encoding="utf-8", errors="replace")
                if r.returncode == 0 and PUBLIC_REPO_NAME.lower() in r.stdout.lower():
                    return d
    return None


def sync_files(files: list[Path], clone: Path, root: Path = ROOT, prune: bool = False) -> dict:
    """Copy the files that differ. Returns {"copied": [...], "removed": [...], "skipped": [...]}."""
    copied, removed, skipped = [], [], []
    for rel in files:
        src, dst = root / rel, clone / rel
        if src.stat().st_size > MAX_BYTES:
            skipped.append(f"{rel.as_posix()} (over 95 MB)")
            continue
        if dst.is_file() and dst.stat().st_size == src.stat().st_size and dst.read_bytes() == src.read_bytes():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        copied.append(rel.as_posix())
    if prune:
        keep = {r.as_posix() for r in files}
        for d in PUBLIC_DIRS:
            base = clone / d
            if base.is_dir():
                for p in sorted(base.rglob("*")):
                    rel = p.relative_to(clone)
                    if p.is_file() and rel.as_posix() not in keep and not _excluded(rel):
                        p.unlink()
                        removed.append(rel.as_posix())
    return {"copied": copied, "removed": removed, "skipped": skipped}


def publish(clone: Path, *, branch: str = "main", remote: str = "origin", message: str | None = None,
            dry_run: bool = False, push: bool = True, prune: bool = False, root: Path = ROOT,
            environ=os.environ, log=print) -> int:
    clone = Path(clone)
    if not (clone / ".git").exists():
        log(f"publish: {clone} is not a git clone")
        return 1
    files = public_files(root)
    if not files:
        log("publish: no public files found")
        return 0
    bad = find_secrets(files, root, environ)
    if bad:
        log("publish: REFUSED, possible secret in: " + ", ".join(bad[:10]))
        return 2
    try:
        git(clone, "fetch", remote, branch, check=False)
        cur = git(clone, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        if cur != branch:
            git(clone, "checkout", branch)
        if git(clone, "rev-parse", "--verify", f"{remote}/{branch}", check=False).returncode == 0:
            git(clone, "merge", "--ff-only", f"{remote}/{branch}")
        res = sync_files(files, clone, root, prune) if not dry_run else _plan(files, clone, root)
        for s in res["skipped"]:
            log(f"publish: skipped {s}")
        if dry_run:
            log(f"publish: dry run, would copy {len(res['copied'])} files")
            for c in res["copied"][:50]:
                log(f"  {c}")
            return 0
        paths = res["copied"] + res["removed"]
        if not paths:
            log("publish: nothing changed, nothing pushed")
            return 0
        git(clone, "add", "-A", "--", *paths)
        if git(clone, "diff", "--cached", "--quiet", check=False).returncode == 0:
            log("publish: nothing changed, nothing pushed")
            return 0
        msg = (message or _message(res)) + "\n\n" + TRAILER
        ident = []
        if not git(clone, "config", "user.name", check=False).stdout.strip():
            ident += ["-c", "user.name=Claude"]
        if not git(clone, "config", "user.email", check=False).stdout.strip():
            ident += ["-c", "user.email=noreply@anthropic.com"]
        subprocess.run(["git", "-C", str(clone), *ident, "commit", "-q", "-m", msg], check=True, capture_output=True,
                       env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        log(f"publish: committed {len(res['copied'])} added or changed and {len(res['removed'])} removed files")
        if not push:
            return 0
        for attempt in (1, 2):
            r = git(clone, "push", remote, f"HEAD:{branch}", check=False)
            if r.returncode == 0:
                log(f"publish: pushed to {remote}/{branch}")
                return 0
            if attempt == 1:
                git(clone, "pull", "--rebase", remote, branch)
        err = re.sub(r"https?://[^@\s]*@", "https://***@", r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "")
        log(f"publish: push failed: {err}")
        return 1
    except (RuntimeError, subprocess.CalledProcessError) as e:
        log(f"publish: failed: {e}")
        return 1


def _plan(files, clone, root):
    would = []
    for rel in files:
        dst = clone / rel
        if root.joinpath(rel).stat().st_size <= MAX_BYTES and not (dst.is_file() and dst.read_bytes() == (root / rel).read_bytes()):
            would.append(rel.as_posix())
    return {"copied": would, "removed": [], "skipped": []}


def _message(res: dict) -> str:
    n = len(res["copied"])
    top = sorted({p.split("/")[0] for p in res["copied"]})
    what = ", ".join(top[:4])
    return f"Update translations and reports ({n} files: {what})" + (f"; remove {len(res['removed'])}" if res["removed"] else "")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Mirror the public files to the public repo's main (normal commit, never forced).")
    ap.add_argument("clone", nargs="?", help="path of the public repo clone (default: found next to this repo)")
    ap.add_argument("--find", action="store_true", help="print the clone found and exit")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--message")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-push", action="store_true", help="commit but do not push")
    ap.add_argument("--prune", action="store_true", help="also remove files that left the public folders")
    a = ap.parse_args(argv)
    clone = Path(a.clone) if a.clone else find_clone()
    if a.find:
        print(clone or "")
        return 0 if clone else 1
    if not clone:
        print("publish: no clone of the public repo found; pass its path", file=sys.stderr)
        return 1
    import release
    if not a.dry_run:
        release.update_readmes()          # keep the download block of both READMEs current before copying them
    rc = publish(clone, branch=a.branch, remote=a.remote, message=a.message, dry_run=a.dry_run,
                 push=not a.no_push, prune=a.prune)
    if rc == 0 and not a.no_push:
        rc = release.sync_releases(dry_run=a.dry_run)   # one release per language, after main has the files
    return rc


if __name__ == "__main__":
    sys.exit(main())

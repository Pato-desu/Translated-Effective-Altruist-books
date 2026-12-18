"""Many small archive files per run (M4.3, [D19]): the queue's next open text files, start to finish.

    python scripts/mini.py next [--files N] [--max-kb K]   # fetch, prepare, split, begin, claim; prints the batch jobs as JSON
    python scripts/mini.py finish                         # collect; for every file whose batches all pass: finish,
                                                          # README rows in all three READMEs, tick QUEUE.md

In-flight files are kept in work/mini-run.json, committed, so a later run resumes them.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import config  # noqa: E402

STATE = ROOT / "work" / "mini-run.json"
QUEUE = ROOT / "QUEUE.md"
LINE = re.compile(r"^- \[ \] es · (?P<path>.+?) · (?P<id>[0-9A-Za-z_-]{25,}) · (?P<size>[\d.]+ (?:KB|MB)) · (?P<fmt>txt|md|html|htm)\b")
SITE = re.compile(r"\s+-\s+(EA Forum|LessWrong|AI Alignment Forum|Effective Altruism Forum)$")
LABELS = {  # README, (Spanish label, English label, header of the language column check)
    "README.md": ("Spanish", "English"),
    "README.es.md": ("Español", "Inglés"),
    "README.zh.md": ("西班牙语", "英语"),
}


def sh(*args: str) -> str:
    r = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}")
    return r.stdout


def load() -> dict:
    return json.loads(STATE.read_text()) if STATE.is_file() else {"files": []}


def save(state: dict) -> None:
    STATE.write_text(json.dumps(state, indent=1, ensure_ascii=False) + "\n")


def _kb(size: str) -> float:
    n, unit = size.split()
    return float(n) * (1000 if unit == "MB" else 1)


def open_lines(max_kb: float) -> list[dict]:
    out = []
    for line in QUEUE.read_text(encoding="utf-8").splitlines():
        m = LINE.match(line)
        if m and _kb(m["size"]) <= max_kb:
            out.append(m.groupdict())
    return out


def title_of(name: str) -> str:
    t = SITE.sub("", Path(name).stem)
    return re.sub(r"(^|\s)_(.+?)_(?=\s|$|[,.:;])", r"\1'\2'", t).replace("﹕", ":").strip()


def title_for(src: Path) -> str:
    """The README title: from the file name, or for numbered scrapes (`15.txt`) from the first text line."""
    t = title_of(src.name)
    if not re.fullmatch(r"[\d\s_-]+", t):
        return t
    for line in src.read_text(encoding="utf-8", errors="replace").splitlines():
        line = " ".join(line.split())
        if len(line) > 3:
            return (line[:90].rsplit(" ", 1)[0] + "…") if len(line) > 90 else line
    return t


def _ensure_src(f: dict) -> bool:
    """inbox/ is not committed: a fresh checkout refetches the source of an in-flight file."""
    src = ROOT / f["src"]
    if src.is_file():
        return True
    sh("scripts/drive.py", "fetch", f["id"])
    name = f["path"].split(" / ")[-1]
    hits = [h for h in (ROOT / "inbox").rglob(name) if h.is_file()]
    if not src.is_file() and hits:
        src.parent.mkdir(parents=True, exist_ok=True)
        hits[0].rename(src)
    return src.is_file()


DONE = re.compile(r"^- \[x\] es · (?P<path>.+?) · (?P<id>[0-9A-Za-z_-]{25,}) · (?P<size>[\d.]+ (?:KB|MB)) · ")


def _used(slug: str, name: str, taken: set) -> bool:
    return slug in taken or (ROOT / "work" / slug).exists() or (ROOT / "Español" / "posts" / name).exists()


def _orphan(slug: str, name: str, taken: set) -> bool:
    """work/<slug> was started for this very file, but the file is neither in flight nor finished."""
    index = ROOT / "work" / slug / "es" / "index.json"
    if slug in taken or not index.is_file() or (ROOT / "Español" / "posts" / name).exists():
        return False
    return json.loads(index.read_text(encoding="utf-8")).get("source") == f"inbox/{name}"


def _done_twin(slug: str, size: str) -> str | None:
    """Path of a ticked QUEUE.md line whose file has the same slug and size, if any."""
    for line in QUEUE.read_text(encoding="utf-8").splitlines():
        m = DONE.match(line)
        if m and m["size"] == size and config.slugify(m["path"].split(" / ")[-1]) == slug:
            return m["path"]
    return None


def cmd_next(files: int, max_kb: float) -> list[dict]:
    state = load()
    busy = {f["id"] for f in state["files"]}
    taken = {config.slugify(Path(f["src"]).name) for f in state["files"]}
    jobs = []
    for f in state["files"]:  # resume: claims of an earlier run that never got an output
        if not f.get("done") and _ensure_src(f):
            jobs += _claim(f, reclaim=True)
    for q in open_lines(max_kb):
        if len([f for f in state["files"] if not f.get("done")]) >= files:
            break
        if q["id"] in busy:
            continue
        name = q["path"].split(" / ")[-1]
        if re.fullmatch(r"[\d\s_-]+", Path(name).stem):  # numbered scrapes (13.txt) repeat across folders
            name = f"{q['path'].split(' / ')[0]} {name}"
        slug = config.slugify(name)
        if _orphan(slug, name, taken):  # claimed by an earlier run that lost track of it: resume, never redo
            f = {"id": q["id"], "src": f"inbox/{name}", "path": q["path"], "slug": slug}
            if _ensure_src(f):
                state["files"].append(f)
                taken.add(slug)
                jobs += _claim(f, reclaim=True)
                print(f"mini: {name}: resumed earlier work/{slug}", file=sys.stderr)
            continue
        if _used(slug, name, taken):
            dup = _done_twin(slug, q["size"])
            if dup:  # same name and size as a file already translated: the archive holds it twice
                tick(q["id"], f"duplicate of `{dup}` (same name and size), not translated again")
                print(f"mini: {name}: duplicate of {dup}, ticked", file=sys.stderr)
                continue
            name = f"{q['path'].split(' / ')[0]} {name}"  # same name, other file: prefix the folder
            slug = config.slugify(name)
            if _used(slug, name, taken):
                print(f"mini: skip {name}: slug {slug} or output already used", file=sys.stderr)
                continue
        try:
            sh("scripts/drive.py", "fetch", q["id"])
        except RuntimeError as e:  # e.g. Drive 403 for a file flagged as malware/spam: skip it, keep the wave going
            if "public download" in str(e) or "404" in str(e):
                skip(q["id"], f"skipped {dt.date.today().isoformat()}: Drive refuses the download ({'403' if '403' in str(e) else '404'})")
                print(f"mini: {name}: Drive refused the download, marked [-]", file=sys.stderr)
                continue
            raise
        src = ROOT / "inbox" / name
        fetched = ROOT / "inbox" / q["path"].split(" / ")[-1]
        if not src.is_file() and fetched.is_file() and fetched != src:
            fetched.rename(src)
        if not src.is_file():
            hits = list((ROOT / "inbox").rglob(name))
            if not hits:
                print(f"mini: fetch of {name} left no file", file=sys.stderr)
                continue
            src = hits[0]
        rel = src.relative_to(ROOT).as_posix()
        prep = (ROOT / sh("scripts/archive.py", "prepare", rel, "es").strip()).resolve().relative_to(ROOT).as_posix()
        sh("scripts/epub.py", "split", prep, "es")
        sh("scripts/epub.py", "begin", prep, "es")
        f = {"id": q["id"], "src": rel, "path": q["path"], "slug": slug}
        if prep != rel:  # a word-per-line scrape is translated from its reflowed copy in work/
            f["prep"] = prep
        state["files"].append(f)
        taken.add(slug)
        jobs += _claim(f)
    save(state)
    return jobs


def _claim(f: dict, reclaim: bool = False) -> list[dict]:
    if f.get("done"):
        return []
    args = ["scripts/epub.py", "next-batches", f.get("prep", f["src"]), "es", "--claim", "--json"]
    if reclaim:
        args.append("--reclaim")
    wdir = ROOT / "work" / f["slug"] / "es"
    return [{"src": f.get("prep", f["src"]), "batch": (wdir / b["file"]).relative_to(ROOT).as_posix(),
             "out": (wdir / b["out"]).relative_to(ROOT).as_posix(), "model": b["model"]}
            for b in json.loads(sh(*args) or "[]")]


def add_rows(name_en: str, name_es: str, folder: str, title: str) -> None:
    """Archive texts are not books: their row goes to ARCHIVE*.md, not the README tables (owner request 2026-10-30)."""
    import readme_split
    for readme, (es, en) in LABELS.items():
        row = (f"| **{title}** | {folder} | {es}, {en} | [{es} TXT]({quote(name_es)}) · [{en} TXT]({quote(name_en)}) |")
        if quote(name_es) in (ROOT / readme).read_text(encoding="utf-8"):
            continue
        readme_split.add_archive_row(readme, row, ROOT)
        readme_split.split(readme, ROOT)


def tick(file_id: str, note: str) -> None:
    lines = QUEUE.read_text(encoding="utf-8").splitlines()
    for i, l in enumerate(lines):
        if f"· {file_id} ·" in l and l.startswith("- [ ]"):
            lines[i] = "- [x]" + l[5:] + " · " + note
    QUEUE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def skip(file_id: str, note: str) -> None:
    """Mark an open queue line as skipped (`[-]`) with the reason."""
    lines = QUEUE.read_text(encoding="utf-8").splitlines()
    for i, l in enumerate(lines):
        if f"· {file_id} ·" in l and l.startswith("- [ ]"):
            lines[i] = "- [-]" + l[5:] + " · " + note
    QUEUE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_finish() -> list[str]:
    state = load()
    done = []
    today = dt.date.today().isoformat()
    for f in state["files"]:
        if f.get("done") or not _ensure_src(f):
            continue
        idx = json.loads((ROOT / "work" / f["slug"] / "es" / "index.json").read_text())
        n = len(idx.get("batches", idx)) if isinstance(idx, (dict, list)) else 0
        sh("scripts/epub.py", "collect", f.get("prep", f["src"]), "es")
        passed = sum(1 for q in (ROOT / "work" / f["slug"] / "es").glob("batch-*.qa.json")
                     if json.loads(q.read_text()).get("ok"))
        if not n or passed < n:
            continue
        try:
            out = sh("scripts/archive.py", "finish", f["src"], "es", "--force").strip()
        except RuntimeError as ex:  # one file failing its merge must not hold up the others
            print(f"mini: {ex}", file=sys.stderr)
            continue
        name = Path(f["src"]).name
        folder = f["path"].split(" / ")[0]
        title = title_for(ROOT / f["src"])
        add_rows(f"English, Original/posts/{name}", f"Español/posts/{name}", folder, title)
        tick(f["id"], f"es done {today} ({n}/{n} batches, `Español/posts/{name}`)")
        with (ROOT / "sources.md").open("a", encoding="utf-8") as fh:
            fh.write(f"| {title} | EA Archive, Main content mini / {f['path'].rsplit(' / ', 1)[0]}, Drive id {f['id']}, "
                     f"via scripts/drive.py, original in `English, Original/posts/` | web page text; licence not stated | es (`Español/posts/`) |\n")
        f["done"] = today
        done.append(out)
    state["files"] = [f for f in state["files"] if not f.get("done")]
    save(state)
    return done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("next")
    n.add_argument("--files", type=int, default=20)
    n.add_argument("--max-kb", type=float, default=60)
    sub.add_parser("finish")
    a = ap.parse_args(argv)
    if a.cmd == "next":
        print(json.dumps(cmd_next(a.files, a.max_kb), indent=1, ensure_ascii=False))
    else:
        for o in cmd_finish():
            print("finished", o)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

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
LABELS = {
    "README.md": ("English", "Spanish", "Original English text from the EA Archive ({folder}), source of the Spanish translation.",
                  "Plain text, as in the archive (a saved web page, so menus and page furniture are included)."),
    "README.es.md": ("Inglés", "Español", "Original en inglés (texto) del Archivo EA ({folder}), fuente de la traducción española.",
                     "Texto plano, como en el archivo (una página web guardada, con menús y restos de la página)."),
    "README.zh.md": ("英语", "西班牙语", "EA Archive（{folder}）中的英文原文（文本），西班牙语译本的来源。",
                     "纯文本，与存档相同（保存的网页，包含菜单等页面元素）。"),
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
        if slug in taken or (ROOT / "work" / slug).exists() or (ROOT / "Español" / "archive" / name).exists():
            print(f"mini: skip {name}: slug {slug} or output already used", file=sys.stderr)
            continue
        sh("scripts/drive.py", "fetch", q["id"])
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
        sh("scripts/archive.py", "prepare", rel, "es")
        sh("scripts/epub.py", "split", rel, "es")
        sh("scripts/epub.py", "begin", rel, "es")
        f = {"id": q["id"], "src": rel, "path": q["path"], "slug": slug}
        state["files"].append(f)
        taken.add(slug)
        jobs += _claim(f)
    save(state)
    return jobs


def _claim(f: dict, reclaim: bool = False) -> list[dict]:
    if f.get("done"):
        return []
    args = ["scripts/epub.py", "next-batches", f["src"], "es", "--claim", "--json"]
    if reclaim:
        args.append("--reclaim")
    wdir = ROOT / "work" / f["slug"] / "es"
    return [{"src": f["src"], "batch": (wdir / b["file"]).relative_to(ROOT).as_posix(),
             "out": (wdir / b["out"]).relative_to(ROOT).as_posix(), "model": b["model"]}
            for b in json.loads(sh(*args) or "[]")]


def add_rows(name_en: str, name_es: str, folder: str, title: str) -> None:
    for readme, (en, es, note_en, note_es) in LABELS.items():
        p = ROOT / readme
        text = p.read_text(encoding="utf-8")
        rows = []
        for lang, rel, note in ((en, name_en, note_en.format(folder=folder)), (es, name_es, note_es)):
            if quote(rel) in text:
                continue
            rows.append((lang, f"| **{title}** | {folder} | {lang} | [TXT]({quote(rel)}) | {note} |"))
        lines = text.splitlines()
        for lang, row in rows:
            last = max((i for i, l in enumerate(lines) if l.startswith("|") and f"| {lang} |" in l), default=None)
            if last is None:
                last = max(i for i, l in enumerate(lines) if l.startswith("|"))
            lines.insert(last + 1, row)
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")


def tick(file_id: str, note: str) -> None:
    lines = QUEUE.read_text(encoding="utf-8").splitlines()
    for i, l in enumerate(lines):
        if f"· {file_id} ·" in l and l.startswith("- [ ]"):
            lines[i] = "- [x]" + l[5:] + " · " + note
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
        sh("scripts/epub.py", "collect", f["src"], "es")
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
        add_rows(f"English, Original/archive/{name}", f"Español/archive/{name}", folder, title)
        tick(f["id"], f"es done {today} ({n}/{n} batches, `Español/archive/{name}`)")
        with (ROOT / "sources.md").open("a", encoding="utf-8") as fh:
            fh.write(f"| {title} | EA Archive, Main content mini / {f['path'].rsplit(' / ', 1)[0]}, Drive id {f['id']}, "
                     f"via scripts/drive.py, original in `English, Original/archive/` | web page text; licence not stated | es (`Español/archive/`) |\n")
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

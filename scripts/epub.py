#!/usr/bin/env python3
"""EA books translation pipeline CLI (run from the project folder: python scripts/epub.py --help)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import batches  # noqa: E402
import config  # noqa: E402
import epubcore  # noqa: E402
import segment  # noqa: E402


def _rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(config.ROOT).as_posix()
    except ValueError:
        return str(p)


def cmd_check(a) -> int:
    bad = 0
    for p in a.epub:
        rep = epubcore.check(p, lenient_xml=a.lenient)
        print(f"{'OK  ' if rep.ok else 'FAIL'} {p}  ({len(rep.errors)} errors, {len(rep.warnings)} warnings)")
        for e in rep.errors:
            print("  error:", e)
        for w in rep.warnings[: (None if a.verbose else 5)]:
            print("  warning:", w)
        bad += not rep.ok
    return 1 if bad else 0


def cmd_info(a) -> int:
    ep = epubcore.Epub.open(a.epub)
    print(f"opf: {ep.opf_path}  files: {len(ep.entries)}  manifest: {len(ep.manifest)}  spine: {len(ep.spine)}")
    for i, idref in enumerate(ep.spine, 1):
        m = ep.manifest.get(idref)
        print(f"{i:4d} {idref} -> {m.path if m else '(missing)'}")
    return 0


def cmd_unpack(a) -> int:
    names = epubcore.unpack(a.epub, a.dir)
    print(f"unpacked {len(names)} files into {a.dir}")
    return 0


def cmd_pack(a) -> int:
    epubcore.pack(a.dir, a.epub)
    print(f"wrote {a.epub}")
    return 0


def cmd_split(a) -> int:
    slug, src = config.resolve_book(a.book)
    wdir = config.work_dir(slug, a.lang)
    idx = batches.split_source(src, slug, a.lang, wdir, _rel(src), a.budget)
    print(f"{slug}/{a.lang}: {idx['unit_count']} units in {len(idx['batches'])} batches "
          f"(budget {a.budget}) -> {_rel(wdir)}")
    if idx["stale_batch_files"]:
        print("  note: batch files beyond the new count are stale:", ", ".join(idx["stale_batch_files"]))
    return 0


def cmd_merge(a) -> int:
    slug, src = config.resolve_book(a.book)
    wdir = config.work_dir(slug, a.lang)
    out = Path(a.out) if a.out else config.ROOT / config.lang_cfg(a.lang)["folder"] / src.name
    gl = config.ROOT / config.lang_cfg(a.lang)["glossary"]
    ap = wdir / "qa-accept.txt"
    accept = [x.strip() for x in ap.read_text().splitlines() if x.strip() and not x.startswith("#")] if ap.is_file() else []
    try:
        r = batches.merge_source(src, wdir, a.lang, out, force=a.force, use_qa=not a.no_qa,
                                 allow_missing=a.allow_missing, identity=a.identity, glossary_path=gl,
                                 accept_ids=accept)
    except segment.MergeError as e:
        print("merge failed:", e, file=sys.stderr)
        return 1
    print(f"wrote {_rel(Path(r['out']))}: {r['units']} units, {r['missing']} left in the source language")
    if r["check"] and r["check"]["errors"]:
        print("  structural errors:", *r["check"]["errors"], sep="\n    ")
        return 1
    return 0


def cmd_qa(a) -> int:
    slug, _ = config.resolve_book(a.book)
    wdir = config.work_dir(slug, a.lang)
    accept = []
    ap = wdir / "qa-accept.txt"
    if ap.is_file():
        accept = [x.strip() for x in ap.read_text().splitlines() if x.strip() and not x.startswith("#")]
    gl = config.ROOT / config.lang_cfg(a.lang)["glossary"]
    res = batches.run_qa(wdir, a.lang, gl, accept)
    failed = {n: r for n, r in res.items() if not r.ok}
    print(f"{slug}/{a.lang}: {len(res)} translated batches checked, {len(res) - len(failed)} passed, {len(failed)} failed")
    for n, r in sorted(failed.items()):
        print(f"  batch {n}:")
        for e in r.errors[:8]:
            print("    ", e)
        if len(r.errors) > 8:
            print(f"     ... {len(r.errors) - 8} more")
    return 1 if failed else 0


def cmd_audit(a) -> int:
    import audit
    books = [a.book] if a.book else sorted(
        {config.slugify(p.name): p.name for p in (config.ROOT / config.SOURCE_DIR).glob("*.epub")}.values())
    if not books:
        print("no books to audit", file=sys.stderr)
        return 2
    langs = [a.lang] if a.lang else ["es"]
    for b in books:
        for lang in langs:
            path, res = audit.run(b, lang, translated=a.translated, out=a.out)
            t = audit.totals(res)
            print(f"{_rel(path)}: {t['files']} files, {t['flagged']} flagged, "
                  f"{t['english_share']:.1%} still in English, external links kept {t['ext_kept']:.1%}")
    return 0


def _state(a):
    import dispatch
    slug, _ = config.resolve_book(a.book)
    return dispatch.State(config.work_dir(slug, a.lang), a.lang)


def cmd_begin(a) -> int:
    run = _state(a).begin(a.run)
    print(f"run {run}: cap counters reset")
    return 0


def cmd_status(a) -> int:
    import dispatch
    if a.book:
        targets = [(a.book, a.lang)]
    else:
        targets = []
        for idx in sorted((config.ROOT / "work").glob("*/*/index.json")):
            targets.append((str(idx.parent.parent.name), idx.parent.name))
    if not targets:
        print("nothing split yet: run `epub.py split <book> <lang>` first")
        return 0
    for book, lang in targets:
        if book and lang is None:
            lang = "es"
        if a.book:
            st = _state(argparse.Namespace(book=book, lang=lang))
        else:
            st = dispatch.State(config.ROOT / "work" / book / lang, lang)
        s = st.status(a.cap)
        print(f"{s['book']}/{s['lang']}: {s['done']}/{s['total']} batches passed QA ({s['percent_done']}% of batches, "
              f"{s['percent_chars_done']}% of text); {s['retry']} to retry, {s['pending']} pending, {s['stuck']} stuck")
        print(f"  run {s['run']}: {s['run_attempts']}/{s['cap']} attempts used (self route {s['self_attempts']}/{s['self_cap']})")
        if s["next_step_counts"]:
            print("  next steps:", ", ".join(f"{k} x{v}" for k, v in s["next_step_counts"].items()))
        if s["stuck_batches"]:
            print("  stuck batches:", ", ".join(map(str, s["stuck_batches"][:20])))
        if s["disabled_routes"]:
            print("  disabled routes:", "; ".join(f"{r} ({why})" for r, why in s["disabled_routes"].items()))
    return 0


def cmd_next_batches(a) -> int:
    import json
    st = _state(a)
    routes = a.routes.split(",") if a.routes else None
    only = None
    if a.only:
        import translate_gemini
        only = translate_gemini.parse_batches(a.only)
    todo = st.next_batches(cap=a.cap, routes=routes, claim=a.claim, limit=a.limit, reclaim=a.reclaim, only=only)
    if a.json:
        print(json.dumps(todo, indent=1))
    else:
        for t in todo:
            print(f"{t['n']:>4} {t['file']} -> {t['out']}  {t['route']}:{t['model']}{' (retry)' if t['retry'] else ''}")
        if not todo:
            print("nothing to do within the cap")
    return 0


def cmd_collect(a) -> int:
    st = _state(a)
    done = st.collect()
    ok = sum(1 for _, x in done if x["ok"])
    print(f"judged {len(done)} new outputs: {ok} passed, {len(done) - ok} failed QA")
    for n, x in done:
        if not x["ok"]:
            print(f"  batch {n} failed ({x['errors']} errors); see {batches.batch_name(n, 'qa')}")
    return 0


def cmd_route(a) -> int:
    st = _state(a)
    if a.action == "disable":
        st.disable_route(a.route, a.reason or "disabled by the run")
    else:
        st.enable_route(a.route)
    print(f"route {a.route}: {a.action}d; disabled now: {sorted(st.data['disabled_routes']) or 'none'}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="epub.py", description="EA books translation pipeline (no Calibre).")
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="command")

    p = sub.add_parser("check", help="structural check of one or more EPUBs")
    p.add_argument("epub", nargs="+")
    p.add_argument("--lenient", action="store_true", help="HTML entities in content files are warnings")
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("info", help="list the spine of an EPUB")
    p.add_argument("epub")
    p.set_defaults(fn=cmd_info)

    p = sub.add_parser("unpack", help="unzip an EPUB into a folder")
    p.add_argument("epub")
    p.add_argument("dir")
    p.set_defaults(fn=cmd_unpack)

    p = sub.add_parser("pack", help="zip a folder into a valid EPUB (mimetype first, stored)")
    p.add_argument("dir")
    p.add_argument("epub")
    p.set_defaults(fn=cmd_pack)

    p = sub.add_parser("split", help="segment a book into batch files under work/<book>/<lang>/")
    p.add_argument("book", help="path, or part of a file name in 'English, Original/' or inbox/")
    p.add_argument("lang", choices=sorted(config.LANGS))
    p.add_argument("--budget", type=int, default=config.BATCH_CHARS)
    p.set_defaults(fn=cmd_split)

    p = sub.add_parser("merge", help="apply the translated batches and write the translated file")
    p.add_argument("book")
    p.add_argument("lang", choices=sorted(config.LANGS))
    p.add_argument("--out", help="output path (default: <language folder>/<source file name>)")
    p.add_argument("--force", action="store_true", help="overwrite the output / ignore a changed source")
    p.add_argument("--no-qa", action="store_true", help="do not re-run QA on the batches")
    p.add_argument("--allow-missing", action="store_true", help="keep the source text for untranslated units")
    p.add_argument("--identity", action="store_true", help="use the source as the translation (round-trip test)")
    p.set_defaults(fn=cmd_merge)

    p = sub.add_parser("qa", help="QA the translated batches (*.out.json) of a book")
    p.add_argument("book")
    p.add_argument("lang", choices=sorted(config.LANGS))
    p.set_defaults(fn=cmd_qa)

    p = sub.add_parser("audit", help="compare original and translated EPUB, write reports/audit-<book>-<lang>.md")
    p.add_argument("book", nargs="?", help="default: every EPUB in 'English, Original/'")
    p.add_argument("lang", nargs="?", choices=sorted(config.LANGS), help="default: es")
    p.add_argument("--translated", help="path of the translated EPUB (default: found in the language folder)")
    p.add_argument("--out", help="report path (default: reports/audit-<book>-<lang>.md)")
    p.set_defaults(fn=cmd_audit)

    def book_lang(p, optional=False):
        p.add_argument("book", nargs="?" if optional else None, help="path, or part of a file name in 'English, Original/' or inbox/")
        p.add_argument("lang", nargs="?" if optional else None, choices=sorted(config.LANGS))

    p = sub.add_parser("begin", help="start a run: resets the per-run batch counters")
    book_lang(p)
    p.add_argument("--run", help="run id (default: the current time)")
    p.set_defaults(fn=cmd_begin)

    p = sub.add_parser("status", help="progress of the translation: batches passed, pending, to retry, stuck")
    book_lang(p, optional=True)
    p.add_argument("--cap", type=int, default=None, help=f"batches per run (default {config.MAX_BATCHES_PER_RUN})")
    p.set_defaults(fn=cmd_status)

    p = sub.add_parser("next-batches", help="the batches to translate now, with route and model, within the run cap")
    book_lang(p)
    p.add_argument("--cap", type=int, default=None, help=f"batches per run (default {config.MAX_BATCHES_PER_RUN})")
    p.add_argument("--limit", type=int, default=None, help="return at most this many")
    p.add_argument("--routes", help="comma list of routes available now: subagent,self,gemini")
    p.add_argument("--claim", action="store_true", help="mark the returned batches in flight (counts toward the cap)")
    p.add_argument("--reclaim", action="store_true", help="after a crash: offer again the batches this run claimed without output")
    p.add_argument("--only", help="only these batches, e.g. 1-5,9")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_next_batches)

    p = sub.add_parser("collect", help="QA new .out.json files and record the attempts")
    book_lang(p)
    p.set_defaults(fn=cmd_collect)

    p = sub.add_parser("route", help="disable or enable a translation route (subagent, self, gemini)")
    p.add_argument("action", choices=["disable", "enable"])
    p.add_argument("route", choices=["subagent", "self", "gemini"])
    book_lang(p)
    p.add_argument("--reason")
    p.set_defaults(fn=cmd_route)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())

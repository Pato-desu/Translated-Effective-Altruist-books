import json
import re

import pytest

import archive
import batches
import config
import epubcore

TXT = "First paragraph of the memo.\n\nSecond paragraph, with a number: 42.\n"
HTML = ("<!DOCTYPE html><html><head><title>Report</title></head><body><h1>Title here</h1>"
        "<p>Some <em>important</em> words.</p><pre>keep this</pre></body></html>")


def run(src, root, lang="es"):
    """Prepare, split, translate with a fake translator (identity) and finish."""
    prepared = archive.prepare(src, root)
    wdir = config.work_dir(config.slugify(src.name), lang, root)
    idx = batches.split_source(prepared, config.slugify(src.name), lang, wdir, src.name)
    for b in idx["batches"]:
        batch = json.loads((wdir / b["file"]).read_text(encoding="utf-8"))
        units = [{"id": u["id"], "text": u["text"]} for u in batch["units"]]
        (wdir / f"batch-{b['n']:04d}.out.json").write_text(json.dumps({"units": units}), encoding="utf-8")
    return archive.finish(src, lang, root, allow_missing=True)


def test_out_path_keeps_format_and_pdf_becomes_epub(tmp_path):
    assert archive.out_path(tmp_path / "a.txt", "es", tmp_path) == tmp_path / "Español" / "archive" / "a.txt"
    assert archive.out_path(tmp_path / "a.pdf", "es", tmp_path) == tmp_path / "Español" / "archive" / "a.epub"
    with pytest.raises(SystemExit):
        archive.prepare(tmp_path / "a.docx", tmp_path)


def test_text_and_html_roundtrip_keep_structure(tmp_path):
    for name, content in (("memo.txt", TXT), ("report.html", HTML)):
        src = tmp_path / name
        src.write_text(content, encoding="utf-8")
        out = run(src, tmp_path)
        assert out == tmp_path / "Español" / "archive" / name
        got = out.read_text(encoding="utf-8")
        if name.endswith(".txt"):
            assert got == content
        else:
            assert re.findall(r"<(\w+)", got) == re.findall(r"<(\w+)", content)
            assert "<pre>keep this</pre>" in got


def test_pdf_becomes_epub(tmp_path):
    pytest.importorskip("reportlab")
    pytest.importorskip("pdfplumber")
    from pdffix import make_pdf
    src = make_pdf(tmp_path / "fix.pdf")
    out = run(src, tmp_path)
    assert out == tmp_path / "Español" / "archive" / "fix.epub"
    assert epubcore.check(out).ok
    nav = epubcore.Epub.open(out).entries["OEBPS/nav.xhtml"].decode()
    assert "Introduction" in nav and "The Risks" in nav


def test_strip_cid_keeps_bullets_drops_other_codes():
    import archive
    assert archive.strip_cid("(cid:129) uno (cid:3)dos") == "• uno dos"


def test_finish_keeps_the_english_original(tmp_path):
    src = tmp_path / "inbox" / "Main content mini" / "memo.txt"
    src.parent.mkdir(parents=True)
    src.write_text(TXT, encoding="utf-8")
    run(src, tmp_path)
    kept = tmp_path / "English, Original" / "archive" / "memo.txt"
    assert kept.read_text(encoding="utf-8") == TXT
    assert archive.keep_original(kept, tmp_path) == kept.resolve()     # already there: left in place


def test_resolve_book_looks_in_subfolders(tmp_path):
    f = tmp_path / "English, Original" / "archive" / "Some Book.pdf"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"%PDF")
    (tmp_path / "inbox").mkdir()
    (tmp_path / "inbox" / "Some Book.pdf.part").write_bytes(b"half")
    assert config.resolve_book("some book", tmp_path)[1] == f.resolve()

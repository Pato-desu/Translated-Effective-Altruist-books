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

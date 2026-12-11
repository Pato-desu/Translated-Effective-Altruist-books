"""M4.9: web pages saved as .txt are segmented as HTML; older plain-text splits keep merging as text."""
import json

import lxml.html

import batches
import segment

PAGE = ("\n\n<!DOCTYPE html>\n<html lang=\"en\"><head><title>A page</title>"
        "<script>var x = 'not prose';</script><style>p{color:red}</style></head>"
        "<body><nav><a href=\"/\">Home</a></nav><svg><title>icon</title><path d=\"M0 0\"/></svg>"
        "<h1>Big news</h1><p>Some <em>important</em> words and a <a href=\"https://x.org\">link</a>.</p>"
        "</body></html>\n")


def _identity(wdir, idx):
    for b in idx["batches"]:
        batch = json.loads((wdir / b["file"]).read_text(encoding="utf-8"))
        units = [{"id": u["id"], "text": u["text"].replace("words", "palabras")} for u in batch["units"]]
        (wdir / f"batch-{b['n']:04d}.out.json").write_text(json.dumps({"units": units}), encoding="utf-8")


def test_detects_web_pages():
    assert segment.looks_like_html(PAGE.encode())
    assert segment.looks_like_html(b"\xef\xbb\xbf<html><body>x</body></html>")
    assert not segment.looks_like_html(b"Plain text that mentions <html> later.\n")


def test_html_txt_split_and_merge(tmp_path):
    src = tmp_path / "page.txt"
    src.write_text(PAGE, encoding="utf-8")
    wdir = tmp_path / "w"
    idx = batches.split_source(src, "page", "es", wdir, "page.txt")
    assert idx["mode"] == "html"
    texts = [u["text"] for b in idx["batches"]
             for u in json.loads((wdir / b["file"]).read_text())["units"]]
    joined = " ".join(texts)
    assert "not prose" not in joined and "color:red" not in joined and "M0 0" not in joined
    assert any("Big news" in t for t in texts)
    _identity(wdir, idx)
    out = tmp_path / "out.txt"
    batches.merge_source(src, wdir, "es", out, use_qa=False)
    doc = lxml.html.fromstring(out.read_bytes())
    assert "palabras" in doc.text_content() and "Big news" in doc.text_content()
    assert doc.xpath("//a/@href") == lxml.html.fromstring(PAGE.encode()).xpath("//a/@href")
    assert "var x = 'not prose';" in out.read_text(encoding="utf-8")


def test_old_plain_text_split_still_merges(tmp_path):
    """A .txt page split before M4.9 (no mode in index.json) merges as plain text, unchanged."""
    src = tmp_path / "page.txt"
    src.write_text(PAGE, encoding="utf-8")
    wdir = tmp_path / "w"
    plain = batches.Source(src)   # the old behaviour
    assert isinstance(plain.doc, segment.PlainTextDoc)
    idx = batches.split_source(src, "page", "es", wdir, "page.txt")
    index = json.loads((wdir / "index.json").read_text())
    index.pop("mode")
    # re-split the old way: units from the plain-text document
    flat = [{"id": u.id, "text": u.src} for u in plain.units()]
    (wdir / "batch-0001.json").write_text(json.dumps({"book": "page", "lang": "es", "batch": 1, "units": flat}))
    for p in wdir.glob("batch-*.json"):
        if p.name != "batch-0001.json":
            p.unlink()
    index["batches"] = [{"n": 1, "file": "batch-0001.json", "units": len(flat), "chars": 1}]
    (wdir / "index.json").write_text(json.dumps(index))
    (wdir / "batch-0001.out.json").write_text(json.dumps({"units": [{"id": u["id"], "text": u["text"]} for u in flat]}))
    out = tmp_path / "out.txt"
    batches.merge_source(src, wdir, "es", out, use_qa=False)
    assert out.read_text(encoding="utf-8") == PAGE

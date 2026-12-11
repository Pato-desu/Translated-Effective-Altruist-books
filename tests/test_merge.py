import json
from pathlib import Path

import pytest
from lxml import etree

import batches
import epubcore
import segment
from fixtures import MD, REAL, TXT, make_epub

real = pytest.mark.skipif(not all(p.exists() for p in REAL.values()), reason="real EPUBs not present")


def c14n(data: bytes) -> bytes:
    return etree.tostring(epubcore.parse_xml(data, lenient=True), method="c14n")


def links_ids(data: bytes):
    root = epubcore.parse_xml(data, lenient=True).getroot()
    return [(el.tag, el.get("id"), el.get("href"), el.get("src"))
            for el in root.iter() if isinstance(el.tag, str)]


def text_of(data: bytes) -> str:
    return "".join(epubcore.parse_xml(data, lenient=True).getroot().itertext())


def identity_roundtrip(src: Path, tmp_path: Path):
    w = tmp_path / "w"
    batches.split_source(src, "b", "es", w, str(src))
    out = tmp_path / "out.epub"
    r = batches.merge_source(src, w, "es", out, identity=True)
    return r, epubcore.Epub.open(src), epubcore.Epub.open(out), out


@real
@pytest.mark.parametrize("key", ["dgb", "rat", "dgb_es", "rat_es"])
def test_identity_merge_real_books(key, tmp_path):
    r, a, b, out = identity_roundtrip(REAL[key], tmp_path)
    assert r["missing"] == 0 and r["check"]["errors"] == []
    assert list(a.entries) == list(b.entries)
    changed = 0
    for name, data in a.entries.items():
        if name.endswith((".html", ".xhtml", ".ncx", ".opf")):
            assert text_of(data) == text_of(b.entries[name]), name          # text content
            assert links_ids(data) == links_ids(b.entries[name]), name       # every link, id, image
            assert c14n(data) == c14n(b.entries[name]), name                 # and the whole tree
            changed += data != b.entries[name]
        else:
            assert data == b.entries[name], name                             # images, css untouched
    assert epubcore.check(out, lenient_xml=True).ok


def test_identity_merge_fixture_epub(tmp_path):
    p = make_epub(tmp_path / "t.epub")
    r, a, b, out = identity_roundtrip(p, tmp_path)
    for name, data in a.entries.items():
        if name.endswith(("xhtml", "ncx", "opf")):
            assert c14n(data) == c14n(b.entries[name])
    assert epubcore.check(out).ok


def test_identity_markdown_and_text(tmp_path):
    for name, content in (("a.md", MD), ("b.txt", TXT)):
        src = tmp_path / name
        src.write_text(content, encoding="utf-8")
        w = tmp_path / ("w" + name)
        batches.split_source(src, "x", "es", w, name)
        out = tmp_path / ("out_" + name)
        batches.merge_source(src, w, "es", out, identity=True)
        assert out.read_text(encoding="utf-8") == content


def test_crlf_and_bom_text_roundtrip(tmp_path):
    src = tmp_path / "c.txt"
    raw = b"\xef\xbb\xbfHello there.\r\n\r\nSecond para.\r\n"
    src.write_bytes(raw)
    doc = segment.open_document("c.txt", raw)
    assert doc.render({u.id: u.src for u in doc.units}) == raw


def test_standalone_html_not_xml(tmp_path):
    raw = b"<html><body><p>Hello <b>bold</b><p>Second &amp; last<br>line<ul><li>one<li>two</ul></body></html>"
    doc = segment.open_document("x.html", raw)
    srcs = [u.src for u in doc.units]
    assert "Hello <1>bold</1>" in srcs and "Second & last<1/>line" in srcs and "one" in srcs and "two" in srcs
    out = doc.render({u.id: u.src.replace("Hello", "Hola") for u in doc.units}).decode()
    assert "Hola" in out and "<b>bold</b>" in out


def test_translation_applies_and_keeps_markup(tmp_path):
    src = make_epub(tmp_path / "t.epub")
    w = tmp_path / "w"
    idx = batches.split_source(src, "tiny", "es", w, "t.epub")
    # fake translator: reverse word order of plain text only is hard; swap two words and add a sentence
    for b in idx["batches"]:
        batch = json.loads((w / b["file"]).read_text(encoding="utf-8"))
        outu = []
        for u in batch["units"]:
            t = u["text"]
            if "very" in t:
                t = '<3>las notas</3> y <1>muy <2>importante</2></1>.<4><5>2</5></4> Hecho.'
            else:
                t = "ES " + t
            outu.append({"id": u["id"], "text": t})
        (w / f"batch-{b['n']:04d}.out.json").write_text(json.dumps({"units": outu}), encoding="utf-8")
    out = tmp_path / "es.epub"
    r = batches.merge_source(src, w, "es", out, use_qa=False)
    assert r["missing"] == 0 and r["check"]["errors"] == []
    ep = epubcore.Epub.open(out)
    ch1 = ep.entries["OEBPS/Text/ch1.xhtml"].decode()
    assert '<a href="ch%202.xhtml#n1" id="back">las notas</a> y <em>muy <strong>importante</strong></em>.' in ch1
    assert 'xml:lang="es"' in ch1 and "ES Chapter One" in ch1
    assert "<dc:language>es</dc:language>" in ep.entries["OEBPS/content.opf"].decode()
    assert "<pre>do not translate" in ch1                      # protected block untouched
    assert epubcore.check(out).ok


def test_merge_refuses_missing_stale_and_failed_qa(tmp_path):
    src = make_epub(tmp_path / "t.epub")
    w = tmp_path / "w"
    idx = batches.split_source(src, "tiny", "es", w, "t.epub")
    out = tmp_path / "o.epub"
    with pytest.raises(segment.MergeError, match="no passing translation"):
        batches.merge_source(src, w, "es", out)
    # a batch whose output fails QA (English left in place) is not merged
    b = json.loads((w / "batch-0001.json").read_text(encoding="utf-8"))
    (w / "batch-0001.out.json").write_text(json.dumps({"units": b["units"]}), encoding="utf-8")
    res = batches.run_qa(w, "es")
    assert not res[1].ok and (w / "batch-0001.qa.json").exists()
    with pytest.raises(segment.MergeError, match="skipped|no passing|failed QA"):
        batches.merge_source(src, w, "es", out)
    # allow-missing keeps the source for those units
    r = batches.merge_source(src, w, "es", out, allow_missing=True)
    assert r["missing"] == idx["unit_count"] and r["skipped_batches"] == [1]
    with pytest.raises(segment.MergeError, match="exists"):
        batches.merge_source(src, w, "es", out, allow_missing=True)


def test_stale_batch_detected(tmp_path):
    src = make_epub(tmp_path / "t.epub")
    w = tmp_path / "w"
    batches.split_source(src, "tiny", "es", w, "t.epub")
    p = w / "batch-0001.json"
    b = json.loads(p.read_text(encoding="utf-8"))
    b["units"][0]["text"] = "changed"
    p.write_text(json.dumps(b), encoding="utf-8")
    (w / "batch-0001.out.json").write_text(json.dumps({"units": b["units"]}), encoding="utf-8")
    with pytest.raises(segment.MergeError, match="stale"):
        batches.merge_source(src, w, "es", tmp_path / "o.epub", use_qa=False)


def test_bad_placeholders_rejected_by_render():
    doc = segment.MarkdownDoc(b"A [link](http://x.org) here.\n", "c")
    u = doc.units[0]
    with pytest.raises(segment.MergeError):
        doc.render({u.id: "A link here."})

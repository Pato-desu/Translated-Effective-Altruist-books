import pytest

import audit
from fixtures import CH1, CH2, REAL, make_epub


def _pair(tmp_path, ch1_tr, ch2_tr=None):
    src = make_epub(tmp_path / "src.epub")
    extra = {"OEBPS/Text/ch1.xhtml": ch1_tr.encode()}
    if ch2_tr is not None:
        extra["OEBPS/Text/ch 2.xhtml"] = ch2_tr.encode()
    tr = make_epub(tmp_path / "tr.epub", extra)
    return src, tr


def _file(res, name):
    return next(f for f in res["files"] if f.path.endswith(name))


def test_identity_is_clean(tmp_path):
    src, tr = _pair(tmp_path, CH1)
    res = audit.audit_epubs(src, tr, "es")
    for f in res["files"]:
        assert not f.ext_links_missing and not f.ids_missing and not f.broken_links


def test_detects_lost_link_id_and_english_left(tmp_path):
    ch1 = (CH1.replace('<a href="https://example.com/a?b=1&amp;c=2">a link</a>', "un enlace")
              .replace(' id="back"', "")
              .replace("This is <em>", "Esto es <em>"))
    long_en = ("The movement asks how we can use all of our resources to help other people as much "
               "as we possibly can, and this paragraph has been left in English by mistake.")
    ch1 = ch1.replace("<p>42</p>", f"<p>{long_en}</p>")
    src, tr = _pair(tmp_path, ch1)
    res = audit.audit_epubs(src, tr, "es")
    f = _file(res, "ch1.xhtml")
    assert f.ext_links_missing == ["https://example.com/a?b=1&c=2"]
    assert "back" in f.ids_missing
    assert f.english_units >= 1 and audit.is_untranslated(long_en, "es")
    # ch2 links back to ch1#back, which no longer exists
    assert any("#back" in b for b in _file(res, "ch 2.xhtml").broken_links)
    t = audit.totals(res)
    assert t["ext_lost"] == 1 and t["ext_kept"] == 0.0


def test_empty_translated_file_is_flagged(tmp_path):
    long = "<p>" + "Una frase razonablemente larga para llenar el archivo. " * 8 + "</p>"
    ch2_src = CH2.replace("</body>", long.replace("Una frase razonablemente larga para llenar el archivo.", "A fairly long sentence that fills up the file.") + "</body>")
    src = make_epub(tmp_path / "src.epub", {"OEBPS/Text/ch 2.xhtml": ch2_src.encode()})
    empty = CH2.split("<body>")[0] + "<body></body></html>"
    tr = make_epub(tmp_path / "tr.epub", {"OEBPS/Text/ch 2.xhtml": empty.encode()})
    f = _file(audit.audit_epubs(src, tr, "es"), "ch 2.xhtml")
    assert "empty in the translation" in f.flags


def test_split_files_are_grouped(tmp_path):
    src = make_epub(tmp_path / "src.epub")
    opf = make_epub.__globals__["OPF"].replace(
        b'<item id="c2" href="Text/ch%202.xhtml" media-type="application/xhtml+xml"/>',
        b'<item id="c2" href="Text/ch%202_split_000.xhtml" media-type="application/xhtml+xml"/>'
        b'<item id="c3" href="Text/ch%202_split_001.xhtml" media-type="application/xhtml+xml"/>')
    files = {"OEBPS/content.opf": opf, "OEBPS/Text/ch 2_split_000.xhtml": CH2.encode(),
             "OEBPS/Text/ch 2_split_001.xhtml": CH2.encode()}
    tr = make_epub(tmp_path / "tr.epub", files)
    res = audit.audit_epubs(src, tr, "es")
    assert len(_file(res, "ch 2.xhtml").translated_paths) == 2


def test_report_renders(tmp_path):
    src, tr = _pair(tmp_path, CH1.replace(' id="back"', ""))
    out = tmp_path / "r.md"
    path, res = audit.run(str(src), "es", translated=str(tr), out=str(out), root=tmp_path)
    text = path.read_text(encoding="utf-8")
    assert "## Flagged files" in text and "ids lost" in text and "## Untranslated spans" in text


@pytest.mark.skipif(not (REAL["dgb"].exists() and REAL["dgb_es"].exists()), reason="real books missing")
def test_real_doing_good_better_gaps():
    res = audit.audit_epubs(REAL["dgb"], REAL["dgb_es"], "es")
    by = {f.path: f for f in res["files"]}
    notes, index = by["text/part0021.html"], by["text/part0022.html"]
    # after the M3.1 patch the notes are Spanish (reference titles stay English); the index keeps English terms [D4]
    assert notes.english_units < 10 and index.english_units < 10
    assert audit.totals(res)["english_units"] < 30


@pytest.mark.skipif(not (REAL["rat"].exists() and REAL["rat_es"].exists()), reason="real books missing")
def test_real_rationality_links_restored():
    res = audit.audit_epubs(REAL["rat"], REAL["rat_es"], "es")
    t = audit.totals(res)
    assert t["ext_links"] > 500 and t["ext_kept"] >= 0.95      # restored by scripts/links.py (M3.2)
    assert t["english_units"] > 50

import re
import pytest

pytest.importorskip("reportlab")
pytest.importorskip("pdfplumber")
pytest.importorskip("pypdf")
import pdfread  # noqa: E402
from pdffix import make_pdf  # noqa: E402


def test_fixture_converts(tmp_path):
    pdf = make_pdf(tmp_path / "fix.pdf")
    md, st = pdfread.convert(pdf, "Fixture")
    assert st["chapters"] == 2
    assert re.findall(r"^# (.+)$", md, re.M) == ["Introduction", "The Risks", "Notes"]
    assert "THE FIXTURE BOOK" not in md
    assert not re.search(r"^\d+$", md, re.M)          # page numbers gone
    assert "extra-ordinary" in md                      # real hyphen kept
    assert st["notes"] == 4 and st["markers"] == 4
    assert "[^c1-1]: Source 1.1" in md and "[^c2-2]: Source 2.2" in md
    assert "[^c1-1]" in md.split("[^c1-1]:")[0]       # marker precedes definition


def test_scanned_refused(tmp_path):
    pdf = make_pdf(tmp_path / "scan.pdf", scanned=True)
    with pytest.raises(pdfread.PdfError):
        pdfread.convert(pdf)


def test_markdown_output_segments(tmp_path):
    import segment
    pdf = make_pdf(tmp_path / "fix.pdf")
    md, _ = pdfread.convert(pdf, "Fixture")
    doc = segment.open_document("fix.md", md.encode())
    assert len(doc.units) > 5


def test_dehyphenate():
    assert pdfread._para_join("an exam-", "ple of it") == "an example of it"
    assert pdfread._para_join("a long-", "Term") == "a long- Term"


def test_fix_ligatures_doubled_glyphs():
    import pdfread
    assert pdfread.fix_ligatures("ﬁﬁrst diﬀﬀerent ﬃﬃﬃce ﬂﬂow") == "first different ffice flow"


def test_decode_cid_maps_glyph_ids_to_text():
    assert pdfread.decode_cid("(cid:72)(cid:68)(cid:70)(cid:75)(cid:3)(cid:83)(cid:76)(cid:72)(cid:70)(cid:72)") == "each piece"
    assert pdfread.decode_cid("(cid:191)(cid:87)(cid:86)") == "fits"
    assert pdfread.decode_cid("di(cid:611)erent (cid:9999)x") == "different x"


def test_page_lines_counts_each_cid_char_once():
    class Page:
        def extract_text_lines(self, **kw):
            a = {"text": "(cid:75)", "x0": 0, "x1": 5, "size": 10}
            b = {"text": "(cid:76)", "x0": 5, "x1": 8, "size": 10}
            return [{"chars": [a] * 8 + [b] * 8, "x0": 0, "top": 0}]
    assert pdfread.page_lines(Page())[0]["text"] == "hi"


def test_page_lines_nul_glyph_is_tt_ligature_or_dropped():
    class Page:
        def extract_text_lines(self, **kw):
            chars = [{"text": t, "x0": i * 5, "x1": i * 5 + 5, "size": 10} for i, t in enumerate("ma\x00ers I\x00")]
            return [{"chars": chars, "x0": 0, "top": 0}]
    assert pdfread.page_lines(Page())[0]["text"] == "matters I"

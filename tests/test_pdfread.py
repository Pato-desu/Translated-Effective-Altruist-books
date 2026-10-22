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

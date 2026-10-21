import zipfile

import pytest

import epubcore
from fixtures import REAL, make_epub

real = pytest.mark.skipif(not all(p.exists() for p in REAL.values()), reason="real EPUBs not present")


def test_fixture_checks_clean(tmp_path):
    p = make_epub(tmp_path / "t.epub")
    rep = epubcore.check(p)
    assert rep.ok, rep.errors
    ep = epubcore.Epub.open(p)
    assert ep.opf_path == "OEBPS/content.opf"
    assert ep.manifest["c2"].path == "OEBPS/Text/ch 2.xhtml"    # percent-decoded
    assert ep.spine == ["c1", "c2"]


def test_roundtrip_keeps_files_and_order(tmp_path):
    p = make_epub(tmp_path / "t.epub")
    ep = epubcore.Epub.open(p)
    out = tmp_path / "o.epub"
    ep.write(out)
    ep2 = epubcore.Epub.open(out)
    assert ep.entries == ep2.entries
    with zipfile.ZipFile(out) as z:
        assert z.infolist()[0].filename == "mimetype"
        assert z.infolist()[0].compress_type == zipfile.ZIP_STORED
    assert epubcore.check(out).ok


def test_pack_unpack(tmp_path):
    p = make_epub(tmp_path / "t.epub")
    names = epubcore.unpack(p, tmp_path / "u")
    epubcore.pack(tmp_path / "u", tmp_path / "again.epub")
    assert sorted(epubcore.Epub.open(tmp_path / "again.epub").entries) == sorted(names)
    assert epubcore.check(tmp_path / "again.epub").ok


def test_check_catches_problems(tmp_path):
    # missing manifest file, bad xml, mimetype not first
    ep = epubcore.Epub.open(make_epub(tmp_path / "t.epub"))
    ents = dict(ep.entries)
    del ents["OEBPS/Images/pic.png"]
    ents["mimetype"] = ents.pop("mimetype")      # now last
    ents["OEBPS/Text/ch1.xhtml"] = b"<html><p>broken</html>"
    bad = tmp_path / "bad.epub"
    with zipfile.ZipFile(bad, "w") as z:
        for n, d in ents.items():
            z.writestr(n, d)
    rep = epubcore.check(bad)
    text = " | ".join(rep.errors)
    assert "mimetype" in text and "does not resolve" in text and "not well-formed" in text


@real
@pytest.mark.parametrize("key", ["dgb", "rat", "dgb_es", "rat_es"])
def test_real_epubs_roundtrip(key, tmp_path):
    src = REAL[key]
    ep = epubcore.Epub.open(src)
    out = tmp_path / "rt.epub"
    ep.write(out)
    ep2 = epubcore.Epub.open(out)
    with zipfile.ZipFile(src) as z:
        originals = {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
    assert ep2.entries == originals                # every file, byte for byte
    with zipfile.ZipFile(out) as z:
        first = z.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED
    # the rewritten file passes the structural check; manifest hrefs resolve
    rep = epubcore.check(out, lenient_xml=True)
    assert rep.ok, rep.errors
    assert all(m.path in ep2.entries for m in ep2.manifest.values())


@real
@pytest.mark.parametrize("key", ["dgb", "dgb_es", "rat_es"])
def test_real_xml_strictly_well_formed(key):
    assert epubcore.check(REAL[key]).ok            # strict: all XML parses


@real
def test_rationality_original_needs_lenient_parse():
    strict = epubcore.check(REAL["rat"])
    assert not strict.ok and all("not well-formed" in e for e in strict.errors)   # HTML entities in the source
    assert epubcore.check(REAL["rat"], lenient_xml=True).ok

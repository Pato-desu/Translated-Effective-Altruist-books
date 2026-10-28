import json

import pytest

import batches
import config
import epubcore
import segment
from fixtures import MD, REAL, TXT, make_epub

real = pytest.mark.skipif(not all(p.exists() for p in REAL.values()), reason="real EPUBs not present")


def units_of(tmp_path):
    docs = segment.EpubDocs(epubcore.Epub.open(make_epub(tmp_path / "t.epub")))
    return {u.id: u for _, u in docs.units()}, docs


def by_src(units, needle):
    return next(u for u in units.values() if needle in u.src)


def test_nested_inline_tags_become_numbered_pairs(tmp_path):
    units, _ = units_of(tmp_path)
    u = by_src(units, "very")
    assert u.src == 'This is <1>very <2>important</2> indeed</1>, see <3>the notes</3>.<4><5>2</5></4> Done.'
    assert u.tag == "p"


def test_entities_images_code_and_breaks(tmp_path):
    units, _ = units_of(tmp_path)
    u = by_src(units, "bar")
    # &#233; decoded, &amp; kept readable, a literal '<' escaped, code and br opaque
    assert u.src == "Café & bar: 5 &lt; 6 and the code <1/> works.<2/>Second line."
    assert not any("A picture" in x.src for x in units.values())      # image-only paragraph: no unit
    assert not any("do not translate" in x.src for x in units.values())  # <pre> untouched
    assert any(x.src == "2. Second note\xa0with entity." for x in units.values())


def test_skips_numbers_empty_and_anchor_only(tmp_path):
    units, _ = units_of(tmp_path)
    assert not any(x.src in ("42", "") for x in units.values())


def test_mixed_content_and_nested_lists(tmp_path):
    units, _ = units_of(tmp_path)
    srcs = [x.src for x in units.values()]
    for s in ("First item with <1>a link</1>", "Nested item", "and trailing text.", "Loose text in a div",
              "and a paragraph inside", "tail text of the div.", "Cell <1>one</1>"):
        assert s in srcs


def test_metadata_and_toc_units(tmp_path):
    units, _ = units_of(tmp_path)
    assert {"Tiny Book", "Chapter One"} <= {x.src for x in units.values()}


def test_footnote_links_preserved_in_translation(tmp_path):
    units, docs = units_of(tmp_path)
    tr = {i: u.src.upper().replace("<1>", "<1>") for i, u in units.items()}
    # upper-casing also upper-cases placeholders' digits only (no letters), so they stay valid
    path = next(p for p, d in docs.docs.items() if p.endswith("ch1.xhtml"))
    out = docs.docs[path].render({i: tr[i] for i in tr if i.startswith(docs.docs[path].prefix)}).decode()
    assert 'href="ch%202.xhtml#n1"' in out and 'id="back"' in out and 'href="ch%202.xhtml#n2"' in out
    assert "VERY <strong>IMPORTANT</strong> INDEED" in out


def test_markdown_units():
    doc = segment.MarkdownDoc(MD.encode(), "c000")
    srcs = [u.src for u in doc.units]
    assert srcs[0] == "A Heading with <1/>"
    assert "[link]<1/>" in srcs[1] and "<2/>" in srcs[1] and "**bold**" in srcs[1]
    assert not any("print(" in s or "indented code" in s or "title: Tiny" in s for s in srcs)
    assert "| a | b |" not in " ".join(srcs) and "<1/> a <2/> b <3/>" in srcs
    assert "Setext Heading" in srcs and "Final paragraph without newline" in srcs


def test_plain_text_units():
    doc = segment.PlainTextDoc(TXT.encode(), "c000")
    assert [u.src for u in doc.units] == ["Title line", "First paragraph that\nwraps over two lines.",
                                          "Indented second paragraph.", "Last one."]
    assert doc.units[2].lead == "   "


def test_batches_respect_budget_and_order():
    units = [{"id": f"u{i}", "text": "x" * 300} for i in range(30)]
    groups = batches.build_batches(units, 1000)
    assert [u["id"] for g in groups for u in g] == [u["id"] for u in units]
    assert all(sum(len(u["text"]) for u in g) <= 1000 for g in groups)
    assert len(groups) == 10 and all(len(g) == 3 for g in groups)


def test_oversize_unit_gets_own_batch():
    units = [{"id": "a", "text": "x" * 10}, {"id": "b", "text": "y" * 5000}, {"id": "c", "text": "z" * 10}]
    groups = batches.build_batches(units, 1000)
    assert [[u["id"] for u in g] for g in groups] == [["a"], ["b"], ["c"]]


def test_language_aware_weight_counts_cjk_heavier():
    assert batches.weight("abc") == 3
    assert batches.weight("你好") == 2 * config.CJK_WEIGHT
    zh = [{"id": str(i), "text": "你" * 100} for i in range(10)]    # 300 weight each
    assert [len(g) for g in batches.build_batches(zh, 1000)] == [3, 3, 3, 1]


def test_resplit_is_identical(tmp_path):
    p = make_epub(tmp_path / "t.epub")
    w1, w2 = tmp_path / "w1", tmp_path / "w2"
    batches.split_source(p, "tiny", "es", w1, "t.epub", budget=150)
    batches.split_source(p, "tiny", "es", w2, "t.epub", budget=150)
    files1 = sorted(x.name for x in w1.iterdir())
    assert files1 == sorted(x.name for x in w2.iterdir()) and len(files1) > 3
    for n in files1:
        assert (w1 / n).read_bytes() == (w2 / n).read_bytes()
    # third time into the same folder rewrites nothing
    mt = {n: (w1 / n).stat().st_mtime_ns for n in files1}
    batches.split_source(p, "tiny", "es", w1, "t.epub", budget=150)
    assert mt == {n: (w1 / n).stat().st_mtime_ns for n in files1}
    b = json.loads((w1 / "batch-0001.json").read_text(encoding="utf-8"))
    assert b["lang"] == "es" and b["units"][0]["id"].startswith("c000u")


@real
@pytest.mark.parametrize("key", ["dgb", "rat"])
def test_real_books_resplit_identical(key, tmp_path):
    i1 = batches.split_source(REAL[key], "b", "es", tmp_path / "a", "x")
    i2 = batches.split_source(REAL[key], "b", "es", tmp_path / "b", "x")
    assert i1["unit_count"] > 1000 and i1 == i2
    names = sorted(p.name for p in (tmp_path / "a").iterdir())
    assert names == sorted(p.name for p in (tmp_path / "b").iterdir())
    assert all((tmp_path / "a" / n).read_bytes() == (tmp_path / "b" / n).read_bytes() for n in names)
    ids = [u["id"] for n in names if n.startswith("batch-") for u in json.loads((tmp_path / "a" / n).read_text(encoding="utf-8"))["units"]]
    assert len(ids) == len(set(ids)) == i1["unit_count"]


def test_plain_text_without_blank_lines_splits_by_line():
    text = "\n".join(f"Line number {i} of a scraped page." for i in range(200)) + "\n"
    doc = segment.PlainTextDoc(text.encode(), "c000")
    assert len(doc.units) == 200 and doc.units[5].src == "Line number 5 of a scraped page."
    assert doc.render({}).decode() == text
    assert doc.render({doc.units[0].id: "Línea"}).decode().startswith("Línea\nLine number 1 ")

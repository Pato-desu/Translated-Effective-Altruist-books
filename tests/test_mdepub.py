import re
import zipfile

import epubcore
import mdepub

MD = """---
title: 测试之书
author: 某人
---

# 第一章

这是第一段，带有注释[^c1-1]和*强调*。

## 小节

第二段[^c1-2]，**加粗**，[链接](https://example.org/x)。

- 项目一
- 项目二

> 引文。

# 第二章

第三段。

# 注释

[^c1-1]: 第一条注释。

[^c1-2]: 第二条注释。
"""


def test_build_and_check(tmp_path):
    out = tmp_path / "b.epub"
    r = mdepub.build(MD, out, "zh-Hans")
    assert r["chapters"] == 2 and r["notes"] == 2 and r["markers"] == 2
    assert not r["missing_note_definitions"]
    rep = epubcore.check(out)
    assert rep.ok, rep.errors
    assert not [w for w in rep.warnings if "missing" in w or "manifest" in w]


def test_notes_link_both_ways(tmp_path):
    out = tmp_path / "b.epub"
    mdepub.build(MD, out, "zh-Hans")
    z = zipfile.ZipFile(out)
    ch = z.read("OEBPS/ch001.xhtml").decode()
    notes = z.read("OEBPS/notes.xhtml").decode()
    assert 'href="notes.xhtml#note-c1-1"' in ch and 'id="note-c1-1"' in notes
    assert 'href="ch001.xhtml#ref-c1-1"' in notes and 'id="ref-c1-1"' in ch
    assert 'lang="zh-Hans"' in ch
    nav = z.read("OEBPS/nav.xhtml").decode()
    assert nav.count("<li>") >= 5 and 'ch001.xhtml#s1' in nav     # nested section
    assert "Noto Serif CJK" in z.read("OEBPS/style.css").decode()


def test_missing_definition_reported(tmp_path):
    r = mdepub.build("# A\n\ntext[^x1]\n", tmp_path / "c.epub", "en")
    assert r["missing_note_definitions"] == ["x1"]


def test_pdf_roundtrip(tmp_path):
    import pytest
    pytest.importorskip("reportlab")
    import pdfread
    from pdffix import make_pdf
    md, st = pdfread.convert(make_pdf(tmp_path / "f.pdf"), "Fixture")
    out = tmp_path / "f.epub"
    r = mdepub.build(md, out, "en")
    assert epubcore.check(out).ok
    assert r["chapters"] == st["chapters"] and r["notes"] == st["notes"] == r["markers"]
    assert not r["missing_note_definitions"]

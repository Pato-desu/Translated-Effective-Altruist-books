"""Small synthetic EPUB and Markdown fixtures."""
import zipfile
from pathlib import Path

from conftest import ROOT

REAL = {
    "dgb": ROOT / "English, Original" / "Doing Good Better_ How Effective Altruism can make the difference - William MacAskill.epub",
    "rat": ROOT / "English, Original" / "Rationality_ From AI to Zombies - Eliezer Yudkowsky.epub",
    "dgb_es": ROOT / "Español" / "Hacer el bien mejor_ Como el Altruismo Eficaz puede hacer la diferencia - William MacAskill.epub",
    "rat_es": ROOT / "Español" / "Racionalidad_ de la A a la Z - Eliezer Yudkowsky.epub",
}

CONTAINER = b"""<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>"""

OPF = b"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="id" version="2.0">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title>Tiny Book</dc:title><dc:creator>A. Writer</dc:creator><dc:language>en</dc:language>
<dc:identifier id="id">urn:uuid:1234</dc:identifier></metadata>
<manifest>
<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
<item id="c1" href="Text/ch1.xhtml" media-type="application/xhtml+xml"/>
<item id="c2" href="Text/ch%202.xhtml" media-type="application/xhtml+xml"/>
<item id="img" href="Images/pic.png" media-type="image/png"/>
</manifest>
<spine toc="ncx"><itemref idref="c1"/><itemref idref="c2"/></spine></package>"""

NCX = b"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head/>
<docTitle><text>Tiny Book</text></docTitle>
<navMap><navPoint id="n1" playOrder="1"><navLabel><text>Chapter One</text></navLabel><content src="Text/ch1.xhtml"/></navPoint></navMap></ncx>"""

CH1 = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en"><head><title>Chapter One</title></head>
<body>
<h1 id="top">Chapter One</h1>
<p>This is <em>very <strong>important</strong> indeed</em>, see <a href="ch%202.xhtml#n1" id="back">the notes</a>.<sup><a href="ch%202.xhtml#n2">2</a></sup> Done.</p>
<p><img src="../Images/pic.png" alt="A picture"/></p>
<p>Caf&#233; &amp; bar: 5 &lt; 6 and the code <code>x &lt; y</code> works.<br/>Second line.</p>
<ul><li>First item with <a href="https://example.com/a?b=1&amp;c=2">a link</a>
  <ul><li>Nested item</li></ul> and trailing text.</li><li>Second item</li></ul>
<div>Loose text in a div <p>and a paragraph inside</p> tail text of the div.</div>
<table><tr><td>Cell <b>one</b></td><td>Cell two</td></tr></table>
<pre>do not translate
this block</pre>
<p><a id="anchor"/></p>
<p>   </p>
<p>42</p>
</body></html>
"""

CH2 = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Notes</title></head><body>
<p id="n1">1. First note, back to <a href="ch1.xhtml#back">text</a>.</p>
<p id="n2">2. Second note&#160;with entity.</p>
</body></html>
""".replace("ch1.xhtml", "ch1.xhtml")

PNG = (b"\x89PNG\r\n\x1a\n" + b"0" * 20)


def make_epub(path: Path, extra: dict | None = None) -> Path:
    files = {
        "META-INF/container.xml": CONTAINER, "OEBPS/content.opf": OPF, "OEBPS/toc.ncx": NCX,
        "OEBPS/Text/ch1.xhtml": CH1.encode(), "OEBPS/Text/ch 2.xhtml": CH2.encode(),
        "OEBPS/Images/pic.png": PNG,
    }
    files.update(extra or {})
    with zipfile.ZipFile(path, "w") as zf:
        zi = zipfile.ZipInfo("mimetype")
        zi.compress_type = zipfile.ZIP_STORED
        zf.writestr(zi, b"application/epub+zip")
        for n, d in files.items():
            zf.writestr(n, d, zipfile.ZIP_DEFLATED)
    return path


MD = """---
title: Tiny
---

# A Heading with `code`

This is a paragraph with a [link](https://example.com/page "Title") and **bold** text,
continued on a second line, plus http://bare.example.org/x and a footnote.[^1]

- first item
- second item with `inline code`
  continued here
1. numbered item

> quoted line one
> quoted line two

```python
print("do not translate")
```

    indented code stays

| a | b |
|---|---|
| cell one | cell two |

Setext Heading
==============

![An image alt](img/pic.png)

[^1]: The footnote text.
[ref]: http://example.com/ref
***
Final paragraph without newline"""

TXT = "Title line\n\nFirst paragraph that\nwraps over two lines.\n\n\n   Indented second paragraph.\n\n* * *\n\nLast one.\n"

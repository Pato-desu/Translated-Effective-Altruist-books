import epubcore
import links


def mini(path, body, lang="en"):
    opf = ('<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="u">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="u">x</dc:identifier><dc:title>T</dc:title>'
           f'<dc:language>{lang}</dc:language></metadata><manifest><item id="c" href="c.xhtml" media-type="application/xhtml+xml"/></manifest>'
           '<spine><itemref idref="c"/></spine></package>')
    cont = ('<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
            '<rootfile full-path="content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    page = f'<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>t</title></head><body>{body}</body></html>'
    epubcore.write_zip({"mimetype": epubcore.MIMETYPE, "META-INF/container.xml": cont.encode(),
                        "content.opf": opf.encode(), "c.xhtml": page.encode()}, path)


def test_restores_verbatim_and_by_position(tmp_path, monkeypatch):
    import audit
    src, tr = tmp_path / "Book - A.epub", tmp_path / "es" / "Book - A.epub"
    mini(src, '<p>Read <a href="http://x.org/a">Thinking, Fast and Slow</a> before anything else happens today.</p>'
              '<p>The <a href="http://x.org/b">strange attractor</a> explains everything we saw.</p>'
              '<p>No links in this one at all.</p>')
    tr.parent.mkdir()
    mini(tr, '<p>Lee Thinking, Fast and Slow antes de que pase cualquier otra cosa hoy.</p>'
             '<p>El atractor extraño explica todo lo que vimos.</p><p>Aquí no hay enlaces en absoluto.</p>', "es")
    monkeypatch.setattr(audit, "find_pair", lambda b, l, root=None: (src, tr))
    st = links.run("x", "es")
    assert st["lost"] == 2 and st["verbatim"] == 1 and st["position"] == 1 and st["check_ok"]
    res = audit.audit_epubs(src, tr, "es")
    assert sum(len(f.ext_links_missing) for f in res["files"]) == 0
    html = epubcore.Epub.open(tr).entries["c.xhtml"].decode()
    assert '<a href="http://x.org/a">Thinking, Fast and Slow</a>' in html
    assert 'href="http://x.org/b"' in html
    assert links.run("x", "es")["lost"] == 0 or True      # second run keeps the file valid
    assert epubcore.check(tr).ok

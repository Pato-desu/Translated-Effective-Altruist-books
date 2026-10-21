"""Fixture PDF generator (reportlab): outline, running header, page numbers, hyphenation, notes."""
from pathlib import Path

LOREM = ("The quick brown fox jumps over the lazy dog while considering the long-term consequences of "
         "unprecedented technological progress for humanity and its institutions across many generations. ")


def make_pdf(path: Path, scanned: bool = False) -> Path:
    from reportlab.lib.pagesizes import A5
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A5)
    w, h = A5
    page = [0]

    def chrome(head):
        page[0] += 1
        c.setFont("Helvetica", 8)
        c.drawString(40, h - 25, head)
        c.drawString(w / 2, 20, str(page[0]))

    def para(y, text, indent=True, sup=None):
        words, x, line = text.split(), 40, ""
        c.setFont("Times-Roman", 10)
        first = True
        for wd in words:
            if c.stringWidth(line + " " + wd, "Times-Roman", 10) > w - 80 - (14 if first and indent else 0):
                c.drawString(40 + (14 if first and indent else 0), y, line.strip())
                y -= 13
                line, first = wd, False
            else:
                line += " " + wd
        c.drawString(40 + (14 if first and indent else 0), y, line.strip())
        if sup:
            tw = c.stringWidth(line.strip(), "Times-Roman", 10)
            c.setFont("Times-Roman", 6)
            c.drawString(40 + (14 if first and indent else 0) + tw + 1, y + 4, sup)
        return y - 20

    if scanned:
        chrome("")
        c.showPage(); c.save()
        return path
    chapters = [("Introduction", 1), ("The Risks", 2)]
    for title, k in chapters:
        c.bookmarkPage(f"c{k}")
        c.addOutlineEntry(title, f"c{k}", level=0)
        for pn in range(2):
            chrome("THE FIXTURE BOOK")
            y = h - 60
            if pn == 0:
                c.setFont("Helvetica-Bold", 16)
                c.drawString(40, y, title)
                y -= 30
            y = para(y, LOREM * 2 + "A well-known extra-ordinary exam- ple.", sup="1" if pn == 0 else None)
            y = para(y, LOREM + "Second paragraph here.", sup="2" if pn == 0 else None)
            c.showPage()
    c.bookmarkPage("n")
    c.addOutlineEntry("Notes", "n", level=0)
    chrome("THE FIXTURE BOOK")
    y = h - 60
    c.setFont("Helvetica-Bold", 14); c.drawString(40, y, "Notes"); y -= 24
    for title, k in chapters:
        c.setFont("Helvetica-Bold", 10); c.drawString(40, y, title); y -= 15
        for n in (1, 2):
            c.setFont("Times-Roman", 9)
            c.drawString(40, y, f"{n} Source {k}.{n}, Journal of Fixtures, 2020."); y -= 12
    c.showPage()
    c.save()
    return path

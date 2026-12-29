"""Crea i manuali in PDF da testi e immagini: python manuale/crea.py [it en de]

I testi stanno in manuale/testi/<lingua>.md, le schermate (da schermate.py) in manuale/immagini/<lingua>.
Nel testo una riga «!nome» mette l'immagine; la riga dopo è la didascalia.
"""
import html
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt  # noqa: E402
from PySide6.QtGui import (QAbstractTextDocumentLayout, QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPalette, QPdfWriter, QTextDocument)  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QUI = Path(__file__).resolve().parent
LARGO, ALTO, SPAZIO = 483, 730, 6                                      # area del testo e distanza tra i pezzi [punti]
STILE = """
h1 { font-size: 30px; color: #0f2a43; margin-bottom: 2px; } h2 { font-size: 16px; color: #0f2a43; margin-top: 0; margin-bottom: 0; }
h3 { font-size: 12px; color: #1a62bd; margin-top: 0; margin-bottom: 0; } p { margin-top: 0; margin-bottom: 0; } li { margin-bottom: 3px; } ul, ol { margin-top: 0; margin-bottom: 0; }
.sotto { color: #5a6b7b; } .dida { color: #5a6b7b; font-size: 8px; } th { background: #0f2a43; color: white; text-align: left; } td { background: #f3f6f9; }
"""


def _frase(t):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(t, quote=False))


def in_html(testo, lingua):
    """Il poco Markdown usato nei testi: un pezzo di HTML per ogni titolo, paragrafo, elenco, tabella o immagine."""
    out, righe, i = [], testo.splitlines(), 0
    while i < len(righe):
        t = righe[i].rstrip()
        if t.startswith("#"):
            k = len(t) - len(t.lstrip("#"))
            out.append(f"<h{k}>{_frase(t[k:].strip())}</h{k}>")
            if k == 1:
                out.append(f'<p class="sotto">{_frase(righe[i + 1])}<br>{_frase(righe[i + 2])}</p>')
                i += 2
        elif t.startswith("!"):
            f = QUI / "immagini" / lingua / f"{t[1:]}.jpg"
            q = QImage(str(f))
            if q.isNull():
                raise SystemExit(f"Manca l'immagine {f}")
            w = min(0.86 * LARGO, 330 * q.width() / q.height())
            # Immagine e didascalia nella stessa cella: non si separano a fine pagina
            out.append(f'<table width="100%" cellpadding="0" cellspacing="0"><tr><td style="background: white"><img src="{f.as_uri()}" width="{w:.0f}" height="{w * q.height() / q.width():.0f}">'
                       f'<p class="dida">{_frase(righe[i + 1])}</p></td></tr></table>')
            i += 1
        elif t.startswith("|"):
            r = []
            while i < len(righe) and righe[i].startswith("|"):
                r.append([_frase(c.strip()) for c in righe[i].strip().strip("|").split("|")])
                i += 1
            i -= 1
            corpo = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in q) + "</tr>" for q in r[2:])
            out.append('<table width="100%" cellpadding="5" cellspacing="1"><thead><tr>' + "".join(f"<th>{c}</th>" for c in r[0]) + f"</tr></thead>{corpo}</table>")
        elif m := re.match(r"(-|\d+\.) ", t):
            tag, voci = "ul" if m[1] == "-" else "ol", []
            while i < len(righe) and (m := re.match(r"(-|\d+\.) (.*)", righe[i])):
                voci.append(f"<li>{_frase(m[2])}</li>")
                i += 1
            i -= 1
            out.append(f"<{tag}>{''.join(voci)}</{tag}>")
        elif t:
            out.append(f"<p>{_frase(t)}</p>")
        i += 1
    return out


def _documento(testo):
    d = QTextDocument()
    d.setDocumentMargin(0)
    f = QFont("Helvetica Neue")
    f.setPixelSize(10)
    d.setDefaultFont(f)
    d.setDefaultStyleSheet(STILE)
    d.setHtml(testo)
    d.setTextWidth(LARGO)
    return d


def _pagine(pezzi):
    """Ogni pezzo (titolo, paragrafo, tabella, immagine) è un documento a sé: va a capo pagina intero e un titolo resta con quello che segue."""
    gruppi, attesa = [], []
    for q in pezzi:
        attesa.append(_documento(q))
        if not re.match(r"<h[23]", q):
            gruppi.append(attesa)
            attesa = []
    pagine, y = [[]], 0.0
    for g in gruppi:
        h = sum(d.size().height() + SPAZIO for d in g)
        if y + h > ALTO and pagine[-1]:
            pagine.append([])
            y = 0.0
        for d in g:
            if y and d.toPlainText() and d.begin().blockFormat().headingLevel() == 2:
                y += 10
            pagine[-1].append((y, d))
            y += d.size().height() + SPAZIO
    return pagine


def crea(lingua):
    pagine = _pagine(in_html((QUI / "testi" / f"{lingua}.md").read_text("utf-8"), lingua))
    fuori = QUI / f"Plane-Designer-{lingua}.pdf"
    w = QPdfWriter(str(fuori))
    w.setResolution(300)
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    w.setTitle(f"Plane Designer 1.0.0 ({lingua})")
    w.setAuthor("Mirko Malisan")
    w.setCreator("Plane Designer")
    g, piede = QPainter(w), QFont("Helvetica Neue")
    piede.setPixelSize(8)
    for i, voci in enumerate(pagine):
        if i:
            w.newPage()
        g.save()
        g.scale(300 / 72, 300 / 72)
        g.setFont(piede)
        g.setPen(QColor("#5a6b7b"))
        g.drawText(QRectF(56, 795, LARGO, 14), Qt.AlignLeft, "Plane Designer 1.0.0")
        g.drawText(QRectF(56, 795, LARGO, 14), Qt.AlignRight, f"{i + 1} / {len(pagine)}")
        for y, d in voci:
            g.save()
            g.translate(56, 56 + y)
            c = QAbstractTextDocumentLayout.PaintContext()
            c.palette.setColor(QPalette.Text, QColor("#1c2733"))
            d.documentLayout().draw(g, c)
            g.restore()
        g.restore()
    g.end()
    print(fuori.name, len(pagine), "pagine", round(fuori.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    app = QApplication([])
    for q in sys.argv[1:] or ["it", "en", "de"]:
        crea(q)

"""Icone a tratto disegnate per l'app: SVG in memoria, colorate al momento."""
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

CARTELLA = Path(__file__).parent / "icone"           # file usati dal foglio di stile

# Contenuto di un riquadro 24 x 24
FORME = {
    "modello": '<path d="M12 3v18M2.5 11.5 12 8.5l9.5 3M8.5 20 12 18.5l3.5 1.5"/>',
    "ala": '<path d="M3 8.5C9 6.5 16 7 21 10.5c-1 2-3 3.5-6 4L3 15.5z"/><path d="M9 7.3v7.7M15 7.9v6.6"/>',
    "prestazioni": '<path d="M4 4v16h16"/><path d="M7 16c1.5-7 4-9 6-8s3.500 4.500 7 6"/>',
    "profili": '<path d="M2.500 13C4 8 10 7.500 21.500 14.500 14 15.500 4 16.500 2.500 13z"/>',
    "ottimizza": '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/>',
    "coda": '<path d="M12 20V9M12 9l2-5h3v11l-5 2"/><path d="M12 16 4 18.500V21h16v-2.500L17 17.500"/>',
    "fusoliera": '<path d="M2.500 12c2-4 7-4.500 11-2.500l8 1.500v2l-8 1.500c-4 2-9 1.500-11-2.500z"/><path d="M8 8.500v7M13 9.500v5"/>',
    "struttura": '<path d="M5 5h14M5 19h14M12 5v14"/><path d="M8 5v2h8V5M8 19v-2h8v2"/>',
    "centine": '<path d="M2.500 13C4 8 10 7.500 21.500 14.500 14 15.500 4 16.500 2.500 13z"/><circle cx="7.500" cy="12.500" r="1.200"/><circle cx="12" cy="12.800" r="1.200"/>',
    "servi": '<rect x="4" y="10" width="13" height="10" rx="1.500"/><path d="M2 14h2M17 14h2"/><circle cx="13" cy="7" r="1.500"/><path d="m14.300 6.200 6-3.200"/>',
    "stabilita": '<path d="M3 6c1 8 5 12 9 12s8-4 9-12"/><circle cx="12" cy="13.500" r="2.500"/><path d="M8 21h8M7 9.500 5.500 8M17 9.500 18.500 8"/>',
    "stallo": '<path d="M3 17c1-4 4-7 9-8.500 3-.9 6-1 9-.5-2 3-9 7.500-18 9z"/><path d="M13 5.500c1.500-2 3.500-2 4-.5s-1.500 2-2 .8M18 4.500c1-1.500 3-1 3 .3"/>',
    "galleria": '<path d="M2.500 6c4 0 5 3 9.500 3s5.500-3 9.500-3M2.500 18c4 0 5-3 9.500-3s5.500 3 9.500 3"/><path d="M2.500 12h4M17.500 12h4"/><path d="M8.500 12c2-1.300 5-1 7 .3-2 .7-5 .9-7-.3z"/>',
    "simulatore": '<rect x="3" y="9" width="18" height="11" rx="2.500"/><circle cx="8" cy="14.500" r="2.200"/><circle cx="16" cy="14.500" r="2.200"/><path d="M12 9V3"/>',
    "annulla": '<path d="M8 5 4 9l4 4"/><path d="M4 9h10a5.500 5.500 0 0 1 0 11h-3"/>',
    "ripeti": '<path d="m16 5 4 4-4 4"/><path d="M20 9H10a5.500 5.500 0 0 0 0 11h3"/>',
    "pannello": '<rect x="3.500" y="4.500" width="17" height="15" rx="2"/><path d="M10 4.500v15"/>',
    "intera": '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>',
    "aperto": '<path d="m7 10 5 5 5-5"/>',
    "chiuso": '<path d="m10 7 5 5-5 5"/>',
}


def _disegna(nome, colore, lato, densita=3):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{colore}" stroke-width="1.6" '
           f'stroke-linecap="round" stroke-linejoin="round">{FORME[nome]}</svg>')
    m = QPixmap(QSize(lato, lato) * densita)
    m.fill(Qt.transparent)
    g = QPainter(m)
    QSvgRenderer(QByteArray(svg.encode())).render(g)
    g.end()
    m.setDevicePixelRatio(densita)
    return m


def icona(nome, colore, scelta=None, spenta="#b4bec9", lato=22):
    """`scelta` è il colore quando il pulsante è premuto o selezionato."""
    i = QIcon()
    i.addPixmap(_disegna(nome, colore, lato), QIcon.Normal, QIcon.Off)
    i.addPixmap(_disegna(nome, scelta or colore, lato), QIcon.Normal, QIcon.On)
    i.addPixmap(_disegna(nome, spenta, lato), QIcon.Disabled, QIcon.Off)
    return i

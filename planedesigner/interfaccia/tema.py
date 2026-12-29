"""Colori, stile e grafici con lettura al passaggio del mouse."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QLabel, QScrollArea, QVBoxLayout, QWidget

from ..lingua import decimali, tr
from .icone import CARTELLA

FONDO, CARTA, INCHIOSTRO, TENUE, BORDO, ACCENTO = "#f1f4f7", "#ffffff", "#14202b", "#5b6976", "#dde4eb", "#1b64be"
CAMPO, SCELTA, SPENTO = "#f6f8fa", "#e1ecfa", "#97a3b0"       # caselle, voce selezionata, testo disattivato
TAVOLA, BARRA = "#143a5a", "#0f2b43"                          # fondo dei disegni e barra laterale
# Modello nella tavola: ala, coda, fusoliera, alettoni o elevoni, flap, parti mobili della coda; poi il taglio che le separa
MODELLO = ["#deebf7", "#f4b280", "#a8c0d6", "#6fb2f2", "#7fd6b4", "#e2773a", "#e8452f", "#c3ccd6", "#e8452f", "#33465a"]
TAGLIO = "#0f2b43"
LONGHERONE, ANIMA = "#f2a600", "#8a6a2c"                       # solette o tubo; anima e interno del tubo
# Quanto una striscia è vicina al suo clmax, poi flusso separato; velocità dell'aria rispetto a quella indisturbata
CARICO = [(0.0, "#4f8fc9"), (0.45, "#63c1b8"), (0.75, "#f3d56b"), (1.0, "#f5923e")]
VORTICE = "#ff86dc"                                                 # vortici marginali nella galleria
STACCATO = "#e23b4e"
GIUDIZIO = ["#cc2f41", "#a86a00", "#0b8262"]                     # testo: problema, da tenere d'occhio, bene
MARGINE = ["#e98a94", "#f3d56b", "#7fd6b4", "#9cc7ee", "#c9d5e0"]    # fasce del margine statico, da instabile a pesante di muso
VENTO = [(0.0, "#8a3fb5"), (0.55, "#3f7fe0"), (1.0, "#8fd3f0"), (1.35, "#f6d865"), (1.9, "#f2643d")]
# Simulatore: cielo dall'alto all'orizzonte, erba, e livrea del modello (sopra, estremità, sotto, strisce sotto, fusoliera, capottina, fascia)
CIELO, ORIZZONTE, PRATO, PRATO_SCURO = "#3f7fc4", "#dbe8f1", "#7f9c58", "#5f7d43"
LIVREA = ["#f6f7f9", "#e8452f", "#23406b", "#f3f0e6", "#eef1f5", "#1c2733", "#e8452f"]
RAGGIO = 10
# Ordine fisso: il colore segue la fase di volo ovunque
SERIE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
FASE = dict(termica=SERIE[0], crociera=SERIE[1], veloce=SERIE[2])

_file = lambda nome: (CARTELLA / nome).as_posix()
STILE = f"""
* {{ font-size: 13px; color: {INCHIOSTRO}; outline: 0; }}
QMainWindow, QDialog, QScrollArea, #fondo {{ background: {FONDO}; }}
QScrollArea {{ border: none; }}
#sezione {{ background: {CARTA}; border: 1px solid {BORDO}; border-radius: {RAGGIO}px; }}
#titolo {{ font-weight: 600; font-size: 14px; }}
#nota {{ color: {TENUE}; font-size: 12px; }}
#valore {{ font-size: 21px; font-weight: 600; }}
#cella {{ border-left: 1px solid {BORDO}; }}
#avviso {{ background: #fff5dc; border: 1px solid #f0d490; border-radius: 8px; color: #6b4a00; }}
#fatto {{ background: #e8f5ec; border: 1px solid #aed6ba; border-radius: 8px; color: #1f5a33; }}
#avviso QLabel, #errore QLabel, #fatto QLabel {{ background: transparent; border: none; }}
#errore {{ background: #fdeaea; border: 1px solid #efb1b1; border-radius: 8px; color: #8c1d1d; }}

#testata {{ background: {CARTA}; border-bottom: 1px solid {BORDO}; }}
#progetto {{ font-size: 16px; font-weight: 600; }}
#barra {{ background: {BARRA}; }}
#barra QToolButton {{ color: #a9bfd2; background: transparent; border: none; border-radius: 8px; font-size: 11px; padding: 1px 0; }}
#barra QToolButton:hover {{ background: #1a3d5b; color: white; }}
#barra QToolButton:checked {{ background: #26557d; color: white; font-weight: 600; }}
#barra QToolButton:focus {{ border: 1px solid #6fa3d0; }}
#filo {{ background: #264762; }}

QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox {{ background: {CAMPO}; border: 1px solid {BORDO}; border-radius: 6px; padding: 3px 8px; min-height: 20px;
    selection-background-color: {ACCENTO}; selection-color: white; }}
QLineEdit:hover, QDoubleSpinBox:hover, QSpinBox:hover, QComboBox:hover {{ border-color: #b9c6d3; }}
QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus {{ background: {CARTA}; border: 1px solid {ACCENTO}; }}
QLineEdit:disabled, QDoubleSpinBox:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: {SPENTO}; background: {FONDO}; }}
QComboBox {{ padding: 3px 2px 3px 8px; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox::down-arrow {{ image: url("{_file('freccia.svg')}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {CARTA}; border: 1px solid {BORDO}; selection-background-color: {SCELTA}; selection-color: {INCHIOSTRO}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid #b4c0cc; border-radius: 5px; background: {CARTA}; }}
QCheckBox::indicator:hover, QCheckBox::indicator:focus {{ border-color: {ACCENTO}; }}
QCheckBox::indicator:checked {{ background: {ACCENTO}; border-color: {ACCENTO}; image: url("{_file('spunta.svg')}"); }}

QPushButton {{ background: {CARTA}; border: 1px solid #cbd5df; border-radius: 7px; padding: 5px 12px; font-weight: 500; }}
QPushButton:hover {{ background: {CAMPO}; border-color: #a9b8c7; }}
QPushButton:pressed {{ background: {SCELTA}; }}
QPushButton:focus {{ border-color: {ACCENTO}; }}
QPushButton:disabled {{ color: {SPENTO}; background: {FONDO}; border-color: {BORDO}; }}
QPushButton#primario {{ background: {ACCENTO}; color: white; border: 1px solid {ACCENTO}; font-weight: 600; padding: 7px 16px; }}
QPushButton#primario:hover {{ background: #17569f; }}
QPushButton#primario:pressed {{ background: #12467f; }}
QPushButton#primario:focus {{ border-color: {INCHIOSTRO}; }}
QPushButton#primario:disabled {{ background: #a9c3e3; border-color: #a9c3e3; }}
QPushButton::menu-indicator {{ image: url("{_file('freccia.svg')}"); subcontrol-origin: padding; subcontrol-position: center right; right: 9px; width: 12px; height: 12px; }}
#testata QPushButton#menu {{ padding-right: 28px; }}
#testata QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 4px; }}
#testata QToolButton:hover {{ background: {FONDO}; }}
#testata QToolButton:checked {{ background: {SCELTA}; }}
#testata QToolButton:focus {{ border-color: {ACCENTO}; }}
#testa {{ background: transparent; border: none; text-align: left; font-weight: 600; font-size: 14px; padding: 4px 0; }}
#testa:hover, #testa:focus {{ color: {ACCENTO}; }}
#segmenti {{ background: #0f2f4a; border-radius: 9px; }}
#segmenti QPushButton {{ background: transparent; border: none; color: #bcd0e2; border-radius: 6px; padding: 5px 14px; }}
#segmenti QPushButton:hover {{ color: white; }}
#segmenti QPushButton:checked {{ background: {CARTA}; color: {INCHIOSTRO}; font-weight: 600; }}

QTableWidget {{ background: {CARTA}; gridline-color: #e8edf2; border: 1px solid {BORDO}; }}
QTableWidget QLineEdit, QTableWidget QDoubleSpinBox, QTableWidget QComboBox {{ background: {CARTA}; }}
QTableWidget QLineEdit:disabled, QTableWidget QDoubleSpinBox:disabled {{ background: {CAMPO}; }}
QTableWidget QLineEdit {{ border-radius: 0; padding: 0 3px; }}
QTableWidget#risultati {{ border: none; }}
QTableWidget#risultati::item {{ border-bottom: 1px solid #edf1f5; padding: 0 4px; }}
QTableWidget#risultati QHeaderView::section {{ background: {CARTA}; }}
QHeaderView {{ background: {CARTA}; border: none; }}
QHeaderView::section {{ background: {CAMPO}; border: none; border-bottom: 1px solid {BORDO}; padding: 4px; color: {TENUE}; font-size: 12px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle {{ background: #c3cdd7; border-radius: 3px; margin: 2px; }}
QScrollBar::handle:vertical {{ min-height: 36px; }} QScrollBar::handle:horizontal {{ min-width: 36px; }}
QScrollBar::handle:hover {{ background: #97a6b5; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QToolTip {{ background: {INCHIOSTRO}; color: white; border: none; padding: 6px; }}
QMenu {{ background: {CARTA}; border: 1px solid {BORDO}; padding: 5px; }}
QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 5px; }} QMenu::item:selected {{ background: {SCELTA}; }}
QProgressBar {{ border: none; border-radius: 9px; background: {BORDO}; text-align: center; height: 18px; }}
QProgressBar::chunk {{ background: #9dc8f7; border-radius: 9px; }}
QProgressBar#avanzamento {{ border: 1px solid {ACCENTO}; border-radius: 8px; background: {CARTA}; color: {INCHIOSTRO}; }}
QProgressBar#avanzamento::chunk {{ border-radius: 7px; }}
QStatusBar {{ background: {CARTA}; border-top: 1px solid {BORDO}; }}
"""


def applica(app):
    app.setStyle("Fusion")
    p = QPalette()
    for r, c in ((QPalette.Window, FONDO), (QPalette.Base, CARTA), (QPalette.Text, INCHIOSTRO), (QPalette.WindowText, INCHIOSTRO),
                 (QPalette.Button, CARTA), (QPalette.ButtonText, INCHIOSTRO), (QPalette.Highlight, ACCENTO), (QPalette.HighlightedText, "#ffffff")):
        p.setColor(r, QColor(c))
    app.setPalette(p)
    app.setStyleSheet(STILE)
    pg.setConfigOptions(antialias=True, background=CARTA, foreground=TENUE)


class Asse(pg.AxisItem):
    """Asse con la virgola decimale."""

    def tickStrings(self, valori, scala, passo):
        return [decimali(t).replace("-", "−") for t in super().tickStrings(valori, scala, passo)]

    def tickSpacing(self, mn, mx, lungo):
        """Sull'asse orizzontale tiene solo i passi i cui numeri ci stanno affiancati."""
        livelli = super().tickSpacing(mn, mx, lungo)
        if self.orientation != "bottom" or lungo <= 0:
            return livelli

        def ci_sta(passo):
            testo = max(len(t) for t in self.tickStrings([mn - mn % passo, mx - mx % passo], self.autoSIPrefixScale * self.scale, passo))
            return (mx - mn) / passo * (7.5 * testo + 8) <= lungo
        buoni = [q for q in livelli if ci_sta(q[0])]
        if not buoni:
            passo = livelli[0][0]
            for k in (2, 2.5, 5, 10):
                if ci_sta(passo * k):
                    break
            buoni = [(passo * k, 0)]
        return buoni


class Tela(pg.PlotWidget):
    """Area del grafico: resta leggibile anche nelle finestre piccole, dove è la pagina a scorrere."""

    def sizeHint(self):
        return self.minimumSize()

    def wheelEvent(self, e):
        # Se la pagina scorre, la rotella muove la pagina; con Ctrl (Cmd su Mac) ingrandisce comunque il grafico
        w = self.parentWidget()
        while w is not None and not isinstance(w, QScrollArea):
            w = w.parentWidget()
        if w is not None and w.verticalScrollBar().maximum() > 0 and not e.modifiers() & Qt.ControlModifier:
            e.ignore()
        else:
            super().wheelEvent(e)


class Grafico(QWidget):
    """Titolo + legenda + grafico; passando il mouse si leggono i valori di tutte le serie."""

    def __init__(self, titolo, x="", y="", proporzioni=False, cifre=(2, 3), lettura=True):
        super().__init__()
        self.setObjectName("sezione")
        self.setAttribute(Qt.WA_StyledBackground)
        l = QVBoxLayout(self)
        l.setContentsMargins(14, 11, 12, 8)
        l.setSpacing(2)
        self.titolo = QLabel(tr(titolo), objectName="titolo", wordWrap=True)
        self.legenda = QLabel("", objectName="nota")
        self.legenda.setTextFormat(Qt.RichText)
        self.legenda.setWordWrap(True)
        l.addWidget(self.titolo)
        l.addWidget(self.legenda)
        self.w = Tela(enableMenu=False, axisItems=dict(left=Asse('left'), bottom=Asse('bottom')))
        self.w.setMinimumSize(145, 150)
        self.w.setLabel("bottom", tr(x))
        self.w.setLabel("left", tr(y))
        for a in ("left", "bottom"):
            self.w.getAxis(a).enableAutoSIPrefix(False)
            self.w.getAxis(a).setPen(pg.mkPen("#c3cdd7"))
            self.w.getAxis(a).setTextPen(pg.mkPen(TENUE))
        self.w.showGrid(x=True, y=True, alpha=0.12)
        self.w.setMenuEnabled(False)
        self.w.hideButtons()
        self.w.setAspectLocked(proporzioni)
        l.addWidget(self.w, 1)
        self.curve, self.cifre = [], cifre
        self._punti, self._tracce, self._quadro = [], [], None
        self.w.getPlotItem().vb.sigResized.connect(self._ridisponi)
        self.w.getPlotItem().vb.sigRangeChanged.connect(self._etichette)
        self._riga = pg.InfiniteLine(angle=90, pen=pg.mkPen("#97a3b0", width=1))
        self._testo = pg.TextItem(color=INCHIOSTRO, fill=pg.mkBrush(255, 255, 255, 235), border=pg.mkPen(BORDO))
        self._testo.setZValue(50)
        if lettura:
            self.w.scene().sigMouseMoved.connect(self._muovi)
        self.w.leaveEvent = lambda e: self._mostra(False)

    def pulisci(self):
        self.w.clear()
        self.curve, self._punti, self._tracce, self._quadro = [], [], [], None
        for i in (self._riga, self._testo):
            self.w.addItem(i, ignoreBounds=True)
        self._mostra(False)
        self.legenda.setText("")

    def spazio(self, alto=0.12, x=None, y=None):
        """Inquadra i dati (o i limiti x, y) lasciando aria sopra per le etichette dei punti.

        L'aria si misura in pixel, perché il testo non rimpicciolisce con il grafico: si ricalcola a ogni cambio di misura.
        """
        self._quadro = (alto, x, y)
        self._ridisponi()

    def _ridisponi(self, *_):
        vb = self.w.getPlotItem().vb
        if self._quadro:
            alto, x, y = self._quadro
            if x is None or y is None:
                vb.autoRange(padding=0.03)
            vx, vy = vb.viewRange()
            a, b = y or vy
            H = max(vb.height(), 60)
            px = 30 if self._punti or y else 0
            k = (b - a) * max(alto, px / (H - px))
            vb.setRange(xRange=x or vx, yRange=(a - k, b) if vb.yInverted() else (a, b + k), padding=0)
        self._etichette()

    def _etichette(self, *_):
        """Mette ogni etichetta dove sta tutta nel grafico e copre meno curve."""
        vb = self.w.getPlotItem().vb
        (x0, x1), (y0, y1) = vb.viewRange()
        W, H = vb.width(), vb.height()
        if not self._punti or W < 2 or H < 2 or x1 <= x0 or y1 <= y0:
            return
        X = lambda v: (np.asarray(v) - x0) / (x1 - x0) * W
        Y = lambda v: (np.asarray(v) - y0) / (y1 - y0) * H if vb.yInverted() else (y1 - np.asarray(v)) / (y1 - y0) * H
        curve = []
        for cx, cy in self._tracce:
            u = np.linspace(0, max(len(cx) - 1, 0), 300)             # anche i tratti lunghi tra due soli punti
            curve.append((X(np.interp(u, np.arange(len(cx)), cx)), Y(np.interp(u, np.arange(len(cy)), cy))))
        for t, x, y, prima in self._punti:
            q = t.textItem.boundingRect()
            w, h, px, py = q.width(), q.height(), float(X(x)), float(Y(y))
            m, o = 1 + 7 / h, 8 / w                                  # distanza dal punto
            voto = []
            for i, (ax, ay) in enumerate((prima, (0.5, m), (0, m), (1, m), (0.5, 1 - m), (0, 1 - m), (1, 1 - m), (-o, 0.5), (1 + o, 0.5))):
                l, a = px - ax * w, py - ay * h
                fuori = max(-l, 0) + max(l + w - W, 0) + max(-a, 0) + max(a + h - H, 0)
                sopra = sum(int(((cx > l) & (cx < l + w) & (cy > a) & (cy < a + h)).sum()) for cx, cy in curve)
                voto.append((round(fuori), sopra, i, (ax, ay)))
            t.setAnchor(min(voto)[3])

    def _mostra(self, si):
        self._riga.setVisible(si)
        self._testo.setVisible(si)

    def linea(self, x, y, colore, nome=None, tratto=False, spessore=2, in_legenda=True, **kw):
        x, y = np.asarray(x, float), np.asarray(y, float)
        pen = pg.mkPen(colore, width=spessore, style=Qt.DashLine if tratto else Qt.SolidLine)
        c = self.w.plot(x, y, pen=pen, connect="finite", **kw)
        self._tracce.append((x, y))
        if nome:
            nome = tr(nome)
            self.curve.append((nome, x, y))
            if not in_legenda:
                return c
            seg = "╌╌" if tratto else "━━"
            self.legenda.setText(self.legenda.text() + f"<span style='color:{colore}'>{seg}</span>&nbsp;{nome.replace(' ', '&nbsp;').replace('/', '/&#8288;')} &nbsp; ")
        return c

    def punto(self, x, y, colore, testo=None, ancora=(0, 1)):
        self.w.addItem(pg.ScatterPlotItem([x], [y], size=10, brush=colore, pen=pg.mkPen(CARTA, width=2)))
        if testo:
            t = pg.TextItem(tr(testo), color=INCHIOSTRO, anchor=ancora)
            t.setPos(x, y)
            self.w.addItem(t, ignoreBounds=True)
            self._punti.append((t, x, y, ancora))
            self._etichette()

    def _muovi(self, pos):
        vb = self.w.getPlotItem().vb
        if not self.curve or not vb.sceneBoundingRect().contains(pos):
            return self._mostra(False)
        p = vb.mapSceneToView(pos)
        righe = [f"{self.w.getAxis('bottom').labelText}: " + decimali(f"{p.x():.{self.cifre[0]}f}")]
        for nome, x, y in self.curve:
            ok = np.isfinite(y)
            if ok.sum() > 1:
                o = np.argsort(x[ok])
                xx, yy = x[ok][o], y[ok][o]
                if xx[0] <= p.x() <= xx[-1]:
                    righe.append(f"{nome}: " + decimali(f"{np.interp(p.x(), xx, yy):.{self.cifre[1]}f}"))
        (x0, x1), (y0, y1) = vb.viewRange()
        self._riga.setPos(p.x())
        self._testo.setText("\n".join(righe))
        self._testo.setAnchor((1.05 if p.x() > (x0 + x1) / 2 else -0.05, 0))
        self._testo.setPos(p.x(), y1)
        self._mostra(True)

"""Schede dei risultati e degli ottimizzatori."""
from types import SimpleNamespace as NS

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
                               QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import lingua
from ..lingua import decimali, maiuscola, tr
from ..calcolo import coda as K
from ..calcolo.ottimizza import OBIETTIVI, ottimizza_ala, ottimizza_profilo, punti_da_analisi
from ..calcolo.disegno import ala_disegnata, spigoli
from ..calcolo.pianta import CORDA_MIN_PUNTA, CURVE, bezier, geometria, meno_punti, piu_punti, posizioni_lisce
from ..calcolo.prestazioni import dati_forbici
from ..calcolo.profili import carica, combina, con_bordo, leggi_dat, scrivi_dat
from ..calcolo.missione import consueta, missioni, ottimizza_missione
from ..calcolo.serie import adatta, adatta_profili, gruppi_profili, ottimizza_profili, riserva_punta
from .moduli import Numero, Scelta, casella_profilo
from .tema import ACCENTO, CARTA, FASE, INCHIOSTRO, SERIE, Grafico

GRIGIO = "#8593a1"


def n(v, d=1):
    return decimali(f"{v:,.{d}f}".replace(",", " ")).replace("-", "−")


def nome_fase(p, k):
    """Per i modelli a motore la fase lenta non è una termica."""
    return tr("lenta") if k == "termica" and p.sportivo else tr(k)


def zona(u):
    """Il punto della semiala (0 radice, 1 punta) in parole."""
    return tr("vicino alla radice") if u < 0.35 else tr("a metà ala") if u < 0.65 else tr("verso la punta")


def riquadro(titolo):
    w = QWidget(objectName="sezione")
    w.setAttribute(Qt.WA_StyledBackground)
    l = QVBoxLayout(w)
    l.setContentsMargins(14, 11, 14, 12)
    l.addWidget(QLabel(tr(titolo), objectName="titolo"))
    return w, l


class Tabella(QTableWidget):
    def __init__(self, colonne):
        super().__init__(0, len(colonne))
        self.setObjectName("risultati")
        self.setShowGrid(False)
        self.setHorizontalHeaderLabels([tr(c) for c in colonne])
        self.verticalHeader().hide()
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.setSelectionMode(QTableWidget.NoSelection)
        self.setFocusPolicy(Qt.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        h = self.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeToContents)
        h.setSectionResizeMode(0, QHeaderView.Stretch)

    def riempi(self, righe):
        self.setRowCount(len(righe))
        for i, r in enumerate(righe):
            for j, v in enumerate(r):
                q = QTableWidgetItem(str(tr(v)))
                q.setTextAlignment((Qt.AlignRight if j else Qt.AlignLeft) | Qt.AlignVCenter)
                self.setItem(i, j, q)
            self.setRowHeight(i, 26)
        self.setFixedHeight(26 * len(righe) + self.horizontalHeader().sizeHint().height() + 3)


def segmenti(voci, scelto):
    """Pulsanti affiancati di cui uno solo è acceso; `scelto` riceve il numero di quello premuto."""
    w = QWidget(objectName="segmenti")
    w.setAttribute(Qt.WA_StyledBackground)
    k = QHBoxLayout(w)
    k.setContentsMargins(3, 3, 3, 3)
    k.setSpacing(2)
    bb = []
    for i, t in enumerate(voci):
        b = QPushButton(tr(t), checkable=True, autoExclusive=True, checked=i == 0)
        b.clicked.connect(lambda _, i=i: scelto(i))
        k.addWidget(b)
        bb.append(b)
    return w, bb


def scorri(w):
    a = QScrollArea()
    a.setWidgetResizable(True)
    w.setObjectName("fondo")
    w.setAttribute(Qt.WA_StyledBackground)
    a.setWidget(w)
    a.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)       # non decide l'altezza della pagina
    a.setMinimumHeight(240)
    return a


def colonne(scheda, larghezza=372):
    """Impianto comune delle schede: comandi e risultati a sinistra, che scorrono, grafici a destra. Restituisce (sinistra, griglia di destra)."""
    l = QHBoxLayout(scheda)
    l.setContentsMargins(0, 0, 0, 0)
    sx = QWidget()
    s = QVBoxLayout(sx)
    s.setContentsMargins(0, 0, 0, 0)
    a = scorri(sx)
    a.setFixedWidth(larghezza)
    if lingua.codice != "it":                                       # testi più lunghi: la colonna si allarga quanto serve
        QTimer.singleShot(0, a, lambda: a.setFixedWidth(min(max(larghezza, sx.minimumSizeHint().width() + 12), larghezza + 70)))
    l.addWidget(a)
    d = QGridLayout()
    l.addLayout(d, 1)
    return s, d


class Pagina(QScrollArea):
    """Contenitore di una scheda: se la finestra è piccola la scheda scorre, invece di schiacciarsi o allargare la finestra."""

    def __init__(self, w):
        super().__init__()
        self.setWidgetResizable(True)
        self.setWidget(w)
        w.setObjectName("fondo")
        w.setAttribute(Qt.WA_StyledBackground)


# ------------------------------------------------------------------ prestazioni
class Prestazioni(QWidget):
    def __init__(self):
        super().__init__()
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        self.eff = Grafico(tr("Efficienza"), "V [m/s]", "L/D", cifre=(1, 1))
        self.cad = Grafico(tr("Velocità di caduta"), "V [m/s]", tr("caduta [m/s]"), cifre=(1, 2))
        self.cad.w.invertY(True)
        self.car = Grafico(tr("Portanza lungo l'apertura, in termica"), tr("posizione [% semiala]"), tr("cl locale"), cifre=(0, 2))
        self.res = Grafico(tr("Da dove viene la resistenza"), "", tr("resistenza [N]"), lettura=False)
        self.spi = Grafico(tr("Spinta e resistenza"), "V [m/s]", tr("forza [N]"), cifre=(1, 2))
        for i, w in enumerate((self.eff, self.cad, self.car, self.res)):
            g.addWidget(w, i // 2, i % 2)
        g.addWidget(self.spi, 2, 0, 1, 2)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)

    def mostra(self, r):
        vis, viste = [], set()
        for k, f in r.fasi.items():
            if f.flap in viste:
                continue
            viste.add(f.flap)
            uguali = [q for q in r.fasi if r.fasi[q].flap == f.flap]
            vis.append((k, f, tr("tutte le fasi") if len(uguali) == 3 else tr("{} (flap {}°)", tr(' e ').join(nome_fase(r.m.p, q) for q in uguali), n(f.flap))))
        for gr in (self.eff, self.cad, self.car, self.res, self.spi):
            gr.pulisci()
        vm = 3.2 * r.Vs if not r.m.p.motore else 3.4 * r.Vs
        self.car.titolo.setText(tr("Portanza lungo l'apertura, fase {}", nome_fase(r.m.p, 'termica')))
        for k, f, nome in vis:
            ok = (f.margine > 0) & (f.V < vm)
            self.eff.linea(f.V[ok], f.LD[ok], FASE[k], nome)
            self.cad.linea(f.V[ok], f.caduta[ok], FASE[k], nome)
        self.eff.punto(r.V_eff, r.LD_max, INCHIOSTRO, tr("{} a {} m/s", n(r.LD_max), n(r.V_eff)), (0.5, 1.2))
        self.cad.punto(r.V_min, r.caduta_min, INCHIOSTRO, tr("{} m/s a {} m/s", n(r.caduta_min, 2), n(r.V_min)), (0.0, 1.2))
        f = r.fasi["termica"]
        i = int(np.argmin(abs(f.V - r.V_min)))
        x = 100 * r.m.eta
        d = x >= 0
        self.car.linea(x[d], f.cl[d, i], FASE["termica"], tr("cl di lavoro"))
        self.car.linea(x[d], f.clmax[d, i], GRIGIO, tr("clmax del profilo"), True)
        # Barre impilate alle tre velocità caratteristiche
        voci = (("CDi", tr("indotta")), ("CDala", tr("profilo ala")), ("CDcoda", "coda"), ("CDfus", "fusoliera"), ("CDextra", tr("extra e carrello") if r.m.p.con_ruote and r.m.p.carrello_tipo == "Fisso" else tr("extra")))
        casi = [("termica", r.V_min), ("crociera", r.V_eff), ("veloce", min((2.2 if r.m.p.motore else 1.8) * r.V_eff, f.V[-1], r.extra.get("Vmax", 1e3)))]
        self.res.legenda.setText(" &nbsp; ".join(f"<span style='color:{c}'>■</span> {tr(v)}" for (_, v), c in zip(voci, SERIE)))
        ticks, self._alto = [], 0.0
        for j, (k, V) in enumerate(casi):
            q = r.fasi[k]
            base, tot = 0.0, 0.0
            for (a, _), c in zip(voci, SERIE):
                h = float(np.interp(V, q.V, getattr(q, a)) * 0.5 * r.m.rho * V * V * r.m.w.S)
                self.res.w.addItem(pg.BarGraphItem(x=[j], y0=[base], height=[h], width=0.46, brush=c, pen=pg.mkPen(CARTA, width=2)))
                base += h
            t = pg.TextItem(f"{n(base, 2)} N", color=INCHIOSTRO, anchor=(0.5, 1))
            t.setPos(j, base)
            self._alto = max(self._alto, base)
            self.res.w.addItem(t, ignoreBounds=True)
            ticks.append((j, f"{nome_fase(r.m.p, k)}\n{n(V)} m/s"))
        self.res.w.getAxis("bottom").setTicks([ticks])
        self.res.w.getAxis("bottom").setHeight(44)                # etichette su due righe
        mot = r.m.p.motore and "T" in r.extra
        self.spi.setVisible(mot)
        if mot:
            V = r.inviluppo.V
            ok = np.isfinite(r.extra["D"])
            self.spi.linea(V[ok], r.extra["T"][ok], SERIE[0], tr("spinta disponibile"))
            self.spi.linea(V[ok], r.extra["D"][ok], SERIE[1], tr("resistenza"))
            if "Vmax" in r.extra:
                v = r.extra["Vmax"]
                self.spi.punto(v, float(np.interp(v, V[ok], r.extra["D"][ok])), INCHIOSTRO, tr("Vmax {} m/s ({} km/h)", n(v), n(3.6 * v, 0)), (0.5, 1.3))
        for gr in (self.eff, self.cad, self.car, self.spi):
            gr.spazio()
        self.res.spazio(0.05, x=(-0.5, 2.5), y=(0, self._alto))


# ------------------------------------------------------------------ coda
class CurvaCoda(QWidget):
    """Pianta a spline di un piano di coda: punti di controllo della corda da trascinare e forma che ne esce, cerniera compresa."""
    cambiato = Signal(dict)

    def __init__(self):
        super().__init__()
        self.r, self.quale, self.X, self.Y = None, "h", [], []
        l = QVBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        w, q = riquadro(tr("Pianta a spline"))
        g = QGridLayout()                                             # su due righe: ci stanno anche nella finestra piccola
        self.sup, self.pre = Scelta(), Scelta()
        self.sup.activated.connect(lambda i: (setattr(self, "quale", self.voci[i][0]), self.mostra(self.r)))
        self.pre.addItems([tr("Curva di partenza…"), tr("Come l'ala"), *CURVE])
        self.pre.activated.connect(self._modello)
        self.piu, self.meno = QPushButton(tr("Aggiungi punto")), QPushButton(tr("Togli punto"))
        self.piu.setToolTip(tr("La curva non cambia: hai solo un punto in più da spostare"))
        self.piu.clicked.connect(lambda: self._emetti(*piu_punti(self.X, self.Y)))
        self.meno.clicked.connect(lambda: self._emetti(*meno_punti(self.X, self.Y)))
        for i, x in enumerate((self.sup, self.pre, self.piu, self.meno)):
            g.addWidget(x, i // 2, i % 2)
        q.addLayout(g)
        self.corda = Grafico(tr("Corda: trascina i punti"), tr("posizione / semiapertura"), tr("corda / corda alla radice"), lettura=False)
        self.forma = Grafico(tr("Pianta"), tr("dalla radice [mm]"), tr("x [mm]"), True, lettura=False)
        self.forma.w.invertY(True)
        q.addWidget(self.corda, 5)
        q.addWidget(self.forma, 4)
        l.addWidget(w)

    def mostra(self, r):
        p, self.r = r.p0, r
        nomi = dict(h=tr("Pannelli a V") if r.m.t.tipo == "A V" else "Canard" if r.m.t.tipo == "Canard" else tr("Stabilizzatore"), v="Deriva")
        self.voci = [(k, nomi[k]) for k, c_e in (("h", not p.senza_coda), ("v", r.m.t.tipo != "A V")) if c_e and getattr(p, f"pianta_{k}") == "Spline"]
        self.setVisible(bool(self.voci))
        if not self.voci:
            return
        if self.quale not in dict(self.voci):
            self.quale = self.voci[0][0]
        self.sup.clear()
        self.sup.addItems([v for _, v in self.voci])
        self.sup.setCurrentText(dict(self.voci)[self.quale])
        self.pre.setCurrentIndex(0)
        self.pre.model().item(1).setEnabled(p.pianta == "Curva" and not ala_disegnata(p))
        self.X, self.Y = (list(v) for v in getattr(p, f"curva_{self.quale}"))
        self.piu.setEnabled(len(self.X) < 7)
        self.meno.setEnabled(len(self.X) > 4)
        for g in (self.corda, self.forma):
            g.pulisci()
        self.c_curva = self.corda.linea([0], [0], ACCENTO, "curva", spessore=2.5)
        x = np.linspace(0, np.pi / 2, 120)
        self.corda.linea(np.sin(x), np.cos(x), GRIGIO, tr("ellisse"), True)
        self.c_pol = self.corda.linea([0], [0], "#c5ccd4", None, spessore=1)
        self.c_forma = self.forma.linea([0], [0], ACCENTO, None, spessore=2)
        self.c_cern = self.forma.linea([0], [0], SERIE[1], None, spessore=1.5)
        for i, (a, b) in enumerate(zip(self.X, self.Y)):
            t = pg.TargetItem((a, b), size=13, symbol="o", pen=pg.mkPen(INCHIOSTRO, width=1.5), brush=pg.mkBrush("white"), hoverBrush=pg.mkBrush(ACCENTO))
            t.sigPositionChanged.connect(lambda t, i=i: self._sposta(i, t))
            t.sigPositionChangeFinished.connect(lambda *_: self._emetti(self.X, self.Y))
            t.setZValue(20)
            self.corda.w.addItem(t)
        self._disegna()
        self.corda.w.setXRange(0, 1.05)
        self.corda.w.setYRange(0, max(1.1, max(self.Y) + 0.05))
        self.forma.w.autoRange()

    def _disegna(self):
        """La superficie mostrata ha la stessa area di quella del progetto: la forma cambia, la misura no (se la coda è dimensionata dai volumi)."""
        p, t = self.r.p0, self.r.m.t
        q = t.v if self.quale == "v" else t.pan_v or t.h
        s = K.Spline.da_curva(q.b, q.rif, (self.X, self.Y), **(dict(S=q.S) if p.coda_auto else dict(cr=q.cr)))
        u = s.stazioni(120)
        self.c_curva.setData(u, s.corda(u) / s.cr)
        self.c_pol.setData(self.X, self.Y)
        y, ba, c = 1000 * u * s.b * (1 if self.quale == "v" else 0.5), 1000 * (s.ba(u) - s.ba(0)), 1000 * s.corda(u)
        self.c_forma.setData(np.r_[y, y[::-1], y[0]], np.r_[ba, (ba + c)[::-1], ba[0]])
        mobile = not (p.deriva_fissa if self.quale == "v" else p.tutto_mobile and t.tipo != "A V")
        self.c_cern.setData(y if mobile else [], ba + s.rif * c if mobile else [])

    def _sposta(self, i, t):
        """Limiti: ascisse crescenti, primo punto a corda piena, ultimo all'estremità."""
        X, Y, m = self.X, self.Y, len(self.X) - 1
        x, y = t.pos().x(), t.pos().y()
        a = 1.0 if i == m else float(np.clip(x, X[i - 1] if i else 0, min(X[i + 1], 1 if i else 0.7)))
        b = 1.0 if i == 0 else float(np.clip(y, CORDA_MIN_PUNTA, 1.3))
        X[i], Y[i] = a, b
        if abs(a - x) + abs(b - y) > 1e-9:
            t.blockSignals(True)
            t.setPos(a, b)
            t.blockSignals(False)
        self._disegna()

    def _modello(self, i):
        if i:
            p = self.r.p0
            self._emetti(*((p.pianta_x, p.pianta_y) if i == 1 else CURVE[self.pre.currentText()]))

    def _emetti(self, x, y):
        self.cambiato.emit({f"curva_{self.quale}": [[round(float(v), 4) for v in q] for q in (x, y)]})


class Coda(QWidget):
    cambiato = Signal(dict)

    def __init__(self):
        super().__init__()
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        sx = QWidget()
        s = QVBoxLayout(sx)
        s.setContentsMargins(0, 0, 0, 0)
        w, q = riquadro(tr("Misure da costruire"))
        self.t1 = Tabella(["", tr("Orizzontale"), tr("Verticale")])
        q.addWidget(self.t1)
        self.nota = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.nota)
        s.addWidget(w)
        w, q = riquadro(tr("Stabilità"))
        self.t2 = Tabella(["", tr("Valore"), tr("Riferimento")])
        q.addWidget(self.t2)
        s.addWidget(w)
        s.addStretch(1)
        a = scorri(sx)
        a.setMinimumWidth(400)
        l.addWidget(a, 6)
        self.f = Grafico(tr("Diagramma a forbice"), tr("baricentro [% CMA]"), tr("volume di coda Vht"), lettura=False)
        self.curva = CurvaCoda()
        self.curva.cambiato.connect(self.cambiato)
        d = QVBoxLayout()
        d.addWidget(self.curva, 7)
        d.addWidget(self.f, 4)
        l.addLayout(d, 5)

    def mostra(self, r):
        m, p, t, w = r.m, r.m.p, r.m.t, r.m.w
        self.curva.mostra(r)
        mm = lambda v: tr("{} mm", n(1000 * v, 0))
        d2 = lambda v: tr("{} dm²", n(100 * v, 2))
        ell = [q for q in ((t.pan_v,) if t.tipo == "A V" else (t.h, t.v)) if isinstance(q, K.Ellisse)]

        def meta(*sup):
            """Corde intermedie: servono a tracciare le piante curve."""
            return [(tr("Corda al {}%", n(100 * u, 0)), *(mm(float(q.corda(u))) for q in sup), *[""] * (2 - len(sup))) for u in (0.5, 0.8)] if ell else []
        if t.h is None:
            v = t.v
            self.t1.setHorizontalHeaderLabels(["", tr("Deriva") + (" (×2)" if t.n_derive == 2 else ""), ""])
            fissa = [(tr("Parte mobile"), tr("nessuna"), "")] if p.deriva_fissa else [(tr("Parte mobile, radice"), mm(v.cr * p.dir_corda), ""), (tr("Parte mobile, estremità"), mm(v.ct * p.dir_corda), "")]
            self.t1.riempi([(tr("Altezza"), mm(v.b), ""), (tr("Corda radice"), mm(v.cr), ""), *meta(v), (tr("Corda estremità"), mm(v.ct), ""), (tr("Superficie di ognuna"), d2(v.S), ""), *fissa])
        elif t.tipo == "A V":
            q = t.pan_v
            ce = p.eq_corda
            self.t1.setHorizontalHeaderLabels(["", tr("Pannello (×2)"), ""])
            self.t1.riempi([(tr("Lunghezza pannello"), mm(q.b / 2), ""), (tr("Corda radice"), mm(q.cr), ""), *meta(q), (tr("Corda estremità"), mm(q.ct), ""),
                            (tr("Superficie totale"), d2(q.S), ""), (tr("Diedro di ogni pannello"), f"{n(t.diedro_v, 0)}°", ""),
                            (tr("Parte mobile, radice"), mm(q.cr * ce), ""), (tr("Parte mobile, estremità"), mm(q.ct * ce), "")])
        else:
            h, v = t.h, t.v
            eq = (tr("tutto mobile"),) * 2 if p.tutto_mobile else (mm(h.cr * p.eq_corda), mm(h.ct * p.eq_corda))
            self.t1.setHorizontalHeaderLabels(["", tr("Canard") if t.tipo == "Canard" else tr("Orizzontale"), tr("Verticale") + (" (×2)" if t.n_derive == 2 else "")])
            self.t1.riempi([(tr("Apertura / altezza"), mm(h.b), mm(v.b)), (tr("Corda radice"), mm(h.cr), mm(v.cr)), *meta(h, v), (tr("Corda estremità"), mm(h.ct), mm(v.ct)),
                            (tr("Superficie"), d2(h.S), d2(v.S)), (tr("Parte mobile, radice"), eq[0], tr("fissa") if p.deriva_fissa else mm(v.cr * p.dir_corda)),
                            (tr("Parte mobile, estremità"), eq[1], tr("fissa") if p.deriva_fissa else mm(v.ct * p.dir_corda))])
        fc = r.fasi["crociera"]
        eqv = lambda V: float(np.interp(V, fc.V, fc.eq))
        if t.h is None:
            self.nota.setText(tr("Senza coda equilibrano gli elevoni, dal {} al {}% della semiala: <b>{}°</b> alla massima efficienza, {}° in volo lento (negativo = in su). Braccio "
                                 "della deriva {}.", n(p.alettone_da, 0), n(p.alettone_a, 0), n(eqv(r.V_eff)), n(eqv(r.V_min)), mm(t.l_v)))
        elif t.tipo == "Canard":
            i = int(np.argmin(abs(fc.V - r.Vs)))
            self.nota.setText(tr("Braccio {} davanti all'ala. Calettamento del canard <b>{}°</b> rispetto alla corda alare. Allo stallo il canard arriva al suo limite con l'ala ancora "
                                 "a {} di cl dal proprio: deve restare un margine positivo.", mm(t.l), n(r.calett - p.sezioni[0].svergolo, 1), n(fc.marg_ala[i], 2)))
        else:
            self.nota.setText(tr("Braccio {} dal 25% CMA dell'ala al 25% CMA della coda. Calettamento della coda rispetto alla corda alare di radice: <b>{}°</b> (negativo = naso in "
                                 "giù), con elevatore a zero in crociera.", mm(t.l), n(r.calett - p.sezioni[0].svergolo, 1)))
        if ell:
            perno = p.tutto_mobile and isinstance(t.h, K.Ellisse) and t.tipo != "A V"
            self.nota.setText(self.nota.text() + (tr(" Pianta a spline con cerniera dritta") if all(isinstance(q, K.Spline) for q in ell) else tr(" Pianta curva con cerniera dritta") if any(isinstance(q, K.Spline) for q in ell) else tr(" Pianta ellittica con cerniera dritta")) + (tr(" (nel piano tutto mobile è dritta la linea del 25%, dove sta il perno)") if perno else "") +
                              tr(": le percentuali delle corde vanno dalla radice alla punta."))
        x = lambda h: tr("{}% CMA · {} mm", n(100 * h, 0), n(1000 * (w.xba + h * w.cma), 0))
        righe = [(tr("Vht effettivo"), n(t.vht, 3), tr("scelto: {}", n(p.vht, 2)) if p.coda_auto else tr("manuale")), (tr("Vvt effettivo"), n(t.vvt, 4), tr("scelto: {}", n(p.vvt, 3)) if p.coda_auto else tr("manuale")),
                 (tr("Punto neutro (reticolo)"), x(m.hn), tr("usato dall'app")), (tr("Punto neutro (PDF)"), x(m.hn_pdf), tr("controllo")),
                 (tr("Baricentro"), x(m.h), tr("mm dal BA di radice")), (tr("Margine statico"), f"{n(100 * m.ms)}%", "PDF: 2-10%"),
                 (tr("Stabilità direzionale Cnβ"), tr("{}/rad", n(m.Cn_beta, 3)), tr("positiva = stabile")),
                 (tr("Spirale, parametro B"), n(r.extra["B"]), tr("> 5 stabile da sola"))]
        if t.h is None:
            righe = righe[1:]
        if p.carrello:
            q = 0.5 * m.rho * (1.1 * r.Vs) ** 2
            righe.append((tr("Vht per la rotazione"), n(K.vht_rotazione(p.carrello / 1000, m.W, q, w.S, w.cma), 2), tr("minimo al decollo")))
        self.t2.riempi(righe)
        f = self.f
        f.pulisci()
        if p.config != "Classica":                                    # le forbici del PDF valgono solo con la coda dietro
            f.titolo.setText(tr("Equilibrio alle varie velocità"))
            f.w.setLabel("bottom", "V [m/s]")
            f.w.setLabel("left", tr("elevoni [°]") if t.h is None else tr("elevatore del canard [°]"))
            ok = (fc.margine > 0) & (fc.V < 3.2 * r.Vs)
            f.linea(fc.V[ok], fc.eq[ok], SERIE[0], tr("positivo = in giù"))
            f.punto(r.V_eff, eqv(r.V_eff), INCHIOSTRO, tr("massima efficienza"), (-0.05, 0.5))
            f.w.autoRange()
            return
        f.titolo.setText(tr("Diagramma a forbice"))
        f.w.setLabel("bottom", tr("baricentro [% CMA]"))
        f.w.setLabel("left", tr("volume di coda Vht"))
        d = dati_forbici(r)
        f.linea(100 * d["anteriore"], d["vht"], SERIE[0], tr("limite anteriore"))
        f.linea(100 * d["posteriore"], d["vht"], SERIE[1], tr("limite posteriore ({}%)", n(p.ms, 0)))
        f.linea(100 * d["neutro"], d["vht"], GRIGIO, tr("punto neutro (PDF)"), True)
        f.punto(100 * m.h, t.vht, INCHIOSTRO, tr("progetto attuale"), (-0.08, 0.5))
        f.w.setXRange(-10, 90)
        f.w.setYRange(0, 1.1)


# ------------------------------------------------------------------ profili
class Profili(QWidget):
    usa = Signal(object, object)            # profilo nuovo, indici delle sezioni (None = aggiungi soltanto)
    avvia = Signal(object, object)          # funzione(avanza), funzione(risultato)
    usa_serie = Signal(object)              # progetto con i profili adattati
    scegli = Signal(object)                 # apre «Cambia profilo» sulla sezione

    def __init__(self):
        super().__init__()
        self.r, self.o = None, None
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        sx = QWidget()
        s = QVBoxLayout(sx)
        s.setContentsMargins(0, 0, 0, 0)
        sx.setFixedWidth(350)
        w, q = riquadro(tr("Profilo in esame"))
        r = QHBoxLayout()
        self.sez = Scelta()
        self.sez.activated.connect(self._scelta)
        r.addWidget(self.sez, 1)
        b = QPushButton(tr("Importa .dat"))
        b.clicked.connect(self._importa)
        r.addWidget(b)
        q.addLayout(r)
        self.b_scegli = QPushButton(tr("Cambia profilo…"), objectName="primario")
        self.b_scegli.setToolTip(tr("Profili consigliati per questo modello e tutta la libreria, con il confronto"))
        self.b_scegli.clicked.connect(lambda: self.scegli.emit(self.sez.currentIndex()))
        q.addWidget(self.b_scegli)
        r = QHBoxLayout()
        r.addWidget(QLabel(tr("Confronta con")))
        self.conf = casella_profilo()
        self.conf.setPlaceholderText(tr("nome, es. sd7037"))
        self.conf.editingFinished.connect(self._confronta)
        r.addWidget(self.conf, 1)
        q.addLayout(r)
        r = QHBoxLayout()
        self.b_conf1, self.b_conf2 = QPushButton(tr("Usa in questa sezione")), QPushButton(tr("Usa su tutta l'ala"))
        for b, tutte in ((self.b_conf1, False), (self.b_conf2, True)):
            b.setToolTip(tr("Mette sull'ala il profilo del confronto"))
            b.clicked.connect(lambda _=False, t=tutte: self._usa_confronto(t))
            r.addWidget(b)
        q.addLayout(r)
        self.dati = Tabella(["", tr("Attuale"), tr("Confronto")])
        q.addWidget(self.dati)
        self.est = QCheckBox(tr("Campo esteso ±180° (post-stallo)"))
        self.est.toggled.connect(self._disegna)
        q.addWidget(self.est)
        s.addWidget(w)

        w, q = riquadro(tr("Profili lungo l'ala"))
        q.addWidget(QLabel(tr("Verso la punta la corda cala e con lei il Reynolds: lo stesso profilo porta meno e l'ala può stallare dall'estremità. Da quello di radice ricava un profilo adatto a ogni sezione."), objectName="nota", wordWrap=True))
        self.b_serie = QPushButton(tr("Adatta i profili lungo l'ala"))
        self.b_serie.clicked.connect(self._serie)
        q.addWidget(self.b_serie)
        self.t_serie = Tabella(["", tr("Prima"), tr("Dopo")])
        self.t_serie.hide()
        q.addWidget(self.t_serie)
        self.n_serie = QLabel(objectName="nota", wordWrap=True)
        self.n_serie.hide()
        q.addWidget(self.n_serie)
        self.b_usa = QPushButton(tr("Usa questi profili"))
        self.b_usa.hide()
        self.b_usa.clicked.connect(self._applica_serie)
        q.addWidget(self.b_usa)
        s.addWidget(w)

        w, q = riquadro(tr("Combina due profili"))
        q.addWidget(QLabel(tr("Mescola il profilo in esame con un altro, o ne cambia solo misure, naso e finitura. Il risultato va nel confronto."), objectName="nota", wordWrap=True))
        g = QGridLayout()
        self.c_nome, self.c_curv, self.c_sp, self.c_fr = casella_profilo(), Numero(0, 100, 5, 0, "%"), Numero(0, 30, 0.1, 1, "%"), Numero(-0.1, 12, 0.1, 1, "%")
        self.c_nome.setPlaceholderText(tr("nome, es. mh32"))
        self.c_curv.setValue(100)
        self.c_sp.setSpecialValueText(tr("invariato"))
        self.c_fr.setSpecialValueText(tr("come viene"))
        self.c_fr.setValue(-0.1)
        self.c_come, self.c_spb, self.c_die, self.c_naso, self.c_lis = Scelta(), Numero(0, 100, 5, 0, "%"), Numero(-5, 100, 5, 0, "%"), Numero(30, 300, 5, 0, "%"), Scelta()
        self.c_come.addItems([tr("Spessore e linea media"), tr("Dorso di uno, ventre dell'altro")])
        self.c_die.setSpecialValueText(tr("come davanti"))
        self.c_die.setValue(-5)
        self.c_naso.setValue(100)
        self.c_lis.addItems([tr("No"), tr("Poco"), tr("Media"), tr("Molto")])
        self.c_come.activated.connect(lambda i: [c.setEnabled(i == 0) for c in (self.c_curv, self.c_spb, self.c_die)])
        for i, (t, c, a) in enumerate(((tr("Altro profilo"), self.c_nome, tr("Vuoto: si modifica solo il profilo in esame")), (tr("Come"), self.c_come, tr("Il dorso è quello del profilo in esame")),
                                       (tr("Curvatura dall'altro"), self.c_curv, tr("100% = tutta dell'altro, 50% = a metà strada")), (tr("Spessore dall'altro"), self.c_spb, tr("0% = quello del profilo in esame")),
                                       (tr("Al bordo d'uscita"), self.c_die, tr("Le due quote sopra valgono al bordo d'attacco e lungo la corda diventano questa")),
                                       (tr("Spessore massimo"), self.c_sp, tr("In % della corda")), (tr("Curvatura massima"), self.c_fr, tr("In % della corda")),
                                       (tr("Raggio del naso"), self.c_naso, tr("Più tondo regge incidenze maggiori, più stretto resiste meno in velocità: controlla sulle polari")), (tr("Liscia il contorno"), self.c_lis, tr("Per i profili copiati da un disegno o da un file rovinato")))):
            c.setToolTip(tr(a))
            c.setAccessibleName(tr(t))
            g.addWidget(QLabel(tr(t)), i, 0)
            g.addWidget(c, i, 1)
        q.addLayout(g)
        r = QHBoxLayout()
        self.b_comb, self.b_comb_usa = QPushButton(tr("Combina e confronta")), QPushButton(tr("Usa nella sezione"))
        self.b_comb.clicked.connect(self._combina)
        self.b_comb_usa.clicked.connect(lambda: self.usa.emit(self.comb, [self.sez.currentIndex()]))
        self.b_comb_usa.setEnabled(False)
        r.addWidget(self.b_comb)
        r.addWidget(self.b_comb_usa)
        q.addLayout(r)
        self.n_comb = QLabel(objectName="nota", wordWrap=True)
        self.n_comb.hide()
        q.addWidget(self.n_comb)
        s.addWidget(w)

        w, q = riquadro(tr("Ottimizza il profilo"))
        q.addWidget(QLabel(tr("Riduce la resistenza ai tre punti di lavoro della sezione scelta. Il peso dice quanto conta ogni punto."), objectName="nota", wordWrap=True))
        self.pt = QTableWidget(3, 4)
        self.pt.setHorizontalHeaderLabels([tr("fase"), "cl", tr("Re"), tr("peso")])
        self.pt.verticalHeader().hide()
        self.pt.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for i in range(3):
            self.pt.setRowHeight(i, 28)
        self.pt.setFixedHeight(3 * 28 + self.pt.horizontalHeader().sizeHint().height() + 4)
        q.addWidget(self.pt)
        b = QPushButton(tr("Rileggi i punti dall'ala"))
        b.clicked.connect(self._punti)
        q.addWidget(b)
        g = QGridLayout()
        self.vs, self.vcm, self.vcl, self.v90 = Numero(3, 30, 0.1, 1, "%"), Numero(-0.25, 0.1, 0.01, 3), Numero(0.2, 2.5, 0.05, 2), Numero(0.2, 6, 0.1, 1, "%")
        self.v90.setValue(1.2)
        for i, (t, v, a) in enumerate(((tr("Spessore minimo"), self.vs, tr("Spessore massimo del profilo, in % della corda")),
                                       (tr("Spessore al 90%"), self.v90, tr("Spessore minimo vicino al bordo d'uscita, in % della corda")),
                                       (tr("Cm minimo"), self.vcm, tr("Vale nei tre punti di lavoro qui sopra, non a ogni cl.\nPiù vicino a zero = meno carico in coda e meno torsione")),
                                       (tr("clmax minimo"), self.vcl, tr("Al Reynolds più basso dei tre punti")))):
            e = QLabel(tr(t))
            e.setToolTip(tr(a))
            v.setToolTip(tr(a))
            g.addWidget(e, i, 0)
            g.addWidget(v, i, 1)
        q.addLayout(g)
        self.sim = QCheckBox(tr("Profilo simmetrico"))
        q.addWidget(self.sim)
        self.vai = QPushButton(tr("Ottimizza profilo"), objectName="primario")
        self.vai.clicked.connect(self._ottimizza)
        q.addWidget(self.vai)
        self.b_tutti = QPushButton()
        self.b_tutti.setToolTip(tr("Ogni profilo parte da se stesso e lavora nei punti delle sue sezioni. Valgono i pesi della tabella; spessore, Cm e clmax\nsi prendono da ogni profilo, non dai limiti qui sopra. Alla fine si controlla lo stallo dell'ala intera"))
        self.b_tutti.clicked.connect(self._tutti)
        q.addWidget(self.b_tutti)
        self.esito = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.esito)
        self.t_tutti = Tabella([tr("Ala intera"), tr("Prima"), tr("Dopo")])
        self.n_tutti = QLabel(objectName="nota", wordWrap=True)
        self.u_tutti = QPushButton(tr("Usa tutti questi profili"))
        self.u_tutti.clicked.connect(lambda: self.usa_serie.emit(self.q_tutti.progetto))
        for w_ in (self.t_tutti, self.n_tutti, self.u_tutti):
            q.addWidget(w_)
        r = QHBoxLayout()
        self.b1, self.b2 = QPushButton(tr("Usa in questa sezione")), QPushButton(tr("Usa su tutta l'ala"))
        self.b1.clicked.connect(lambda: self._usa(False))
        self.b2.clicked.connect(lambda: self._usa(True))
        r.addWidget(self.b1)
        r.addWidget(self.b2)
        q.addLayout(r)
        self.b3 = QPushButton(tr("Salva profilo .dat"))
        self.b3.clicked.connect(self._salva)
        q.addWidget(self.b3)
        s.addWidget(w)
        s.addStretch(1)
        a = scorri(sx)
        a.setFixedWidth(364)
        l.addWidget(a)
        dx = QGridLayout()
        self.g0 = Grafico(tr("Contorno"), "x/c", "z/c", True, lettura=False)
        self.g1 = Grafico(tr("Polare"), tr("cd × 1000"), "cl", lettura=False)
        self.g2 = Grafico(tr("Portanza"), tr("alfa [°]"), "cl")
        self.g3 = Grafico(tr("Efficienza del profilo"), "cl", "cl/cd", cifre=(2, 1))
        self.g4 = Grafico(tr("Transizione sul dorso"), "cl", "x/c", cifre=(2, 2))
        # I due grafici a destra cambiano grandezza: (nome, unità, valore dalla polare)
        self.altre = [(tr("Efficienza del profilo"), "cl/cd", lambda p: p["cl"] / p["cd"]), (tr("Transizione sul dorso"), "x/c", lambda p: p["xtr_sup"]), (tr("Fattore di potenza"), "cl^1,5/cd", lambda p: np.maximum(p["cl"], 0)**1.5 / p["cd"]),
                      (tr("Momento al 25%"), tr("Cm"), lambda p: p["cm"]), (tr("Transizione sul ventre"), "x/c", lambda p: p["xtr_inf"]), (tr("Resistenza"), tr("cd × 1000"), lambda p: 1000 * p["cd"])]
        self.quale = []
        for g, i in ((self.g3, 0), (self.g4, 1)):
            c = Scelta()
            c.addItems([q[0] for q in self.altre])
            c.setCurrentIndex(i)
            c.setAccessibleName(tr("Grandezza del grafico"))
            c.activated.connect(lambda *_: self._disegna())
            g.layout().insertWidget(1, c)
            g.titolo.hide()
            self.quale.append(c)
        self.g0.w.setMinimumHeight(100)
        dx.addWidget(self.g0, 0, 0, 1, 2)
        dx.addWidget(self.g1, 1, 0)
        dx.addWidget(self.g3, 1, 1)
        dx.addWidget(self.g2, 2, 0)
        dx.addWidget(self.g4, 2, 1)
        dx.setRowStretch(0, 2)
        dx.setRowStretch(1, 3)
        dx.setRowStretch(2, 3)
        l.addLayout(dx, 1)
        self._bottoni()

    def _bottoni(self):
        for b in (self.b1, self.b2, self.b3):
            b.setEnabled(self.o is not None)

    def mostra(self, r):
        self._togli_serie()
        self._togli_tutti()
        k = len(gruppi_profili(r.p0))
        self.b_tutti.setVisible(k > 1)                               # con un profilo solo basta il pulsante sopra
        self.b_tutti.setText(tr("Ottimizza tutti i {} profili dell'ala", k))
        primo = self.r is None or [s.profilo for s in self.r.p0.sezioni] != [s.profilo for s in r.p0.sezioni]
        self.r = r
        self.b_serie.setEnabled(self.serie_possibile())
        self.b_serie.setToolTip("" if self.serie_possibile() else tr("Solo per gli alianti con piano di coda: negli altri modelli profilo e svergolo hanno altri compiti"))
        i = max(self.sez.currentIndex(), 0)
        self.sez.blockSignals(True)
        self.sez.clear()
        for k, s in enumerate(r.p0.sezioni):
            self.sez.addItem(tr("Sezione {}, y = {} mm: {}", k + 1, format(s.y, ".0f"), s.profilo))
        self.sez.setCurrentIndex(min(i, len(r.p0.sezioni) - 1))
        self.sez.blockSignals(False)
        if primo:
            self._vincoli()
        self._punti()
        self._disegna()

    # ------------------------------------------------------------ serie lungo l'ala
    def serie_possibile(self):
        return self.r is not None and adatta(self.r.p0)

    def _togli_serie(self):
        self.q_serie = None
        for w in (self.t_serie, self.n_serie, self.b_usa):
            w.hide()

    def _serie(self):
        p = self.r.p0.copia()
        self.avvia.emit(lambda av: adatta_profili(p, av), self._serie_fatta)

    def _confronto_ala(self, a, d):
        """Righe prima / dopo dell'ala intera."""
        V = 2.2 * a.V_eff
        D = lambda r: float(np.interp(V, r.inviluppo.V, r.inviluppo.CD)) * 0.5 * r.m.rho * V**2 * r.m.w.S
        return [(tr("Riserva allo stallo in punta"), *(f"{n(100 * riserva_punta(r), 0)}%" for r in (a, d))), (tr("Stallo [m/s]"), n(a.Vs), n(d.Vs)), (tr("Efficienza massima"), n(a.LD_max), n(d.LD_max)),
                             (tr("Caduta minima [m/s]"), n(a.caduta_min, 3), n(d.caduta_min, 3)), (tr("Resistenza a {} m/s [N]", n(V, 0)), n(D(a), 2), n(D(d), 2))]

    def _serie_fatta(self, o):
        self.q_serie = o.progetto
        self.t_serie.riempi(self._confronto_ala(o.prima, o.dopo))
        f = lambda q: carica(q.nome, o.progetto.profili_personali)
        self.n_serie.setText(tr("Profili dalla radice alla punta (il numero è il Reynolds in crociera, in migliaia):<br>") + "<br>".join(
            tr("y = {} mm: <b>{}</b>, spessore {}%, curvatura {}%", n(q.y, 0), q.nome, n(100 * f(q).spessore), n(100 * f(q).curvatura)) for q in o.righe) +
            (tr("<br>In più {}° di svergolo negativo in punta: a Reynolds così bassi il profilo da solo non basta.", n(o.svergolo, 2)) if o.svergolo else tr("<br>Lo svergolo non cambia.")))
        for w in (self.t_serie, self.n_serie, self.b_usa):
            w.show()
        self.o = None
        self._togli_tutti()
        self._bottoni()
        self._disegna()

    # ------------------------------------------------------------ tutti i profili insieme
    def _togli_tutti(self):
        self.q_tutti = None
        for w in (self.t_tutti, self.n_tutti, self.u_tutti):
            w.hide()

    def _tutti(self):
        pesi = {self.pt.item(i, 0).data(Qt.UserRole): self.pt.cellWidget(i, 3).value() for i in range(3)}
        if not any(pesi.values()):
            self.esito.setText(tr("Dai un peso maggiore di zero ad almeno un punto."))
            return
        p = self.r.p0.copia()
        self.avvia.emit(lambda av: ottimizza_profili(p, pesi, av), self._tutti_fatti)

    def _tutti_fatti(self, o):
        self._togli_tutti()
        self.o, self.q_tutti = None, o
        self._bottoni()
        self.esito.setText("")
        righe = []
        for q in o.righe:
            dove = tr("sezione {}" if len(q.sezioni) == 1 else "sezioni {}", ', '.join(str(i + 1) for i in q.sezioni))
            x = q.risultato
            righe.append(tr("<b>{}</b> ({}): resta com'è, non c'è un miglioramento utile", q.nome, dove) if x is None else
                         tr("<b>{} → {}</b> ({}): {}% di resistenza in meno, clmax {} → {}", q.nome, q.nuovo, dove, n(100 * x.guadagno), n(x.clmax_prima, 2), n(x.clmax_dopo, 2)))
        cambia = any(q.risultato for q in o.righe)
        self.n_tutti.setText("<br>".join(righe) + "".join(tr("<br><b>Avviso nuovo:</b> {}", a) for a in o.avvisi) + (tr("<br>Scegli una sezione in alto per confrontare i due profili nei grafici.") if cambia else ""))
        self.t_tutti.riempi(self._confronto_ala(o.prima, o.dopo))
        self.n_tutti.show()
        self.t_tutti.setVisible(cambia)
        self.u_tutti.setVisible(cambia)
        self._disegna()

    def _applica_serie(self):
        self.usa_serie.emit(self.q_serie)

    @property
    def base(self):
        return self._con_bordo(carica(self.r.p0.sezioni[self.sez.currentIndex()].profilo, self.r.p0.profili_personali))

    def _con_bordo(self, q):
        """Il profilo come sarà sull'ala: con il bordo d'uscita scelto, alla corda della sezione."""
        return q and con_bordo(q, self.r.p0.bordo_ala, self.r.p0.sezioni[self.sez.currentIndex()].corda)

    def _scelta(self):
        self.o = None
        self.esito.setText("")
        self._bottoni()
        self._vincoli()
        self._punti()
        self._disegna()

    def _vincoli(self):
        b = self.base
        p = b.polare(np.arange(-2, 15, 0.5), 1.5e5, self.r.m.p.ncrit)
        self.vs.setValue(100 * b.spessore)
        self.vcm.setValue(min(float(p["cm"][:16].min()) - 0.005, 0.0))
        self.sim.setChecked(abs(b.curvatura) < 1e-3)
        self._cl_auto = True

    def _punti(self):
        i = self.sez.currentIndex()
        s = self.r.p0.sezioni
        eta = min(s[i].y / s[-1].y, 0.95)
        P = punti_da_analisi(self.r, eta)
        for k, q in enumerate(P):
            it = QTableWidgetItem(nome_fase(self.r.m.p, q.nome))
            it.setData(Qt.UserRole, q.nome)
            it.setFlags(Qt.ItemIsEnabled)
            self.pt.setItem(k, 0, it)
            for j, (v, a) in enumerate(((q.cl, (-0.5, 1.8, 0.05, 2)), (q.Re / 1000, (15, 3000, 10, 0, "k")), (q.peso, (0, 10, 0.5, 1)))):
                vecchio = self.pt.cellWidget(k, j + 1)
                if j == 2 and vecchio:
                    continue
                w = Numero(*a)
                w.setStyleSheet("border:none")
                w.setValue(v)
                self.pt.setCellWidget(k, j + 1, w)
        if getattr(self, "_cl_auto", True):
            Rm = min(q.Re for q in P)
            c = self.base.polare(np.arange(4, 16, 0.5), Rm, self.r.m.p.ncrit)["cl"].max()
            self.vcl.setValue(np.floor((c - 0.04) * 100) / 100)
            self._cl_auto = False

    def _leggi_punti(self):
        v = lambda i, j: self.pt.cellWidget(i, j).value()
        P = [NS(nome=self.pt.item(i, 0).data(Qt.UserRole), cl=v(i, 1), Re=v(i, 2) * 1000, peso=v(i, 3)) for i in range(3)]
        return [q for q in P if q.peso > 0]

    def _combina(self):
        if self.r is None:
            return
        p = self.r.p0
        a = carica(p.sezioni[self.sez.currentIndex()].profilo, p.profili_personali)
        t = self.c_nome.text().strip()
        try:
            b = carica(t if t in p.profili_personali else t.lower().replace(" ", ""), p.profili_personali) if t else a
        except (ValueError, KeyError) as e:
            self.n_comb.setText(str(e).strip("'"))
            self.n_comb.show()
            return
        base, k = f"{a.nome}+{b.nome}-" if t else f"{a.nome}-m", 1
        while f"{base}{k}" in p.profili_personali:
            k += 1
        try:
            q = self.comb = combina(a, b, self.c_curv.value() if t else 0.0, self.c_sp.value() or None, self.c_fr.value() if self.c_fr.value() >= 0 else None, f"{base}{k}", self.c_spb.value(),
                                    self.c_die.value() if self.c_die.value() >= 0 else None, self.c_come.currentIndex() == 1, self.c_naso.value(), self.c_lis.currentIndex())
        except ValueError as e:
            self.n_comb.setText(str(e))
            self.n_comb.show()
            return
        self.n_comb.setText(tr("<b>{}</b>: è tra i tuoi profili.", q.nome))
        self.n_comb.show()
        self.b_comb_usa.setEnabled(True)
        self.conf.setText(q.nome)
        self.usa.emit(q, None)

    def _nome_confronto(self):
        """Profilo scritto nella casella."""
        t, p = self.conf.text().strip(), self.r.p0
        try:
            q = carica(t if t in p.profili_personali else t.lower().replace(" ", ""), p.profili_personali) if t else None
        except Exception:
            return None
        return q

    def _usa_confronto(self, tutte):
        q = self._nome_confronto()
        if q is not None:
            self.conf.clear()
            self.usa.emit(q, list(range(len(self.r.p0.sezioni))) if tutte else [self.sez.currentIndex()])

    def _confronta(self):
        if self.r:
            self._disegna()

    def _altro(self):
        if self.o is not None:
            return self.o.profilo
        if self.q_tutti is not None:
            x = next(q.risultato for q in self.q_tutti.righe if self.sez.currentIndex() in q.sezioni)
            if x is not None:
                return x.profilo
        if self.q_serie is not None:                                  # profili adattati lungo l'ala, non ancora usati
            y = self.r.p0.sezioni[self.sez.currentIndex()].y
            s = min(self.q_serie.sezioni, key=lambda q: abs(q.y - y))
            if s.profilo != self.r.p0.sezioni[self.sez.currentIndex()].profilo:
                return carica(s.profilo, self.q_serie.profili_personali)
        t = self.conf.text().strip()
        if not t:
            return None
        try:
            return carica(t if t in self.r.m.p.profili_personali else t.lower().replace(" ", ""), self.r.m.p.profili_personali)
        except Exception:
            self.conf.setText("")
            self.conf.setPlaceholderText(tr("«{}» non trovato", t))
            return None

    def _disegna(self, *_):
        if self.r is None:
            return
        b, a, nc = self.base, self._con_bordo(self._altro()), self.r.m.p.ncrit
        si = self._nome_confronto() is not None
        self.b_conf1.setEnabled(si)
        self.b_conf2.setEnabled(si)
        for g in (self.g0, self.g1, self.g2, self.g3, self.g4):
            g.pulisci()
        for g, c in zip((self.g3, self.g4), self.quale):
            g.w.setLabel("left", self.altre[c.currentIndex()][1])
        coppie = [(b, True)] if a is None else [(b, False), (a, True)]
        for q, _ in coppie:
            c = q.coordinate
            self.g0.linea(c[:, 0], c[:, 1], GRIGIO if (a is not None and q is b) else ACCENTO, q.nome, tratto=a is not None and q is b)
        P = self._leggi_punti()
        esteso = self.est.isChecked()
        al = np.arange(-180, 180.1, 2.0) if esteso else np.arange(-6, 15.01, 0.25)
        for j, pt in enumerate(P):
            for q, pieno in coppie:
                p = q.polare_estesa(al, pt.Re, nc) if esteso else q.polare(al, pt.Re, nc)
                col, nome = FASE[pt.nome], f"Re {pt.Re / 1000:.0f}k" + ("" if a is None else f" {q.nome}")
                kw = dict(tratto=not pieno, in_legenda=False)
                self.g2.linea(al, p["cl"], col, nome, **kw)
                self.g1.linea(1000 * p["cd"], p["cl"], col, nome, **kw)
                if not esteso:
                    k = int(np.argmax(p["cl"]))
                    for g, c in zip((self.g3, self.g4), self.quale):
                        g.linea(p["cl"][:k + 1], self.altre[c.currentIndex()][2](p)[:k + 1], col, nome, **kw)
        leg = " &nbsp; ".join(f"<span style='color:{FASE[q.nome]}'>━━</span>&nbsp;Re&nbsp;{q.Re / 1000:.0f}k" for q in P)
        for g in (self.g1, self.g2, self.g3, self.g4):
            g.legenda.setText(leg + (f" &nbsp; (╌╌&nbsp;{b.nome})" if a is not None else ""))
        for g in (self.g1, self.g2, self.g3, self.g4, self.g0):
            g.w.enableAutoRange()
        if not esteso:
            self.g1.w.setXRange(0, 45)
            self.g1.w.setYRange(-0.6, 1.6)
        R = P[0].Re if P else 1e5
        dati = lambda q: (tr("{}% a {}%", n(100 * q.spessore), n(100 * q.x_spessore, 0)), f"{n(100 * q.curvatura)}%", *_sintesi(q, R, nc))
        A, B = dati(b), dati(a) if a is not None else ("",) * 5
        self.dati.setHorizontalHeaderLabels([tr("a Re {}k", format(R / 1000, '.0f')), b.nome, a.nome if a is not None else ""])
        self.dati.riempi(list(zip((tr("Spessore"), tr("Curvatura"), tr("clmax"), tr("cl/cd massimo"), tr("Cm a cl 0,5")), A, B)))

    def _importa(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("Importa profilo"), "", tr("Profili (*.dat *.txt *.cor)"))
        if not f:
            return
        try:
            from ..calcolo.profili import Profilo
            nome, c = leggi_dat(f)
            q = Profilo(nome[:24].strip(), c)
        except Exception as e:
            QMessageBox.warning(self, tr("Profilo non importato"), tr("Non riesco a leggere questo file: {}", e))
            return
        self.usa.emit(q, None)
        self.conf.setText(q.nome)
        self.esito.setText(tr("«{}» è ora nel progetto e nel confronto: per usarlo premi uno dei due pulsanti lì sotto.", q.nome))
        self.o = None
        self._disegna()

    def _ottimizza(self):
        P = self._leggi_punti()
        if not P:
            self.esito.setText(tr("Dai un peso maggiore di zero ad almeno un punto."))
            return
        b, nc = self.base, self.r.m.p.ncrit
        esist = self.r.m.p.profili_personali
        k = 1
        while f"{b.nome.split('-o')[0]}-o{k}" in esist:
            k += 1
        kw = dict(spessore_min=self.vs.value() / 100, cm_min=self.vcm.value(), clmax_min=self.vcl.value(), spessore_90=self.v90.value() / 100,
                  simmetrico=self.sim.isChecked(), nome=f"{b.nome.split('-o')[0]}-o{k}")
        self.avvia.emit(lambda av: ottimizza_profilo(b, P, nc, avanza=av, **kw), self._fatto)

    def _fatto(self, o):
        righe = [tr("{}: cd {} → {} ×10⁻³", q.nome, n(1000 * a, 2), n(1000 * d, 2)) for q, a, d in zip(o.punti, o.cd_prima, o.cd_dopo)]
        if not o.fattibile:
            self.o = None
            self.esito.setText(tr("I vincoli scelti non si possono rispettare tutti insieme. Prova ad abbassare clmax o spessore, oppure a lasciare un Cm più negativo."))
        else:
            self.o = o
            segno = tr("in meno") if o.guadagno >= 0 else tr("in più")
            self.esito.setText(tr("<b>{}</b>: {}% di resistenza {} sulla media pesata.<br>", o.profilo.nome, n(abs(100 * o.guadagno)), segno) + "<br>".join(righe) +
                               tr("<br>clmax {} → {}<br>Cm più negativo nei punti di lavoro: {}<br>confidenza NeuralFoil {}%", n(o.clmax_prima, 2), n(o.clmax_dopo, 2), n(o.cm, 3), n(100 * o.confidenza, 0)))
        self._bottoni()
        self._disegna()

    def _usa(self, tutte):
        o = self.o
        self.o = None
        self._bottoni()
        i = list(range(len(self.r.p0.sezioni))) if tutte else [self.sez.currentIndex()]
        self.usa.emit(o.profilo, i)

    def _salva(self):
        f, _ = QFileDialog.getSaveFileName(self, tr("Salva profilo"), self.o.profilo.nome + ".dat", tr("Profilo (*.dat)"))
        if f:
            scrivi_dat(f, self.o.profilo.nome, self.o.profilo.coordinate)


def _sintesi(q, R, nc):
    p = q.polare(np.arange(-6, 16, 0.25), R, nc)
    k = int(np.argmax(p["cl"]))
    cl = np.maximum.accumulate(p["cl"][:k + 1]) + 1e-9 * np.arange(k + 1)
    return n(p["cl"].max(), 2), n((p["cl"] / p["cd"]).max(), 0), n(float(np.interp(0.5, cl, p["cm"][:k + 1])), 3)


# ------------------------------------------------------------------ ottimizza ala
def sezione_a(r, y):
    """Corda, svergolo e profilo dell'ala alla distanza y [mm]: un'ottimizzazione può aggiungere sezioni, quindi quelle di due modelli non si confrontano per numero."""
    S, E = r.p0.sezioni, r.m.p.sezioni
    v = lambda k: float(np.interp(y, [s.y for s in E], [getattr(s, k) for s in E]))
    i = min(max(int(np.searchsorted([s.y for s in S], y + 0.5)) - 1, 0), len(S) - 2)
    a, b = S[i], S[i + 1]
    w = round(float(np.clip((y - a.y) / (b.y - a.y), 0, 1)), 3)
    uno = a.profilo if w < 0.005 or a.profilo == b.profilo else b.profilo if w > 0.995 else None
    return NS(corda=v("corda"), svergolo=round(v("svergolo"), 2), profilo=uno or f"{a.profilo}|{b.profilo}|{w}", nome=uno or tr("tra {} e {}", a.profilo, b.profilo))


def pianta(g, r, base, colore, nome, tratto=False):
    """Contorno della semiala di r nel grafico g, spostato come sta sulla fusoliera rispetto al modello `base`."""
    p, dx = r.p0, r.m.p.x_ala - base.m.p.x_ala
    if p.pianta == "Curva":                                          # la curva vera, non le poche sezioni del calcolo: in punta si vedrebbero i segmenti
        v = posizioni_lisce(p, 160, spigoli(p))
        c, a = geometria(p, v)
    else:
        v, c, a = np.array([(q.y, q.corda, q.x_ba) for q in p.sezioni]).T
    y, x = v.tolist(), [*(a + dx), *(a + dx + c)[::-1]]
    g.linea(y + y[::-1] + y[:1], x + x[:1], colore, nome, tratto)


class OttimizzaAla(QWidget):
    usa = Signal(object)
    usa_tutto = Signal(object)              # progetto ottimizzato per una missione
    avvia = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.r, self.o = None, None
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        sx = QVBoxLayout()
        self.w_mis, q = riquadro(tr("Ottimizza tutto il modello"))
        self.w_mis.setFixedWidth(376)
        q.addWidget(QLabel(tr("Pianta, svergolo, coda e baricentro insieme per la missione scelta; negli alianti con coda anche profili e flap. Restano apertura e profilo di radice."), objectName="nota", wordWrap=True))
        self.mis = Scelta()
        self.mis.scelto.connect(lambda t: t and self.d_mis.setText(tr(missioni(self.r.p0)[t].testo)))
        self.d_mis = QLabel("", objectName="nota", wordWrap=True)
        q.addWidget(self.mis)
        q.addWidget(self.d_mis)
        self.b_mis = QPushButton(tr("Ottimizza tutto"), objectName="primario")
        self.b_mis.clicked.connect(self._missione)
        q.addWidget(self.b_mis)
        self.e_mis = QLabel(wordWrap=True)
        self.e_mis.setTextFormat(Qt.RichText)
        self.u_mis = QPushButton(tr("Usa questo modello"))
        self.u_mis.clicked.connect(lambda: self.usa_tutto.emit(self.o_mis.progetto))
        q.addWidget(self.e_mis)
        q.addWidget(self.u_mis)
        sx.addWidget(self.w_mis)
        w, q = riquadro(tr("Ottimizza la pianta alare"))
        w.setFixedWidth(376)
        q.addWidget(QLabel(tr("L'apertura resta fissa: cambiano le corde e, se vuoi, lo svergolamento, tenendo una forma normale. Coda, baricentro e massa si aggiornano a ogni prova."), objectName="nota", wordWrap=True))
        g = QGridLayout()
        self.ob = Scelta()
        self.ob.addItems(OBIETTIVI)
        self.desc = QLabel(objectName="nota", wordWrap=True)
        self.ob.scelto.connect(self._cambia)
        self.v, self.cmin, self.vs = Numero(3, 120, 1, 1, "m/s"), Numero(15, 2000, 5, 0, "mm"), Numero(2, 60, 0.1, 1, "m/s")
        self.rap, self.sup = Numero(10, 100, 5, 0, "%"), Numero(2, 80, 5, 0, "%")
        self.rap.setToolTip(tr("Corda in punta rispetto a quella al centro. La punta non è mai più larga del centro e le corde calano sempre verso l'esterno"))
        self.sup.setToolTip(tr("Quanto può crescere o calare la superficie alare rispetto a quella attuale"))
        self.rap.setValue(40)
        self.sup.setValue(25)
        self.cmin.setValue(80)
        self.ev = QLabel(tr("Velocità di riferimento"))
        for i, (e, c) in enumerate(((QLabel(tr("Obiettivo")), self.ob), (self.ev, self.v), (QLabel(tr("Corda minima")), self.cmin), (QLabel(tr("Punta / centro, minimo")), self.rap), (QLabel(tr("Superficie: cambia al più")), self.sup), (QLabel(tr("Stallo massimo ammesso")), self.vs))):
            g.addWidget(e, i, 0)
            g.addWidget(c, i, 1)
        q.addLayout(g)
        q.addWidget(self.desc)
        self.sv = QCheckBox(tr("Cambia anche lo svergolamento"))
        q.addWidget(self.sv)
        self.vai = QPushButton(tr("Ottimizza ala"), objectName="primario")
        self.vai.clicked.connect(self._ottimizza)
        q.addWidget(self.vai)
        self.tab = Tabella(["", tr("Prima"), tr("Dopo")])
        self.tab.hide()
        q.addWidget(self.tab)
        self.nota = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.nota)
        self.b = QPushButton(tr("Usa questa pianta"))
        self.b.setEnabled(False)
        self.b.clicked.connect(self._usa)
        q.addWidget(self.b)
        q.addStretch(1)
        sx.addWidget(w, 1)
        l.addLayout(sx)
        d = QVBoxLayout()
        self.g0 = Grafico(tr("Semiala in pianta"), tr("y [mm]"), tr("x [mm]"), True, lettura=False)
        self.g0.w.invertY(True)
        self.gp = Grafico(tr("Profilo"), tr("x [mm]"), tr("z [mm]"), True, lettura=False)
        self.gp.titolo.hide()
        self.sez = Scelta()
        self.sez.setAccessibleName(tr("Sezione da confrontare"))
        self.sez.activated.connect(lambda *_: self._profilo())
        self.gp.layout().insertWidget(0, self.sez)
        self.g1 = Grafico(tr("Efficienza"), "V [m/s]", "L/D", cifre=(1, 1))
        d.addWidget(self.g0, 4)
        d.addWidget(self.gp, 3)
        d.addWidget(self.g1, 4)
        l.addLayout(d, 1)
        self._cambia(self.ob.currentText())

    def _cambia(self, t):
        self.desc.setText(maiuscola(OBIETTIVI[t]) + ".")
        s = t in ("Termica + trasferimento", "Velocità")
        self.v.setVisible(s)
        self.ev.setVisible(s)

    def mostra(self, r):
        nuovo = self.r is None or self.r.m.p.categoria != r.m.p.categoria or abs(self.r.Vs / r.Vs - 1) > 0.15
        nuovo = self.r is None or self.r.p0.categoria != r.p0.categoria
        self.r = r
        if nuovo:
            self.mis.clear()
            self.mis.addItems(missioni(r.p0))
            self.mis.setCurrentText(consueta(r.p0))
        self.o = self.o_mis = None
        self.e_mis.hide()
        self.u_mis.hide()
        self.b.setEnabled(False)
        if nuovo:
            self.v.setValue(1.8 * r.V_eff)
            self.vs.setValue(np.ceil(10.5 * r.Vs) / 10)
            self.cmin.setValue(min(80, np.floor(self._c95(r))))
        self._disegna()

    def _missione(self):
        p, t = self.r.p0.copia(), self.mis.currentText()
        self.avvia.emit(lambda av: ottimizza_missione(p, t, av), self._missione_fatta)

    def _missione_fatta(self, o):
        from .guida import confronto_missione
        self.o, self.o_mis = None, o                                  # nei grafici si vede l'ultima ottimizzazione
        self.b.setEnabled(False)
        self._disegna()
        self.e_mis.setText(confronto_missione(o, tr("prima → dopo")) + tr("<br>Dopo averlo usato ridimensiona il longherone: corde e spessori sono cambiati."))
        self.e_mis.show()
        self.u_mis.show()

    @staticmethod
    def _c95(r):
        """Corda minima utile: nelle ali a curva la punta è solo un raccordo."""
        w = r.m.w
        return 1000 * float(np.interp(0.95 * w.semi, w.y, w.c)) if r.p0.pianta == "Curva" else r.m.p.sezioni[-1].corda

    @property
    def _dopo(self):
        """Il modello ottimizzato da sovrapporre a quello attuale; None se non c'è o se non cambia niente."""
        o = self.o or self.o_mis
        return o.dopo if o is not None else None

    def _profilo(self):
        """Il profilo di una sezione, prima e dopo, alla corda vera e con il bordo d'attacco nello stesso punto."""
        g, i = self.gp, max(self.sez.currentIndex(), 0)
        g.pulisci()
        for r, c, nome, tratti in self._serie_grafici():
            s = sezione_a(r, self.r.p0.sezioni[i].y)
            q = con_bordo(carica(s.profilo, r.p0.profili_personali), r.p0.bordo_ala, s.corda).coordinate * s.corda
            a = np.radians(s.svergolo)
            x, z = (q[:, 0] - s.corda / 4) * np.cos(a) + q[:, 1] * np.sin(a) + s.corda / 4, -(q[:, 0] - s.corda / 4) * np.sin(a) + q[:, 1] * np.cos(a)
            g.linea(x, z, c, tr("{}: {}, corda {} mm", nome, s.nome, n(s.corda, 0)) + (tr(", svergolo {}°", n(s.svergolo)) if s.svergolo else ""), tratti)
        g.w.autoRange()

    def _serie_grafici(self):
        d = self._dopo
        return [(self.r, GRIGIO if d else ACCENTO, tr("attuale"), bool(d))] + ([(d, ACCENTO, tr("ottimizzata"), False)] if d else [])

    def _disegna(self):
        i = max(self.sez.currentIndex(), 0)
        self.sez.clear()
        self.sez.addItems([tr("Profilo a y = {} mm", n(s.y, 0)) for s in self.r.p0.sezioni])
        self.sez.setCurrentIndex(min(i, len(self.r.p0.sezioni) - 1))
        self._profilo()
        self.g0.pulisci()
        self.g1.pulisci()
        self.tab.setVisible(self.o is not None)
        for r, c, nome, tratti in self._serie_grafici():
            pianta(self.g0, r, self.r, c, nome, tratti)
            self.g1.linea(r.inviluppo.V, r.inviluppo.LD, c, nome, tratti)
        for g in (self.g0, self.g1):
            g.w.autoRange()

    def _ottimizza(self):
        p = self.r.p0.copia()
        kw = dict(obiettivo=self.ob.currentText(), V_rif=self.v.value(), corda_min=self.cmin.value(), rapporto_min=self.rap.value() / 100, superficie_max=self.sup.value() / 100, Vs_max=self.vs.value(), svergolo=self.sv.isChecked())
        self.avvia.emit(lambda av: ottimizza_ala(p, avanza=av, **kw), self._fatto)

    def _fatto(self, o):
        self.o, self.o_mis = o, None
        self.e_mis.hide()
        self.u_mis.hide()
        a, d = o.prima, o.dopo
        righe = [(tr("Efficienza massima"), n(a.LD_max), n(d.LD_max)), (tr("Caduta minima [m/s]"), n(a.caduta_min, 3), n(d.caduta_min, 3))]
        if self.v.isVisible():
            righe.append((tr("Resistenza a {} m/s [N]", n(o.V_rif, 0)), n(o.D[0], 2), n(o.D[1], 2)))
        righe += [(tr("Stallo [m/s]"), n(a.Vs), n(d.Vs)), (tr("Superficie [dm²]"), n(100 * a.m.w.S), n(100 * d.m.w.S)), (tr("Massa [g]"), n(a.m.p.massa, 0), n(d.m.p.massa, 0))]
        S, T = a.p0.sezioni, d.p0.sezioni
        if a.p0.pianta == "Curva":
            c = lambda r, x: n(1000 * np.interp(x * r.m.w.semi, r.m.w.y, r.m.w.c), 0)
            righe += [(tr("Corda {} [mm]", t), c(a, x), c(d, x)) for t, x in ((tr("alla radice"), 0), (tr("a metà semiala"), 0.5), (tr("al 95%"), 0.95))]
        else:
            righe += [(tr("Corda sezione {} [mm]", i + 1), n(s.corda, 0), n(t.corda, 0)) for i, (s, t) in enumerate(zip(S, T))]
        if self.sv.isChecked():
            righe += [(tr("Svergolamento sezione {} [°]", i + 1), n(s.svergolo), n(t.svergolo)) for i, (s, t) in enumerate(zip(S, T)) if i]
        self.tab.riempi(righe)
        lim = d.Vs > self.vs.value() * 0.985
        self.nota.setText(tr("Il risultato è fermo sul limite di stallo: alzandolo otterresti un'ala più piccola e veloce.") if lim else "")
        self.b.setEnabled(True)
        self._disegna()

    def _usa(self):
        self.usa.emit(self.o.progetto)

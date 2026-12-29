"""Scheda Disegno ala: pianta a curva continua con punti trascinabili."""
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from ..lingua import tr
from ..calcolo.disegno import TONDO_ALA, ala_disegnata, applica_ala, disegna_da_sezioni, senza_curve
from ..calcolo.pianta import CORDA_MIN_PUNTA, CURVE, aggiorna, bezier, confronto_ellisse, da_sezioni, efficienza_pianta, espandi, geometria, leggi_pc2, meno_punti, piu_punti, scrivi_pc2
from ..calcolo.prestazioni import Cerniere, tratti_mobili, tratto_freni
from .lavagna import Barretta, Lavagna, SchedaIntera, separa_bordi
from .moduli import Numero, Scelta
from .pagine import Tabella, n, riquadro, scorri
from .tema import ACCENTO, INCHIOSTRO, SERIE, Grafico

GRIGIO = "#8593a1"


def contorno_mobili(p, y, ba, c):
    """Contorno delle parti mobili nella pianta, dai valori di bordo d'attacco e corda alle distanze y [mm]; NaN stacca un tratto dall'altro."""
    X, Y, linea = [], [], Cerniere(p, y, c, ba)
    for a, b in tratti_mobili(p):
        q = np.linspace(a, b, 60) * y[-1]
        A, C = np.interp(q, y, ba), np.interp(q, y, c)
        X += [*q, *q[::-1], q[0], np.nan]
        Y += [*linea.x(q), *(A + C)[::-1], linea.x(q[0]), np.nan]
    return np.array(X), np.array(Y)


def contorno_freni(p, y, ba, c):
    """Contorno degli aerofreni nella pianta: una lama rettangolare con la cerniera dritta. Vuoto se non ci sono."""
    if not (t := tratto_freni(p)):
        return np.array([]), np.array([])
    q = np.array(t) * y[-1]
    a = np.interp(q, y, ba) + p.freni_pos / 100 * np.interp(q, y, c)
    return q[[0, 1, 1, 0, 0]], np.array([a[0], a[1], a[1] + p.freni_corda, a[0] + p.freni_corda, a[0]])


CAMPI = [("pianta_corda", tr("Corda alla radice"), (20, 3000, 5, 1, "mm"), ""),
         ("pianta_rif", tr("Riferimento alla radice"), (0, 100, 1, 0, tr("% corda")), tr("Quanta corda sta davanti alla linea di riferimento. Con il valore della cerniera, flap e alettoni hanno la stessa percentuale di corda ovunque")),
         ("pianta_rif_e", tr("Riferimento all'estremità"), (0, 100, 1, 0, tr("% corda")), ""),
         ("pianta_freccia", tr("Freccia del riferimento"), (-30, 60, 0.5, 1, "°"), tr("Positiva = estremità indietro")),
         ("pianta_n", tr("Sezioni di calcolo"), (6, 60, 1, 0, ""), tr("Quante sezioni approssimano la curva nel calcolo e in AI Foam Cut"))]
CHIAVI = ("sezioni", "pianta", "pianta_corda", "pianta_x", "pianta_y", "pianta_rif", "pianta_rif_e", "pianta_freccia", "piega_x", "piega_y", "pianta_n", "pianta_dis")


class DisegnoAla(SchedaIntera):
    cambiato = Signal(dict)
    importa = Signal(object)                # progetto intero letto da un .pc2

    def __init__(self):
        super().__init__()
        self.r, self.p, self.punti, self.w = None, None, [], {}
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        sx = QWidget()
        s = QVBoxLayout(sx)
        s.setContentsMargins(0, 0, 0, 0)
        w, q = riquadro(tr("Forma in pianta"))
        g = QGridLayout()
        g.setColumnStretch(0, 1)
        self.tipo = Scelta()
        self.tipo.addItems([tr("A sezioni (trapezi)"), tr("A curva (ellittica)"), tr("Disegnata: linee e curve")])
        self.tipo.activated.connect(self._tipo)
        self.pre = Scelta()
        self.pre.addItems([tr("Scegli…"), *CURVE])
        self.pre.activated.connect(self._modello)
        self.righe = []
        for i, (t, c) in enumerate(((tr("Tipo"), self.tipo), (tr("Curva di partenza"), self.pre))):
            e = QLabel(tr(t))
            c.setFixedWidth(195)
            g.addWidget(e, i, 0)
            g.addWidget(c, i, 1)
            if i:
                self.righe += [e, c]
        for i, (k, t, a, aiuto) in enumerate(CAMPI, 2):
            e, c = QLabel(tr(t)), Numero(*a)
            c.setFixedWidth(195)
            for x in (e, c):
                x.setToolTip(tr(aiuto))
            c.valueChanged.connect(lambda v, k=k: self.cambiato.emit({k: int(v) if k == "pianta_n" else v}))
            g.addWidget(e, i, 0)
            g.addWidget(c, i, 1)
            self.w[k] = c
            self.righe += [e, c]
        q.addLayout(g)
        r = QHBoxLayout()
        self.b_piu, self.b_meno = QPushButton(tr("Aggiungi punto")), QPushButton(tr("Togli punto"))
        self.b_piu.setToolTip(tr("La curva non cambia: hai solo un punto in più da spostare"))
        self.b_piu.clicked.connect(self._piu)
        self.b_meno.clicked.connect(self._meno)
        r.addWidget(self.b_piu)
        r.addWidget(self.b_meno)
        q.addLayout(r)
        self.nota = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.nota)
        s.addWidget(w)
        w, q = riquadro(tr("Risultato"))
        self.t = Tabella(["", tr("Valore")])
        q.addWidget(self.t)
        s.addWidget(w)
        w, q = riquadro("PlanformCreator2")
        q.addWidget(QLabel(tr("Scambia la pianta con PlanformCreator2: curva, sezioni, svergolamento, cerniere e profili."), objectName="nota", wordWrap=True))
        r = QHBoxLayout()
        a, b = QPushButton(tr("Apri .pc2…")), QPushButton(tr("Salva .pc2…"))
        a.clicked.connect(self._apri)
        b.clicked.connect(self._salva)
        r.addWidget(a)
        r.addWidget(b)
        q.addLayout(r)
        s.addWidget(w)
        s.addStretch(1)
        a = scorri(sx)
        a.setFixedWidth(408)
        self.sinistra = a
        l.addWidget(a)
        d = QVBoxLayout()
        self.g0 = Grafico(tr("Semiala in pianta"), tr("y [mm]"), tr("x [mm]"), True, lettura=False)
        self.g0.w.invertY(True)
        self.g1 = Grafico(tr("Corda lungo la semiala"), tr("posizione / semiala"), tr("corda / corda alla radice"), lettura=False)
        self.g2 = Grafico(tr("Portanza lungo l'apertura, alla massima efficienza"), tr("posizione [% semiala]"), tr("corda × cl, relativo"), cifre=(0, 2))
        d.addWidget(self.g0, 4)
        d.addWidget(self.g1, 5)
        d.addWidget(self.g2, 4)
        self.lav = Lavagna(tr("Semiala in pianta: bordo d'attacco e bordo d'uscita"), giu=True, tondo=TONDO_ALA)
        self.lav.nomi, self.lav.colori = dict(ba=tr("bordo d'attacco"), bu=tr("bordo d'uscita")), dict(ba=SERIE[1], bu=SERIE[2])
        self.lav.fissi = lambda nome, i: (i == 0, i == 0 and nome == "ba")   # la radice sta in mezzeria e il suo bordo d'attacco a zero
        self.lav.legame = lambda nome, i: separa_bordi(self.lav, nome, i, 15.0)
        self.lav.extra = self._mobili
        self.lav.modificata.connect(self._disegnata)
        self.lav.immagine.connect(self._immagine)
        self.barra = Barretta([self.lav])
        riga = QHBoxLayout()
        riga.addWidget(self.barra, 1)
        riga.addWidget(self.b_intera, 0, Qt.AlignRight | Qt.AlignTop)
        d.insertLayout(0, riga)
        d.insertWidget(1, self.lav, 9)
        l.addLayout(d, 1)

    def a_tutta(self, si):
        self.g2.setVisible(not si)                                    # resta solo quello che si trascina
        super().a_tutta(si)

    # ------------------------------------------------------------ comandi
    def _emetti(self, q):
        self.cambiato.emit({k: getattr(q, k) for k in CHIAVI})

    def _tipo(self, i):
        q = self.p.copia()
        ora = 2 if ala_disegnata(q) else int(q.pianta == "Curva")
        if ora == i:
            return
        if i == 2:
            N, b2 = disegna_da_sezioni(q), q.sezioni[-1].y
            k = q.pianta_corda if ora else q.sezioni[0].corda
            applica_ala(q, *[[[v[0] * b2, v[1] * k, v[2], v[3]] for v in N[c]] for c in ("ba", "bu")])
        elif i:
            if ora == 2:                                              # la Bézier riparte dalla superficie disegnata
                aggiorna(q)
            q.pianta, q.pianta_dis = "Curva", senza_curve(q.pianta_dis)
            da_sezioni(q)
        else:                                                         # restano poche sezioni che ricalcano la curva
            q = espandi(q, 7)
            for s in q.sezioni:
                s.y, s.corda, s.x_ba, s.svergolo = round(s.y, 1), round(s.corda, 1), round(s.x_ba, 1), round(s.svergolo, 2)
                if "|" in s.profilo:                                  # nel progetto si tiene il profilo più vicino
                    a, b, k = s.profilo.split("|")
                    s.profilo = a if float(k) < 0.5 else b
        if not i:
            q.pianta_dis = senza_curve(q.pianta_dis)
        self._emetti(q)

    def _disegnata(self):
        q = self.p.copia()
        q.pianta_dis = dict(self.p.pianta_dis)
        applica_ala(q, self.lav.curve["ba"], self.lav.curve["bu"])
        self._emetti(q)

    def _immagine(self, f):
        d = {k: v for k, v in self.p.pianta_dis.items() if k != "img"}
        self.p.pianta_dis = {**d, "img": f} if f else d
        self.cambiato.emit(dict(pianta_dis=self.p.pianta_dis))

    def _mobili(self, g, lav):
        """Parti mobili e sezioni di progetto, sotto i tracciati."""
        if self.p is None or not ala_disegnata(self.p):
            return
        p = self.p
        y = np.linspace(0, p.sezioni[-1].y, 120)
        c, ba = geometria(p, y)
        X, Y = contorno_mobili(p, y, ba, c)
        g.setPen(QPen(QColor(255, 255, 255, 90), 1.2))
        u, v = lav._S(X, Y)
        for i in np.where(np.isfinite(X[:-1]) & np.isfinite(X[1:]))[0]:
            g.drawLine(QPointF(u[i], v[i]), QPointF(u[i + 1], v[i + 1]))
        g.setPen(QPen(QColor(255, 255, 255, 60), 1, Qt.DashLine))
        for s in p.sezioni:
            (a, d), (b, e) = lav._S(s.y, s.x_ba), lav._S(s.y, s.x_ba + s.corda)
            g.drawLine(QPointF(a, d), QPointF(b, e))

    def _modello(self, i):
        if i:
            q = self.p.copia()
            S = 2 * np.trapezoid([s.corda for s in espandi(q, 40).sezioni], [s.y for s in espandi(q, 40).sezioni])
            q.pianta_x, q.pianta_y = (list(map(float, v)) for v in CURVE[self.pre.currentText()])
            k = 2 * np.trapezoid([s.corda for s in espandi(q, 40).sezioni], [s.y for s in espandi(q, 40).sezioni])
            q.pianta_corda = round(q.pianta_corda * S / k, 1)         # stessa superficie di prima
            self._emetti(q)

    def _piu(self):
        """Eleva il grado della curva di Bézier: la forma resta identica."""
        q = self.p.copia()
        q.pianta_x, q.pianta_y = piu_punti(q.pianta_x, q.pianta_y)
        self._emetti(q)

    def _meno(self):
        """Toglie un punto e riadatta gli altri alla curva attuale, ai minimi quadrati."""
        q = self.p.copia()
        q.pianta_x, q.pianta_y = meno_punti(q.pianta_x, q.pianta_y)
        self._emetti(q)

    def _apri(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("Apri un progetto PlanformCreator2"), "", tr("PlanformCreator2 (*.pc2)"))
        if f:
            self.carica_pc2(f)

    def carica_pc2(self, f):
        try:
            q, note = leggi_pc2(f, self.p)
        except Exception as e:
            QMessageBox.warning(self, tr("File non aperto"), tr("Non riesco a leggere {}: {}", Path(f).name, e))
            return
        self.importa.emit(q)
        if note:
            QMessageBox.information(self, tr("Ala importata"), "\n\n".join(note))

    def _salva(self):
        f, _ = QFileDialog.getSaveFileName(self, tr("Salva per PlanformCreator2"), tr("{}.pc2", self.p.nome), tr("PlanformCreator2 (*.pc2)"))
        if f:
            try:
                scrivi_pc2(f, self.p)
            except OSError as e:
                QMessageBox.warning(self, tr("File non salvato"), str(e))

    # ------------------------------------------------------------ punti trascinabili
    def _sposta(self, i, t):
        """Limiti: ascisse crescenti, primo punto a corda piena, ultimo all'estremità."""
        X, Y = self._x, self._y
        x, y = t.pos().x(), t.pos().y()
        m = len(X) - 1
        x = 1.0 if i == m else float(np.clip(x, X[i - 1] if i else 0, X[i + 1] if i < m else 1))
        x = min(x, 0.7) if i == 0 else x
        y = 1.0 if i == 0 else float(np.clip(y, CORDA_MIN_PUNTA, 1.3))
        X[i], Y[i] = x, y
        if abs(x - t.pos().x()) + abs(y - t.pos().y()) > 1e-9:
            b = QSignalBlocker(t)
            t.setPos(x, y)
            del b
        self._disegna_curva()

    def _fine(self):
        self.cambiato.emit(dict(pianta_x=[round(v, 4) for v in self._x], pianta_y=[round(v, 4) for v in self._y]))

    def _disegna_curva(self):
        x = np.linspace(0, 1, 201) ** 0.6
        self.c_curva.setData(x, bezier(self._x, self._y, x))
        self.c_pol.setData(self._x, self._y)
        q = self.p.copia()
        q.pianta_x, q.pianta_y = self._x, self._y
        y = x * q.sezioni[-1].y
        c, ba = geometria(q, y)
        self.c_pianta.setData(np.concatenate([y, y[::-1]]), np.concatenate([ba, (ba + c)[::-1]]))
        self.c_cern.setData(*contorno_mobili(q, y, ba, c))

    # ------------------------------------------------------------ dati
    def mostra(self, r):
        self.r, self.p = r, r.p0
        p = self.p
        disegnata = ala_disegnata(p)
        curva = p.pianta == "Curva" and not disegnata
        for c in (self.tipo, self.pre):
            c.blockSignals(True)
        self.tipo.setCurrentIndex(2 if disegnata else int(curva))
        self.pre.setCurrentIndex(next((i + 1 for i, v in enumerate(CURVE.values()) if np.allclose(v[0], p.pianta_x) and np.allclose(v[1], p.pianta_y)), 0)
                                 if len(p.pianta_x) == 4 else 0)
        for c in (self.tipo, self.pre):
            c.blockSignals(False)
        for k, c in self.w.items():
            b = QSignalBlocker(c)
            c.setValue(getattr(p, k))
            del b
        for w in self.righe:
            w.setVisible(curva)
        for w in (self.lav, self.barra):
            w.setVisible(disegnata)
        self.g0.setVisible(not disegnata)
        self.w["pianta_n"].setVisible(curva or disegnata)
        self.righe[self.righe.index(self.w["pianta_n"]) - 1].setVisible(curva or disegnata)
        if disegnata:
            b2 = p.sezioni[-1].y
            self.lav.metti({k: [[q[0] * b2, q[1] * p.pianta_corda, q[2], q[3]] for q in p.pianta_dis[k]] for k in ("ba", "bu")}, p.pianta_dis.get("img", {}))
            self.barra.aggiorna()
        for b in (self.b_piu, self.b_meno):
            b.setVisible(curva)
        self.b_piu.setEnabled(len(p.pianta_x) < 7)
        self.b_meno.setEnabled(len(p.pianta_x) > 4)
        self.nota.setText(tr("Trascina i punti nel grafico della corda. Diedro, svergolamento e profili restano nella tabella delle sezioni a sinistra: lì le corde sono calcolate.")
                          if curva else tr("Trascina i nodi dei due bordi, doppio clic per aggiungerne. Apri una foto o una tavola e ricalcala: prima mettila in scala con due punti. Diedro, svergolamento e profili restano nella tabella a sinistra.")
                          if disegnata else tr("Le corde si scrivono nella tabella a sinistra. Passando alla curva, superficie e apertura restano quelle attuali."))
        for g in (self.g0, self.g1, self.g2):
            g.pulisci()
        b2 = p.sezioni[-1].y
        self.g1.setVisible(curva)
        if curva:
            self._x, self._y = list(p.pianta_x), list(p.pianta_y)
            self.c_curva = self.g1.linea([0], [0], ACCENTO, "curva", spessore=2.5)
            x = np.linspace(0, np.pi / 2, 120)
            self.g1.linea(np.sin(x), np.cos(x), GRIGIO, tr("ellisse perfetta"), True)
            self.c_pol = self.g1.linea([0], [0], "#c5ccd4", None, spessore=1)
            self.c_pianta = self.g0.linea([0], [0], ACCENTO, "ala")
            self.c_cern = self.g0.linea([0], [0], SERIE[1], tr("parti mobili"), spessore=1.5)
            for i, (a, b) in enumerate(zip(self._x, self._y)):
                t = pg.TargetItem((a, b), size=13, symbol="o", pen=pg.mkPen(INCHIOSTRO, width=1.5), brush=QColor("white"), hoverBrush=QColor(ACCENTO))
                t.sigPositionChanged.connect(lambda t, i=i: self._sposta(i, t))
                t.sigPositionChangeFinished.connect(lambda *_: self._fine())
                self.g1.w.addItem(t)
            self._disegna_curva()
            self.g1.w.setXRange(0, 1.03)
            self.g1.w.setYRange(0, 1.08)
        else:
            s = p.sezioni
            y = [q.y for q in s]
            self.g0.linea(y + y[::-1] + y[:1], [q.x_ba for q in s] + [q.x_ba + q.corda for q in s[::-1]] + [0], ACCENTO, "ala")
            if tratti_mobili(p):
                self.g0.linea(*contorno_mobili(p, y, [q.x_ba for q in s], [q.corda for q in s]), SERIE[1], tr("parti mobili"), spessore=1.5)
        for i, q in enumerate(p.sezioni):
            self.g0.linea([q.y] * 2, [q.x_ba, q.x_ba + q.corda], GRIGIO, tr("sezioni di progetto") if i == 0 else None, spessore=1)
        if tratto_freni(p):
            e = r.m.p.sezioni
            self.g0.linea(*contorno_freni(p, [q.y for q in e], [q.x_ba for q in e], [q.corda for q in e]), SERIE[2], "aerofreni", spessore=1.5)
        self.g0.w.autoRange()
        # Portanza e confronto con la distribuzione ellittica
        m, f = r.m, r.fasi["crociera"]
        i = int(np.argmin(abs(f.V - r.V_eff)))
        d = m.eta > 0
        e = m.eta[d]
        G = (f.cl[:, i] * m.R.strisce["corda"][m.s_ala])
        ell = np.trapezoid(np.append(G[d], 0), np.append(e, 1)) / (np.pi / 4)
        self.g2.linea(100 * e, G[d] / ell, SERIE[0], "ala")
        self.g2.linea(100 * np.linspace(0, 1, 80), confronto_ellisse(p, np.linspace(0, 1, 80)), GRIGIO, tr("ellittica ideale"), True)
        self.g2.w.setYRange(0, 1.25)
        self.g2.w.setXRange(0, 100)
        w = m.w
        c = lambda x: 1000 * float(np.interp(x * w.semi, w.y, w.c))
        eff = efficienza_pianta(m.R.strisce["ym"][m.s_ala] / (w.b / 2), G)
        Re = r.V_min * c(0.95) / 1000 / m.nu
        self.t.riempi([*([(tr("Apertura con la fusoliera"), tr("{} mm", n(1000 * w.b, 0)))] if w.y0 else []), (tr("Superficie"), tr("{} dm²", n(100 * w.S))), (tr("Allungamento"), n(w.AR)), (tr("Corda media aerodinamica"), tr("{} mm", n(1000 * w.cma, 0))),
                       (tr("Corda a metà semiala"), tr("{} mm", n(c(0.5), 0))), (tr("Corda al 95% della semiala"), tr("{} mm", n(c(0.95), 0))),
                       (tr("Reynolds al 95%, volo lento"), f"{n(Re / 1000, 0)}k"), (tr("Efficienza della pianta (1 = ellisse)"), n(eff, 3)),
                       (tr("Efficienza massima del modello"), n(r.LD_max))])

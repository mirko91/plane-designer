"""Scheda Carichi: diagramma di manovra e sollecitazioni lungo l'ala alla velocità scelta."""
import numpy as np
from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QWidget

from ..lingua import tr
from ..calcolo.involucro import involucro, punto
from .pagine import Tabella, colonne, n, riquadro
from .tema import GIUDIZIO, INCHIOSTRO, SERIE, Grafico
from .virata import cursore

GRIGIO = "#8593a1"


class Carichi(QWidget):
    def __init__(self):
        super().__init__()
        self.r, self.scelta = None, False
        s, d = colonne(self)
        w, q = riquadro(tr("Prova una velocità"))
        self.t_v, self.c_v = cursore("Velocità", self._velocita)
        self.t_g, self.c_g = cursore(tr("Raffica verticale"), self._ricalcola, 0, 150, 50)
        self.c_g.setToolTip(tr("Velocità dell'aria che sale all'improvviso: 3 m/s giornata mossa, 5–8 m/s pendio con vento"))
        self.t = Tabella(["", tr("Valore"), tr("Esito")])
        self.esito = QLabel(wordWrap=True)
        for c in (self.t_v, self.c_v, self.t_g, self.c_g, self.t, self.esito):
            q.addWidget(c)
        s.addWidget(w)
        w, q = riquadro(tr("Velocità da ricordare"))
        self.tv = Tabella(["", "m/s", "km/h"])
        q.addWidget(self.tv)
        q.addWidget(QLabel(tr("Fino alla velocità di manovra puoi dare tutto l'elevatore: l'ala stalla prima di arrivare al carico ammesso. Oltre, cabra con dolcezza."), objectName="nota", wordWrap=True))
        s.addWidget(w)
        s.addWidget(QLabel(tr("Riguarda l'ala: longherone, baionetta, divergenza e flutter. Fusoliera, piani di coda e superfici mobili non sono verificati."), objectName="nota", wordWrap=True))
        s.addStretch(1)
        self.g_n = Grafico(tr("Diagramma di manovra"), "V [m/s]", tr("carico [g]"), cifre=(1, 1))
        self.g_m = Grafico(tr("Quanto è sfruttato il longherone"), tr("posizione [% semiala]"), tr("% del carico ammesso"), cifre=(0, 0))
        self.g_t = Grafico(tr("Quanto si torce l'ala"), tr("posizione [% semiala]"), tr("torsione [°]"), cifre=(0, 2))
        d.addWidget(self.g_n, 0, 0, 1, 2)
        d.addWidget(self.g_m, 1, 0)
        d.addWidget(self.g_t, 1, 1)
        d.setRowStretch(0, 3)
        d.setRowStretch(1, 2)
        for i in (0, 1):
            d.setColumnStretch(i, 1)

    prima = staticmethod(lambda r, avanza: involucro(r))

    def mostra(self, r):
        self.r = r
        q = involucro(r)
        b = QSignalBlocker(self.c_v)
        v = self.c_v.value()
        self.c_v.setRange(int(np.ceil(10 * r.Vs)), int(10 * q.V[-1]))
        self.c_v.setValue(v if self.scelta else int(20 * r.Vs))
        del b
        self._ricalcola()

    def _velocita(self, *_):
        self.scelta = True
        self._ricalcola()

    def _ricalcola(self, *_):
        r = self.r
        if r is None:
            return
        V, w = self.c_v.value() / 10, self.c_g.value() / 10
        q = involucro(r, w)
        u, a = punto(r, q, V, w), q.a
        self.t_v.setText(tr("Velocità: <b>{} m/s</b> ({} km/h)", n(V), n(3.6 * V, 0)))
        self.t_g.setText(tr("Raffica verticale: <b>{} m/s</b>", n(w)))
        voto = lambda c: 2 if c <= q.regge else 1 if c <= q.rottura else 0
        voti = [voto(u.tirata), voto(u.raffica), 2 if abs(u.torsione) < 1.5 else 1, 2 if V <= q.V_max else 0]
        nomi = (tr("oltre rottura"), tr("oltre il limite"), tr("bene"))
        self.t.riempi([(tr("Tutto a cabrare"), f"{n(u.tirata)} g", nomi[voti[0]]), (tr("Raffica"), f"{n(u.raffica)} g", nomi[voti[1]]),
                       (tr("Torsione in punta"), f"{n(u.torsione, 2)}°", tr("bene") if voti[2] == 2 else tr("sensibile")), (tr("Flutter e divergenza"), f"{n(min(q.V_max, 999), 0)} m/s", nomi[voti[3]] if voti[3] else tr("troppo veloce"))])
        for i, v in enumerate(voti):
            self.t.item(i, 2).setForeground(QColor(GIUDIZIO[v]))
        self.esito.setText(tr("L'ala regge <b>{} g</b> con il coefficiente di sicurezza {}; per primo cede {}. ", n(q.regge), n(r.m.p.sic_strutt), tr('la baionetta') if q.debole == 'baionetta' else tr('il longherone'))
                           + (tr("A {} m/s tutto l'elevatore può superarli.", n(V)) if u.tirata > q.regge else tr("A {} m/s l'ala stalla prima.", n(V))))
        km = lambda v: (n(v), n(3.6 * v, 0)) if np.isfinite(v) else (tr("oltre"), "")
        self.tv.riempi([(tr("Stallo"), *km(r.Vs)), (tr("Manovra"), *km(q.V_manovra)), (tr("Verifica della struttura"), *km(q.V_verifica)), (tr("Massima sicura"), *km(q.V_max))])
        g = self.g_n
        g.pulisci()
        su, giu = np.minimum(q.stallo, q.regge), np.maximum(q.stallo_giu, -q.regge)
        fine = min(q.V_max, q.V[-1])
        k = q.V <= fine
        g.linea(q.V[k], su[k], SERIE[0], tr("limite dell'ala"), spessore=2.5)
        g.linea(q.V[k], giu[k], SERIE[0], None, spessore=2.5)
        if q.V_max <= q.V[-1]:
            g.linea([fine, fine], [giu[k][-1], su[k][-1]], SERIE[0], None, spessore=2.5)
        z = q.V >= r.Vs
        g.linea(q.V[z], np.minimum(q.raffica_su, np.maximum(q.stallo, 1))[z], SERIE[1], tr("raffica"), True)
        g.linea(q.V[z], np.maximum(q.raffica_giu, q.stallo_giu)[z], SERIE[1], None, True)
        g.linea([V, V], [-q.regge, q.regge], GRIGIO, tr("velocità scelta"), spessore=1)
        g.punto(V, min(u.tirata, q.regge), INCHIOSTRO, f"{n(min(u.tirata, q.regge))} g")
        if q.V_manovra < fine:
            g.punto(q.V_manovra, q.regge, SERIE[0], tr("manovra"))
        g.spazio()
        x = 100 * a.s.y / a.s.y[-1]
        carico = max(min(u.tirata, q.regge), min(u.raffica, q.regge))
        g = self.g_m
        g.pulisci()
        uso = 100 * carico / (r.m.p.n_max * a.long.margine[a.long.k])
        g.linea(x[a.long.k], uso, SERIE[0], tr("a {} g", n(carico)))
        i = int(np.argmax(uso))
        g.punto(x[i], uso[i], INCHIOSTRO, f"{n(uso[i], 0)}%")
        g.linea([0, 100], [100, 100], GRIGIO, tr("limite"), True, spessore=1)
        g.spazio()
        g = self.g_t
        g.pulisci()
        g.linea(x, a.rotazione * (V / q.V_verifica) ** 2, SERIE[2], tr("torsione"))
        g.linea([0, 100], [0, 0], GRIGIO, None, spessore=1)
        g.spazio()

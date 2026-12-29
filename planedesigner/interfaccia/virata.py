"""Scheda Virata: il cerchio migliore in termica e la virata più stretta possibile."""
import numpy as np
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QLabel, QSlider, QWidget

from ..lingua import tr
from ..calcolo.virata import ascendenza, caduta_inclinato, raggio_minimo, stretta, termica
from .pagine import Tabella, colonne, n, riquadro
from .tema import INCHIOSTRO, SERIE, Grafico

GRIGIO = "#8593a1"


def cursore(nome, f, mn=0, mx=100, v=0):
    c = QSlider(Qt.Horizontal)
    c.setAccessibleName(nome)
    c.setRange(mn, mx)
    c.setValue(v)
    c.valueChanged.connect(f)
    return QLabel(), c


class Virata(QWidget):
    def __init__(self):
        super().__init__()
        self.r, self.scelta = None, False
        s, d = colonne(self)
        w, q = riquadro(tr("In termica"))
        self.t_f, self.c_f = cursore(tr("Forza della termica"), self._ricalcola, 5, 60, 20)
        self.t_r, self.c_r = cursore(tr("Raggio della termica"), self._ricalcola, 8, 100, 25)
        self.c_r.setToolTip(tr("Distanza dal centro dove l'aria sale ancora al 37% della forza massima"))
        self.tt = Tabella([tr("Cerchio migliore"), tr("Valore")])
        self.n_t = QLabel(objectName="nota", wordWrap=True)
        for c in (self.t_f, self.c_f, self.t_r, self.c_r, self.tt, self.n_t):
            q.addWidget(c)
        s.addWidget(w)
        w, q = riquadro(tr("Virata stretta di 180°"))
        self.t_v, self.c_v = cursore(tr("Velocità di ingresso"), self._velocita)
        self.ts = Tabella([tr("Al limite"), tr("Valore")])
        self.n_s = QLabel(objectName="nota", wordWrap=True)
        for c in (self.t_v, self.c_v, self.ts, self.n_s):
            q.addWidget(c)
        s.addWidget(w)
        s.addWidget(QLabel(tr("Calcolato dalla polare in volo rettilineo: a pari incidenza la velocità cresce con la radice del carico, la caduta con la potenza 1,5. "
                           "La resistenza dei comandi tenuti in virata non è compresa."), objectName="nota", wordWrap=True))
        s.addStretch(1)
        self.g_t = Grafico(tr("Quanto si sale a ogni raggio"), tr("raggio del cerchio [m]"), tr("velocità verticale [m/s]"), cifre=(0, 2))
        self.g_p = Grafico(tr("Caduta a diverse inclinazioni"), "V [m/s]", tr("caduta [m/s]"), cifre=(1, 2))
        self.g_p.w.invertY(True)
        self.g_s = Grafico(tr("Quota persa in 180°"), tr("carico [g]"), tr("quota persa [m]"), cifre=(1, 1))
        self.g_r = Grafico(tr("Raggio minimo"), "V [m/s]", tr("raggio [m]"), cifre=(1, 1))
        for i, c in enumerate((self.g_t, self.g_p, self.g_s, self.g_r)):
            d.addWidget(c, i // 2, i % 2)
            d.setColumnStretch(i % 2, 1)

    def mostra(self, r):
        self.r = r
        b = QSignalBlocker(self.c_v)
        v = self.c_v.value()
        self.c_v.setRange(int(np.ceil(12 * r.Vs)), int(10 * min(4 * r.Vs, r.inviluppo.V[-1])))
        self.c_v.setValue(v if self.scelta else int(25 * r.Vs))
        del b
        self._ricalcola()

    def _velocita(self, *_):
        self.scelta = True
        self._ricalcola()

    def _ricalcola(self, *_):
        r = self.r
        if r is None:
            return
        forza, raggio, V = self.c_f.value() / 10, float(self.c_r.value()), self.c_v.value() / 10
        self.t_f.setText(tr("Forza al centro: <b>{} m/s</b>", n(forza)))
        self.t_r.setText(tr("Raggio: <b>{} m</b>", n(raggio, 0)))
        self.t_v.setText(tr("Velocità di ingresso: <b>{} m/s</b> ({} km/h)", n(V), n(3.6 * V, 0)))
        t, q = termica(r, forza, raggio), stretta(r, V)
        self.tt.riempi([(tr("Inclinazione"), f"{n(t.gradi, 0)}°"), (tr("Raggio"), f"{n(t.R)} m"), (tr("Velocità di volo"), f"{n(t.V)} m/s"), (tr("Tempo per un giro"), f"{n(t.giro)} s"),
                        (tr("Salita") if t.sale >= 0 else tr("Discesa"), f"{n(abs(t.sale), 2)} m/s")])
        self.n_t.setText(tr("In questa termica il modello non sale: serve aria più forte o più larga.") if t.sale < 0 else
                         tr("Cerchio stretto a {} volte lo stallo in volo diritto: tieni la velocità, in virata lo stallo sale.", n(t.V / r.Vs, 2)))
        k = lambda v: v[-1]
        self.ts.riempi([(tr("Carico"), f"{n(k(q.n))} g"), (tr("Raggio"), f"{n(k(q.R))} m"), (tr("Tempo"), f"{n(k(q.t), 2)} s"), (tr("Quota persa"), f"{n(k(q.persa))} m")])
        i = int(np.argmin(q.persa))
        testo = tr("A questa velocità ti fermi prima allo stallo: oltre quel carico l'ala non porta.") if q.limite == "stallo" else tr("A questa velocità conta la struttura: il progetto prevede {} g.", n(q.n_struttura))
        self.n_s.setText(tr("{} La virata che perde meno quota è a {} g: {} m.", testo, n(q.n[i]), n(q.persa[i])))
        g = self.g_t
        g.pulisci()
        R, ok = t.cerchi.R, np.isfinite(t.netto)
        g.linea(R[ok], ascendenza(R[ok], forza, raggio), SERIE[1], tr("aria che sale"))
        g.linea(R[ok], t.cerchi.caduta[ok], SERIE[2], tr("caduta del modello"))
        g.linea(R[ok], t.netto[ok], SERIE[0], "salita")
        g.linea(R[ok][[0, -1]], [0, 0], GRIGIO, None, spessore=1)
        g.punto(t.R, t.sale, INCHIOSTRO, tr("{} m/s a {} m", n(t.sale, 2), n(t.R, 0)))
        g.spazio()
        g = self.g_p
        g.pulisci()
        for f, c in zip((0, 30, 45, 60), SERIE):
            v, w = caduta_inclinato(r, f)
            k = v < 3.2 * r.Vs
            g.linea(v[k], w[k], c, f"{f}°")
        g.spazio()
        g = self.g_s
        g.pulisci()
        g.linea(q.n, q.persa, SERIE[0], tr("quota persa"))
        g.punto(q.n[i], q.persa[i], INCHIOSTRO, tr("{} m a {} g", n(q.persa[i]), n(q.n[i])))
        g.spazio()
        g = self.g_r
        g.pulisci()
        v = np.linspace(1.05 * r.Vs, self.c_v.maximum() / 10, 120)
        g.linea(v, raggio_minimo(r, v), SERIE[0], tr("raggio minimo"))
        g.punto(V, float(raggio_minimo(r, V)), INCHIOSTRO, f"{n(float(raggio_minimo(r, V)))} m")
        g.spazio()

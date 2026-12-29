"""Voli registrati del simulatore: due a confronto nel tempo, planate misurate sopra la polare calcolata e tempi del percorso F3F."""
import numpy as np
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..lingua import tr
from ..calcolo.registro import efficienza, polare
from .moduli import Scelta
from .pagine import Tabella, n
from .tema import FASE, SERIE, Grafico

COLORI = SERIE[0], SERIE[1]


def riassunto(q):
    """Le grandezze di un volo per la tabella."""
    d = q.dati()
    E = efficienza(d)[1]
    E = E[np.isfinite(E)]
    minuti = f"{int(q.durata // 60)}:{int(q.durata % 60):02d}"
    return [minuti, f"{n(q.tempo, 2)} s" if q.tempo else "–", f"{n(min(q.tratti), 2)} s" if q.tratti else "–", f"{n(d.V.mean())} m/s", f"{n(d.V.max())} m/s", f"{n(d.quota.max(), 0)} m",
            f"{n(d.n.max())} g", n(np.median(E), 1) if len(E) else "–"]


class DialogoVoli(QDialog):
    """`voli`: i Registro da mostrare, l'ultimo è il più recente. `calcolate`: {fase: (V, caduta)} della versione in volo."""

    def __init__(self, padre, voli, calcolate, nome_calcolo):
        super().__init__(padre)
        self.setWindowTitle(tr("Voli registrati"))
        self.voli, self.calcolate, self.nome_calcolo = voli, calcolate, nome_calcolo
        l = QVBoxLayout(self)
        r = QHBoxLayout()
        self.a, self.b = Scelta(), Scelta()
        nomi = [f"{i}. {q.nome}" + (tr(", F3F {} s", n(q.tempo, 1)) if q.tempo else "") for i, q in enumerate(voli, 1)]
        self.a.addItems(nomi)
        self.b.addItems([tr("Nessun confronto"), *nomi])
        self.a.setCurrentIndex(len(voli) - 1)
        self.b.setCurrentIndex(max(len(voli) - 1, 0))                 # quello prima dell'ultimo; 0 = nessuno
        for t, c in ((tr("Volo"), self.a), (tr("Confronta con"), self.b)):
            r.addWidget(QLabel(tr(t)))
            r.addWidget(c, 1)
            c.currentIndexChanged.connect(self._disegna)
        l.addLayout(r)
        g = QGridLayout()
        self.g_v = Grafico(tr("Velocità di volo"), tr("tempo [s]"), "m/s", cifre=(1, 1))
        self.g_q = Grafico(tr("Quota"), tr("tempo [s]"), "m", cifre=(1, 0))
        self.g_n = Grafico(tr("Fattore di carico"), tr("tempo [s]"), "g", cifre=(1, 1))
        self.g_e = Grafico(tr("Efficienza rispetto all'aria, ogni 3 s"), tr("tempo [s]"), "", cifre=(1, 1))
        self.g_p = Grafico(tr("Polare: planate misurate in volo"), "V [m/s]", tr("caduta [m/s]"), cifre=(1, 2))
        self.g_p.w.invertY(True)
        for i, c in enumerate((self.g_v, self.g_q, self.g_n, self.g_e)):
            g.addWidget(c, i // 2, i % 2)
        g.addWidget(self.g_p, 0, 2, 2, 1)
        for i, k in enumerate((3, 3, 4)):
            g.setColumnStretch(i, k)
        l.addLayout(g, 1)
        self.nota = QLabel(objectName="nota", wordWrap=True)
        l.addWidget(self.nota)
        self.t = Tabella(["", tr("Durata"), "F3F", tr("Tratto migliore"), tr("V media"), tr("V massima"), tr("Quota massima"), tr("Carico massimo"), tr("Efficienza tipica")])
        l.addWidget(self.t)
        r = QHBoxLayout()
        b = QPushButton(tr("Chiudi"))
        b.setAutoDefault(False)
        b.clicked.connect(self.accept)
        r.addStretch(1)
        r.addWidget(b)
        l.addLayout(r)
        self.setMinimumSize(900, 640)
        self.resize(1150, 760)
        self._disegna()

    @property
    def scelti(self):
        return [self.voli[i] for i in (self.a.currentIndex(), self.b.currentIndex() - 1) if i >= 0]

    def _disegna(self, *_):
        grafici = (self.g_v, self.g_q, self.g_n, self.g_e, self.g_p)
        for g in grafici:
            g.pulisci()
        quanti = 0
        for nome, (V, w) in self.calcolate.items():
            self.g_p.linea(V, w, FASE[nome], tr("{}, calcolata", nome))
        for i, (q, c) in enumerate(zip(self.scelti, COLORI)):
            d = q.dati()
            passo = max(len(d.t) // 1500, 1)                          # sullo schermo di più non si distingue
            nome = q.nome if i == 0 or q.nome != self.scelti[0].nome else tr("{} (confronto)", q.nome)
            for g, y in ((self.g_v, d.V), (self.g_q, d.quota), (self.g_n, d.n)):
                g.linea(d.t[::passo], y[::passo], c, nome, tratto=i > 0)
            t, e = efficienza(d)
            if np.isfinite(e).any():
                self.g_e.linea(t, e, c, nome, tratto=i > 0)
            P = polare(d)
            quanti += len(P)
            for V, w, fase in P:
                self.g_p.w.plot([V], [w], pen=None, symbol="o" if i == 0 else "t", symbolSize=9, symbolBrush=FASE[fase], symbolPen="w")
        for g in grafici:
            g.spazio()
        self.nota.setText((tr("Polare: {} tratti misurati (cerchi il primo volo, triangoli il confronto), colorati secondo la fase, sopra le curve calcolate per {}. ", quanti, self.nome_calcolo) if quanti else
                           tr("Polare: nessuna planata abbastanza stabile. Servono almeno 3 s ad ali livellate e velocità costante, senza motore, cavo e freni. "))
                          + tr("La caduta è rispetto all'aria. Con la turbolenza a zero i punti sono più precisi."))
        self.t.riempi([[q.nome, *riassunto(q)] for q in self.scelti])

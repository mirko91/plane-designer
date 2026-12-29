"""Scheda Struttura: longherone, baionetta, torsione e aeroelasticità."""
import numpy as np
from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from ..lingua import tr
from ..calcolo.struttura import BAIONETTE, MATERIALI, NUCLEI, RIVESTIMENTI, TIPI, analizza_struttura, dimensiona
from ..calcolo.progetto import ZONE
from .longherone import Anteprima
from .moduli import Numero, Scelta
from .pagine import Tabella, n, riquadro, scorri, segmenti
from .tema import INCHIOSTRO, SERIE, Grafico

GRIGIO = "#8593a1"
CAMPI = [
    (tr("Carichi"), [("n_max", tr("Fattore di carico"), (1, 60, 1, 0, "g"), tr("Traino a verricello e richiamate veloci: 15-25. Volo tranquillo: 6-10")),
                 ("sic_strutt", tr("Coefficiente di sicurezza"), (1, 4, 0.1, 1), tr("Sui valori di rottura dei materiali"))]),
    (tr("Longherone"), [("long_tipo", tr("Tipo"), TIPI, ""), ("long_mat", tr("Materiale"), list(MATERIALI), ""), ("long_pos", tr("Posizione"), (10, 60, 1, 0, tr("% corda")), tr("Alla radice. Longherone e baionetta corrono sullo stesso asse, perpendicolare alla mezzeria: se da qui la linea uscirebbe dal profilo, il programma usa la posizione più vicina che la contiene e lo scrive sotto l'anteprima")),
                    ("long_larg", tr("Larghezza soletta"), (1, 100, 0.5, 1, "mm"), ""), ("long_sp_r", tr("Spessore alla radice"), (0.1, 20, 0.1, 1, "mm"), tr("Di ogni soletta")),
                    ("long_sp_e", tr("Spessore all'estremità"), (0.1, 20, 0.1, 1, "mm"), ""), ("tubo_d", tr("Diametro esterno"), (1, 80, 0.5, 1, "mm"), ""),
                    ("tubo_di", tr("Diametro interno"), (0, 79, 0.5, 1, "mm"), tr("0 = pieno"))]),
    (tr("Baionetta"), [("bai_mat", tr("Materiale"), list(BAIONETTE), ""), ("bai_d", tr("Diametro"), (1, 40, 0.5, 1, "mm"), tr("Tondo pieno")),
                   ("bai_l", tr("Inserimento per lato"), (10, 1000, 5, 0, "mm"), ""), ("bai_y", tr("Giunto a"), (0, 5000, 10, 0, "mm"), tr("Distanza dalla radice della semiala. 0 = giunto al centro"))]),
    (tr("Torsione"), [("riv_mat", tr("Rivestimento"), list(RIVESTIMENTI), ""), ("rivestimento", tr("Spessore rivestimento"), (0, 10, 0.1, 2, "mm"), tr("Lo stesso valore usato per AI Foam Cut")),
                  ("riv_zona", tr("Estensione"), ZONE, tr("Cassone anteriore = dal naso al longherone")), ("nucleo", tr("Nucleo"), list(NUCLEI), ""),
                  ("cg_sez", tr("Baricentro della sezione"), (20, 60, 1, 0, tr("% corda")), tr("Più è avanti, più il flutter è lontano. Di solito 38-45%"))]),
]


class Struttura(QWidget):
    cambiato = Signal(dict)

    def __init__(self):
        super().__init__()
        self.r, self.w = None, {}
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        sx = QWidget()
        s = QVBoxLayout(sx)
        s.setContentsMargins(0, 0, 0, 0)
        w, q = riquadro(tr("Esito"))
        self.esito = QLabel(wordWrap=True)
        q.addWidget(self.esito)
        self.t = Tabella(["", tr("Valore"), tr("Limite")])
        q.addWidget(self.t)
        self.b = QPushButton(tr("Dimensiona longherone e baionetta"), objectName="primario")
        self.b.setToolTip(tr("Trova le misure minime che rispettano il coefficiente di sicurezza"))
        self.b.clicked.connect(self._dimensiona)
        q.addWidget(self.b)
        s.addWidget(w)
        for titolo, campi in CAMPI:
            w, q = riquadro(tr(titolo))
            g = QGridLayout()
            g.setColumnStretch(0, 1)
            for i, (k, e, a, aiuto) in enumerate(campi):
                if isinstance(a, list):
                    c = Scelta()
                    c.addItems(a)
                    c.activated.connect(lambda _, k=k, c=c: self.cambiato.emit({k: c.currentText()}))
                else:
                    c = Numero(*a)
                    c.valueChanged.connect(lambda v, k=k: self.cambiato.emit({k: v}))
                c.setFixedWidth(165)
                c.setToolTip(tr(aiuto))
                c.etichetta = QLabel(tr(e))
                c.etichetta.setToolTip(tr(aiuto))
                g.addWidget(c.etichetta, i, 0)
                g.addWidget(c, i, 1)
                self.w[k] = c
            q.addLayout(g)
            s.addWidget(w)
        s.addWidget(QLabel(tr("Calcolo di massima con proprietà tipiche dei materiali. Prova sempre l'ala a terra con un carico statico prima di volare. "
                           "Non comprende il flutter delle superfici mobili, che nasce da giochi e squilibri: tieni i comandi senza gioco."), objectName="nota", wordWrap=True))
        s.addStretch(1)
        a = scorri(sx)
        a.setFixedWidth(372)
        l.addWidget(a)
        dx = QVBoxLayout()
        self.pile = QStackedWidget()
        testa, self.b_vista = segmenti((tr("Anteprima"), tr("Grafici")), self.pile.setCurrentIndex)
        riga = QHBoxLayout()
        riga.addWidget(testa)
        riga.addStretch(1)
        dx.addLayout(riga)
        dx.addWidget(self.pile, 1)
        self.ante = Anteprima()
        self.pile.addWidget(self.ante)
        grafici = QWidget()
        self.pile.addWidget(grafici)
        g = QGridLayout(grafici)
        g.setContentsMargins(0, 0, 0, 0)
        self.g1 = Grafico(tr("Margine del longherone"), tr("y [mm]"), tr("margine"), cifre=(0, 2))
        self.g2 = Grafico(tr("Flessione a pieno carico"), tr("y [mm]"), tr("freccia [mm]"), cifre=(0, 0))
        self.g3 = Grafico(tr("Smorzamento aeroelastico"), "V [m/s]", tr("smorzamento"), cifre=(0, 3))
        self.g4 = Grafico(tr("Rotazione in affondata (negativa = naso in giù)"), tr("y [mm]"), tr("torsione [°]"), cifre=(0, 1))
        for i, c in enumerate((self.g1, self.g2, self.g3, self.g4)):
            g.addWidget(c, i // 2, i % 2)
        l.addLayout(dx, 1)

    def _dimensiona(self):
        try:
            self.cambiato.emit(dimensiona(self.r))
        except ValueError as e:
            QMessageBox.information(self, tr("Dimensionamento"), str(e))

    prima = staticmethod(lambda r, avanza: analizza_struttura(r))

    def mostra(self, r):
        self.r, p = r, r.m.p
        for k, c in self.w.items():
            b = QSignalBlocker(c)
            c.setCurrentText(getattr(p, k)) if isinstance(c, Scelta) else c.setValue(getattr(p, k))
            del b
        tubo = p.long_tipo == "Tubo"
        for ks, si in ((("long_larg", "long_sp_r", "long_sp_e"), not tubo), (("tubo_d", "tubo_di"), tubo)):
            for k in ks:
                self.w[k].setVisible(si)
                self.w[k].etichetta.setVisible(si)
        self.ante.mostra(r)
        a = analizza_struttura(r)
        lo, y = a.long, 1000 * a.s.y
        mg = float(lo.margine[lo.k].min())
        self.esito.setText("<br>".join("⚠ " + q for q in a.avvisi) if a.avvisi else tr("<b>Verificata</b> a {} g e {} m/s, con coefficiente di sicurezza {}.", n(p.n_max, 0), n(a.V, 0), n(p.sic_strutt)))
        inf = lambda v: tr("oltre ") + n(max(4 * a.V, 80), 0) if not np.isfinite(v) else n(v, 0)
        righe = [(tr("Momento alla radice"), f"{n(a.M[0])} N·m", ""), (tr("Taglio alla radice"), f"{n(a.T[0], 0)} N", ""), (tr("Margine longherone"), n(mg, 2), "≥ 1"),
                 (tr("Freccia all'estremità"), tr("{} mm", n(1000 * a.freccia[-1], 0)), tr("{} mm a 1 g", n(1000 * a.freccia1[-1]))), (tr("Massa longherone"), f"{n(lo.massa, 0)} g", "")]
        if lo.anima is not None:
            righe.append((tr("Taglio nell'anima"), tr("{} N/mm", n(lo.anima[0] / 1000, 1)), tr("colla e anima")))
        righe += [(tr("Margine baionetta"), n(a.bai.margine, 2), "≥ 1"), (tr("Pressione nella sede"), f"{n(a.bai.pressione, 1)} MPa", ""),
                  (tr("Rigidezza torsionale"), f"{n(a.GJ[0], 1)} N·m²", ""), (tr("Velocità di divergenza"), f"{inf(a.ae.Vd)} m/s", ""),
                  (tr("Velocità di flutter"), f"{inf(a.ae.Vf)} m/s", f"{n(a.ae.wf / 6.2832, 0)} Hz" if a.ae.wf else ""),
                  (tr("Velocità massima sicura"), f"{inf(a.Vlim)} m/s", tr("verifica {}", n(a.V, 0)))]
        self.t.riempi(righe)
        for g in (self.g1, self.g2, self.g3, self.g4):
            g.pulisci()
        k = slice(0, -4)
        self.g1.linea(y[k], np.minimum(lo.margine[k], 6), SERIE[0], tr("margine (fino a 6)"))
        self.g1.linea([0, y[-1]], [1, 1], GRIGIO, tr("minimo"), True)
        self.g2.linea(y, 1000 * a.freccia, SERIE[0], tr("a {} g", n(p.n_max, 0)))
        V = np.array([q[0] for q in a.ae.storia])
        Z = np.array([q[2] for q in a.ae.storia])
        for j in range(min(3, Z.shape[1])):
            self.g3.linea(V, Z[:, j], SERIE[j], tr("modo {} ({} Hz)", j + 1, n(a.ae.freq[j], 0)))
        self.g3.linea([a.V, a.V], [-0.3, 0.2], GRIGIO, tr("velocità di verifica"), True)
        self.g3.linea([0, V[-1]], [0, 0], INCHIOSTRO, spessore=1)
        if np.isfinite(a.ae.Vf):
            self.g3.punto(a.ae.Vf, 0, INCHIOSTRO, tr("flutter"), (0.5, 1.2))
        self.g4.linea(y, a.rotazione, SERIE[0], tr("a {} m/s", n(a.V, 0)))
        for g in (self.g1, self.g2, self.g4):
            g.spazio(0.05)
        self.g3.spazio(0, x=(0, V[-1]), y=(-0.3, 0.2))

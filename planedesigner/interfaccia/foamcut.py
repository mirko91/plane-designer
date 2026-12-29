"""Finestra di esportazione verso AI Foam Cut."""
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout

from ..lingua import tr
from ..calcolo.foamcut import SCHEDE, esporta_foamcut, progetto_foamcut, tagli
from ..calcolo.progetto import COSTRUZIONI
from .lavoro import Calcoli
from .moduli import Numero, Scelta
from .pagine import n
from .tema import SERIE, Grafico

SITO = "https://ai-foam-cut.com/index-en"


class DialogoFoamCut(QDialog):
    TITOLO, PULSANTE, PROGRAMMA = tr("Esporta per AI Foam Cut"), tr("Esporta"), "AI Foam Cut"
    SPIEGA = tr("Passa ala e piani di coda, con profili, svergolamento e cerniere. La fusoliera resta esclusa.")
    ridotta = False                                                   # solo le scelte che non dipendono dal programma che riceve

    def __init__(self, padre, p, r):
        super().__init__(padre)
        ridotta = self.ridotta
        self.setWindowTitle(self.TITOLO)
        self.setFixedWidth(620)
        self.p, self.r, self.tratti, self.uscita = p, r, None, None
        l = QVBoxLayout(self)
        l.setSpacing(10)
        l.addWidget(QLabel(self.SPIEGA, wordWrap=True))
        g = QGridLayout()
        self.met, self.riv, self.passo = Scelta(), Numero(0, 10, 0.1, 1, "mm"), Numero(5, 500, 5, 0, "mm")
        self.met.addItems(COSTRUZIONI)
        self.met.setCurrentText(p.costruzione)
        self.riv.setValue(p.rivestimento)
        self.passo.setValue(p.passo_centine)
        self.riv.setToolTip(tr("Balsa, impiallacciatura o tessuto: {} lo toglie dai nuclei dell'ala", self.PROGRAMMA))
        self.scarto, self.minimo = Numero(0.05, 3, 0.05, 2, "mm"), Numero(3, 100, 1, 0, "mm")
        self.scarto.setValue(p.taglio_scarto)
        self.minimo.setValue(p.taglio_minimo)
        self.scarto.setToolTip(tr("Tra due centine il filo sta dritto: ogni tratto è un trapezio. Il programma usa il minor numero di tratti che resta entro questa distanza dalla forma vera"))
        self.minimo.setToolTip(tr("Il tratto più corto che vuoi tagliare. In punta la curva ne chiederebbe di più corti: l'ultimo viene lasciato abbondante, da sagomare a mano"))
        righe = [(tr("Costruzione"), self.met), (tr("Spessore rivestimento ala"), self.riv), (tr("Passo centine"), self.passo)][1 if ridotta else 0:2 if ridotta else 3]
        self.curve = p.pianta == "Curva" or any(len(f.q.stazioni(9)) > 2 for f in r.m.t.sup)
        if self.curve:
            righe += [(tr("Scarto massimo dalla curva"), self.scarto), (tr("Tratto più corto"), self.minimo)]
        for i, (t, w) in enumerate(righe):
            e = QLabel(tr(t))
            g.addWidget(e, i, 0)
            g.addWidget(w, i, 1)
            if w is self.passo:
                self.e_passo = e
        l.addLayout(g)
        self.disegno, self.esito = Grafico(tr("Tratti del filo caldo"), tr("dalla radice [mm]"), tr("corda [mm]"), proporzioni=True), QLabel(wordWrap=True)
        self.disegno.setFixedHeight(230)
        self.calcoli = Calcoli(self)
        self.calcoli.passo.connect(lambda q, t: self.esito.setText(f"{t}: {int(100 * q)}%"))
        self.calcoli.fallito.connect(self._fallito)
        if self.curve:
            l.addWidget(self.disegno)
            l.addWidget(self.esito)
            for c in (self.scarto, self.minimo):
                c.valueChanged.connect(self._dividi)
        self.e_passo = getattr(self, "e_passo", None)
        self.piatta = QCheckBox(tr("Pannelli piatti: il diedro si fa incollandoli ad angolo"))
        self.piatta.setToolTip(tr("Se non è attivo, AI Foam Cut inclina il pannello dentro il blocco e serve un blocco più alto"))
        l.addWidget(self.piatta)
        self.guida = QLabel(objectName="nota", wordWrap=True)
        l.addWidget(self.guida)
        for w in (self.piatta, self.guida):
            w.setVisible(not ridotta)
        b = QHBoxLayout()
        sito = QPushButton(tr("Sito di AI Foam Cut"))
        sito.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(SITO)))
        annulla, ok = QPushButton(tr("Annulla la finestra")), QPushButton(self.PULSANTE, objectName="primario")
        annulla.clicked.connect(self.reject)
        ok.clicked.connect(self._esporta)
        sito.setVisible(not ridotta)
        ok.setDefault(True)
        b.addWidget(sito)
        b.addStretch(1)
        b.addWidget(annulla)
        b.addWidget(ok)
        l.addLayout(b)
        self.met.scelto.connect(self._metodo)
        self._metodo(self.met.currentText())
        self.ok = ok
        self._dividi()

    def _dividi(self, *_):
        """Cerca i tratti in secondo piano; finché non sono pronti non si esporta."""
        r, k, self.tratti = self.r, (self.scarto.value(), self.minimo.value()), None
        self.ok.setEnabled(False)
        self.calcoli.chiedi(lambda av: (k, tagli(r, *k, avanza=av)), self._divisi, True)

    def _divisi(self, d):
        k, T = d
        if k != (self.scarto.value(), self.minimo.value()):
            return                                                    # nel frattempo è cambiata la richiesta
        self.tratti = T
        self.ok.setEnabled(True)
        righe = []
        for t in T:
            if t.vera is None:
                continue
            a = tr("<b>{}</b>: {} tratti, scarto massimo {} mm", t.nome, len(t.y) - 1, n(t.scarto, 2))
            if t.y_punta is not None:
                a += tr("; negli ultimi {} mm la curva chiederebbe tratti più corti di {} mm: restano abbondanti fino a {} mm, da sagomare a mano", n(t.y[-1] - t.y_punta, 0), n(k[1], 0), n(t.punta, 1))
            righe.append(a + ".")
        self.esito.setText("<br>".join(righe))
        self.esito.setMinimumHeight(self.esito.heightForWidth(max(self.esito.width(), 400)))      # altrimenti il testo su più righe finisce sopra il disegno
        self._disegna(next((t for t in T if t.vera is not None), None))
        QTimer.singleShot(0, self.adjustSize)

    def _disegna(self, t):
        if t is None:
            return
        g, (Y, c, x) = self.disegno, t.vera
        g.pulisci()
        g.linea([*Y, *Y[::-1]], [*x, *(x + c)[::-1]], SERIE[0], tr("Forma vera"))
        g.linea([*t.y, *t.y[::-1]], [*t.ba, *(t.ba + t.corda)[::-1]], SERIE[1], tr("Tratti tagliati"))
        for y, a, b in zip(t.y, t.ba, t.ba + t.corda):
            g.linea([y, y], [a, b], SERIE[1])
        QTimer.singleShot(0, lambda: g.spazio(0.02))                  # a finestra già disposta, altrimenti l'ala resta tutta da un lato

    def _fallito(self, e):
        self.esito.setText(e or tr("Non riesco a dividere le superfici in tratti."))

    def _metodo(self, t):
        if self.ridotta:
            return
        self.piatta.setChecked(t == COSTRUZIONI[2])
        for w in (self.e_passo, self.passo):                          # nuclei pieni e stampi non hanno centine
            w.setVisible(t in COSTRUZIONI[:2])
        QTimer.singleShot(0, self.adjustSize)
        self.guida.setText(tr("In AI Foam Cut carica il file come progetto («Projekt laden…»), poi apri: ") + SCHEDE[t])

    def _esporta(self):
        f, _ = QFileDialog.getSaveFileName(self, tr("Esporta per AI Foam Cut"), f"{self.p.nome} - foamcut.json", tr("Progetto AI Foam Cut (*.json)"))
        if f:
            self.salva(f)

    def _scrivi(self):
        """Le scelte della finestra nel progetto."""
        for q in (self.p, self.r.m.p):
            q.costruzione, q.rivestimento, q.passo_centine = self.met.currentText(), self.riv.value(), self.passo.value()
            q.taglio_scarto, q.taglio_minimo = self.scarto.value(), self.minimo.value()

    def salva(self, f):
        self._scrivi()
        try:
            esporta_foamcut(self.r, f, self.piatta.isChecked(), tratti=self.tratti)
        except OSError as e:
            QMessageBox.warning(self, tr("File non salvato"), tr("Non riesco a scrivere {}: {}", Path(f).name, e))
            return
        self.accept()

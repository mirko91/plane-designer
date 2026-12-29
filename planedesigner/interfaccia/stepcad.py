"""Finestra di esportazione STEP."""
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout

from ..lingua import maiuscola, pezzo, tr
from ..calcolo.step import LATI, MOBILI, esporta_step
from ..calcolo.superfici import controlla, gusci
from .lavoro import Calcoli, Lavoro
from .moduli import Numero, Scelta
from .pagine import n


class DialogoStep(QDialog):
    def __init__(self, padre, p, r):
        super().__init__(padre)
        self.setWindowTitle(tr("Esporta in STEP"))
        self.setFixedWidth(560)
        self.p, self.r, self.lavoro = p, r, None
        l = QVBoxLayout(self)
        l.setSpacing(10)
        l.addWidget(QLabel(tr("Solidi chiusi con poche superfici lisce: dorso, ventre e bordo d'uscita sono facce distinte, così vanno bene sia nel CAD sia per gli stampi. Millimetri, origine sul naso."), wordWrap=True))
        g = QGridLayout()
        self.bordo = Numero(0.1, 5, 0.1, 1, "mm")
        self.bordo.setValue(0.4)
        self.bordo.setToolTip(tr("I profili appuntiti vengono ispessiti dietro fino a questo valore: un bordo a spessore zero crea problemi nei CAD.\nSe nel progetto hai scelto un bordo più sottile, vale quello"))
        g.addWidget(QLabel(tr("Spessore minimo del bordo d'uscita")), 0, 0)
        g.addWidget(self.bordo, 0, 1)
        self.mobili, self.gioco = Scelta(), Numero(0, 3, 0.1, 1, "mm")
        self.mobili.addItems(MOBILI)
        self.mobili.setToolTip(tr("Separate: flap, alettoni (o elevoni), elevatore e direzionale sono solidi a sé, accanto alle parti fisse tagliate. Senza: restano solo le parti fisse"))
        self.gioco.setValue(0.5)
        self.gioco.setToolTip(tr("Fessura lungo la cerniera e alle estremità"))
        self.e_gioco = QLabel(tr("Gioco attorno alle superfici mobili"))
        g.addWidget(QLabel(tr("Superfici mobili")), 1, 0)
        g.addWidget(self.mobili, 1, 1)
        g.addWidget(self.e_gioco, 2, 0)
        g.addWidget(self.gioco, 2, 1)
        self.smussi = QCheckBox(tr("Smussa il fronte per farle scendere"), checked=True)
        self.smussi.setToolTip(tr("Cerniera sul dorso; l'angolo è la corsa della scheda Servi più 4 gradi"))
        g.addWidget(self.smussi, 3, 0, 1, 2)
        self.mobili.currentIndexChanged.connect(self._abilita)
        self.lati = Scelta()
        self.lati.addItems(LATI)
        self.lati.setToolTip(tr("Un solo solido: ala continua, senza giunto in mezzeria. Due metà: una per lato, chiuse in mezzeria. La metà sinistra è lo specchio esatto della destra.\nSe hai scelto la larghezza della fusoliera all'ala o alla deriva, i due lati sono staccati e restano comunque solidi separati"))
        g.addWidget(QLabel(tr("Lati")), 4, 0)
        g.addWidget(self.lati, 4, 1)
        l.addLayout(g)
        self.c = {}
        for k, testo, si in (("ala", "Ala", True), ("coda", tr("Piani di coda"), True), ("fusoliera", tr("Fusoliera (solo indicativa)"), False), ("struttura", tr("Longherone e baionetta"), False), ("riferimenti", tr("Baricentro e linee di cerniera"), False)):
            self.c[k] = QCheckBox(tr(testo), checked=si)
            self.c[k].toggled.connect(self._abilita)
            l.addWidget(self.c[k])
        self.precisione = QLabel(tr("Misuro la precisione delle superfici…"), objectName="nota", wordWrap=True)
        l.addWidget(self.precisione)
        self.calcoli = Calcoli(self)
        self.calcoli.fallito.connect(lambda _: self.precisione.setText(tr("Non riesco a misurare la precisione delle superfici.")))
        self.bordo.valueChanged.connect(self._misura)
        self._misura()
        b = QHBoxLayout()
        annulla, ok = QPushButton(tr("Annulla la finestra")), QPushButton(tr("Esporta"), objectName="primario")
        annulla.clicked.connect(self.reject)
        ok.clicked.connect(self._esporta)
        ok.setDefault(True)
        b.addStretch(1)
        b.addWidget(annulla)
        b.addWidget(ok)
        self.barra = QProgressBar(minimum=0, maximum=100, visible=False)
        l.addWidget(self.barra)
        l.addLayout(b)
        self.ok, self.annulla, self.scelte = ok, annulla, (self.bordo, self.mobili, self.gioco, self.smussi, self.lati)
        self._abilita()

    def _misura(self, *_):
        r, bordo = self.r, self.bordo.value()
        self.calcoli.chiedi(lambda: controlla(r, gusci(r, bordo)), self._misurata)

    def _misurata(self, d):
        self.precisione.setText(tr("Scarto massimo dalla forma di progetto: ") + ", ".join(tr("{} {} mm", maiuscola(pezzo(k.replace(' destra', '').replace(' destro', ''))), n(v, 2)) for k, v in d.items()) + ".")
        QTimer.singleShot(0, self.adjustSize)

    def _abilita(self, *_):
        ala = self.c["ala"].isChecked() or self.c["coda"].isChecked()
        self.mobili.setEnabled(ala)
        self.lati.setEnabled(ala)
        self.ok.setEnabled(any(c.isChecked() for c in self.c.values()))
        for w in (self.gioco, self.e_gioco, self.smussi):
            w.setEnabled(ala and self.mobili.currentIndex() == 1)

    def _esporta(self):
        f, _ = QFileDialog.getSaveFileName(self, tr("Esporta in STEP"), f"{self.p.nome}.step", tr("STEP (*.step *.stp)"))
        if f:
            self.salva(f)

    def salva(self, f):
        """Scrive il file in secondo piano; la finestra si chiude da sola quando è pronto."""
        r = self.r
        k = dict(bordo=self.bordo.value(), mobili=self.mobili.currentText(), lati=self.lati.currentText(), gioco=self.gioco.value(), smussi=self.smussi.isChecked(), **{k: c.isChecked() for k, c in self.c.items()})
        self.lavoro = q = Lavoro(lambda av: esporta_step(r, f, avanza=av, **k), True)
        self.nome, self.esito = Path(f).name, None
        q.passo.connect(self._passo)
        q.fatto.connect(lambda _: setattr(self, "esito", True))
        q.fallito.connect(lambda e: setattr(self, "esito", e))
        q.finished.connect(self._finito)
        self._passo(0, tr("Preparo le superfici"))
        self._occupata(True)
        q.start()

    def _passo(self, q, t):
        self.barra.setValue(int(100 * q))
        self.barra.setFormat(f"{int(100 * q)}% · {t}")

    def _occupata(self, si):
        self.barra.setVisible(si)
        for w in (*self.scelte, *self.c.values(), self.ok):
            w.setEnabled(not si)
        self.annulla.setText(tr("Interrompi") if si else tr("Annulla la finestra"))
        self.annulla.setEnabled(True)
        if not si:
            self._abilita()
        QTimer.singleShot(0, self.adjustSize)

    def _finito(self):
        self.lavoro.wait()
        self.lavoro = None
        if self.esito is True:
            return self.accept()
        self._occupata(False)
        if self.esito:                                                # vuoto = interrotto dall'utente
            QMessageBox.warning(self, tr("STEP non creato"), f"{self.nome}: {self.esito}")

    def reject(self):
        """Durante l'esportazione «Interrompi», Esc e la chiusura fermano il lavoro al primo passo utile; la finestra resta aperta."""
        if self.lavoro is None:
            return super().reject()
        self.lavoro.ferma = True
        self.annulla.setEnabled(False)
        self.barra.setFormat(tr("Mi fermo appena finisce questo passo"))

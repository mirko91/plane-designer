"""Scheda Taratura: pesi e planate misurate correggono le stime del progetto."""
import numpy as np
from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QFileDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton, QTableWidget, QWidget

from ..lingua import tr
from ..calcolo.taratura import correzione, curva, leggi_volo, pesi, spiega, tara
from .moduli import Numero
from .pagine import Tabella, colonne, n, riquadro
from .tema import INCHIOSTRO, SERIE, Grafico

PESI = (("ala", tr("Ala completa")), ("coda", tr("Piani di coda")), ("fus", tr("Fusoliera vuota")), ("totale", tr("Modello pronto al volo")))


class Taratura(QWidget):
    cambiato = Signal(dict)

    def __init__(self):
        super().__init__()
        self.r = self.q = self.z = None
        s, d = colonne(self)
        w, q = riquadro(tr("Planate misurate"))
        q.addWidget(QLabel(tr("In aria calma e a motore spento, quota persa diviso tempo a velocità costante. Bastano tre velocità diverse."), objectName="nota", wordWrap=True))
        self.t = QTableWidget(0, 3)
        self.t.setHorizontalHeaderLabels(["V [m/s]", tr("Caduta [m/s]"), tr("Massa [g]")])
        self.t.verticalHeader().hide()
        self.t.setSelectionBehavior(QTableWidget.SelectRows)
        self.t.setSelectionMode(QTableWidget.SingleSelection)
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.t.setFixedHeight(190)
        self.t.setAccessibleName(tr("Planate misurate"))
        q.addWidget(self.t)
        k = QHBoxLayout()
        self.b_piu, self.b_meno, self.b_csv = QPushButton(tr("Aggiungi")), QPushButton(tr("Togli")), QPushButton(tr("Da un volo…"))
        self.b_csv.setToolTip(tr("File CSV del telemetro o del variometro con colonne tempo, quota e velocità dell'aria"))
        self.b_piu.clicked.connect(lambda: self._punti([*self._letti(), [round(self.r.V_eff, 1), 0.0, 0.0]]))
        self.b_meno.clicked.connect(self._togli)
        self.b_csv.clicked.connect(self._csv)
        for b in (self.b_piu, self.b_meno, self.b_csv):
            k.addWidget(b)
        q.addLayout(k)
        self.esito = QLabel(wordWrap=True)
        self.b_extra = QPushButton(tr("Usa la resistenza tarata"))
        self.b_extra.clicked.connect(lambda: self.cambiato.emit({"resistenza_extra": round(self.z.extra, 1)}))
        q.addWidget(self.esito)
        q.addWidget(self.b_extra)
        s.addWidget(w)
        w, q = riquadro(tr("Pesi, baricentro e stallo veri"))
        g = QGridLayout()
        g.setColumnStretch(0, 1)
        self.campi = {}
        for i, (c, nome, mx, dec, un) in enumerate([*((c, nome, 50000, 0, "g") for c, nome in PESI), ("cg", tr("Baricentro dal bordo d'attacco"), 2000, 0, "mm"), ("stallo", tr("Velocità di stallo"), 60, 1, "m/s")]):
            v = self.campi[c] = Numero(0, mx, 1, dec, un)
            v.setSpecialValueText(tr("non misurato"))
            v.setAccessibleName(nome)
            v.setFixedWidth(120)
            v.valueChanged.connect(lambda x, c=c: self._misure({c: float(x)}))
            g.addWidget(QLabel(nome), i, 0)
            g.addWidget(v, i, 1)
        q.addLayout(g)
        self.b_pesi = QPushButton(tr("Usa i pesi veri"))
        self.b_pesi.setToolTip(tr("Aggiorna la massa in volo e le densità di ala, coda e fusoliera, usate nel calcolo del baricentro"))
        self.b_pesi.clicked.connect(lambda: self.cambiato.emit(self.q.cambi))
        q.addWidget(self.b_pesi)
        s.addWidget(w)
        s.addStretch(1)
        self.g_c = Grafico(tr("Caduta calcolata e misurata"), "V [m/s]", tr("caduta [m/s]"), cifre=(1, 2))
        self.g_c.w.invertY(True)
        w, q = riquadro(tr("Stima e misura"))
        self.tp = Tabella(["", tr("Stima"), tr("Misura"), tr("Scarto")])
        self.nota = QLabel(objectName="nota", wordWrap=True)
        self.t_cg = QLabel(wordWrap=True)
        q.addWidget(self.tp)
        q.addWidget(self.t_cg)
        q.addWidget(self.nota)
        q.addStretch(1)
        d.addWidget(self.g_c, 0, 0)
        d.addWidget(w, 1, 0)
        d.setRowStretch(0, 1)

    # ------------------------------------------------------------ misure
    def _misure(self, nuovi):
        self.cambiato.emit({"misure": {**self.r.p0.misure, **nuovi}})

    def _letti(self):
        return [[float(self.t.cellWidget(i, j).value()) for j in range(3)] for i in range(self.t.rowCount())]

    def _punti(self, q):
        self._misure({"punti": q})

    def _togli(self):
        q, i = self._letti(), self.t.currentRow()
        if q:
            q.pop(i if i >= 0 else -1)
            self._punti(q)

    def _csv(self):
        c, _ = QFileDialog.getOpenFileName(self, tr("Registrazione del volo"), "", tr("Dati di volo (*.csv *.txt)"))
        if c:
            try:
                nuovi = leggi_volo(c)
            except (OSError, ValueError) as e:
                QMessageBox.warning(self, tr("File non letto"), str(e))
                return
            if not nuovi:
                QMessageBox.information(self, tr("Nessuna planata"), tr("Non ho trovato tratti di almeno 8 secondi a velocità costante in discesa."))
                return
            self._punti([*self._letti(), *nuovi])

    # ------------------------------------------------------------ dati
    def mostra(self, r):
        self.r, p = r, r.p0
        punti = p.misure.get("punti", [])
        if self.t.rowCount() != len(punti) or self._letti() != punti:
            self.t.setRowCount(len(punti))
            for i, u in enumerate(punti):
                for j, (v, mx, dec) in enumerate(zip(u, (100, 30, 50000), (1, 2, 0))):
                    c = Numero(0, mx, 0.1, dec)
                    c.setValue(v)
                    c.setAccessibleName(tr("{} della planata {}", ('Velocità', tr('Caduta'), tr('Massa'))[j], i + 1))
                    if j == 2:
                        c.setSpecialValueText(tr("progetto"))
                    c.valueChanged.connect(lambda *_: self._punti(self._letti()))
                    self.t.setCellWidget(i, j, c)
        self.b_meno.setEnabled(bool(punti))
        for k, c in self.campi.items():
            b = QSignalBlocker(c)
            c.setValue(p.misure.get(k, 0))
            del b
        z, q = self.z, self.q = tara(r), pesi(r)
        if z.extra is None:
            self.esito.setText(tr("Aggiungi almeno una planata.") if not z.punti else tr("Le velocità misurate sono fuori dalla polare calcolata: controlla unità e massa."))
        else:
            fuori = tr(" {} planate sono fuori dalla polare e non contano.", len(z.punti) - z.usati) if z.usati < len(z.punti) else ""
            self.esito.setText(tr("La resistenza extra che spiega le misure è <b>{}%</b>; il progetto ha {}%. Lo scarto medio passa da {} a {} m/s.{}", n(z.extra, 0), n(p.resistenza_extra, 0), n(z.prima, 2), n(z.dopo, 2), fuori)
                               + (tr(" Il valore è al limite: controlla le misure, la massa e l'aria di quel giorno.") if z.limite else "") + (tr(" Con tre o più velocità il risultato è più affidabile.") if z.usati < 3 else ""))
        self.b_extra.setEnabled(z.extra is not None and abs(z.extra - p.resistenza_extra) >= 0.5)
        self.b_pesi.setEnabled(any(abs(getattr(p, k) - v) > 0.006 for k, v in q.cambi.items()))
        riga = lambda nome, a, b, un, dec=0: (nome, f"{n(a, dec)} {un}", f"{n(b, dec)} {un}" if b else "–", f"{'+' if b > a else ''}{n(100 * (b / a - 1), 0)}%" if b and a else "")
        self.tp.riempi([*(riga(nome, a, b, "g") for nome, a, b in q.righe), riga(tr("Baricentro delle masse"), q.cg_masse, q.cg, "mm"), riga(tr("Baricentro del progetto"), q.voluto, q.cg, "mm"),
                        riga(tr("Velocità di stallo"), r.Vs, p.misure.get("stallo", 0), "m/s", 1)])
        self.t_cg.setText(spiega(correzione(r)))
        self.nota.setText(tr("Le stime dei pesi vengono dalle densità del progetto."))
        g = self.g_c
        g.pulisci()
        for e, c, nome in ((p.resistenza_extra, SERIE[0], "progetto"), *(((z.extra, SERIE[2], "tarata"),) if z.extra is not None else ())):
            v, w = curva(r, e)
            k = v < 3.4 * r.Vs
            g.linea(v[k], w[k], c, nome, nome == "tarata")
        for u in z.punti:
            # Le misure con un'altra massa si riportano a quella del progetto
            k = np.sqrt(p.massa / u[2]) if u[2] else 1.0
            g.punto(u[0] * k, u[1] * k, INCHIOSTRO)
        g.spazio()

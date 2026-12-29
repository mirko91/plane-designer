"""Scheda Servi: leve modificabili, coppia richiesta e andamento con la velocità."""
from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from ..lingua import minuscola, tr
from ..calcolo.servi import calcola_servi, curve_servi, velocita_verifica
from .moduli import Numero
from .pagine import n, riquadro
from .tema import INCHIOSTRO, SERIE, Grafico

COL = ["Superficie", "Servi", "Corsa ±", "Leva servo", "Squadretta", "Rotazione servo", "Momento cerniera", "Forza astina", "Coppia minima servo"]


class Servi(QWidget):
    cambiato = Signal(dict)

    def __init__(self):
        super().__init__()
        self.r, self.nomi = None, []
        l = QVBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        w, q = riquadro(tr("Dimensionamento dei servi"))
        r = QHBoxLayout()
        self.v, self.k = Numero(0, 150, 1, 0, "m/s"), Numero(1, 5, 0.1, 1)
        self.v.setToolTip(tr("Velocità alla quale si pretende la corsa piena. 0 = automatica"))
        self.k.setToolTip(tr("Copre raffiche, manovre, attriti e tensione bassa. 2 è un valore prudente"))
        for t, c in ((tr("Velocità di verifica (0 = automatica)"), self.v), (tr("Coefficiente di sicurezza"), self.k)):
            c.setFixedWidth(90)
            r.addWidget(QLabel(tr(t)))
            r.addWidget(c)
            r.addSpacing(18)
        r.addStretch(1)
        q.addLayout(r)
        self.v.valueChanged.connect(lambda x: self.cambiato.emit(dict(servi_v=x)))
        self.k.valueChanged.connect(lambda x: self.cambiato.emit(dict(servi_sicurezza=x)))
        self.t = QTableWidget(0, len(COL))
        self.t.setHorizontalHeaderLabels([tr(c) for c in COL])
        self.t.verticalHeader().hide()
        self.t.setSelectionMode(QTableWidget.NoSelection)
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.t.horizontalHeader().setDefaultAlignment(Qt.AlignCenter | Qt.TextWordWrap)
        self.t.horizontalHeader().setFixedHeight(54)
        q.addWidget(self.t)
        self.nota = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.nota)
        l.addWidget(w)
        self.g = Grafico(tr("Coppia per servo al crescere della velocità"), "V [m/s]", tr("coppia [kg·cm]"), cifre=(0, 1))
        l.addWidget(self.g, 1)

    def _leva(self, *_):
        d = {k: list(v) for k, v in self.r.m.p.servi_leve.items()}
        for i, nome in enumerate(self.nomi):
            c = lambda j: self.t.cellWidget(i, j).value()
            d[nome] = [c(2), c(3), c(4), int(c(1))]
        g = next((d[k][0] for k in ("Alettone", "Elevone") if k in self.nomi), self.r.m.p.alettone_gradi)
        self.cambiato.emit(dict(servi_leve=d, alettone_gradi=g))

    prima = staticmethod(lambda r, avanza: curve_servi(r))

    def mostra(self, r):
        self.r = r
        p = r.m.p
        S = calcola_servi(r)
        for w, v in ((self.v, p.servi_v), (self.k, p.servi_sicurezza)):
            b = QSignalBlocker(w)
            w.setValue(v)
            del b
        nomi = [s.nome for s in S]
        if nomi != self.nomi:
            self.nomi = nomi
            self.t.setRowCount(len(S))
            for i in range(len(S)):
                for j, a in ((1, (1, 4, 1, 0)), (2, (1, 80, 1, 0, "°")), (3, (3, 60, 0.5, 1, "mm")), (4, (3, 100, 0.5, 1, "mm"))):
                    w = Numero(*a)
                    w.setStyleSheet("border:none;border-radius:0")
                    w.valueChanged.connect(self._leva)
                    self.t.setCellWidget(i, j, w)
                self.t.setRowHeight(i, 32)
            self.t.setFixedHeight(32 * len(S) + 58)
        guai = []
        for i, s in enumerate(S):
            for j, v in ((1, s.servi), (2, s.corsa), (3, s.leva), (4, s.squadretta)):
                w = self.t.cellWidget(i, j)
                b = QSignalBlocker(w)
                w.setValue(v)
                del b
            ang = tr("non ci arriva") if s.angolo is None else f"±{n(s.angolo, 0)}°"
            for j, v in ((0, s.nome), (5, ang), (6, tr("{} N·cm", n(100 * s.momento))), (7, f"{n(s.forza, 0)} N"), (8, tr("{} kg·cm", n(s.richiesta)))):
                q = QTableWidgetItem(tr(v))
                q.setFlags(Qt.ItemIsEnabled)
                q.setTextAlignment((Qt.AlignLeft if j == 0 else Qt.AlignRight) | Qt.AlignVCenter)
                q.setToolTip(tr("{}. Verifica a {} m/s, parte mobile {} dm²", s.nota, n(s.V, 0), n(100 * s.area, 2)).lstrip(". "))
                if j == 8:
                    f = q.font()
                    f.setBold(True)
                    q.setFont(f)
                self.t.setItem(i, j, q)
            if s.angolo is None:
                guai.append(tr("{}: con queste leve la corsa non si raggiunge. Allunga la leva del servo o accorcia la squadretta.", s.nome))
            elif s.angolo > 55:
                guai.append(tr("{}: il servo deve ruotare di {}°, oltre la corsa di molti servi.", s.nome, n(s.angolo, 0)))
            elif s.angolo < 20:
                guai.append(tr("{}: il servo ruota solo di {}° e lavora con poca precisione. Accorcia la leva del servo: servirà anche meno coppia.", s.nome, n(s.angolo, 0)))
        V = velocita_verifica(r)
        testo = (tr("Superfici di volo verificate a {} m/s con corsa piena; i flap a {} m/s, in atterraggio. La coppia comprende il coefficiente di sicurezza: confrontala "
                    "con quella dichiarata alla tensione che usi davvero.", n(V, 0), n(1.5 * r.Vs, 0)))
        self.nota.setText("<br>".join([testo] + ["⚠ " + g for g in guai]))
        g = self.g
        g.pulisci()
        vv, curve = curve_servi(r)
        curve = {k: y for k, y in curve.items() if k != "Flap"}
        for i, (k, y) in enumerate(curve.items()):
            g.linea(vv, y, SERIE[i], minuscola(tr(k)))
        for s in S:
            if s.nome in curve:
                g.punto(s.V, s.richiesta, INCHIOSTRO)
        g.w.enableAutoRange()

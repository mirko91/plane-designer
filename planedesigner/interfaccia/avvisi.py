"""Riquadro degli avvisi sopra le schede: una riga per avviso, con «Risolvi» dove c'è una correzione automatica."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..lingua import tr

AIUTO = {
    "deriva": tr("Prova a ingrandire la deriva quanto basta. Puoi tornare indietro con Annulla"),
    "appoggio": tr("Prova ad allungare la fusoliera fino in fondo alla deriva. Puoi tornare indietro con Annulla"),
    "elevoni": tr("Prova profili più autostabili, di libreria o ritoccati su misura (con la freccia anche più svergolo), e sceglie quello che rende di più. Il margine statico non cambia. Puoi tornare indietro con Annulla"),
    "stallo": tr("Prova svergolo, punta più larga e, negli alianti, profili adattati, e sceglie la soluzione che toglie meno prestazioni. Puoi tornare indietro con Annulla"),
}


class Avvisi(QFrame):
    risolvi = Signal(str)

    def __init__(self):
        super().__init__()
        self.pieno, self.pulsanti = False, {}
        self.l = QVBoxLayout(self)
        self.l.setContentsMargins(10, 6, 10, 6)
        self.l.setSpacing(4)
        self.hide()

    def testo(self):
        return "\n".join(q.text() for q in self.findChildren(QLabel))

    def mostra(self, righe, stile, fatto="", segno="⚠ "):
        """righe: frasi, con `rimedio` se si possono correggere; fatto: esito dell'ultima correzione."""
        while self.l.count():
            w = self.l.takeAt(0).widget()
            w.hide()
            w.setParent(None)
            w.deleteLater()
        self.pulsanti = {}
        for t, quale in [*(((tr("✓ {} Per tornare indietro usa Annulla.", fatto), ""),) if fatto else ()), *((segno + a, getattr(a, "rimedio", "")) for a in righe)]:
            w = QWidget()
            r = QHBoxLayout(w)
            r.setContentsMargins(0, 0, 0, 0)
            r.setSpacing(12)
            r.addWidget(QLabel(tr(t), wordWrap=True), 1)
            if quale:
                b = self.pulsanti[quale] = QPushButton(tr("Risolvi"), toolTip=AIUTO[quale])
                b.setAccessibleName(tr("Risolvi: {}", t[2:]))
                b.clicked.connect(lambda _, q=quale: self.risolvi.emit(q))
                r.addWidget(b, 0, Qt.AlignVCenter)
            self.l.addWidget(w)
        self.pieno = self.l.count() > 0
        self.setObjectName(stile)
        self.setAttribute(Qt.WA_StyledBackground)
        self.style().unpolish(self)
        self.style().polish(self)

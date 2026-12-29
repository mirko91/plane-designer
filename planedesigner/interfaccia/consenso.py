"""Primo avvio: scelta della lingua e condizioni d'uso. Senza la spunta il programma non si apre. Come `avvio.py`, qui si importa solo Qt."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout

from ..licenza import CONDIZIONI, condizioni
from ..lingua import LINGUE

# spunta, continua, esci
VOCI = {"it": ("Ho letto e accetto le condizioni d'uso", "Continua", "Esci"),
        "en": ("I have read and accept the terms of use", "Continue", "Quit"),
        "de": ("Ich habe die Nutzungsbedingungen gelesen und akzeptiere sie", "Weiter", "Beenden")}


class Consenso(QDialog):
    def __init__(self, lingua="en", padre=None):
        super().__init__(padre)
        self.setWindowTitle("Plane Designer")
        self.resize(620, 560)
        l = QVBoxLayout(self)
        l.setContentsMargins(22, 20, 22, 18)
        l.setSpacing(12)
        k = QHBoxLayout()
        k.addWidget(QLabel("Lingua · Language · Sprache"))
        self.menu = QComboBox()
        for c, nome in LINGUE.items():
            self.menu.addItem(nome, c)
        self.menu.setAccessibleName("Lingua, Language, Sprache")
        k.addWidget(self.menu)
        k.addStretch(1)
        l.addLayout(k)
        self.titolo, self.testo = QLabel(), QTextBrowser()
        f = self.titolo.font()
        f.setPixelSize(20)
        f.setBold(True)
        self.titolo.setFont(f)
        l.addWidget(self.titolo)
        l.addWidget(self.testo, 1)
        self.spunta = QCheckBox()
        l.addWidget(self.spunta)
        b = QHBoxLayout()
        self.esci, self.avanti = QPushButton(), QPushButton(enabled=False)
        self.avanti.setDefault(True)
        b.addStretch(1)
        b.addWidget(self.esci)
        b.addWidget(self.avanti)
        l.addLayout(b)
        self.spunta.toggled.connect(self.avanti.setEnabled)
        self.esci.clicked.connect(self.reject)
        self.avanti.clicked.connect(self.accept)
        self.menu.currentIndexChanged.connect(self._scrivi)
        self.menu.setCurrentIndex(max(self.menu.findData(lingua), 0))
        self._scrivi()
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)

    @property
    def lingua(self) -> str:
        return self.menu.currentData()

    def _scrivi(self, *_):
        """La spunta vale per il testo che si legge: cambiando lingua va rimessa."""
        q = self.lingua
        self.titolo.setText(CONDIZIONI[q][0])
        self.testo.setHtml(condizioni(q))
        for w, t in zip((self.spunta, self.avanti, self.esci), VOCI[q]):
            w.setText(t)
        self.spunta.setChecked(False)

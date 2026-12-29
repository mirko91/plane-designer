"""Finestra «Cambia profilo»: un profilo diverso per l'ala, una sezione o i piani di coda, in qualsiasi momento."""
import re
from types import SimpleNamespace as NS

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..lingua import maiuscola, tr
from ..calcolo.consiglia import PROFILI, cerca_libreria, consiglia
from ..calcolo.ottimizza import punti_da_analisi
from ..calcolo.profili import Profilo, carica, con_bordo, leggi_dat, nomi_libreria
from ..calcolo.serie import adatta
from .lavoro import Lavoro
from .moduli import Scelta
from .pagine import Tabella, _sintesi, n
from .tema import ACCENTO, INCHIOSTRO, SCELTA, SERIE, Grafico

ALA, CODA = "ala", "coda"
CONSIGLIATI, MIGLIORI, LIBRERIA, MIEI = "Consigliati per questo modello", "I migliori di tutta la libreria", "Tutta la libreria, in ordine alfabetico", "Profili del progetto"
# Simmetrici adatti a stabilizzatore e deriva
PER_CODA = {"ht08": tr("Drela, molto sottile, per alianti"), "ht12": tr("Drela, sottile, per alianti"), "ht13": tr("Drela, per alianti"), "ht14": tr("Drela, per alianti"), "naca0006": tr("Sottile, poca resistenza"),
            "naca0007": tr("Sottile"), "naca0008": "Tuttofare", "naca0009": "Tuttofare", "naca0010": tr("Robusto"), "naca0012": tr("Spesso, regge incidenze maggiori"), "s9026": tr("Selig, simmetrico"),
            "s9033": tr("Selig, simmetrico sottile"), "sd8020": tr("Selig-Donovan, simmetrico per Reynolds bassi"), "jhsym10": tr("Simmetrico per Reynolds bassi"), "lastra3": tr("Tavoletta piana")}


class CambiaProfilo(QDialog):
    """Dopo `exec` valgono `scelto` (nome), `dove` (ALA, CODA o indice della sezione), `importati` e `da_adattare`."""

    def __init__(self, padre, p, r, dove=ALA):
        super().__init__(padre)
        self.setWindowTitle(tr("Cambia profilo"))
        self.resize(1160, 700)
        self.p, self.r, self.lavoro, self.importati = p, r, None, {}
        self.scelto, self.liste, self.righe = None, {}, []
        l = QVBoxLayout(self)
        l.setContentsMargins(18, 16, 18, 16)
        l.setSpacing(10)
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        self.c_dove, self.fonte, self.cerca = Scelta(), Scelta(), QLineEdit()
        self.c_dove.addItem("Tutta l'ala", ALA)
        for i, s in enumerate(p.sezioni):
            self.c_dove.addItem(tr("Solo la sezione {}, y = {} mm ({})", i + 1, n(s.y, 0), s.profilo), i)
        self.c_dove.addItem(tr("Piani di coda ({})", p.profilo_coda) if p.config != "Senza coda" else tr("Deriva o winglet ({})", p.profilo_coda), CODA)
        self.c_dove.setCurrentIndex(max(self.c_dove.findData(dove), 0))
        self.fonte.addItems([CONSIGLIATI, MIGLIORI, LIBRERIA, MIEI])
        self.cerca.setPlaceholderText(tr("scrivi parte del nome: cerca in tutta la libreria, es. mh32, naca2412"))
        self.cerca.setClearButtonEnabled(True)
        self.b_dat = QPushButton(tr("Importa .dat"))
        self.b_dat.setAutoDefault(False)
        for i, (t, c) in enumerate(((tr("Dove"), self.c_dove), (tr("Elenco"), self.fonte))):
            c.setAccessibleName(tr(t))
            g.addWidget(QLabel(tr(t)), 0, 2 * i)
            g.addWidget(c, 0, 2 * i + 1)
        self.cerca.setAccessibleName(tr("Cerca"))
        g.addWidget(QLabel(tr("Cerca")), 1, 0)
        g.addWidget(self.cerca, 1, 1, 1, 2)
        g.addWidget(self.b_dat, 1, 3, Qt.AlignLeft)
        l.addLayout(g)
        r_ = QHBoxLayout()
        self.tab = QTableWidget(0, 6)
        self.tab.setHorizontalHeaderLabels([tr("Profilo"), tr("Voto"), tr("Efficienza"), tr("Stallo"), tr("Spessore"), tr("Note")])
        self.tab.verticalHeader().hide()
        self.tab.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tab.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tab.setStyleSheet(f"QTableWidget::item:selected{{background:{SCELTA};color:{INCHIOSTRO}}}")
        h = self.tab.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        for i, w in enumerate((112, 46, 74, 66, 70)):
            self.tab.setColumnWidth(i, w)
        h.setSectionResizeMode(5, QHeaderView.Stretch)
        r_.addWidget(self.tab, 6)
        d = QVBoxLayout()
        self.g0 = Grafico(tr("Contorno"), "", "", True, lettura=False)
        self.g1 = Grafico(tr("Polare"), tr("cd × 1000"), "cl", lettura=False)
        self.g0.setMaximumHeight(150)
        self.dati = Tabella(["", tr("Attuale"), tr("Nuovo")])
        self.nota = QLabel(objectName="nota", wordWrap=True)
        for w, k in ((self.nota, 0), (self.g0, 0), (self.g1, 1), (self.dati, 0)):
            d.addWidget(w, k)
        r_.addLayout(d, 5)
        l.addLayout(r_, 1)
        self.stato = QLabel(objectName="nota", wordWrap=True)
        l.addWidget(self.stato)
        self.adattare = QCheckBox(tr("Poi adattalo lungo l'ala: un profilo per ogni sezione, contro lo stallo d'estremità"))
        self.adattare.setToolTip(tr("Ricava dal profilo scelto quello adatto al Reynolds di ogni sezione. Richiede qualche secondo"))
        self.adattare.setChecked(any("-re" in s.profilo for s in p.sezioni))
        l.addWidget(self.adattare)
        b = QHBoxLayout()
        b.addStretch(1)
        annulla, self.usa = QPushButton(tr("Annulla la finestra")), QPushButton(tr("Usa questo profilo"), objectName="primario")
        annulla.setAutoDefault(False)
        self.usa.setDefault(True)
        annulla.clicked.connect(self.reject)
        self.usa.clicked.connect(self.accept)
        b.addWidget(annulla)
        b.addWidget(self.usa)
        l.addLayout(b)
        self.c_dove.currentIndexChanged.connect(lambda _: self._elenco())
        self.fonte.currentIndexChanged.connect(lambda _: self._elenco())
        self.cerca.textChanged.connect(lambda _: self._elenco())
        self.b_dat.clicked.connect(self._importa)
        self.tab.itemSelectionChanged.connect(self._mostra)
        self.tab.itemDoubleClicked.connect(lambda _: self.accept() if self.usa.isEnabled() else None)
        self._elenco()

    # ------------------------------------------------------------ dati
    @property
    def dove(self):
        return self.c_dove.currentData()

    @property
    def da_adattare(self):
        return self.adattare.isVisibleTo(self) and self.adattare.isChecked()

    @property
    def personali(self):
        return {**self.p.profili_personali, **self.importati}

    def attuale(self):
        return self.p.profilo_coda if self.dove == CODA else self.p.sezioni[0 if self.dove == ALA else self.dove].profilo

    def _lavoro_ala(self):
        """Corda, Reynolds e bordo d'uscita a cui confrontare i profili."""
        m = self.r.m
        if self.dove == CODA:
            c = 1000 * float(m.t.sup[0].q.corda(0.4))
            V = self.r.V_eff
            return c, V * c / 1000 / m.nu, self.p.bordo_coda
        s = self.p.sezioni
        i = 0 if self.dove == ALA else self.dove
        eta = min(s[i].y / s[-1].y, 0.95)
        return s[i].corda, float(np.median([q.Re for q in punti_da_analisi(self.r, eta)])), self.p.bordo_ala

    # ------------------------------------------------------------ elenco
    def _elenco(self):
        coda, t = self.dove == CODA, self.cerca.text().strip().lower().replace(" ", "")
        self.adattare.setVisible(self.dove == ALA and adatta(self.p))
        fonte, self.righe = self.fonte.currentText(), []
        self.stato.setText("")
        att = self.attuale()
        semplice = lambda nome, nota="": NS(nome=nome, nota=nota, voto=None)
        if t:                                                         # chi cerca un nome lo trova sempre, qualunque sia l'elenco
            tutti = [*self.personali, *nomi_libreria()]
            trovati = sorted((q for q in tutti if t in q.lower()), key=lambda q: (not q.lower().startswith(t), q.lower()))
            if re.fullmatch(r"(naca|lastra)[\d.]+", t) and t not in map(str.lower, trovati):   # NACA e lastre piane si calcolano
                try:
                    carica(t, self.personali)
                    trovati.insert(0, t)
                except Exception:
                    pass
            self.righe = [semplice(q) for q in trovati]
            self.stato.setText(tr("{} profili trovati.", len(trovati)) if trovati else tr("Nessun profilo si chiama «{}». Puoi importarlo da un file .dat.", t))
        elif fonte == LIBRERIA:
            self.righe = [semplice(q) for q in nomi_libreria()]
        elif fonte == MIEI:
            self.righe = [semplice(q) for q in self.personali]
            if not self.righe:
                self.stato.setText(tr("Il progetto non ha profili suoi: compaiono qui quelli importati, combinati o ottimizzati."))
        elif coda:
            self.righe = [semplice(k, v) for k, v in PER_CODA.items()]
            self.stato.setText(tr("Profili simmetrici, adatti ai piani di coda."))
        elif fonte in self.liste:
            self.righe = self.liste[fonte]
            self.stato.setText(tr("Voto e valori calcolati con le misure di questo modello e quel profilo su tutta l'ala. Differenze di 2-3 punti non si sentono in volo."))
        else:
            self._calcola(fonte)
        self._riempi(att)

    def _riempi(self, att):
        self.tab.blockSignals(True)
        self.tab.setRowCount(len(self.righe))
        for i, o in enumerate(self.righe):
            nota = (tr("In uso. ") if o.nome == att else "") + o.nota + (". " + maiuscola(", ".join(o.pregi)) if getattr(o, "pregi", None) else "")
            v = ("", "", "", "") if o.voto is None else (n(o.voto, 0), n(o.E), f"{n(o.Vs)} m/s", f"{n(100 * o.sp)}%")
            for j, x in enumerate((o.nome, *v, nota)):
                q = QTableWidgetItem(tr(x))
                q.setTextAlignment((Qt.AlignLeft if j in (0, 5) else Qt.AlignRight) | Qt.AlignVCenter)
                q.setToolTip(tr(x))
                self.tab.setItem(i, j, q)
        for j in range(1, 5):                                         # i nomi soli non hanno voti
            self.tab.setColumnHidden(j, all(o.voto is None for o in self.righe))
        self.tab.clearSelection()
        self.tab.blockSignals(False)
        k = next((i for i, o in enumerate(self.righe) if o.nome == att), 0)
        if self.righe:
            self.tab.selectRow(k)
            self.tab.scrollToItem(self.tab.item(k, 0))
        self._mostra()

    def _calcola(self, fonte):
        """Classifica con corda, allungamento e carico del modello vero, fuori dal thread dell'interfaccia."""
        self.stato.setText(tr("Calcolo i profili consigliati…") if fonte == CONSIGLIATI else tr("Cerco in tutta la libreria…"))
        if self.lavoro is not None:
            return                                                    # alla fine si riguarda che cosa serve
        w, p, att = self.r.m.w, self.p, self.p.sezioni[0].profilo
        misure = (p.categoria, 1000 * w.cma, w.b**2 / w.S, p.massa / (100 * w.S))
        if fonte == CONSIGLIATI:
            extra, pers = [] if att in PROFILI[p.categoria] else [att], dict(self.personali)
            f = lambda av: consiglia(*misure, p.quota, p.ncrit, extra, av, pers)
        else:
            f = lambda av: cerca_libreria(*misure, p.quota, av)
        self.lavoro = q = Lavoro(f, True)
        q.passo.connect(lambda x, t: self.stato.setText(f"{tr('Calcolo i consigliati') if fonte == CONSIGLIATI else tr('Cerco in tutta la libreria')}: {100 * x:.0f}%") if self.fonte.currentText() == fonte and not self.cerca.text() and self.dove != CODA else None)
        q.fatto.connect(lambda lista: self.liste.__setitem__(fonte, lista))
        q.fallito.connect(lambda t: (self.liste.__setitem__(fonte, []), self.stato.setText(tr(t))))
        q.finished.connect(self._finito)
        q.start()

    def _finito(self):
        self.lavoro.wait()
        self.lavoro = None
        if self.isVisible() and not self.cerca.text() and self.dove != CODA and self.fonte.currentText() in (CONSIGLIATI, MIGLIORI):
            self._elenco()

    # ------------------------------------------------------------ confronto
    def _mostra(self):
        i = self.tab.currentRow() if self.tab.selectedItems() else -1
        self.scelto = None
        for g in (self.g0, self.g1):
            g.pulisci()
        if 0 <= i < len(self.righe):
            try:
                corda, Re, bordo = self._lavoro_ala()
                nome, att = self.righe[i].nome, self.attuale()
                a, b = (con_bordo(carica(k, self.personali), bordo, corda) for k in (att, nome))
                self.scelto = nome
            except Exception as e:
                self.stato.setText(tr("Questo profilo non si può usare: {}", e))
        self.usa.setEnabled(self.scelto is not None)
        self.nota.setText("" if self.scelto is None else f"<b>{nome}</b>" + (f": {self.tab.item(i, 5).text()}" if self.tab.item(i, 5).text() else ""))
        if self.scelto is None:
            self.dati.riempi([])
            return
        coppie = [(b, ACCENTO, False)] if nome == att else [(a, SERIE[1], True), (b, ACCENTO, False)]
        al = np.arange(-6, 15.01, 0.25)
        for q, col, tratto in coppie:
            self.g0.linea(q.coordinate[:, 0], q.coordinate[:, 1], col, q.nome, tratto=tratto)
            c = q.polare(al, Re, self.p.ncrit)
            self.g1.linea(1000 * c["cd"], c["cl"], col, q.nome, tratto=tratto)
        self.g0.w.autoRange()
        self.g1.w.setXRange(0, 45)
        self.g1.w.setYRange(-0.6, 1.6)
        riga = lambda q: (f"{n(100 * q.spessore)}%", f"{n(round(100 * q.curvatura, 1) + 0.0)}%", *_sintesi(q, Re, self.p.ncrit))
        self.dati.setHorizontalHeaderLabels([tr("a Re {}k", format(Re / 1000, '.0f')), att, nome])
        self.dati.riempi(list(zip((tr("Spessore"), tr("Curvatura"), tr("clmax"), tr("cl/cd massimo"), tr("Cm a cl 0,5")), riga(a), riga(b))))

    def _importa(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("Importa profilo"), "", tr("Profili (*.dat *.txt *.cor)"))
        if f:
            self.importa(f)

    def importa(self, f):
        try:
            nome, c = leggi_dat(f)
            q = Profilo(nome[:24].strip(), c)
        except Exception as e:
            self.stato.setText(tr("Non riesco a leggere questo file: {}", e))
            return
        self.importati[q.nome] = q.coordinate.tolist()
        self.cerca.clear()
        self.fonte.setCurrentText(MIEI)
        self._elenco()
        self.tab.selectRow(next(i for i, o in enumerate(self.righe) if o.nome == q.nome))

    def done(self, esito):
        if self.lavoro is not None and self.lavoro.isRunning():
            self.lavoro.ferma = True
            self.lavoro.wait()
        super().done(esito)

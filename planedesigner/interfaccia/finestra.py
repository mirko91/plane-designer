"""Finestra principale: collega dimensioni, calcolo in sottofondo e risultati."""
from pathlib import Path

import numpy as np
from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMessageBox, QProgressBar, QPushButton, QSizePolicy,
                               QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from .. import __version__, licenza, lingua
from ..lingua import tr
from ..calcolo import esporta as X
from ..calcolo.masse import riscala
from ..calcolo.mobili import rollio_pieno
from ..calcolo.pianta import aggiorna, coda_come_ala
from ..calcolo.prestazioni import analizza, segui_coda
from ..calcolo.profili import carica, con_bordo, scrivi_dat
from ..calcolo.progetto import PROPOSTI, Progetto, esempio
from ..calcolo.rimedi import rimedia
from ..calcolo.serie import adatta_profili
from ..calcolo.struttura import analizza_struttura
from .ala import CHIAVI, DisegnoAla
from .foamcut import DialogoFoamCut
from .avvisi import Avvisi
from .fusoliera import Fusoliera
from .carichi import Carichi
from .confronto import Confronto
from .flap_interni import FlapInterni
from .galleria import Galleria
from .motore import Motore
from .prove import Prove
from .radio import Radio
from .taratura import Taratura
from .virata import Virata
from .servi import Servi
from .simulatore import Simulatore
from .stabilita import Stabilita
from .stallo import Stallo
from .stampo import DialogoStampo
from .stepcad import DialogoStep
from .ricalco import Ricalco
from .guida import Guida
from .lavoro import Avanzamento, Calcoli, Lavoro, aereo_di
from .struttura import Struttura
from .mobili import Mobili
from .moduli import Pannello
from .profilo import ALA, CODA, CambiaProfilo
from .pagine import Coda, OttimizzaAla, Pagina, Prestazioni, Profili, n, segmenti
from .icone import icona
from .tema import INCHIOSTRO
from .vista3d import Vista


class Finestra(QMainWindow):
    def __init__(self, progetto=None):
        super().__init__()
        self.p = progetto or esempio()
        self.percorso, self.modificato = None, False
        self.r, self.lavoro, self.ott, self.da_rifare = None, None, None, False
        self.storia, self.pos = [self.p.a_dict()], 0
        self.resize(1400, 880)
        self._menu()

        c = QWidget(objectName="fondo")
        self.setCentralWidget(c)
        l = QHBoxLayout(c)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(0)
        self.barra = QWidget(objectName="barra")
        self.barra.setAttribute(Qt.WA_StyledBackground)
        self.barra.setFixedWidth(88)
        l.addWidget(self.barra)
        fuori = QVBoxLayout()
        fuori.setSpacing(0)
        l.addLayout(fuori, 1)
        self.testata = self._testata()
        fuori.addWidget(self.testata)
        l = QHBoxLayout()
        l.setContentsMargins(0, 0, 12, 12)
        l.setSpacing(4)
        fuori.addLayout(l, 1)
        self.pan = Pannello()
        a = QScrollArea()
        a.setWidgetResizable(True)
        a.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        a.setFixedWidth(min(max(396, self.pan.minimumSizeHint().width() + 14), 460))      # in tedesco le etichette sono più lunghe
        a.setWidget(self.pan)
        self.lato = a
        l.addWidget(a)
        d = QVBoxLayout()
        d.setContentsMargins(8, 12, 0, 0)
        d.setSpacing(8)
        l.addLayout(d, 1)

        striscia = QWidget(objectName="sezione")
        striscia.setAttribute(Qt.WA_StyledBackground)
        k = QHBoxLayout(striscia)
        k.setContentsMargins(4, 9, 4, 9)
        k.setSpacing(0)
        self.kpi = {}
        for nome in (tr("Efficienza massima"), tr("Caduta minima"), tr("Stallo"), tr("Carico alare"), tr("Superficie alare"), tr("Baricentro"), tr("Rollio")):
            w = QWidget(objectName="cella" if self.kpi else "")
            w.setAttribute(Qt.WA_StyledBackground)
            v = QVBoxLayout(w)
            v.setContentsMargins(11, 0, 6, 0)
            v.setSpacing(0)
            e, val, sotto = QLabel(nome, objectName="nota"), QLabel("–", objectName="valore"), QLabel("", objectName="nota")
            for q in (e, val, sotto):
                v.addWidget(q)
            k.addWidget(w, 1)
            self.kpi[nome] = (e, val, sotto)
        d.addWidget(striscia)
        self.striscia, self.intera, self.era = striscia, None, None
        self.avv, self.rimediati = Avvisi(), []
        self.avv.risolvi.connect(self._rimedia)
        d.addWidget(self.avv)
        self.schede = QStackedWidget()
        self.vista, self.pre, self.pro, self.ala, self.cod, self.fus, self.stru, self.ser, self.dis = Vista(), Prestazioni(), Profili(), OttimizzaAla(), Coda(), Fusoliera(), Struttura(), Servi(), DisegnoAla()
        self.stb, self.con, self.vir, self.mot = Stabilita(), Confronto(), Virata(), Motore()
        self.car, self.rad, self.tar, self.prv = Carichi(), Radio(), Taratura(), Prove()
        self.sta, self.gal, self.sim, self.mob = Stallo(), Galleria(), Simulatore(), Mobili()
        self.fli = FlapInterni()
        self._navigazione()
        d.insertWidget(0, self.linguette)
        self.schede.currentChanged.connect(self._scheda)
        d.addWidget(self.schede, 1)
        self.bar = QWidget()
        b = QHBoxLayout(self.bar)
        b.setContentsMargins(0, 0, 0, 0)
        self.prog = QProgressBar()
        self.stop = QPushButton(tr("Interrompi"))
        self.stop.clicked.connect(self._ferma)
        b.addWidget(self.prog, 1)
        b.addWidget(self.stop)
        self.bar.hide()
        d.addWidget(self.bar)

        self.orologio = QTimer(self, singleShot=True, interval=90)
        self.orologio.timeout.connect(self.calcola)
        self.conti, self.anticipi, self.giri = Calcoli(self), Calcoli(self), Calcoli(self)
        self.conti.fallito.connect(self._errore)
        self.avanzamento = Avanzamento(self.schede)
        for q in self.findChildren(Calcoli):                          # quelli di tutte le schede; `anticipi` non dice nulla: nessuno lo aspetta
            self.avanzamento.segui(q, q.finito)
        self.quiete = QTimer(self, singleShot=True, interval=600)
        self.quiete.timeout.connect(self._anticipa)
        self.pan.cambiato.connect(self._cambiato)
        self.pan.categoria.connect(self._categoria)
        self.pro.usa.connect(self._usa_profilo)
        self.pro.usa_serie.connect(self._usa_serie)
        for w in (self.ser, self.fus, self.stru, self.dis, self.cod, self.stb, self.con, self.mot, self.tar, self.sim, self.fli, self.mob):
            w.cambiato.connect(self._campi)
        self.dis.intera.connect(lambda si: self.a_tutta(self.dis if si else None))
        self.con.riprendi.connect(self._riprendi)
        self.dis.importa.connect(lambda q: (self._imposta(q, nuovo=False), self._cambiato()))
        self.pan.pianta.connect(self._pianta)
        self.pan.profilo.connect(self._cambia_profilo)
        self.pro.scegli.connect(self._cambia_profilo)
        self.pan.guida.clicked.connect(lambda: self._guidato())
        self.pan.ricalca.clicked.connect(lambda: self._ricalca())
        self.ala.usa.connect(self._usa_ala)
        self.ala.usa_tutto.connect(self._usa_tutto)
        self.pro.avvia.connect(self._ottimizza)
        self.ala.avvia.connect(self._ottimizza)
        self.pan.mostra(self.p)
        self._titolo()
        c.setFocusPolicy(Qt.ClickFocus)                               # all'avvio nessun pulsante appare selezionato
        c.setFocus()
        self.calcola()

    def _testata(self):
        """Nome del progetto e comandi più usati; gli stessi comandi restano nei menu."""
        w = QWidget(objectName="testata")
        w.setAttribute(Qt.WA_StyledBackground)
        l = QHBoxLayout(w)
        l.setContentsMargins(14, 9, 14, 9)
        l.setSpacing(6)

        def strumento(nome, aiuto, f, **kw):
            b = QToolButton(**kw)
            b.setIcon(icona(nome, INCHIOSTRO))
            b.setIconSize(QSize(20, 20))
            b.setToolTip(tr(aiuto))
            b.setAccessibleName(tr(aiuto))
            b.clicked.connect(f)
            return b
        self.b_lato = strumento("pannello", tr("Mostra o nascondi le dimensioni"), self._mostra_lato, checkable=True, checked=True)
        self.t_nome, self.t_stato = QLabel(objectName="progetto"), QLabel(objectName="nota")
        self.t_nome.setTextFormat(Qt.PlainText)
        self.b_ann = strumento("annulla", tr("Annulla"), lambda: self._storia(-1))
        self.b_rip = strumento("ripeti", tr("Ripeti"), lambda: self._storia(1))
        self.b_avanti = QPushButton()
        self.b_avanti.clicked.connect(lambda: self.schede.setCurrentIndex(self._vicina(1)))
        salva, esporta = QPushButton(tr("Salva")), QPushButton(tr("Esporta"), objectName="menu")
        salva.clicked.connect(lambda: self._salva())
        esporta.setMenu(self.m_esporta)
        for q in (self.b_lato, self.t_nome, self.t_stato):
            l.addWidget(q)
        l.addStretch(1)
        for q in (self.b_avanti, self.b_ann, self.b_rip, salva, esporta):
            l.addWidget(q)
        self.comandi = (self.b_ann, self.b_rip, salva, esporta)
        return w

    def _navigazione(self):
        """Barra laterale con i gruppi; le schede del gruppo scelto stanno in fila sopra i risultati."""
        l = QVBoxLayout(self.barra)
        l.setContentsMargins(8, 8, 8, 8)
        l.setSpacing(4)
        # Le dimensioni a sinistra servono dove si disegna; nei gruppi con False partono nascoste, per lasciare spazio
        gruppi = ((tr("Modello"), "modello", tr("Il modello intero"), True, ((self.vista, tr("Vista 3D"), ""), (self.con, tr("Confronto"), tr("Confronto tra versioni")))),
                  (tr("Ala"), "ala", tr("Forma, profili e ottimizzazione"), True, ((self.dis, tr("Disegno"), tr("Disegno dell'ala")), (self.pro, tr("Profili"), tr("Scegli, combina e ottimizza i profili")),
                                                                           (self.ala, tr("Ottimizza"), tr("Ottimizza l'ala o tutto il modello")), (self.mob, tr("Parti mobili"), tr("Muovi flap, alettoni e timoni: spazio, cerniere ed effetto")))),
                  (tr("Corpo"), "fusoliera", tr("Il resto del modello"), True, ((self.fus, "Fusoliera", tr("Fusoliera, componenti e baricentro")), (self.cod, tr("Coda"), tr("Piani di coda")), (self.mot, "Motore", tr("Motore, elica e batteria")))),
                  (tr("Prestazioni"), "prestazioni", tr("Quanto rende in volo"), True, ((self.pre, tr("Polari"), tr("Efficienza e caduta")), (self.vir, tr("Virata"), tr("Termica e virate strette")))),
                  (tr("Analisi"), "galleria", tr("Come si comporta nell'aria"), False, ((self.sta, tr("Stallo"), tr("Analisi dello stallo")), (self.gal, tr("Galleria del vento"), tr("Filetti d'aria, vortici e forze")), (self.stb, tr("Stabilità"), tr("Stabilità e modi naturali")),
                                                                                     (self.fli, tr("Flap interni"), tr("Flap interni e butterfly delle tuttala")))),
                  (tr("Struttura"), "struttura", tr("Se l'ala regge"), False, ((self.stru, tr("Longherone"), tr("Longherone, baionetta e torsione")), (self.car, tr("Carichi"), tr("Diagramma di manovra")), (self.ser, "Servi", tr("Coppia dei servi")))),
                  (tr("Volo"), "simulatore", tr("Prova in volo, poi il modello vero"), False, ((self.sim, tr("Simulatore"), tr("Simulatore di volo")), (self.prv, tr("Prove di volo"), tr("Manovre automatiche con baricentri e carichi alari diversi")), (self.rad, tr("Radio"), tr("Regolazioni della radio")), (self.tar, tr("Taratura"), tr("Taratura con misure vere")))))
        self.voci, self.righe, self.gruppo, self.ultima, self.lato_si = [], [], [], [], [g[3] for g in gruppi]
        self.nomi, self.azioni, self.nascoste = [], [], set()         # di tutte le schede, in ordine; numeri di quelle che al modello non servono
        self.linguette = QStackedWidget()
        self.linguette.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        for g, (testo, disegno, scopo, _, schede) in enumerate(gruppi):
            b = QToolButton(text=testo, checkable=True, autoExclusive=True)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIcon(icona(disegno, "#a9bfd2", "#ffffff"))
            b.setIconSize(QSize(22, 22))
            b.setFixedWidth(76)
            b.setMinimumHeight(44)
            b.setMaximumHeight(58)
            b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
            tasto = QKeySequence(tr("Ctrl+{}", g + 1))
            b.setProperty("aiuto", (scopo, tasto.toString(QKeySequence.NativeText)))
            b.setAccessibleName(tr(testo))
            b.clicked.connect(lambda _, g=g: self._apri_gruppo(g))
            l.addWidget(b, 100)
            self.voci.append(b)
            primo = self.schede.count()
            self.ultima.append(primo)
            menu = self.m_schede.addMenu(tr(testo))
            nomi = []
            for w, nome, esteso in schede:
                i = self.schede.addWidget(Pagina(w))
                self.gruppo.append(g)
                nomi.append(nome)
                self.azioni.append(menu.addAction(esteso or nome, lambda i=i: self.schede.setCurrentIndex(i)))
            self.nomi += nomi
            fila, bb = segmenti(nomi, lambda k, a=primo: self.schede.setCurrentIndex(a + k))
            for q, (_, _, esteso) in zip(bb, schede):
                q.setToolTip(tr(esteso))
            riga = QWidget()
            k = QHBoxLayout(riga)
            k.setContentsMargins(0, 0, 0, 0)
            k.addWidget(fila)
            k.addStretch(1)
            self.linguette.addWidget(riga)
            self.righe.append((primo, bb))
            QShortcut(tasto, self, lambda g=g: self._apri_gruppo(g))
        self.linguette.setFixedHeight(self.linguette.sizeHint().height())
        l.addStretch(1)
        self.voci[0].setChecked(True)
        for testo, tasti, verso in ((tr("Scheda precedente"), "Ctrl+Alt+Left", -1), (tr("Scheda successiva"), "Ctrl+Alt+Right", 1)):
            a = QAction(tr(testo), self)
            a.setShortcut(QKeySequence(tasti))
            a.triggered.connect(lambda *_, v=verso: self.schede.setCurrentIndex(self._vicina(v)))
            self.m_schede.addAction(tr(a))
        self.schede.currentChanged.connect(self._segna_scheda)
        self._schede_utili(False)
        self._segna_scheda(0)

    def _vicina(self, verso):
        """Numero della scheda visibile successiva (1) o precedente (-1); dopo l'ultima si ricomincia."""
        i = self.schede.currentIndex()
        while (i := (i + verso) % self.schede.count()) in self.nascoste:
            pass
        return i

    def _schede_utili(self, senza_coda):
        """Toglie da linguette, menu e «Avanti» le schede che a questo modello non servono: Flap interni è solo per i modelli senza coda."""
        self.nascoste = set() if senza_coda else {next(i for i in range(self.schede.count()) if self.schede.widget(i).widget() is self.fli)}
        for g, (primo, bb) in enumerate(self.righe):
            for k, b in enumerate(bb):
                b.setVisible(primo + k not in self.nascoste)
                self.azioni[primo + k].setVisible(primo + k not in self.nascoste)
            if self.ultima[g] in self.nascoste:
                self.ultima[g] = primo
            scopo, tasto = self.voci[g].property("aiuto")
            self.voci[g].setToolTip(f"{scopo}: {', '.join(b.text() for k, b in enumerate(bb) if primo + k not in self.nascoste)}  {tasto}")
        i = self.schede.currentIndex()
        if i in self.nascoste:                                        # era aperta: si resta nello stesso gruppo
            self.schede.setCurrentIndex(self.righe[self.gruppo[i]][0])
        else:
            self._segna_avanti(i)

    def _apri_gruppo(self, g):
        self.schede.setCurrentIndex(self.ultima[g])
        self.voci[g].setChecked(True)

    def _segna_scheda(self, i):
        g = self.gruppo[i]
        self.a_tutta(None)
        self.ultima[g] = i
        self.voci[g].setChecked(True)
        self.linguette.setCurrentIndex(g)
        primo, bb = self.righe[g]
        bb[i - primo].setChecked(True)
        self._segna_avanti(i)
        self.b_lato.setChecked(self.lato_si[g])
        self.lato.setVisible(self.lato_si[g])

    def _segna_avanti(self, i):
        """«Avanti» segue il filo del lavoro: la scheda dopo, o il gruppo dopo quando questo è finito."""
        dopo = next((k for k in range(i + 1, len(self.nomi)) if k not in self.nascoste), None)
        ultima = dopo is None
        self.b_avanti.setVisible(not ultima)
        if not ultima:
            g = self.gruppo[dopo]
            nome = self.nomi[dopo] if g == self.gruppo[i] else self.voci[g].text()
            self.b_avanti.setText(tr("Avanti: {}  ›", nome))
            self.b_avanti.setToolTip(tr("Apre la scheda successiva") if g == self.gruppo[i] else tr("Passa al gruppo successivo"))

    def vai(self, w):
        """Apre la scheda che contiene w."""
        self.schede.setCurrentIndex(next(i for i in range(self.schede.count()) if self.schede.widget(i).widget() is w))

    def a_tutta(self, w):
        """Dà tutta la finestra, ingrandita, al disegno della scheda w; None = torna come prima."""
        if w is self.intera:
            return
        prima, self.intera = self.intera, w
        for q in (self.barra, self.testata, self.striscia, self.linguette):
            q.setVisible(w is None)
        self.lato.setVisible(w is None and self.lato_si[self.gruppo[self.schede.currentIndex()]])
        self.avv.setVisible(w is None and self.avv.pieno)
        (w or prima).a_tutta(w is not None)
        if w is not None:
            self.era = self.windowState()
            if not self.era & (Qt.WindowMaximized | Qt.WindowFullScreen):
                self.showMaximized()
        elif self.windowState() & Qt.WindowMaximized and not self.era & Qt.WindowMaximized:
            self.showNormal()

    def _mostra_lato(self, si):
        """La scelta di vedere le dimensioni vale per il gruppo aperto."""
        self.lato_si[self.gruppo[self.schede.currentIndex()]] = si
        self.lato.setVisible(si)

    # ------------------------------------------------------------ menu e file
    def _menu(self):
        m = self.menuBar().addMenu(tr("File"))
        a = QAction(tr("Nuovo modello guidato…"), self)
        a.setShortcut(QKeySequence.New)
        a.triggered.connect(lambda *_: self._guidato())
        m.addAction(tr(a))
        a = QAction(tr("Nuovo modello da foto o disegno…"), self)
        a.setShortcut("Ctrl+Shift+N")
        a.triggered.connect(lambda *_: self._ricalca())
        m.addAction(tr(a))
        nuovo = m.addMenu(tr("Nuovo da esempio"))
        for c in PROPOSTI:
            nuovo.addAction(tr(c), lambda c=c: self._nuovo(c))

        def voce(menu, t, f, k=None):
            a = QAction(tr(t), self)
            a.triggered.connect(lambda *_: f())
            if k:
                a.setShortcut(k)
            menu.addAction(a)
            return a
        voce(m, tr("Apri…"), self._apri, QKeySequence.Open)
        voce(m, tr("Salva"), self._salva, QKeySequence.Save)
        voce(m, tr("Salva con nome…"), self._salva_come, QKeySequence.SaveAs)
        e = self.m_esporta = self.menuBar().addMenu(tr("Esporta"))
        voce(e, tr("Modello in STEP (CAD)…"), self._step)
        voce(e, tr("Stampi di ala e coda in STEP…"), self._stampo)
        voce(e, tr("Plug di ala e coda in STEP…"), lambda: self._stampo(True))
        voce(e, tr("Parti piene in STL…"), lambda: self._cartella("STL", lambda r, d: [f.name for f in X.esporta_stl(r, d)]))
        voce(e, tr("Sezioni dell'ala in DXF 1:1…"), lambda: self._file("sezioni_ala.dxf", X.esporta_dxf_centine))
        voce(e, tr("Pianta in DXF 1:1…"), lambda: self._file("pianta.dxf", X.esporta_dxf_pianta))
        voce(e, tr("Profili in .dat (anche per XFLR5)…"), lambda: self._cartella("profili", self._dat))
        voce(e, tr("Progetto per AI Foam Cut…"), self._foamcut)
        voce(e, tr("Polari in CSV…"), lambda: self._file("polari.csv", X.esporta_csv))
        m = self.menuBar().addMenu(tr("Modifica"))
        voce(m, tr("Annulla"), lambda: self._storia(-1), QKeySequence.Undo)
        voce(m, tr("Ripeti"), lambda: self._storia(1), QKeySequence.Redo)
        m.addSeparator()
        voce(m, tr("Cambia profilo…"), self._cambia_profilo, "Ctrl+P")
        voce(m, tr("Riscala il modello…"), self._riscala)
        self.m_schede = self.menuBar().addMenu(tr("Schede"))
        self.m_lingua = self.menuBar().addMenu(tr("Lingua"))
        gruppo = QActionGroup(self)
        for k, nome in lingua.LINGUE.items():
            a = self.m_lingua.addAction(nome, lambda k=k: self._lingua(k))
            a.setCheckable(True)
            a.setChecked(k == lingua.codice)
            gruppo.addAction(a)
        m = self.menuBar().addMenu(tr("Aiuto"))
        voce(m, tr("Manuale"), self._manuale, QKeySequence.HelpContents)
        voce(m, tr("Informazioni su Plane Designer"), self._informazioni).setMenuRole(QAction.AboutRole)

    def _lingua(self, k):
        try:
            lingua.ricorda(k)
        except OSError as e:
            QMessageBox.warning(self, tr("Lingua"), tr("Non riesco a scrivere {}: {}", "preferenze.json", e))
            return
        QMessageBox.information(self, tr("Lingua"), tr("La lingua cambia al prossimo avvio del programma."))

    def _informazioni(self):
        q = QMessageBox(self)
        q.setWindowTitle(tr("Informazioni su Plane Designer"))
        q.setIconPixmap(self.windowIcon().pixmap(96, 96))
        q.setTextFormat(Qt.RichText)
        q.setText(f"<h3>Plane Designer {__version__}</h3><p>{licenza.COPYRIGHT} · GNU GPL 3.0</p>")
        q.setInformativeText(licenza.condizioni(lingua.codice))
        q.exec()

    def _manuale(self):
        f = Path(__file__).resolve().parents[2] / "manuale" / f"Plane-Designer-{lingua.codice}.pdf"
        if f.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(f)))
        else:
            QMessageBox.information(self, tr("Manuale"), tr("Non trovo il manuale: {}", f"manuale/{f.name}"))

    def _titolo(self):
        self.setWindowTitle(tr("{}{} — Plane Designer", self.p.nome, ' •' if self.modificato else ''))
        self.t_nome.setText(self.p.nome)
        self.t_stato.setText(tr("Modifiche non salvate") if self.modificato else tr(Path(self.percorso).name) if self.percorso else "")
        self.b_ann.setEnabled(self.pos > 0)
        self.b_rip.setEnabled(self.pos < len(self.storia) - 1)

    def _imposta(self, p, percorso=None, nuovo=True):
        self.p = p
        if nuovo:
            self.percorso, self.modificato = percorso, False
            self.storia, self.pos = [p.a_dict()], 0
        self.pan.mostra(p)
        self._titolo()
        self.calcola()

    def _conferma(self):
        if not self.modificato:
            return True
        b = QMessageBox(QMessageBox.Question, tr("Modifiche non salvate"), tr("Vuoi salvare «{}» prima di continuare?", self.p.nome), parent=self)
        s, x, _ = (b.addButton(tr("Salva"), QMessageBox.AcceptRole), b.addButton(tr("Non salvare"), QMessageBox.DestructiveRole), b.addButton(tr("Annulla la finestra"), QMessageBox.RejectRole))
        b.exec()
        return self._salva() if b.clickedButton() is s else b.clickedButton() is x

    def closeEvent(self, e):
        if not self._conferma():
            return e.ignore()
        for w in (self.ott, self.lavoro):
            if w and w.isRunning():
                w.ferma = True
                w.wait(5000)
        Calcoli.ferma_tutte()
        e.accept()

    def _nuovo(self, c):
        if self._conferma():
            self._imposta(esempio(c))
            if c == "Aliante veloce / pendio":                        # pianta ellittica: con un solo profilo stallerebbe dalla punta
                self._ottimizza(lambda av, p=self.p.copia(): adatta_profili(p, av), self._serie_iniziale)

    def _serie_iniziale(self, o):
        self._usa_serie(o.progetto)
        self.modificato = False                                       # è ancora il modello di partenza, non una modifica dell'utente
        self._titolo()

    def _ricalca(self):
        self._guidato(lambda: Ricalco(self, self.p))

    def _guidato(self, finestra=None):
        if self._conferma():
            d = finestra() if finestra else Guida(self)
            if d.exec() and d.progetto:
                self._imposta(d.progetto)
                self.modificato = True                                # non è ancora salvato da nessuna parte
                self._titolo()

    def _apri(self):
        if not self._conferma():
            return
        f, _ = QFileDialog.getOpenFileName(self, tr("Apri progetto"), "", tr("Progetto (*.json)"))
        if f:
            try:
                self._imposta(Progetto.apri(f), f)
            except Exception as e:
                QMessageBox.warning(self, tr("File non aperto"), tr("Questo file non è un progetto leggibile: {}", e))

    def _salva(self):
        if not self.percorso:
            return self._salva_come()
        self.p.salva(self.percorso)
        self.modificato = False
        self._titolo()
        return True

    def _salva_come(self):
        f, _ = QFileDialog.getSaveFileName(self, tr("Salva progetto"), f"{self.p.nome}.json", tr("Progetto (*.json)"))
        if not f:
            return False
        self.percorso = f
        return self._salva()

    def _pronto(self):
        if self.r is None or self.orologio.isActive() or (self.lavoro and self.lavoro.isRunning()):
            QMessageBox.information(self, tr("Calcolo in corso"), tr("Aspetta che il calcolo finisca, poi riprova."))
            return False
        return True

    def _file(self, nome, f):
        if self._pronto():
            q, _ = QFileDialog.getSaveFileName(self, tr("Esporta"), nome)
            if q:
                f(self.r, q)
                self.statusBar().showMessage(tr("Salvato {}", Path(q).name), 6000)

    def _cartella(self, titolo, f):
        if self._pronto():
            d = QFileDialog.getExistingDirectory(self, tr("Cartella per {}", titolo))
            if d:
                self.statusBar().showMessage(tr("Salvati {} file", len(f(self.r, d))), 6000)

    def _step(self):
        if self._pronto() and DialogoStep(self, self.p, self.r).exec():
            self.statusBar().showMessage(tr("File STEP salvato"), 6000)

    def _stampo(self, plug=False):
        if self._pronto() and DialogoStampo(self, self.p, self.r, plug).exec():
            self._cambiato()
            self.statusBar().showMessage(tr("Plug salvati") if plug else tr("Stampi salvati"), 6000)

    def _foamcut(self):
        if self._pronto() and DialogoFoamCut(self, self.p, self.r).exec():
            self._cambiato()


    def _dat(self, r, d):
        p = r.p0
        P = [carica(s.profilo, p.profili_personali) for s in p.sezioni]
        # Con il bordo d'uscita scelto in mm il profilo dipende dalla corda: un file per ogni sezione
        out = {f"{q.nome}-sez{i + 1}": con_bordo(q, p.bordo_ala, s.corda) for i, (q, s) in enumerate(zip(P, p.sezioni))} if p.bordo_ala else {q.nome: q for q in P}
        if p.bordo_coda:
            out |= {f"{r.m.coda_base.nome}-{f.nome.lower().replace(' ', '_')}-{dove}": r.m.profilo_coda(1000 * float(f.q.corda(u))) for f in r.m.t.sup for dove, u in (("radice", 0.0), ("punta", 1.0))}
        else:
            out[r.m.coda_base.nome] = r.m.coda_base
        for k, q in out.items():
            scrivi_dat(Path(d) / f"{k}.dat", k, q.coordinate)
        return list(out)

    # ------------------------------------------------------------ modifiche
    def _cambiato(self):
        self.modificato = True
        if segui_coda(self.p, Progetto.da_dict(self.storia[self.pos])):
            self.pan.mostra_fusoliera()
        d = self.p.copia().a_dict()
        if d != self.storia[self.pos]:
            self.storia = self.storia[:self.pos + 1][-60:] + [d]
            self.pos = len(self.storia) - 1
        self._titolo()
        self.quiete.stop()
        self.orologio.start()

    def _storia(self, verso):
        k = self.pos + verso
        if 0 <= k < len(self.storia):
            self.pos = k
            self.modificato = True
            self._imposta(Progetto.da_dict(self.storia[k]).copia(), nuovo=False)

    def _categoria(self, c):
        self.p.applica_categoria(c)
        self.pan.mostra(self.p)
        self._cambiato()

    def _riprendi(self, dati):
        """Torna a una versione della scheda Confronto; quella attuale resta tra i passi da annullare."""
        q = Progetto.da_dict(dati)
        q.versioni = self.p.versioni
        self._imposta(q, nuovo=False)
        self._cambiato()

    def _usa_profilo(self, prof, sezioni):
        try:
            libreria = np.array_equal(carica(prof.nome).coordinate, prof.coordinate)
        except Exception:
            libreria = False
        if not libreria:                                              # quelli di libreria bastano per nome
            self.p.profili_personali[prof.nome] = prof.coordinate.tolist()
        for i in sezioni or []:
            self.p.sezioni[i].profilo = prof.nome
        self.pan.mostra(self.p)
        self._cambiato()

    def _cambia_profilo(self, dove=ALA):
        if self.r is None or self.p.verifica() or len(self.r.p0.sezioni) != len(self.p.sezioni):
            self.statusBar().showMessage(tr("Aspetta la fine del calcolo, o correggi prima le misure segnalate"), 6000)
            return
        d = CambiaProfilo(self, self.p, self.r, dove)
        if not d.exec() or d.scelto is None:
            self.p.profili_personali.update(d.importati)              # un file importato resta a disposizione
            return
        self.p.profili_personali.update(d.importati)
        if d.dove == CODA:
            self.p.profilo_coda = d.scelto
        else:
            for i in range(len(self.p.sezioni)) if d.dove == ALA else [d.dove]:
                self.p.sezioni[i].profilo = d.scelto
        self.pan.mostra(self.p)
        self._cambiato()
        chi = tr("i piani di coda usano") if d.dove == CODA else tr("tutta l'ala usa") if d.dove == ALA else tr("la sezione {} usa", d.dove + 1)
        self.statusBar().showMessage(tr("Ora {} {}. Con Annulla torni al profilo di prima", chi, d.scelto), 9000)
        if d.da_adattare:
            self._ottimizza(lambda av, p=self.p.copia(): adatta_profili(p, av), lambda o: self._usa_serie(o.progetto))

    def _usa_tutto(self, q):
        """Aliante ottimizzato per una missione; quello di prima resta tra i passi da annullare."""
        self._imposta(q.copia(), nuovo=False)
        self._cambiato()

    def _riscala(self):
        """Tutta la geometria in proporzione alla nuova apertura."""
        if self.r is None or self.r.p0.verifica():
            return
        b = self.p.apertura
        nuova, ok = QInputDialog.getDouble(self, tr("Riscala il modello"), tr("Apertura alare [mm], ora {}.\nAla, coda e fusoliera cambiano in proporzione; componenti, longherone e motore restano gli stessi.", format(b, ".0f")), b, 200, 10000, 0)
        if not ok or abs(nuova - b) < 0.5:
            return
        try:
            q = riscala(self.r, nuova / b)
        except ValueError as e:
            QMessageBox.warning(self, tr("Riscala il modello"), str(e))
            return
        self._usa_tutto(q)
        self.statusBar().showMessage(tr("Modello riscalato a {} mm. Ora controlla componenti, longherone e motore", n(nuova, 0)), 9000)

    def _usa_serie(self, q):
        """Profili adattati lungo l'apertura: cambiano solo le sezioni e i profili del progetto."""
        self.p.sezioni, self.p.profili_personali = q.copia().sezioni, dict(q.profili_personali)
        self.pan.mostra(self.p)
        self._cambiato()

    def _rimedia(self, quale):
        """Pulsante «Risolvi» di un avviso: se ci riesce cambia il progetto, e «Annulla» torna indietro."""
        self._ottimizza(lambda av, p=self.p.copia(): rimedia(p, quale, av), self._rimediato, tr("Correzione non riuscita"))

    def _rimediato(self, o):
        for k, v in vars(o.progetto.copia()).items():
            if v != getattr(self.p, k):
                setattr(self.p, k, v)
        self.pan.mostra(self.p)
        self.rimediati = [*self.rimediati[-9:], (self.p.copia().a_dict(), o.testo)]
        self._cambiato()

    def _campi(self, valori):
        """Modifiche fatte nelle schede."""
        prima = self.p.copia() if set(CHIAVI) & set(valori) else None
        for k, v in valori.items():
            setattr(self.p, k, v)
        if set(CHIAVI) & set(valori):
            aggiorna(self.p)
            coda_come_ala(self.p, prima)
        if {*CHIAVI, *self.pan.campi, "flap_interni", "massa", "rivestimento", "ms", "cg", "motore", "spinta", "elica_passo", "elica_giri", "ventola_d", "resistenza_extra"} & set(valori):
            self.pan.mostra(self.p)
        self._cambiato()

    def _pianta(self, i):
        if self.r is not None:
            self.dis.r, self.dis.p = self.r, self.p.copia()
            self.dis._tipo(i)

    def _usa_ala(self, q):
        for k in (*CHIAVI, "massa", "x_ala"):
            setattr(self.p, k, getattr(q, k))
        self.pan.mostra(self.p)
        self._cambiato()

    # ------------------------------------------------------------ calcolo
    def calcola(self):
        if self.lavoro and self.lavoro.isRunning():
            self.da_rifare = True
            return
        p = self.p.copia()
        self.lavoro = Lavoro(lambda av: analizza(p, avanza=av), True)
        self.avanzamento.segui(self.lavoro, self.lavoro.finished)
        self.lavoro.fatto.connect(self._risultati)
        self.lavoro.fallito.connect(self._errore)
        self.lavoro.finished.connect(self._ancora)
        self.lavoro.start()

    def _ancora(self):
        if self.da_rifare:
            self.da_rifare = False
            self.calcola()

    def _errore(self, t):
        self.avv.mostra([t] if t else [], "errore", segno="")
        self.avv.setVisible(bool(t))                                  # un errore si vede anche a finestra intera

    def _risultati(self, r):
        self.r = r
        p, w, e = r.m.p, r.m.w, r.extra
        k = lambda nome, v, s, titolo=None: (self.kpi[nome][0].setText(titolo or nome), self.kpi[nome][1].setText(tr(v)), self.kpi[nome][2].setText(tr(s)))
        k(tr("Efficienza massima"), n(r.LD_max), tr("a {} m/s", n(r.V_eff)))
        if p.motore and p.categoria != "Motoaliante":
            k(tr("Caduta minima"), f"{n(e['Vmax'])} m/s" if "Vmax" in e else "–", tr("salita {} m/s", n(e['salita'])), tr("Velocità massima"))
        else:
            k(tr("Caduta minima"), f"{n(r.caduta_min, 2)} m/s", tr("a {} m/s", n(r.V_min)))
        k(tr("Stallo"), f"{n(r.Vs)} m/s", tr("CLmax {}", n(r.CLmax, 2)))
        k(tr("Carico alare"), tr("{} g/dm²", n(e['carico'])), f"{n(p.massa, 0)} g")
        k(tr("Superficie alare"), tr("{} dm²", n(100 * w.S)), tr("AR {}, CMA {}", n(w.AR), n(1000 * w.cma, 0)))
        k(tr("Baricentro"), tr("{} mm", n(1000 * r.m.cg, 0)), tr("margine {}%", n(100 * r.m.ms)))
        if e["rollio"]:                                               # il valore vero vuole il modello a strisce: arriva da `_anticipa`
            k(tr("Rollio"), "…", tr("a {} m/s", n(e['V_rollio'])))
        else:
            k(tr("Rollio"), "—", tr("si vira di direzionale"))
        d = r.p0.a_dict()
        fatto = next((t for q, t in reversed(self.rimediati) if q == d), "")      # solo finché il progetto è quello corretto
        self.avv.mostra(r.avvisi, "avviso" if r.avvisi else "fatto", fatto)
        self.avv.setVisible(self.avv.pieno and not self.intera)
        self.vecchie = {self.vista, self.pre, self.pro, self.cod, self.ser, self.ala, self.fus, self.stru, self.dis, self.stb, self.sta, self.gal, self.sim, self.mob, self.con, self.vir, self.mot, self.car, self.rad, self.tar, self.prv, self.fli}
        self._schede_utili(p.senza_coda)
        self._scheda()
        self.quiete.start()

    def _scheda(self, *_):
        """Aggiorna solo la scheda visibile; le altre si aggiornano quando le apri."""
        w, r = self.schede.currentWidget().widget(), self.r
        if r is None or w not in getattr(self, "vecchie", ()):
            return
        prima = getattr(w, "prima", None)                             # i conti lunghi della scheda: lasciano il risultato in `r`
        if prima is None:
            self._mostra_scheda((r, w))
        else:
            self.conti.chiedi(lambda av: (prima(r, av), (r, w))[1], self._mostra_scheda, True)

    def _mostra_scheda(self, q):
        r, w = q
        if r is self.r and w is self.schede.currentWidget().widget() and w in self.vecchie:
            self.vecchie.discard(w)
            w.mostra(r)

    def _anticipa(self):
        """Quando l'utente si ferma prepara i conti che servono a più schede, così si aprono subito."""
        r = self.r
        if r is not None and r.extra["rollio"]:
            self.giri.chiedi(lambda: (r, rollio_pieno(r, aereo_di(r))), self._mostra_rollio)
        if r is not None and not (self.lavoro and self.lavoro.isRunning()) and not (self.ott and self.ott.isRunning()):
            self.anticipi.chiedi(lambda: (aereo_di(r), analizza_struttura(r)) and None, lambda _: None)

    def _mostra_rollio(self, q):
        if q[0] is self.r:                                            # intanto il progetto può essere cambiato
            self.kpi[tr("Rollio")][1].setText(f"{n(q[1], 0)}°/s")

    def _ottimizza(self, f, fatto, titolo="Ottimizzazione"):
        if self.ott and self.ott.isRunning():
            return
        self.ott = Lavoro(f, True)
        self.prog.setRange(0, 100)
        self.prog.setValue(0)
        self.prog.setFormat(tr("0% · Preparo"))
        self.bar.show()
        self._blocca(True)
        self.ott.passo.connect(lambda q, t: (self.prog.setValue(int(100 * q)), self.prog.setFormat(f"{int(100 * q)}% · {t}")))
        self.ott.fatto.connect(fatto)
        self.ott.fallito.connect(lambda t: QMessageBox.information(self, tr(titolo), t) if t else None)
        self.ott.finished.connect(lambda: (self.bar.hide(), self._blocca(False)))
        self.ott.start()

    def _blocca(self, si):
        self.pan.setEnabled(not si)
        self.avv.setEnabled(not si)
        self.pro.vai.setEnabled(not si)
        self.pro.b_tutti.setEnabled(not si)
        self.pro.b_serie.setEnabled(not si and self.pro.serie_possibile())
        self.ala.vai.setEnabled(not si)
        self.ala.b_mis.setEnabled(not si)
        self.menuBar().setEnabled(not si)
        for b in self.comandi:
            b.setEnabled(not si)
        if not si:
            self._titolo()

    def _ferma(self):
        if self.ott:
            self.ott.ferma = True

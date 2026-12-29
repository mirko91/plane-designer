"""Creazione guidata: tipo, misure, profilo consigliato, costruzione, riepilogo."""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QScrollArea,
                               QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..lingua import maiuscola, minuscola, tr
from ..calcolo.avanzamento import tratto
from ..calcolo.consiglia import TIPICI, _superficie, cerca_libreria, consiglia, crea, lunghezza_tipica, stima_misure
from ..calcolo.pianta import CURVE, ELLITTICHE, forme_coda
from ..calcolo.profili import carica
from ..calcolo.prestazioni import G0, analizza, atmosfera, tratto_flap
from ..calcolo.masse import bilancio
from ..calcolo.motore import VENTOLE
from ..calcolo.missione import MINIMO, consueta, missioni, resistenza, rollio, salita
from ..calcolo.serie import adatta, riserva_punta
from ..calcolo.progetto import CARRELLI, COSTRUZIONI, DERIVE, PIANTE_CODA, PROPOSTI, TIPI_CODA, esempio
from .lavoro import Lavoro
from .mobili import confronto_mobili
from .moduli import Numero, Scelta, casella_profilo
from .pagine import Tabella, n, pianta
from .tema import ACCENTO, INCHIOSTRO, SCELTA, SERIE, TENUE, Grafico

TESTI = {
    "Aliante da termica": tr("Volo lento in termica, da 1,5 a 4 m. Poca massa, diedro generoso."),
    "Aliante RES": tr("Classe da 2 m in legno: direzionale, elevatore e aerofreni, senza alettoni. Leggero, molto diedro."),
    "Aliante veloce / pendio": tr("F3F, F3B, pendio e traino. Pianta ellittica e coda a V di partenza."),
    "Motoaliante": tr("Aliante con motore elettrico ed elica ripiegabile."),
    "Acrobatico": tr("Profilo simmetrico, superfici mobili grandi, molta spinta."),
    "Trainer / divertimento": tr("Ala alta, stallo dolce, volo rilassato."),
    "Warbird": tr("Caccia a elica: ala bassa rastremata, flap, carrello retrattile. Carico alare alto, atterra veloce."),
    "Jet EDF": tr("Ventola intubata, freccia, flap per decollo e atterraggio. Veloce, carico alare alto."),
    "Tuttala dritta": tr("Senza coda e senza freccia: profilo autostabile, naso lungo, deriva fissa. Da pendio."),
    "Tuttala": tr("Senza coda, ala a freccia con elevoni."),
}
USI = {"Volo tranquillo": 0.7, "Normale": 1.0, "Spinto: verricello, picchiate, acrobazia dura": 1.6}
SOLO_PROFILI, NIENTE = "Solo i profili lungo l'ala", "Niente, modello tipico"
PASSI = ["Tipo di modello", "Misure", "Profilo alare", "Struttura e carichi", "Riepilogo"]



def confronto_missione(o, verso="modello tipico → il tuo"):
    """Una frase con i numeri prima e dopo l'ottimizzazione."""
    a, d, k, p, q = o.prima, o.dopo, o.criterio, o.prima.p0, o.progetto
    motore, veleggia = salita(a) is not None, not p.sportivo
    voci = [(tr("stallo"), f"{n(a.Vs)} → {n(d.Vs)} m/s"), (tr("efficienza"), f"{n(a.LD_max)} → {n(d.LD_max)}")]
    if veleggia or not motore:
        voci.append((tr("caduta minima"), f"{n(a.caduta_min, 2)} → {n(d.caduta_min, 2)} m/s"))
    else:
        voci.append((tr("salita"), f"{n(salita(a))} → {n(salita(d))} m/s"))
    if p.sportivo:
        voci.append((tr("rollio a {} m/s", n(k.V, 0)), f"{n(rollio(a) * k.V, 0)} → {n(rollio(d) * k.V, 0)} °/s"))
    voci += [(tr("resistenza a {} m/s", n(k.V, 0)), f"{n(resistenza(a, k.V), 2)} → {n(resistenza(d, k.V), 2)} N")]
    if k.n > 1:
        voci.append((tr("in virata a {} g", n(k.n, 0)), f"{n(resistenza(a, k.Vt, k.n), 1)} → {n(resistenza(d, k.Vt, k.n), 1)} N"))
    voci += [(tr("riserva allo stallo in punta"), f"{n(100 * riserva_punta(a), 0)} → {n(100 * riserva_punta(d), 0)}%"), (tr("superficie"), tr("{} → {} dm²", n(100 * a.m.w.S), n(100 * d.m.w.S))),
             (tr("margine statico"), f"{n(p.ms)} → {n(q.ms)}%"),
             ]
    if q.massa != p.massa:
        voci.append((tr("massa"), f"{n(p.massa, 0)} → {n(q.massa, 0)} g"))
    if adatta(p) and not p.senza_alettoni:
        voci.append((tr("flap termica / veloce"), f"{n(p.flap_termica, 0)}° / {n(p.flap_veloce, 0)}° → {n(q.flap_termica, 0)}° / {n(q.flap_veloce, 0)}°"))
    elif (x := [s[-1].svergolo - s[0].svergolo for s in (p.sezioni, q.sezioni)])[0] != x[1]:
        voci.append((tr("svergolo in punta"), f"{n(x[0])}° → {n(x[1])}°"))
    if p.flap_atterraggio and p.flap_termica != q.flap_termica:
        voci.append((tr("flap in volo lento"), f"{n(p.flap_termica, 0)}° → {n(q.flap_termica, 0)}°"))
    voci.append((tr("volume della deriva"), f"{n(p.vvt, 3)} → {n(q.vvt, 3)}") if p.senza_coda else (tr("volume di canard") if p.config == "Canard" else tr("volume di coda"), f"{n(p.vht, 2)} → {n(q.vht, 2)}"))
    za, zd = (bilancio(r).zavorra for r in (a, d))
    if max(abs(za), abs(zd)) >= 5:
        voci.append((tr("zavorra"), f"{n(za, 0)} → {n(zd, 0)} g"))
    if o.costo > MINIMO:
        return tr("<b>Ottimizzato per: {}</b>. Il modello di partenza è già vicino al meglio per questa missione: resta com'è, il guadagno sarebbe sotto lo 0,5%.", o.missione)
    return tr("<b>Ottimizzato per: {}</b> ({})<br>", o.missione, verso) + " &nbsp;·&nbsp; ".join(f"{t} <b>{v}</b>" for t, v in voci)


class Guida(QDialog):
    def __init__(self, padre=None):
        super().__init__(padre)
        self.setWindowTitle(tr("Nuovo modello guidato"))
        self.resize(980, 770)
        self.progetto, self.lista, self.scelto, self._chiave = None, [], 0, None
        self.lavoro, self.extra = None, []
        l = QVBoxLayout(self)
        self.testa = QLabel()
        self.testa.setTextFormat(Qt.RichText)
        l.addWidget(self.testa)
        self.pagine = QStackedWidget()
        l.addWidget(self.pagine, 1)
        for f in (self._p_tipo, self._p_misure, self._p_profilo, self._p_costruzione, self._p_fine):
            self.pagine.addWidget(f())
        r = QHBoxLayout()
        a = QPushButton(tr("Annulla la finestra"))
        a.clicked.connect(self.reject)
        self.ind, self.av = QPushButton(tr("Indietro")), QPushButton(tr("Avanti"), objectName="primario")
        self.ind.clicked.connect(lambda: self._vai(self.pagine.currentIndex() - 1))
        self.av.clicked.connect(self._avanti)
        self.av.setDefault(True)
        self.t_passo = QLabel(objectName="nota")
        r.addWidget(a)
        r.addStretch(1)
        r.addWidget(self.t_passo)
        r.addWidget(self.ind)
        r.addWidget(self.av)
        l.addLayout(r)
        self._categoria()
        self._vai(0)

    # ------------------------------------------------------------ pagine
    def _foglio(self):
        w = QWidget(objectName="sezione")
        w.setAttribute(Qt.WA_StyledBackground)
        l = QVBoxLayout(w)
        l.setContentsMargins(18, 14, 18, 14)
        l.setSpacing(10)
        return w, l

    @staticmethod
    def _griglia(l, righe):
        g = QGridLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(8)
        for i, (t, c, a) in enumerate(righe):
            e = QLabel(tr(t))
            c.setFixedWidth(290)
            g.addWidget(e, i, 0)
            g.addWidget(c, i, 1)
            q = a if isinstance(a, QLabel) else QLabel(tr(a), objectName="nota", wordWrap=True)
            g.addWidget(q, i, 2)
            c.etichetta, c.aiuto = e, q
        g.setColumnStretch(2, 1)
        l.addLayout(g)

    def _p_tipo(self):
        w, l = self._foglio()
        l.addWidget(QLabel(tr("Che modello vuoi progettare?"), objectName="titolo"))
        self.cat = QListWidget()
        self.cat.setStyleSheet(f"QListWidget{{border:none}} QListWidget::item{{padding:9px 12px;border-radius:8px}} QListWidget::item:hover{{background:#f1f4f7}} QListWidget::item:selected{{background:{SCELTA};color:{INCHIOSTRO}}}")
        self.cat.setFocusPolicy(Qt.StrongFocus)
        for c in PROPOSTI:
            q = QListWidgetItem(f"{tr(c)}\n{TESTI[c]}")
            q.setData(Qt.UserRole, c)
            self.cat.addItem(q)
        self.cat.setCurrentRow(0)
        self.cat.currentRowChanged.connect(lambda _: self._categoria())
        self.cat.itemDoubleClicked.connect(lambda _: self._avanti())
        l.addWidget(self.cat, 1)
        return w

    def _p_misure(self):
        w, l = self._foglio()
        l.addWidget(QLabel(tr("Misure principali"), objectName="titolo"))
        self.nome = QLineEdit()
        self.ap, self.corda, self.massa, self.quota = Numero(300, 8000, 50, 0, "mm"), Numero(40, 1500, 5, 0, "mm"), Numero(20, 40000, 50, 0, "g"), Numero(-400, 5000, 100, 0, "m")
        self.quota.setValue(200)
        self.pia, self.coda = Scelta(), Scelta()
        self.pia.addItems([tr("A sezioni (trapezi)"), *CURVE])
        self.coda.addItems(TIPI_CODA)
        self.pia_h, self.pia_v, self.der = Scelta(), Scelta(), Scelta()
        self.der.addItems(DERIVE)
        for q in (self.pia_h, self.pia_v):
            q.addItems(PIANTE_CODA)
        self.ang = Numero(0, 60, 1, 0, "°")
        self.ang.setSpecialValueText(tr("automatico"))
        self.lung = Numero(0, 10000, 10, 0, "mm")
        self.lung.setSpecialValueText(tr("consigliata"))
        self.carr = Scelta()
        self.carr.addItems(CARRELLI)
        self.fl = Scelta()
        self.fl.addItems([tr("Flap e alettoni insieme"), tr("Solo i flap")])
        self.ven = Scelta()
        self.ven.addItem(tr("Automatica"), 0)
        for d in sorted({v.d for v in VENTOLE}):
            self.ven.addItem(tr("{} mm", d), d)
        self.stima = QPushButton(tr("Proponi corda e massa tipiche"))
        self.stima.clicked.connect(self._stima)
        self._griglia(l, [(tr("Nome"), self.nome, ""), (tr("Apertura alare"), self.ap, ""), (tr("Corda media"), self.corda, tr("Superficie divisa per apertura")), (tr("Massa in volo"), self.massa, tr("Pronto al volo, batteria compresa")),
                          ("", self.stima, tr("Dalla categoria e dall'apertura")), (tr("Ventola"), self.ven, tr("Automatica = la più leggera del catalogo con una spinta da ferma di almeno 1,1 volte il peso")), (tr("Flap nelle fasi di volo"), self.fl, tr("Insieme: si muove tutto il bordo d'uscita, con più portanza in volo lento. Solo i flap: gli alettoni restano al rollio")), (tr("Carrello"), self.carr, tr("Il retrattile frena solo da aperto, il fisso sempre")), (tr("Lunghezza fusoliera"), self.lung, tr("0 = consigliata per la categoria e l'apertura")),
                          (tr("Pianta dell'ala"), self.pia, tr("Le piante ellittiche sono tipiche degli alianti veloci in composito o foam core. A centine sono più facili i trapezi")),
                          (tr("Tipo di coda"), self.coda, tr("A V: due superfici invece di tre, meno interferenza e niente erba sotto. Serve la miscelazione in radio")),
                          (tr("Angolo dei pannelli a V"), self.ang, tr("Automatico = quello che dà le superfici necessarie. Usuali 35-45°")),
                          ("Deriva", self.der, tr("Centrale: una sola, sulla fusoliera, che nella tuttala diventa più lunga. Alle estremità: due winglet, fusoliera corta")),
                          (tr("Pianta orizzontale"), self.pia_h, tr("Stabilizzatore, canard o pannelli a V. Segue la pianta dell'ala, ma puoi cambiarla")),
                          (tr("Pianta deriva"), self.pia_v, tr("Trapezia: più facile da costruire")), (tr("Quota del campo"), self.quota, "")])
        self.ap.valueChanged.connect(lambda _: self._stima())
        for c in (self.corda, self.massa, self.lung):
            c.valueChanged.connect(lambda _: self._numeri())
        self.quota.valueChanged.connect(lambda _: self._numeri())
        self.coda.scelto.connect(lambda _: (self._visibili(), self._coda_come_ala()))
        self.pia.scelto.connect(lambda _: self._coda_come_ala())
        self.der.scelto.connect(lambda _: self._numeri())
        self.numeri = QLabel(wordWrap=True)
        self.numeri.setTextFormat(Qt.RichText)
        l.addWidget(self.numeri)
        l.addStretch(1)
        return w

    def _p_profilo(self):
        w, l = self._foglio()
        self.t_prof = QLabel(tr("Profili consigliati"), objectName="titolo")
        l.addWidget(self.t_prof)
        self.d_prof = QLabel(objectName="nota", wordWrap=True)
        l.addWidget(self.d_prof)
        r = QHBoxLayout()
        self.altro = casella_profilo()
        self.altro.setPlaceholderText(tr("nome, es. s7055"))
        self.altro.setFixedWidth(170)
        self.b_altro, self.b_cerca = QPushButton(tr("Aggiungi al confronto")), QPushButton(tr("Cerca in tutta la libreria"))
        for b in (self.b_altro, self.b_cerca):
            b.setAutoDefault(False)
        self.b_cerca.setToolTip(tr("Calcola tutti i profili con spessore, curvatura e momento adatti alla categoria: ci vogliono circa dieci secondi"))
        self.b_altro.clicked.connect(self._aggiungi)
        self.b_cerca.clicked.connect(self._cerca)
        self.t_cerca = QLabel(objectName="nota")
        for q in (QLabel(tr("Altro profilo")), self.altro, self.b_altro, self.b_cerca, self.t_cerca):
            r.addWidget(q)
        r.addStretch(1)
        l.addLayout(r)
        self.tab = QTableWidget(0, 8)
        self.tab.setHorizontalHeaderLabels([tr("Profilo"), tr("Voto"), tr("Efficienza"), tr("Caduta"), tr("Stallo"), tr("clmax"), tr("Spessore"), tr("Perché")])
        self.tab.verticalHeader().hide()
        self.tab.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tab.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tab.setStyleSheet(f"QTableWidget::item:selected{{background:{SCELTA};color:{INCHIOSTRO}}}")
        h = self.tab.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeToContents)
        h.setSectionResizeMode(7, QHeaderView.Stretch)
        self.tab.itemSelectionChanged.connect(self._scegli)
        self.tab.setMinimumHeight(255)
        l.addWidget(self.tab, 3)
        self.mis = Scelta()
        self.mis.setFixedWidth(260)
        self.mis.scelto.connect(lambda _: self._scegli())
        self.d_mis = QLabel(objectName="nota", wordWrap=True)
        self.r_mis = QWidget()
        r = QHBoxLayout(self.r_mis)
        r.setContentsMargins(0, 0, 0, 0)
        r.addWidget(QLabel(tr("Ottimizza per")))
        r.addWidget(self.mis)
        r.addWidget(self.d_mis, 1)
        l.addWidget(self.r_mis)
        r = QHBoxLayout()
        self.g1 = Grafico(tr("Contorno"), "", "", True, lettura=False)
        self.g2 = Grafico(tr("Efficienza stimata dell'aereo"), "V [m/s]", "L/D", cifre=(1, 1))
        r.addWidget(self.g1, 1)
        r.addWidget(self.g2, 1)
        for g in (self.g1, self.g2):
            g.setMaximumHeight(220)
        l.addLayout(r, 2)
        return w

    def _p_costruzione(self):
        w, l = self._foglio()
        l.addWidget(QLabel(tr("Come lo costruisci e quanto deve reggere?"), objectName="titolo"))
        self.cos, self.uso = Scelta(), Scelta()
        self.cos.addItems(COSTRUZIONI)
        self.uso.addItems(USI)
        self.uso.setCurrentIndex(1)
        self.nmax = Numero(2, 60, 1, 0, "g")
        self.uso.scelto.connect(lambda t: self.nmax.setValue(round(esempio(self.categoria).n_max * USI[t])))
        self._griglia(l, [(tr("Metodo costruttivo"), self.cos, tr("Imposta materiali di rivestimento, nucleo e longherone")), (tr("Uso"), self.uso, ""),
                          (tr("Fattore di carico"), self.nmax, tr("Quante volte il proprio peso deve reggere l'ala, prima del coefficiente di sicurezza"))])
        self.dim = QCheckBox(tr("Dimensiona longherone e baionetta"), checked=True)
        l.addWidget(self.dim)
        self.par = QCheckBox(tr("Ottimizza le parti mobili"), checked=True)
        self.par.setToolTip(tr("Sceglie profondità, lunghezza e corsa di alettoni, flap, elevatore, direzionale e aerofreni, con le leve dei servi"))
        l.addWidget(self.par)
        l.addWidget(QLabel(tr("Tutto resta modificabile dopo, in Struttura > Longherone."), objectName="nota", wordWrap=True))
        l.addStretch(1)
        return w

    def _p_fine(self):
        w, l = self._foglio()
        fuori = QScrollArea(widgetResizable=True)                    # con tutte le voci può essere più alta della finestra
        fuori.setFrameShape(QScrollArea.NoFrame)
        fuori.setWidget(w)
        self.t_fine = QLabel(tr("Il tuo modello"), objectName="titolo")
        l.addWidget(self.t_fine)
        self.t = Tabella(["", tr("Valore")])
        l.addWidget(self.t)
        self.t_ott = QLabel(wordWrap=True)
        self.t_ott.setTextFormat(Qt.RichText)
        l.addWidget(self.t_ott)
        self.t_mob = QLabel(wordWrap=True)
        self.t_mob.setTextFormat(Qt.RichText)
        l.addWidget(self.t_mob)
        self.g_ott = Grafico(tr("Semiala prima e dopo l'ottimizzazione"), tr("y [mm]"), tr("x [mm]"), True, lettura=False)
        self.g_ott.w.invertY(True)
        self.g_ott.setFixedHeight(210)
        l.addWidget(self.g_ott)
        self.avv = QLabel(objectName="nota", wordWrap=True)
        l.addWidget(self.avv)
        l.addStretch(1)
        return fuori

    # ------------------------------------------------------------ logica
    @property
    def categoria(self):
        return self.cat.currentItem().data(Qt.UserRole)

    def _categoria(self):
        p = esempio(self.categoria)
        self.nome.setText(p.nome)
        self.ap.blockSignals(True)
        self.ap.setValue(p.apertura)
        self.ap.blockSignals(False)
        self.lung.setValue(0)
        self.extra = []
        self.mis.blockSignals(True)
        self.mis.clear()
        self.mis.addItems([*missioni(p), *([SOLO_PROFILI] if adatta(p) else []), NIENTE])
        self.mis.setCurrentText(consueta(p))
        self.mis.blockSignals(False)
        self.ven.setCurrentIndex(0)
        self.fl.setCurrentIndex(0 if esempio(self.categoria).alettoni_flap else 1)
        self.der.setCurrentText(p.deriva_tipo)
        self.pia_h.setCurrentText(p.pianta_h)
        self.pia_v.setCurrentText(p.pianta_v)
        self.coda.setCurrentText(p.coda_tipo)
        self.pia.clear()
        self.pia.addItems(["Trapezia", "Ellittica"] if self.categoria == "Tuttala dritta" else [tr("A sezioni (trapezi)"), *CURVE])
        self.pia.setCurrentText("Sovraellittica F3B / F3F" if p.pianta == "Curva" else self.pia.itemText(0))
        self.uso.setCurrentIndex(1)
        self.nmax.setValue(p.n_max)
        self.cos.setCurrentText(COSTRUZIONI[2] if self.categoria in ("Aliante veloce / pendio", "Tuttala", "Tuttala dritta", "Jet EDF") else COSTRUZIONI[0])
        self._stima()
        self._visibili()
        self._coda_come_ala()

    def _coda_come_ala(self):
        """Ala ellittica, coda ellittica: si può sempre cambiare a mano dopo."""
        if self.categoria == "Tuttala dritta":                         # ha solo la deriva
            self.pia_v.setCurrentText("Ellittica" if self.pia.currentText() in ELLITTICHE else "Trapezia")
        elif esempio(self.categoria).config == "Classica":
            for q, v in zip((self.pia_h, self.pia_v), forme_coda("Ellittica" if self.pia.currentText() in ELLITTICHE else "Trapezia", self.coda.currentText())):
                q.setCurrentText(v)

    def _visibili(self):
        p = esempio(self.categoria)
        classica = p.config == "Classica"
        a_v = classica and self.coda.currentText() == "A V"
        freccia = self.categoria == "Tuttala"
        for c, si in ((self.fl, not p.senza_coda and tratto_flap(p) and any((p.flap_termica, p.flap_crociera, p.flap_veloce))), (self.ven, p.ventola), (self.carr, p.con_ruote), (self.coda, classica), (self.ang, a_v), (self.der, not classica and self.categoria != "Tuttala dritta"), (self.pia_h, not p.senza_coda), (self.pia_v, not a_v), (self.pia, not freccia)):
            for q in (c, c.etichetta, c.aiuto):
                q.setVisible(bool(si))

    def _stima(self):
        c, m = stima_misure(self.categoria, self.ap.value())
        self.corda.setValue(c)
        self.massa.setValue(m)
        self._numeri()

    def _numeri(self):
        b, c, m = self.ap.value(), self.corda.value(), self.massa.value()
        S = b * c / 1e4
        k = m / S
        rho, nu = atmosfera(self.quota.value())
        Vs = float(np.sqrt(2 * k * G0 / 10 / (rho * 1.1)))
        lo, hi = (v * (b / esempio(self.categoria).apertura) ** 0.7 for v in TIPICI[self.categoria][2])
        giudizio = tr("nella norma") if lo <= k <= hi else tr("leggero: volo lento, soffre il vento") if k < lo else tr("alto: volo veloce, atterraggi più impegnativi")
        AR = b / c
        ex = esempio(self.categoria)
        lo_f, tipica, hi_f = lunghezza_tipica(self.categoria, b, ex.sezioni[0].corda * c / (1e4 * _superficie(ex) / ex.apertura), self.der.currentText())
        L = self.lung.value()
        fus = "" if not L or lo_f <= L <= hi_f else tr(", la tua è più corta") if L < lo_f else tr(", la tua è più lunga")
        self.numeri.setText(tr("Superficie <b>{} dm²</b> &nbsp;·&nbsp; allungamento <b>{}</b> &nbsp;·&nbsp; carico alare <b>{} g/dm²</b>, {}<br>Stallo circa <b>{} m/s</b> "
                               "&nbsp;·&nbsp; Reynolds in volo lento circa <b>{}k</b><br>Fusoliera consigliata <b>{} mm</b>, tra {} e {} mm{}", n(S), n(AR), n(k), giudizio, n(Vs), n(1.2 * Vs * c / 1000 / nu / 1000, 0), tipica, lo_f, hi_f, fus))

    def _classifica(self):
        chiave = (self.categoria, self.ap.value(), self.corda.value(), self.massa.value(), self.quota.value(), tuple(self.extra))
        if chiave == self._chiave:
            return
        self._chiave = chiave
        self.t_cerca.setText("")
        b, c, m = chiave[1:4]
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.lista = consiglia(self.categoria, 1.03 * c, b / c, m / (b * c / 1e4), chiave[4], extra=self.extra)
        finally:
            QApplication.restoreOverrideCursor()
        self._elenco()

    def _aggiungi(self):
        """Un profilo scelto a mano entra in classifica con gli altri."""
        nome = self.altro.text().strip().replace(" ", "")
        if not nome:
            return
        try:
            carica(nome)
        except Exception:
            self.t_cerca.setText(tr("«{}» non è in libreria.", nome))
            return
        i = next((i for i, o in enumerate(self.lista) if o.nome.lower() == nome.lower()), None)
        if i is None:
            self.extra.append(nome)
            self._classifica()
            i = next((i for i, o in enumerate(self.lista) if o.nome == nome), 0)
        self.altro.clear()
        self.tab.selectRow(i)

    def _cerca(self):
        b, c, m = self.ap.value(), self.corda.value(), self.massa.value()
        cat, quota = self.categoria, self.quota.value()
        self.lavoro = Lavoro(lambda avanza: cerca_libreria(cat, 1.03 * c, b / c, m / (b * c / 1e4), quota, avanza), True)
        self.lavoro.passo.connect(lambda q, t: self.t_cerca.setText(f"{t}: {100 * q:.0f}%"))
        self.lavoro.fatto.connect(self._trovati)
        self.lavoro.fallito.connect(self.t_cerca.setText)
        self.lavoro.finished.connect(lambda: self._occupata(False))
        self._occupata(True)
        self.lavoro.start()

    def _occupata(self, si):
        for q in (self.b_altro, self.b_cerca, self.altro, self.pagine, self.ind, self.av):
            q.setEnabled(not si)

    def _trovati(self, lista):
        self.lista = lista
        self._elenco()
        self.t_cerca.setText(tr("{} profili: i migliori della libreria e i consigliati.", len(lista)))

    def done(self, esito):
        if self.lavoro and self.lavoro.isRunning():                  # finestra chiusa durante la ricerca
            self.lavoro.ferma = True
            self.lavoro.wait()
        super().done(esito)

    def _elenco(self):
        self.d_prof.setText(tr("Calcolati ai Reynolds del tuo modello (circa {}k alla massima efficienza), con la resistenza del resto dell'aereo. Differenze di 2-3 punti non si "
                               "sentono in volo: a pari voto scegli il più facile da costruire o quello che conosci.", n(np.median([o.Re for o in self.lista]) / 1000, 0)))
        self.tab.setRowCount(len(self.lista))
        for i, o in enumerate(self.lista):
            nota = o.nota + (". " + maiuscola(", ".join(o.pregi)) if o.pregi else "")
            for j, v in enumerate((o.nome, n(o.voto, 0), n(o.E), f"{n(o.caduta, 2)} m/s", f"{n(o.Vs)} m/s", n(o.clmax, 2), f"{n(100 * o.sp)}%", nota)):
                q = QTableWidgetItem(tr(v))
                q.setTextAlignment((Qt.AlignLeft if j in (0, 7) else Qt.AlignRight) | Qt.AlignVCenter)
                q.setToolTip(tr(v))
                self.tab.setItem(i, j, q)
            self.tab.setRowHeight(i, 26)
        self.tab.selectRow(0)
        self._scegli()

    def _scegli(self):
        t = self.mis.currentText()
        p = esempio(self.categoria)
        cosa = tr("corde, profili lungo l'ala, flap") if adatta(p) else tr("corde, svergolo e freccia, derive") if p.senza_coda else tr("corde, svergolo, flap di volo lento") if p.flap_atterraggio else tr("corde, svergolo") if p.categoria != "Acrobatico" else tr("corde")
        self.d_mis.setText(missioni(p)[t].testo + tr(" Cambiano {}{} e baricentro; resta l'apertura.", cosa, '' if p.senza_coda else tr(', coda')) if t in missioni(p) else
                           tr("Dal profilo di radice ne ricava uno per ogni sezione, contro lo stallo d'estremità.") if t == SOLO_PROFILI else tr("Misure e profili tipici della categoria, da ottimizzare a mano."))
        r = self.tab.currentRow()
        if not self.lista or r < 0:
            return
        self.scelto = min(r, len(self.lista) - 1)
        o, best = self.lista[self.scelto], self.lista[0]
        self.g1.pulisci()
        self.g2.pulisci()
        c = o.profilo.coordinate
        self.g1.linea(c[:, 0], c[:, 1], ACCENTO, o.nome)
        self.g1.w.autoRange()
        self.g2.linea(o.V, o.cl / o.CD, ACCENTO, o.nome)
        if best is not o:
            self.g2.linea(best.V, best.cl / best.CD, SERIE[1], best.nome, True)
        self.g2.spazio(0.05)
        fam = [o.nome] + [q for q in (o.medio, o.punta) if q != o.nome]
        self.t_prof.setText(tr("Profili consigliati: {} alla radice, poi adattato sezione per sezione", o.nome) if self._missione() != NIENTE and adatta(esempio(self.categoria)) else tr("Profili consigliati: ") + (" → ".join(dict.fromkeys(fam)) + tr(" dalla radice alla punta") if len(set(fam)) > 1 else tr("{} su tutta l'ala", o.nome)))

    def _missione(self):
        return self.mis.currentText()

    def _crea(self):
        """Legge le scelte e restituisce la funzione che crea il modello, da eseguire in secondo piano."""
        o = self.lista[self.scelto]
        freccia = self.categoria == "Tuttala"
        dati = (self.categoria, self.ap.value(), self.corda.value(), self.massa.value())
        kw = dict(nome=self.nome.text().strip(),
                    pianta=None if freccia else self.pia.currentText() if self.pia.currentText() in CURVE else "Sezioni", coda=self.coda.currentText(), angolo_v=self.ang.value(),
                    profilo=(o.nome, o.medio, o.punta), costruzione=self.cos.currentText(), n_max=self.nmax.value(), dimensiona_tutto=self.dim.isChecked(), mobili=self.par.isChecked(), quota=self.quota.value(), lunghezza=self.lung.value(),
                    pianta_h=self.pia_h.currentText(), pianta_v=self.pia_v.currentText(), deriva=self.der.currentText(), ventola=0 if self.ven.isHidden() else self.ven.currentData(), carrello=self.carr.currentText(), alettoni_flap=None if self.fl.isHidden() else self.fl.currentIndex() == 0, serie=self._missione() == SOLO_PROFILI, missione=self._missione() if self._missione() not in (SOLO_PROFILI, NIENTE) else None)
        return lambda avanza, esito: crea(*dati, avanza=avanza, esito=esito, **kw)

    def _riepilogo(self):
        from ..calcolo.struttura import analizza_struttura
        crea_modello = self._crea()

        def calcola(avanza):
            esito = {}
            p = crea_modello(tratto(avanza, 0.0, 0.9), esito)
            r = analizza(p, avanza=tratto(avanza, 0.9, 1.0))
            a = analizza_struttura(r)
            return p, r, a, esito.get("ottimo"), esito.get("mobili")
        self.lavoro = Lavoro(calcola, True)
        self.lavoro.passo.connect(lambda q, t: self.t_passo.setText(f"{t}: {100 * q:.0f}%"))
        self.lavoro.fatto.connect(self._mostra)
        self.lavoro.fallito.connect(lambda t: t and self._non_va(t))
        self.lavoro.finished.connect(lambda: (self._occupata(False), self.t_passo.setText("")))
        self._occupata(True)
        self.t_passo.setText(tr("Calcolo il modello"))
        self.lavoro.start()

    def _mostra(self, tutto):
        self.progetto, r, a, o, mob = tutto
        p = self.progetto
        self.t_fine.setText(p.nome)
        prof = " → ".join(dict.fromkeys(s.profilo for s in p.sezioni))
        lon = tr("tubo {}/{} mm", n(p.tubo_d), n(p.tubo_di)) if p.long_tipo == "Tubo" else tr("solette {} × {} mm alla radice, {} mm in punta", n(p.long_larg), n(p.long_sp_r), n(p.long_sp_e))
        t = r.m.t
        piante = [f"{nome}: {minuscola(tr(v))}" for nome, v, si in ((tr("pannelli") if t.tipo == "A V" else tr("canard") if p.config == "Canard" else tr("piano orizzontale"), p.pianta_h, not p.senza_coda), (tr("deriva"), p.pianta_v, t.tipo != "A V")) if si]
        self.t.riempi([(tr("Apertura, superficie, massa"), tr("{} mm, {} dm², {} g", n(p.apertura, 0), n(100 * r.m.w.S), n(p.massa, 0))), (tr("Profilo"), prof), (tr("Lunghezza della fusoliera"), tr("{} mm, {}% dell'apertura", n(p.fus_lunghezza, 0), n(100 * p.fus_lunghezza / p.apertura, 0))),
                       (tr("Efficienza massima"), tr("{} a {} m/s", n(r.LD_max), n(r.V_eff))), (tr("Caduta minima"), f"{n(r.caduta_min, 2)} m/s"), (tr("Stallo"), f"{n(r.Vs)} m/s"),
                       *([(tr("Ventola"), tr("{} mm, {}S {} mAh, {} g di spinta: {} volte il peso", n(p.ventola_d, 0), p.bat_celle, n(p.bat_mah, 0), n(p.spinta, 0), n(p.spinta / p.massa, 2))),
                          (tr("Velocità massima"), tr("{} m/s, getto a {} m/s", n(r.extra['Vmax']), n(p.v_spinta, 0)) if "Vmax" in r.extra else "–")] if p.ventola else []),
                       (tr("Coda"), tr(p.coda_tipo) + (tr(", pannelli a {}°", n(r.m.t.diedro_v, 0)) if r.m.t.tipo == "A V" else "") if p.config == "Classica" else f"{tr(p.config)}, " + (tr("deriva centrale") if p.deriva_tipo == "Centrale" else tr("derive alle estremità"))), (tr("Pianta della coda"), ", ".join(piante)),
                       (tr("Baricentro"), tr("{} mm dal bordo d'attacco alla radice", n(1000 * r.m.cg, 0))), (tr("Longherone"), f"{lon}, {minuscola(tr(p.long_mat))}"),
                       (tr("Baionetta"), tr("Ø {} mm, {}", n(p.bai_d), minuscola(tr(p.bai_mat))))])
        self.t_mob.setVisible(mob is not None)
        if mob is not None:
            self.t_mob.setText(tr("<b>Parti mobili</b> (modello tipico → il tuo)<br>") + " &nbsp;·&nbsp; ".join(f"{minuscola(k)} <b>{x} → {y}</b>" for k, x, y in confronto_mobili(mob) if x != y))
        self.t_ott.setVisible(o is not None)
        self.g_ott.setVisible(o is not None)
        if o is not None:
            self.t_ott.setText(confronto_missione(o))
            self.g_ott.pulisci()
            pianta(self.g_ott, o.prima, o.prima, TENUE, tr("modello tipico"), True)
            pianta(self.g_ott, o.dopo, o.prima, ACCENTO, tr("ottimizzata"))
            self.g_ott.w.autoRange()
        av = [*r.avvisi, *a.avvisi]
        self.avv.setText((tr("Da guardare dopo la creazione:<br>") + "<br>".join("⚠ " + q for q in av)) if av else tr("Nessun avviso: il modello di partenza è coerente."))
        self._vai(4)

    def _non_va(self, e):
        QMessageBox.warning(self, tr("Queste misure non funzionano"), tr("{}\n\nTorna indietro e cambia apertura, corda o massa.", e))

    def _vai(self, i):
        self.pagine.setCurrentIndex(i)
        self.testa.setText(" &nbsp;›&nbsp; ".join(f"<b style='color:{ACCENTO}'>{k + 1}. {tr(t)}</b>" if k == i else f"<span style='color:{TENUE}'>{k + 1}. {tr(t)}</span>" for k, t in enumerate(PASSI)))
        self.ind.setEnabled(i > 0)
        self.av.setText(tr("Crea il modello") if i == len(PASSI) - 1 else tr("Avanti"))

    def _avanti(self):
        i = self.pagine.currentIndex()
        try:
            if i == 1:
                self._classifica()
            elif i == 3:
                return self._riepilogo()
            elif i == len(PASSI) - 1:
                return self.accept()
        except Exception as e:
            return self._non_va(e)
        self._vai(i + 1)

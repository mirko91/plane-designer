"""Pannello sinistro: tutte le dimensioni del progetto."""
from PySide6.QtCore import QEvent, QLocale, QStringListModel, Qt, Signal
from PySide6.QtWidgets import (QAbstractSpinBox, QCheckBox, QComboBox, QCompleter, QDoubleSpinBox, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton, QTableWidget, QVBoxLayout, QWidget)

from ..lingua import decimali, minuscola, originale, tr
from .. import lingua
from ..calcolo.disegno import ala_disegnata
from ..calcolo.profili import carica, nomi_libreria
from ..calcolo.fusoliera import FORME, IN_SCALA, RICALCATA, cambia_lunghezza, consigliata, larghezza_a, misure_in_scala, posto_ala, posto_deriva
from ..calcolo.pianta import aggiorna
from ..calcolo.prestazioni import allinea_coda, appoggio_coda, braccio_deriva, cambia_config, monta_deriva, radice_coda
from ..calcolo.progetto import CARRELLI, PROPOSTI, CONFIGURAZIONI, DERIVE, PIANTE_CODA, TIPI_CODA, Sezione
from .icone import icona
from .tema import TENUE


class Numero(QDoubleSpinBox):
    """Casella numerica che ignora la rotella: scorrendo il pannello non si cambiano valori."""

    def __init__(self, mn, mx, passo, dec, unita=""):
        super().__init__()
        self.setLocale(QLocale(QLocale.English) if lingua.codice == "en" else QLocale(QLocale.Italian, QLocale.Italy))
        self.setRange(mn, mx)
        self.setSingleStep(passo)
        self.setDecimals(dec)
        self.setSuffix(f" {unita}" if unita else "")
        self.setKeyboardTracking(False)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setAlignment(Qt.AlignRight)

    # Accetta sia "3,5" sia "3.5": il segno che non è della lingua varrebbe come separatore delle migliaia
    def validate(self, t, pos):
        return super().validate(self._virgola(t), pos)

    def valueFromText(self, t):
        return super().valueFromText(self._virgola(t))

    def textFromValue(self, v):
        return decimali(f"{v:.{self.decimals()}f}")

    @staticmethod
    def _virgola(t):
        return t.replace(",", ".") if lingua.codice == "en" else t.replace(".", ",")

    def wheelEvent(self, e):
        e.ignore()


class Automatico(Numero):
    """Numero in cui 0 vale «automatico»: mostra il valore in uso e le frecce partono da lì."""
    tipico = 0.0

    def mostra_tipico(self, v, da):
        self.tipico = v
        self.setSpecialValueText(f"{self.textFromValue(v)}{self.suffix()} ({tr(da)})")

    def stepBy(self, k):
        if self.value() == self.minimum() and k > 0:
            self.setValue(round(self.tipico) + k * self.singleStep())
        else:
            super().stepBy(k)


class Scelta(QComboBox):
    """Menu che mostra le voci nella lingua scelta ma le tratta sempre con il loro nome italiano, quello salvato nei progetti."""
    scelto = Signal(str)                                              # come currentTextChanged, con il nome italiano

    def __init__(self, *a):
        super().__init__(*a)
        self.currentIndexChanged.connect(lambda i: self.scelto.emit(self.itemText(i)))

    def addItem(self, testo, dato=None):
        prima, muto = self.currentIndex(), self.blockSignals(True)     # il segnale della prima voce parte quando il nome italiano è già al suo posto
        super().addItem(tr(testo), dato)
        super().setItemData(self.count() - 1, testo, Qt.UserRole + 1)
        self.blockSignals(muto)
        if self.currentIndex() != prima:
            self.currentIndexChanged.emit(self.currentIndex())

    def addItems(self, voci):
        for v in voci:
            self.addItem(v)

    def itemText(self, i):
        return super().itemData(i, Qt.UserRole + 1) or originale(super().itemText(i))

    def setItemText(self, i, testo):
        super().setItemText(i, tr(testo))
        super().setItemData(i, testo, Qt.UserRole + 1)

    def currentText(self):
        return self.itemText(self.currentIndex())

    def findText(self, testo, *_):
        return next((i for i in range(self.count()) if self.itemText(i) == testo), -1)

    def setCurrentText(self, testo):
        i = self.findText(testo)
        if i >= 0:
            self.setCurrentIndex(i)

    def wheelEvent(self, e):
        e.ignore()


class CasellaProfilo(QLineEdit):
    """L'elenco della libreria nasce quando ci si entra, ed è uno per tutte: prepararlo per ogni casella rallentava ogni modifica."""
    nomi = None

    def focusInEvent(self, e):
        super().focusInEvent(e)
        if self.completer() is None:
            if CasellaProfilo.nomi is None:
                CasellaProfilo.nomi = QStringListModel(nomi_libreria())
            comp = QCompleter(CasellaProfilo.nomi, self)
            comp.setCaseSensitivity(Qt.CaseInsensitive)
            comp.setFilterMode(Qt.MatchContains)
            comp.setMaxVisibleItems(12)
            self.setCompleter(comp)
            comp.popup().setMinimumWidth(190)                        # nella tabella delle sezioni la casella è stretta


def casella_profilo(testo=""):
    c = CasellaProfilo(testo)
    c.setToolTip(tr("Nome del profilo: libreria UIUC (es. ag35, mh32, sd7037), NACA a 4 o 5 cifre, lastra piana (es. lastra5 = spessa 5%) o un profilo del progetto"))
    return c


class Sezione_(QWidget):
    """Riquadro richiudibile."""

    def __init__(self, titolo, aperto=True):
        super().__init__()
        self.titolo = titolo
        self.setObjectName("sezione")
        self.setAttribute(Qt.WA_StyledBackground)
        l = QVBoxLayout(self)
        l.setContentsMargins(12, 7, 12, 9)
        l.setSpacing(4)
        self.testa = QPushButton(tr(titolo), objectName="testa")
        self._freccia(aperto)
        self.corpo = QWidget()
        self.g = QGridLayout(self.corpo)
        self.g.setContentsMargins(0, 0, 0, 0)
        self.g.setVerticalSpacing(5)
        self.g.setColumnStretch(0, 1)
        self.corpo.setVisible(aperto)
        self.testa.clicked.connect(self.scambia)
        l.addWidget(self.testa)
        l.addWidget(self.corpo)

    def scambia(self):
        v = not self.corpo.isVisible()
        self.corpo.setVisible(v)
        self._freccia(v)

    def _freccia(self, aperto):
        self.testa.setIcon(icona("aperto" if aperto else "chiuso", TENUE, lato=16))

    def riga(self, testo, w, aiuto=""):
        n = self.g.rowCount()
        e = QLabel(tr(testo))
        e.setToolTip(tr(aiuto))
        w.setToolTip(aiuto or w.toolTip())
        self.g.addWidget(e, n, 0)
        w.setFixedWidth(172)
        self.g.addWidget(w, n, 1)
        w.etichetta = e
        return w

    def larga(self, w):
        self.g.addWidget(w, self.g.rowCount(), 0, 1, 2)
        return w


LARGHEZZE = ("fus_larg_ala", "fus_larg_deriva")                      # 0 = automatica

# (attributo, testo, min, max, passo, decimali, unità, aiuto)
C = {
    "Modello": [
        ("massa", tr("Massa in volo"), 5, 50000, 50, 0, "g", tr("Peso totale pronto al volo, batteria compresa")),
        ("densita_ala", tr("Massa ala per area"), 0, 200, 1, 1, "g/dm²", tr("Serve solo all'ottimizzatore: se l'ala cambia superficie, cambia anche la massa")),
        ("quota", tr("Quota"), -400, 5000, 100, 0, "m", tr("Quota del campo: cambia densità dell'aria e Reynolds")),
        ("ncrit", tr("Ncrit"), 3, 14, 1, 1, "", tr("Turbolenza dell'aria: 9 normale, 11-13 aria calma, 4-7 superfici ruvide o aria mossa")),
        ("resistenza_extra", tr("Resistenza extra"), 0, 60, 1, 0, "%", tr("Interferenze, squadrette, fessure: percentuale su tutta la resistenza non indotta")),
    ],
    "Mobili": [
        ("flap_corda", tr("Corda flap e alettoni"), 5, 50, 1, 0, "%", tr("Percentuale della corda dell'ala. La cerniera è sempre una retta: dove il contorno curva la percentuale vera cambia un po'")),
        ("flap_termica", tr("Flap in termica"), -15, 15, 0.5, 1, "°", tr("Positivo = giù. Se gli alettoni li seguono lo scegli qui sopra")),
        ("flap_crociera", tr("Flap in crociera"), -15, 15, 0.5, 1, "°", ""),
        ("flap_veloce", tr("Flap in velocità"), -15, 15, 0.5, 1, "°", ""),
        ("flap_da", tr("Flap da"), 0, 95, 1, 0, tr("% semiala"), tr("0 = dalla radice della semiala: i due flap si uniscono in mezzeria, oppure partono dal fianco della fusoliera se hai scelto la larghezza all'ala.\nSe le semiali si toccano, per farli partire dal fianco lascia almeno metà della larghezza")),
        ("flap_a", tr("Flap fino a"), 0, 95, 1, 0, tr("% semiala"), tr("Non possono superare l'inizio degli alettoni: se serve, quello si sposta")),
        ("alettone_da", tr("Alettoni da"), 0, 95, 5, 0, tr("% semiala"), tr("Se i flap arrivavano fin qui, li segue anche la loro fine")),
        ("alettone_a", tr("Alettoni fino a"), 5, 100, 5, 0, tr("% semiala"), ""),
        ("alettone_gradi", tr("Corsa alettoni"), 1, 45, 1, 0, "°", tr("Usata per stimare la velocità di rollio")),
    ],
    "Freni": [
        ("freni_da", tr("Aerofreni da"), 0, 95, 1, 0, tr("% semiala"), tr("Lame sul dorso che si alzano per scendere ripidi e atterrare corti. Con inizio e fine uguali non ci sono")),
        ("freni_a", tr("Aerofreni fino a"), 0, 95, 1, 0, tr("% semiala"), ""),
        ("freni_pos", tr("Aerofreni: posizione"), 20, 90, 1, 0, tr("% corda"), tr("Bordo davanti della lama, dove sta la cerniera. Nei RES tra la lama e il bordo d'uscita servono almeno 50 mm")),
        ("freni_corda", tr("Aerofreni: larghezza"), 5, 200, 1, 0, "mm", tr("Misura lungo la corda")),
        ("freni_gradi", tr("Aerofreni: apertura"), 10, 90, 5, 0, "°", ""),
    ],
    "Fusoliera": [
        ("fus_lunghezza", tr("Lunghezza"), 50, 10000, 10, 0, "mm", ""),
        ("fus_larghezza", tr("Larghezza della forma"), 3, 1500, 1, 0, "mm", tr("Nel punto più largo della forma scelta, di solito davanti all'ala")),
        ("fus_larg_ala", tr("Larghezza all'ala"), 0, 1500, 1, 0, "mm", tr("Misurata a metà della corda di radice dell'ala. Le due semiali partono dai fianchi, a questa distanza l'una dall'altra: l'apertura totale cresce.\n0 = larghezza della forma, semiali unite in mezzeria")),
        ("fus_larg_deriva", tr("Larghezza alla deriva"), 0, 1500, 1, 0, "mm", tr("Misurata a metà della corda di radice della deriva, o della coda a V. Se sono attaccati alla fusoliera, i due lati del piano orizzontale o della coda a V partono dai fianchi, a questa distanza.\n0 = larghezza della forma, lati uniti in mezzeria")),
        ("fus_altezza", tr("Altezza massima"), 3, 1500, 1, 0, "mm", ""),
        ("fus_trave", tr("Diametro trave di coda"), 2, 1000, 1, 0, "mm", ""),
        ("x_ala", tr("Naso → bordo d'attacco"), 0, 9000, 5, 0, "mm", tr("Distanza dal naso al bordo d'attacco dell'ala alla radice")),
        ("z_ala", tr("Ala sopra l'asse"), -500, 500, 5, 0, "mm", ""),
    ],
    "Volumi": [
        ("vht", tr("Volume orizzontale Vht"), 0.0, 1.5, 0.05, 3, "", tr("Vht = braccio · S coda / (CMA · S ala). Tabella Raymer del PDF")),
        ("vvt", tr("Volume verticale Vvt"), 0.005, 0.2, 0.005, 3, "", tr("Vvt = braccio · S deriva / (apertura · S ala)")),
    ],
    "Forma": [
        ("ar_h", tr("Allungamento orizzontale"), 1.5, 12, 0.5, 1, "", ""),
        ("lam_h", tr("Rastremazione orizzontale"), 0.2, 1, 0.05, 2, "", tr("Corda estremità / corda radice")),
        ("ar_v", tr("Allungamento deriva"), 0.5, 4, 0.1, 1, "", tr("PDF: 1,2-1,8 per aerei leggeri")),
        ("lam_v", tr("Rastremazione deriva"), 0.2, 1, 0.05, 2, "", ""),
        ("freccia_h", tr("Freccia orizzontale"), -30, 60, 1, 1, "°", tr("Del 25% della corda nei trapezi, della cerniera nelle altre piante. Il 25% CMA resta fermo")),
        ("freccia_v", tr("Freccia deriva"), -30, 70, 1, 1, "°", tr("Del 25% della corda nei trapezi, della cerniera nelle altre piante. Il 25% CMA resta fermo")),
        ("deriva_x", tr("Deriva più indietro"), -1000, 1000, 5, 0, "mm", tr("Rispetto allo stabilizzatore, tra i 25% CMA. Negativo = più avanti")),
    ],
    "Manuale": [
        ("bh", tr("Apertura orizzontale"), 20, 5000, 10, 0, "mm", tr("Per la coda a V: sviluppo totale dei due pannelli")),
        ("crh", tr("Corda radice"), 10, 1500, 5, 0, "mm", ""),
        ("cth", tr("Corda estremità"), 5, 1500, 5, 0, "mm", ""),
        ("bv", tr("Altezza deriva"), 10, 3000, 10, 0, "mm", ""),
        ("crv", tr("Corda radice deriva"), 10, 1500, 5, 0, "mm", ""),
        ("ctv", tr("Corda estremità deriva"), 5, 1500, 5, 0, "mm", ""),
    ],
}


class Pannello(QWidget):
    cambiato = Signal()
    categoria = Signal(str)
    pianta = Signal(int)
    profilo = Signal(object)                # apre «Cambia profilo»: "ala" o "coda"

    def __init__(self):
        super().__init__()
        self.setObjectName("fondo")
        self.setAttribute(Qt.WA_StyledBackground)
        self.p, self._carico, self.campi, self._riga = None, False, {}, -1
        l = QVBoxLayout(self)
        l.setContentsMargins(12, 12, 4, 12)
        l.setSpacing(10)

        s = Sezione_("Modello")
        self.nome = s.riga(tr("Nome"), QLineEdit())
        self.nome.editingFinished.connect(lambda: self._metti("nome", self.nome.text()))
        self.cat = s.riga(tr("Categoria"), Scelta(), tr("Imposta volumi di coda, braccio, margine statico e parti mobili tipici"))
        self.cat.addItems(PROPOSTI)
        self.cat.activated.connect(lambda _: self.categoria.emit(self.cat.currentText()))
        self.conf = s.riga(tr("Configurazione"), Scelta(), tr("Classica = coda dietro. Senza coda = tuttala e delta, con elevoni al posto degli alettoni"))
        self.conf.addItems(CONFIGURAZIONI)
        self.conf.activated.connect(lambda _: self._metti("config", self.conf.currentText()))
        self.tipo = s.riga(tr("Tipo di coda"), Scelta(), tr("Convenzionale, a T, a croce o a V"))
        self.tipo.addItems(TIPI_CODA)
        self.tipo.activated.connect(lambda _: self._metti("coda_tipo", self.tipo.currentText()))
        self._campo(s, "diedro_vcoda", tr("Angolo dei pannelli a V"), 0, 60, 1, 0, "°", tr("Di ogni pannello rispetto all'orizzontale. 0 = automatico: quello che dà le superfici chieste dai volumi di coda.\nAngoli usuali: 35-45°"))
        self.campi["diedro_vcoda"].setSpecialValueText(tr("automatico"))
        self._gruppo(s, "Modello")
        self.guida = QPushButton(tr("Nuovo modello guidato…"))
        self.guida.setToolTip(tr("Dalle misure al profilo consigliato e al longherone, un passo alla volta"))
        s.larga(self.guida)
        self.ricalca = QPushButton(tr("Da foto o disegno…"))
        self.ricalca.setToolTip(tr("Ricalca ala, fusoliera e coda sopra le immagini del modello, visto dall'alto e di fianco"))
        s.larga(self.ricalca)
        l.addWidget(s)

        s = Sezione_("Ala")
        self.ap = s.riga(tr("Apertura"), Numero(50, 20000, 50, 0, "mm"), tr("Somma delle due semiali. Cambiandola, tutte le stazioni si spostano in proporzione.\nLa distanza tra le radici, scelta con «Larghezza all'ala», si aggiunge"))
        self.ap.valueChanged.connect(self._apertura)
        self.pia = s.riga("Pianta", Scelta(), tr("A curva = ellittica o simile: la forma si disegna in Ala > Disegno"))
        self.pia.addItems([tr("A sezioni"), tr("A curva (ellittica)"), tr("Disegnata")])
        self.pia.activated.connect(lambda i: self.pianta.emit(i))
        self._bordo(s, "bordo_ala", tr("Rivestimento compreso."))
        s.larga(QLabel(tr("Sezioni dalla radice all'estremità (mm e gradi)"), objectName="nota"))
        self.tab = QTableWidget(0, 6)
        self.tab.setHorizontalHeaderLabels(["y", tr("corda"), tr("BA"), tr("diedro"), tr("sverg."), tr("profilo")])
        for i, t in enumerate([tr("Distanza dalla radice della semiala"), tr("Corda"), tr("Arretramento del bordo d'attacco rispetto alla radice"),
                               tr("Diedro del pannello che parte da qui"), tr("Svergolamento: positivo = naso in su"), tr("Profilo")]):
            self.tab.horizontalHeaderItem(i).setToolTip(tr(t))
        self.tab.verticalHeader().hide()
        self.tab.setSelectionMode(QTableWidget.SingleSelection)
        h = self.tab.horizontalHeader()
        h.setMinimumSectionSize(30)
        for i, q in enumerate((52, 52, 50, 56, 50)):
            h.resizeSection(i, q)
        h.setSectionResizeMode(5, QHeaderView.Stretch)
        s.larga(self.tab)
        self.b_prof = s.larga(QPushButton(tr("Cambia profilo…")))
        self.b_prof.setToolTip(tr("Elenco dei profili consigliati e di tutta la libreria, con il confronto. Per tutta l'ala o per una sezione"))
        self.b_prof.clicked.connect(lambda: self.profilo.emit("ala"))
        r = QWidget()
        rl = QHBoxLayout(r)
        rl.setContentsMargins(0, 0, 0, 0)
        for t, f in ((tr("Aggiungi sezione"), self._aggiungi), (tr("Togli sezione"), self._togli)):
            b = QPushButton(tr(t))
            b.clicked.connect(f)
            rl.addWidget(b)
        s.larga(r)
        l.addWidget(s)

        s = Sezione_(tr("Flap e alettoni"), False)
        self.senza_al = s.larga(QCheckBox(tr("Senza alettoni né flap")))
        self.senza_al.setToolTip(tr("Come nei RES: si vira con il direzionale, e il diedro inclina l'ala"))
        self.senza_al.toggled.connect(lambda v: self._metti("senza_alettoni", v))
        self.interni = s.larga(QCheckBox(tr("Flap interni davanti agli elevoni")))
        self.interni.setToolTip(tr("Tra la radice e gli elevoni, per fasi di volo e atterraggio. La scheda Flap interni dice quanto farli lunghi e che angoli usare"))
        self.interni.toggled.connect(lambda v: self._metti("flap_interni", v))
        self.al_fl = s.larga(QCheckBox(tr("Gli alettoni seguono i flap")))
        self.al_fl.setToolTip(tr("Nelle fasi di volo tutto il bordo d'uscita si muove insieme: più portanza in volo lento. Senza spunta si muovono solo i flap e gli alettoni restano al rollio: "
                              "la velocità di stallo sale di poco"))
        self.al_fl.toggled.connect(lambda v: self._metti("alettoni_flap", v))
        self._gruppo(s, "Mobili")
        self._gruppo(s, "Freni")
        self.t_mob = s.larga(QLabel(objectName="nota", wordWrap=True))
        self.cambiato.connect(self._lunghezze_mobili)
        l.addWidget(s)
        s = Sezione_("Fusoliera")
        self.forma = s.riga(tr("Forma tipo"), Scelta(), tr("Con lunghezza, larghezza, altezza e trave basta a stimare resistenza, stabilità e baricentro"))
        self.forma.addItems(list(FORME))
        self.forma.activated.connect(lambda _: self._forma())
        self._campo(s, *C["Fusoliera"][0])
        self.t_lung = s.larga(QLabel(objectName="nota", wordWrap=True))
        self.b_lung = s.larga(QPushButton())
        self.b_lung.setToolTip(tr("Porta la fusoliera alla lunghezza consigliata e sposta in proporzione ala, componenti e zavorra"))
        self.b_lung.clicked.connect(self._lunghezza)
        self.b_scala = s.larga(QPushButton())
        self.b_scala.clicked.connect(self._in_scala)
        self.b_coda = s.larga(QPushButton(tr("Allinea la fusoliera alla coda")))
        self.b_coda.setToolTip(tr("Allunga o accorcia la fusoliera dietro l'ala finché finisce sotto i piani di coda. Ala, coda e bracci in mm non si muovono"))
        self.b_coda.clicked.connect(self._allinea)
        self.cambiato.connect(self._consiglio)
        for q in C["Fusoliera"][1:]:
            self._campo(s, *q)
        l.addWidget(s)

        s = Sezione_(tr("Piani di coda"))
        self.pc = s.riga(tr("Profilo"), casella_profilo())
        self.pc.editingFinished.connect(lambda: self._profilo(self.pc, None))
        self.b_prof_coda = s.larga(QPushButton(tr("Cambia profilo della coda…")))
        self.b_prof_coda.clicked.connect(lambda: self.profilo.emit("coda"))
        self._bordo(s, "bordo_coda", tr("Vale per piano orizzontale, deriva, canard e winglet."))
        self.campi["braccio"] = s.riga(tr("Braccio / fusoliera"), Numero(0.2, 1.2, 0.01, 3), tr("Dal 25% CMA dell'ala al 25% CMA della coda. PDF: 0,65 alianti, 0,60 elica anteriore"))
        self.campi["braccio"].valueChanged.connect(lambda v: self._metti("braccio", v))
        self.der = s.riga("Deriva", Scelta(), tr("Centrale = una sola deriva sulla fusoliera.\nAlle estremità = una winglet per ogni punta dell'ala.\nSenza coda la fusoliera si allunga o si accorcia di conseguenza dietro l'ala"))
        self.der.addItems(DERIVE)
        self.der.activated.connect(lambda _: self._deriva())
        self._campo(s, "braccio_v", tr("Braccio deriva / fus."), 0.05, 1.0, 0.01, 3, "", tr("Dal 25% CMA dell'ala al 25% CMA della deriva centrale"))
        self.piante = {}
        for a, testo, aiuto in (("pianta_h", tr("Pianta orizzontale"), tr("Forma dello stabilizzatore, del canard o dei pannelli a V")), ("pianta_v", tr("Pianta deriva"), tr("Forma della deriva"))):
            q = self.piante[a] = s.riga(testo, Scelta(), aiuto + tr(".\nEllittica: la cerniera resta dritta e la punta è larga il 10% della corda di radice.\nSpline: la corda segue una curva che regoli nella scheda «Coda»; anche qui la cerniera resta dritta.\nSegue la pianta dell'ala quando la cambi; poi puoi sceglierla diversa"))
            q.addItems(PIANTE_CODA)
            q.activated.connect(lambda _, a=a, q=q: self._metti(a, q.currentText()))
        self.mob = s.larga(QCheckBox(tr("Piano orizzontale tutto mobile (Vht −12,5%)")))
        self.mob.toggled.connect(lambda v: self._metti("tutto_mobile", v))
        self.fissa = s.larga(QCheckBox(tr("Deriva fissa, senza direzionale")))
        self.fissa.toggled.connect(lambda v: self._metti("deriva_fissa", v))
        self.auto = s.larga(QCheckBox(tr("Dimensiona dai volumi di coda")))
        self.auto.toggled.connect(lambda v: self._metti("coda_auto", v))
        self._gruppo(s, "Volumi")
        self._campo(s, "eq_corda", tr("Corda elevatore"), 0.1, 0.8, 0.01, 2, "", tr("Frazione della corda. PDF: 0,43 alianti, 0,45 monomotore"))
        self._campo(s, "dir_corda", tr("Corda direzionale"), 0.1, 0.8, 0.01, 2, "", tr("Frazione della corda. PDF: 0,40"))
        self._gruppo(s, "Forma")
        self._gruppo(s, "Manuale")
        l.addWidget(s)

        s = Sezione_(tr("Baricentro"))
        self.cga = s.larga(QCheckBox(tr("Calcola dal margine statico")))
        self.cga.toggled.connect(lambda v: self._metti("cg_auto", v))
        self._campo(s, "ms", tr("Margine statico"), -10, 40, 1, 1, "% CMA", tr("Distanza tra baricentro e punto neutro. PDF: 2-10%"))
        self._campo(s, "cg", tr("Baricentro dal BA"), -1000, 3000, 1, 0, "mm", tr("Dal bordo d'attacco alla radice"))
        self._campo(s, "carrello", tr("Passo carrello triciclo"), 0, 3000, 10, 0, "mm", tr("0 = assente. Serve a verificare la rotazione al decollo"))
        l.addWidget(s)

        s = Sezione_("Motore")
        self.mot = s.larga(QCheckBox(tr("Il modello ha un motore")))
        self.mot.toggled.connect(lambda v: self._metti("motore", v))
        self.carr = s.riga(tr("Carrello"), Scelta(), tr("Fisso: frena sempre.\nRetrattile: frena solo da aperto; nel simulatore si muove con G o con un interruttore della radio.\nAssente: si lancia a mano e si atterra sulla pancia"))
        self.carr.addItems(CARRELLI)
        self.carr.activated.connect(lambda _: self._metti("carrello_tipo", self.carr.currentText()))
        self._campo(s, "ventola_d", tr("Ventola intubata"), 0, 300, 1, 0, "mm", tr("Diametro della girante di un jet EDF. 0 = elica"))
        self._campo(s, "spinta", tr("Spinta statica"), 1, 100000, 50, 0, "g", tr("Misurata al banco o dai dati del costruttore"))
        self._campo(s, "elica_passo", tr("Passo elica"), 1, 40, 0.5, 1, tr("pollici"), "")
        self._campo(s, "elica_giri", tr("Giri in volo"), 500, 100000, 500, 0, tr("giri/min"), tr("La spinta cala in modo lineare fino a zero alla velocità di passo"))
        l.addWidget(s)
        l.addStretch(1)

    # ------------------------------------------------------------ costruzione
    def _campo(self, s, attr, testo, mn, mx, passo, dec, un, aiuto):
        w = s.riga(testo, (Automatico if attr in LARGHEZZE else Numero)(mn, mx, passo, dec, un), aiuto)
        w.valueChanged.connect(lambda v, a=attr: self._metti(a, v))
        self.campi[attr] = w

    def _bordo(self, s, attr, nota):
        self._campo(s, attr, tr("Spessore bordo d'uscita"), 0, 10, 0.1, 2, "mm", tr("Costante dalla radice all'estremità. 0 = quello del profilo, che cambia con la corda.\n"
                    "Il profilo si raccorda nella parte posteriore e il calcolo ne tiene conto.\n") + nota)
        self.campi[attr].setSpecialValueText(tr("come il profilo"))

    def _gruppo(self, s, nome):
        for r in C[nome]:
            self._campo(s, *r)

    # ------------------------------------------------------------ dati
    def _metti(self, attr, v):
        if self._carico or getattr(self.p, attr) == v:
            return
        prima = getattr(self.p, attr)
        if attr == "config":
            cambia_config(self.p, v)
            self.mostra(self.p)                                       # cambiano anche coda e fusoliera
        else:
            setattr(self.p, attr, v)
        for nome in ("Alettone", "Elevone") if attr == "alettone_gradi" else ():      # la corsa sta anche accanto alle leve dei servi: resta la stessa
            if nome in self.p.servi_leve:
                self.p.servi_leve = {**self.p.servi_leve, nome: [v, *self.p.servi_leve[nome][1:]]}
        if attr in ("flap_a", "alettone_da"):
            self._confine(attr, prima)
        self._visibilita()
        self.cambiato.emit()

    def _confine(self, attr, prima):
        """Flap e alettoni non si sovrappongono: il confine toccato sposta l'altro. Se erano attaccati restano attaccati quando si muove l'alettone."""
        p = self.p
        altro = "flap_a" if attr == "alettone_da" else "alettone_da"
        if p.flap_a > p.alettone_da or (attr == "alettone_da" and p.flap_a == prima):
            setattr(p, altro, getattr(p, attr))
            self._carico = True
            self.campi[altro].setValue(getattr(p, altro))
            self._carico = False

    def _lunghezze_mobili(self):
        """Lunghezza in mm di ogni parte mobile, per semiala."""
        p, mm = self.p, lambda a, b: tr("{} mm", format(max(b - a, 0) / 100 * self.p.apertura / 2, ".0f"))
        if p.senza_alettoni and not p.senza_coda:
            self.t_mob.setText(tr("L'ala non ha alettoni né flap.") + (tr(" Aerofreni {} per semiala.", mm(p.freni_da, p.freni_a)) if p.freni_a > p.freni_da else ""))
            return
        t = f"{tr('Elevone') if p.senza_coda else tr('Alettone')} {mm(p.alettone_da, p.alettone_a)}"
        if not p.senza_coda or p.flap_interni:
            t = tr("Flap {}, ", mm(p.flap_da, p.flap_a)) + minuscola(t)
            if not p.senza_coda and not any((p.flap_termica, p.flap_crociera, p.flap_veloce)):
                t += tr(". Con i flap a 0° in tutte le fasi il disegno non li mostra")
        self.t_mob.setText(tr("Lunghezza per semiala: {}.", minuscola(t)))

    def _forma(self):
        self.p.fus_forma = self.forma.currentText()
        self._visibilita()
        self.cambiato.emit()

    def _deriva(self):
        if self.der.currentText() != self.p.deriva_tipo:
            monta_deriva(self.p, self.der.currentText())
            self.mostra(self.p)
            self.cambiato.emit()

    def _consiglio(self):
        """Lunghezza consigliata: dipende da categoria e apertura, quindi si aggiorna a ogni modifica."""
        if self.p.apertura <= 0:
            return
        lo, tipica, hi = consigliata(self.p)
        L = self.p.fus_lunghezza
        esito = "" if lo <= L <= hi else tr(" (ora è più corta)") if L < lo else tr(" (ora è più lunga)")
        self.t_lung.setText(tr("Consigliata per l'apertura: {}–{} mm{}", lo, hi, esito))
        self.b_lung.setText(tr("Usa {} mm", tipica))
        self.b_lung.setVisible(abs(L - tipica) >= 1)
        scala = misure_in_scala(self.p)
        self.b_scala.setVisible(any(abs(getattr(self.p, a) - v) >= 0.5 for a, v in scala.items()))
        if scala:
            v = IN_SCALA[self.p.fus_forma]
            self.b_scala.setText(tr("Proporzioni dell'{}", v.vero))
            self.b_scala.setToolTip(tr("Con questa lunghezza la scala è 1:{}: ", decimali(format(v.lunghezza / L, ".1f"))) + ", ".join(tr("{} {} mm", n, format(scala[a], ".0f")) for n, a in ((tr("larghezza"), "fus_larghezza"), (tr("altezza"), "fus_altezza"), (tr("trave"), "fus_trave"))))
        if self.p.verifica():
            self.b_coda.setVisible(False)
            return
        dove = posto_ala(self.p), posto_deriva(self.p)
        for a, t in zip(LARGHEZZE, dove):
            si = t is not None                                        # con le derive in punta all'ala la seconda non serve
            self.campi[a].setVisible(si)
            self.campi[a].etichetta.setVisible(si)
            if si and not getattr(self.p, a):
                self.campi[a].mostra_tipico(larghezza_a(self.p, t), "forma")
        q = appoggio_coda(self.p)
        self.b_coda.setVisible(q is not None and not 0.4 <= q <= 1.2)

    def _allinea(self):
        """La fusoliera arriva al 70% della corda di radice della coda, come nei modelli di partenza."""
        ba, corda = radice_coda(self.p)
        allinea_coda(self.p, ba + 0.7 * corda)
        self.mostra(self.p)
        self.cambiato.emit()

    def mostra_fusoliera(self):
        """Aggiorna solo le misure che cambiano quando la fusoliera segue la coda: la casella che si sta modificando non perde il cursore."""
        self._carico = True
        for a in ("fus_lunghezza", "braccio", "braccio_v"):
            self.campi[a].setValue(getattr(self.p, a))
        self._carico = False
        self._consiglio()

    def _lunghezza(self):
        cambia_lunghezza(self.p, consigliata(self.p)[1])
        if self.p.senza_coda and self.p.deriva_tipo == "Centrale" and self.p.categoria != "Delta":
            self.p.braccio_v = braccio_deriva(self.p)
        self.mostra(self.p)
        self.cambiato.emit()

    def _in_scala(self):
        for a, v in misure_in_scala(self.p).items():
            setattr(self.p, a, v)
        self.mostra(self.p)
        self.cambiato.emit()

    def _apertura(self, v):
        if not self._carico:
            self.p.scala_apertura(v)
            self.mostra(self.p)
            self.cambiato.emit()

    def _visibilita(self):
        p = self.p
        classica, senza = p.config == "Classica", p.senza_coda
        v = classica and p.coda_tipo == "A V"

        def vis(nomi, si):
            for n in nomi:
                self.campi[n].setVisible(si)
                self.campi[n].etichetta.setVisible(si)
        for w, si in ((self.tipo, classica), (self.der, not classica)):
            w.setVisible(si)
            w.etichetta.setVisible(si)
        vis(["diedro_vcoda"], v)
        no_al = p.senza_alettoni and not senza
        self.senza_al.setVisible(not senza)
        vis(["flap_da", "flap_a", "flap_termica", "flap_crociera", "flap_veloce"], p.flap_interni if senza else not no_al)
        self.interni.setVisible(senza)
        self.al_fl.setVisible(not senza and not no_al)
        vis(["flap_corda", "alettone_da", "alettone_a", "alettone_gradi"], not no_al)
        vis(["freni_pos", "freni_corda", "freni_gradi"], p.freni_a > p.freni_da)
        vis(["braccio", "eq_corda"], not senza)
        vis(["braccio_v"], not classica and p.deriva_tipo == "Centrale")
        self.mob.setVisible(not senza)
        self.fissa.setVisible(not v)
        vis(["dir_corda"], not v and not p.deriva_fissa)
        vis(["vht"], p.coda_auto and not senza)
        vis(["vvt"], p.coda_auto)
        for a, si in (("pianta_h", not senza), ("pianta_v", not v)):
            self.piante[a].setVisible(si)
            self.piante[a].etichetta.setVisible(si)
        th, tv = p.pianta_h == "Trapezia", p.pianta_v == "Trapezia"       # ellisse e spline non hanno rastremazione né corda di estremità
        vis(["ar_h"], p.coda_auto and not senza)
        vis(["lam_h"], p.coda_auto and not senza and th)
        vis(["ar_v"], p.coda_auto and not v)
        vis(["lam_v"], p.coda_auto and not v and tv)
        vis(["freccia_h"], not senza)
        vis(["freccia_v"], not v)
        vis(["deriva_x"], p.config == "Classica" and not v)
        vis(["bh", "crh"], not p.coda_auto and not senza)
        vis(["cth"], not p.coda_auto and not senza and th)
        vis(["bv", "crv"], not p.coda_auto and not v)
        vis(["ctv"], not p.coda_auto and not v and tv)
        vis(["ms"], p.cg_auto)
        vis(["cg"], not p.cg_auto)
        vis(["spinta", "elica_giri", "ventola_d"], p.motore)
        vis(["elica_passo"], p.motore and not p.ventola)
        for w in (self.carr, self.carr.etichetta):
            w.setVisible(p.motore and p.categoria != "Motoaliante")

    def mostra(self, p):
        self._carico = True
        self.p = p
        self.nome.setText(p.nome)
        while self.cat.count() > len(PROPOSTI):
            self.cat.removeItem(len(PROPOSTI))
        if p.categoria not in PROPOSTI:                               # delta e canard dei progetti già salvati
            self.cat.addItem(p.categoria)
        self.cat.setCurrentText(p.categoria)
        self.ap.setValue(p.apertura)
        self.pia.setCurrentIndex(2 if ala_disegnata(p) else int(p.pianta == "Curva"))
        self.tipo.setCurrentText(p.coda_tipo)
        self.conf.setCurrentText(p.config)
        self.der.setCurrentText(p.deriva_tipo)
        self.carr.setCurrentText(p.carrello_tipo)
        if (i := self.forma.findText(RICALCATA)) >= 0 and not p.fus_dis:
            self.forma.removeItem(i)
        elif i < 0 and p.fus_dis:
            self.forma.addItem(RICALCATA)
        self.forma.setCurrentText(p.fus_forma)
        self.pc.setText(tr(p.profilo_coda))
        for a, w in self.piante.items():
            w.setCurrentText(getattr(p, a))
        for w, a in ((self.mob, "tutto_mobile"), (self.fissa, "deriva_fissa"), (self.senza_al, "senza_alettoni"), (self.interni, "flap_interni"), (self.al_fl, "alettoni_flap"), (self.auto, "coda_auto"), (self.cga, "cg_auto"), (self.mot, "motore")):
            w.setChecked(getattr(p, a))
        for a, w in self.campi.items():
            w.setValue(getattr(p, a))
        self._tabella()
        self._visibilita()
        self._consiglio()
        self._lunghezze_mobili()
        self._carico = False

    def _tabella(self):
        s = self.p.sezioni
        self.tab.setRowCount(len(s))
        for i, q in enumerate(s):
            for j, (a, mn, mx, d) in enumerate((("y", 0, 10000, 0), ("corda", 1, 3000, 0), ("x_ba", -2000, 3000, 0), ("diedro", -30, 60, 1), ("svergolo", -10, 10, 1))):
                w = Numero(mn, mx, 1, d)
                w.setStyleSheet("border:none;border-radius:0;padding:0 2px")
                w.setValue(getattr(q, a))
                if (i == 0 and a in ("y", "x_ba")) or (i == len(s) - 1 and a == "diedro") or (self.p.pianta == "Curva" and a in ("corda", "x_ba")):
                    w.setEnabled(False)
                w.valueChanged.connect(lambda v, i=i, a=a: self._cella(i, a, v))
                w.riga = w.lineEdit().riga = i
                w.installEventFilter(self)
                w.lineEdit().installEventFilter(self)
                self.tab.setCellWidget(i, j, w)
            c = casella_profilo(q.profilo)
            c.setStyleSheet("border:none;padding:0 2px")
            c.setCursorPosition(0)
            c.riga = i
            c.installEventFilter(self)
            c.editingFinished.connect(lambda c=c, i=i: self._profilo(c, i))
            self.tab.setCellWidget(i, 5, c)
            self.tab.setRowHeight(i, 28)
        self.tab.setFixedHeight(28 * len(s) + self.tab.horizontalHeader().sizeHint().height() + 4)

    def eventFilter(self, w, e):
        if e.type() == QEvent.FocusIn and hasattr(w, "riga"):
            self._riga = w.riga
        return False

    def _cella(self, i, a, v):
        if self._carico:
            return
        setattr(self.p.sezioni[i], a, v)
        if a == "y" and i == len(self.p.sezioni) - 1:
            self._carico = True
            self.ap.setValue(2 * v)
            self._carico = False
        if a == "y" and self.p.pianta == "Curva":                       # corda e bordo d'attacco seguono la curva
            aggiorna(self.p)
            self._carico = True
            for k, q in enumerate(self.p.sezioni):
                self.tab.cellWidget(k, 1).setValue(q.corda)
                self.tab.cellWidget(k, 2).setValue(q.x_ba)
            self._carico = False
        self.cambiato.emit()

    def _profilo(self, w, i):
        if self._carico:
            return
        prec = self.p.profilo_coda if i is None else self.p.sezioni[i].profilo
        nome = w.text().strip()
        if nome == prec:
            return
        try:
            nome = nome if nome in self.p.profili_personali else nome.lower().replace(" ", "")
            carica(nome, self.p.profili_personali)
        except Exception:
            w.setText(prec)
            w.setToolTip(tr("«{}» non è in libreria: ho rimesso {}", nome, prec))
            return
        w.setText(nome)
        if i is None:
            self.p.profilo_coda = nome
        else:
            self.p.sezioni[i].profilo = nome
        self.cambiato.emit()

    def _aggiungi(self):
        s = self.p.sezioni
        i = self._riga
        i = i if 0 <= i < len(s) - 1 else len(s) - 2
        a, b = s[i], s[i + 1]
        s.insert(i + 1, Sezione(*[round((getattr(a, k) + getattr(b, k)) / 2, 1) for k in ("y", "corda", "x_ba")], a.diedro, round((a.svergolo + b.svergolo) / 2, 1), a.profilo))
        aggiorna(self.p)
        self.mostra(self.p)
        self.cambiato.emit()

    def _togli(self):
        s = self.p.sezioni
        i = self._riga
        i = i if 0 < i < len(s) - 1 else len(s) - 2
        if len(s) > 2:
            s.pop(i)
            self.mostra(self.p)
            self.cambiato.emit()

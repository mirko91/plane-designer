"""Scheda Simulatore: il modello del progetto in volo, disegnato dalla scheda grafica (`gpu.py`) o, dove non c'è, con QPainter."""
import copy
import gc
import sys

import numpy as np
from PySide6.QtCore import QElapsedTimer, QEvent, QLineF, QPointF, QRectF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSlider, QAbstractSpinBox, QApplication, QCheckBox, QComboBox,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSlider, QVBoxLayout, QWidget)

from ..lingua import tr
from ..calcolo.simulatore import CORSE, DT, FLAP_MAX, LUOGHI, PILOTAGGI, Aria, Volo, a_flettere
from ..calcolo.prestazioni import G0, analizza, tratto_flap, tratto_freni
from ..calcolo.mobili import rollio_pieno
from ..calcolo.radio import differenziale
from ..calcolo.registro import Percorso, calcolata
from ..calcolo.stabilita import con_baricentro, con_massa
from . import gpu
from .lavoro import Calcoli, aereo_di
from .moduli import Numero, Scelta
from .pagine import Tabella, n, nome_fase, riquadro, scorri
from .radiocomando import SEGUENTE, DialogoRadio, Radiocomando, opzioni
from .registro import DialogoVoli
from .scenario import LUCE_CIELO, LUCE_PRATO, LUCE_SOLE, SOLE, Scenario, vernicia
from .stabilita import Fascia
from .stallo import colori_carico
from .suono import Altoparlante, Sintesi
from .tema import CIELO, FONDO, RAGGIO, STACCATO
from .vista3d import dipingi, maglia, muovi, piega

RITARDO = 0.13                                                      # [s] con cui la visuale in coda segue il modello
OCCHIO = 0.10                                                       # ritardo con cui chi guarda da terra o di fianco segue il modello [s]
GIRO = 4.0                                                          # quanto in fretta si gira il pilota a terra [rad/s]
PRUA = 0.33                                                         # quanto ci mette la visuale in coda a girarsi con il modello [s]
CAMERE = ["Pilota a terra", "In coda", "Da fermo a fianco"]
ZOOM = 0.4, 5.0                                                     # ingrandimento minimo e massimo della visuale
ZUMA = {Qt.Key_Plus: 1.15, Qt.Key_Equal: 1.15, Qt.Key_Minus: 1 / 1.15, Qt.Key_Underscore: 1 / 1.15, Qt.Key_0: None}
TASTI = {Qt.Key_Left: ("rollio", -1), Qt.Key_Right: ("rollio", 1), Qt.Key_Down: ("beccheggio", 1), Qt.Key_Up: ("beccheggio", -1),
         Qt.Key_A: ("imbardata", -1), Qt.Key_D: ("imbardata", 1), Qt.Key_W: ("gas", 1), Qt.Key_S: ("gas", -1)}
AIUTO = (tr("Frecce: ← → rollio, ↓ cabra, ↑ picchia · A D direzionale · W S motore · F flap · B aerofreni o butterfly · G carrello retrattile · T sgancia il cavo · C visuale · + − zoom, 0 normale · Q E baricentro avanti e indietro · Spazio vola o pausa · R rilancia. "
         "Oppure trascina con il mouse: il disegno diventa lo stick."))


def _con_flessione(a):
    """Prepara in secondo piano anche la flessibilità dell'ala, che usa i conti della struttura."""
    a_flettere(a)
    if tratto_flap(a.p):                                                # tabelle dei profili con i flap: girando il potenziometro non si aspetta
        b = copy.copy(a)                                              # quello del modello ha un suo stato
        for g in (-FLAP_MAX, FLAP_MAX):
            b.planata(None, g)
    return a


class _Scena:
    """Mondo, modello e strumenti, uguali per la scheda grafica e per il processore. Tiene il tempo: la fisica avanza a passi fissi, il disegno quando può."""

    pittore = None                                                  # gpu.Pittore quando disegna la scheda grafica

    def __init__(self):
        super().__init__()
        self.setMinimumSize(350, 340)
        self.setFocusPolicy(Qt.StrongFocus)
        self.volo = self.M = None
        self.pausa, self.camera, self.colora, self.zoomate = True, 1, False, [1.0] * len(CAMERE)
        self.premuti, self.stick, self.presa = set(), np.zeros(4), None
        self.resto, self.attesa = 0.0, ""
        self.trascorso, self.meta, self.ferma = 0.0, None, False     # tempo dall'ultimo disegno, dove tendeva la visuale, memoria congelata
        self.orologio = QTimer(self, interval=16)
        self.orologio.setTimerType(Qt.PreciseTimer)
        self.orologio.timeout.connect(self._avanza)
        self.cronometro = QElapsedTimer()
        self.sposta = lambda mm: None                               # tasti del baricentro
        self.cambio = lambda: None                                  # la scheda aggiorna pulsanti ed elenchi
        self.cam, self.scenario, self.mostra_termiche, self.con_scia = None, None, True, True
        self.calcoli = Calcoli(self)
        self.calcoli.fallito.connect(lambda t: setattr(self, "attesa", t))
        self.radio, self.cerca_tra, self.tasto_radio = Radiocomando(), 0.0, False
        self.con_radio = False
        self.suono = Sintesi()
        self.cassa = Altoparlante(self.suono)
        self.con_vario, self.vz = False, (-1.0, 0.0, 0.0)           # variometro acceso; istante, salita e rollio scritti sul cruscotto
        self.guarda, self.t_sguardo = (0.0, 0.4), -10.0               # direzione e altezza dello sguardo del pilota [rad]
        self.basi = 0
        self.da_radio = {}
        self.collegato = lambda: None                               # la scheda scrive se il radiocomando c'è

    # ------------------------------------------------------------ modello e tempo
    def modello(self, r):
        """Facce in assi corpo, in metri, attorno al baricentro."""
        self.r = r
        self.M, self.M_media, self.M_rada = (vernicia(maglia(r, rada, False, media), r.m.p) for rada, media in ((False, False), (False, True), (True, False)))

    def showEvent(self, e):
        self.cronometro.restart()
        self.orologio.start()
        QApplication.instance().installEventFilter(self)
        QTimer.singleShot(0, self.setFocus)                         # i tasti funzionano appena si apre la scheda

    def hideEvent(self, e):
        self.orologio.stop()
        QApplication.instance().removeEventFilter(self)
        self.pausa = True
        self.cassa.spegni()
        self._congela(False)
        self.cambio()

    def _congela(self, si):
        """In volo la pulizia periodica della memoria di Python non ripassa tutto il programma: bloccherebbe il disegno per 30 ms."""
        if si != self.ferma:
            self.ferma = si
            if si:
                gc.collect()
                gc.freeze()
            else:
                gc.unfreeze()

    def eventFilter(self, q, e):
        """I tasti di volo valgono anche con il fuoco altrove, tranne dove servono a scrivere o a scegliere."""
        if e.type() != QEvent.KeyPress or q is self or q is not QApplication.focusWidget() or q.window() is not self.window():
            return False
        if isinstance(q, QAbstractSpinBox):
            nostro = e.key() == Qt.Key_Space                        # in un numero lo spazio non serve
        else:
            nostro = (e.key() in TASTI or e.key() in ZUMA or e.key() in (Qt.Key_Space, Qt.Key_R, Qt.Key_C, Qt.Key_F, Qt.Key_B, Qt.Key_T, Qt.Key_G)) and not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier) \
                and not isinstance(q, (QLineEdit, QComboBox, QAbstractButton, QAbstractSlider, QAbstractItemView))
        if nostro:
            self.setFocus()
            self.keyPressEvent(e)
        return nostro

    def focusOutEvent(self, e):
        self.premuti.clear()
        super().focusOutEvent(e)

    def _avanza(self):
        dt = min(self.cronometro.restart() / 1000, 0.05)
        v = self.volo
        if v is None:
            return
        self._radio(dt)
        self._comandi(dt)
        self.trascorso += dt
        if not self.pausa and not v.esito and self.scenario is not None and self.scenario.pronto:
            cavo = v.cavo
            self.resto += dt
            while self.resto >= DT:
                v.passo()
                self.resto -= DT
            if cavo and not v.cavo:
                self.cambio()
            if v.basi != self.basi:                                 # superata una base del percorso
                self.basi = v.basi
                if v.basi:
                    self.suono.base(v.percorso is not None and v.percorso.stato == "finito")
            if v.esito:
                self.resto = 0.0
                self.cambio()
        self._suona()
        self.update()

    def _suona(self):
        """Il suono arriva dove sta chi guarda: da terra si attenua con la distanza e cambia tono quando il modello passa."""
        v, s = self.volo, self.suono
        if self.pausa or v.esito or v.st is None or s.volume <= 0:
            s.tace()
            return
        self.cassa.accendi()
        d = self.C - v.pos if getattr(self, "C", None) is not None else np.zeros(3)
        lontano = float(np.linalg.norm(d))
        terra = self.camera == 0                                    # le altre visuali seguono il modello
        ala = v.aereo.ala
        s.regola(float(np.linalg.norm(v.st.V)), v.elica.giri, getattr(v.elica, "n0", 1.0), lontano if terra else 0.0, float(v.vel @ d) / max(lontano, 1.0) if terra else 0.0,
                 float(v.st.distacco[ala].mean()), v.aereo.m.w.cma, carico=float(v.acc[2]) / G0, freni=v.freni, gas=v.comandi["gas"],
                 quota=float(v.pos[2] - v.aria.quota(v.pos[0], v.pos[1])) if terra else None, brezza=v.aria.vento if terra else 0.0, ventola=v.aereo.p.ventola)
        # Come VarioS3 segue la velocità verticale vera, senza compensare le variazioni di velocità; a terra tace
        s.vario = v.salita if self.con_vario and not v.a_terra else None

    def _radio(self, dt):
        """Il radiocomando si collega e si scollega da solo; il primo pulsante rilancia."""
        q, v = self.radio, self.volo
        self.cerca_tra -= dt
        prima = self.con_radio
        if q.d is None and self.cerca_tra <= 0:
            self.cerca_tra = 1.0
            if q.aggiorna():
                self.collegato()
        self.da_radio = q.comandi()
        self.con_radio = q.in_uso
        if self.con_radio != prima:
            self.collegato()
        if prima and q.d is None and not self.pausa:
            self.avvia(False)                                       # cavo staccato in volo: si ferma invece di volare senza comandi
        v.lineare = bool(self.da_radio)
        giu = bool(self.da_radio and q.primo_libero and q.pulsanti and q.pulsanti[0])
        if giu and not self.tasto_radio:
            self.rilancia()
        self.tasto_radio = giu
        self._interruttori(q.azioni())
        g = q.flap() if self.da_radio else 0.0                        # staccata la radio restano i flap della fase
        if g is not None and v.ha_flap and (abs(g - v.flap_piu) > 0.25 or g != v.flap_piu and g == 0):      # il tremolio del potenziometro non conta
            v.imposta_flap(g)
        if "fase" in self.da_radio and "fase" not in q.regola.interruttori:      # calibrazioni di prima: un asse per le fasi
            f = list(v.aereo.fasi())
            k = f[int(np.clip(round((self.da_radio["fase"] + 1) / 2 * (len(f) - 1)), 0, len(f) - 1))]
            if k != v.fase:
                v.imposta_fase(k)
                self.cambio()

    def _interruttori(self, azioni):
        """Applica gli interruttori del radiocomando. Una posizione vale finché resta lì; vola, rilancia e «la seguente» solo quando si muove."""
        v = self.volo
        for k, voce, scatto in azioni:
            if k == "rilancia":
                if scatto:
                    self.rilancia()
                continue
            if k == "vola":
                vola = self.pausa if voce == SEGUENTE else voce == "vola"
                if scatto and vola == self.pausa:
                    self.avvia(vola)
                continue
            if k == "cavo":
                if scatto:
                    v.sgancia()
                continue
            if k == "carrello":                                       # solo quando si muove: così un interruttore dimenticato su «su» non lo chiude dopo il decollo
                if scatto:
                    v.carrello = ("su" if v.giu else "giù") if voce == SEGUENTE else voce
                continue
            if k == "snap":
                v.snap_acceso = not v.snap_acceso if voce == SEGUENTE else voce == "acceso"
                continue
            voci = list(v.aereo.fasi()) if k == "fase" else opzioni(k)
            ora = v.fase if k == "fase" else voci[self.camera] if k == "visuale" else voci[int(v.comandi["freni"] > 0.5)] if k == "freni" else getattr(v, k)
            if voce == SEGUENTE:
                voce = voci[(voci.index(ora) + 1) % len(voci)] if ora in voci else voci[0]
            if voce == ora or voce not in voci:                       # la tuttala ha una fase sola
                continue
            if k == "fase":
                v.imposta_fase(voce)
            elif k == "visuale":
                self.camera, self.cam = voci.index(voce), None
            elif k == "freni":
                v.comandi["freni"] = float(voci.index(voce))
            else:
                setattr(v, k, voce)
            self.cambio()

    def _comandi(self, dt):
        """Con i tasti lo stick si muove in modo graduale e torna al centro da solo; il motore resta dove lo lasci."""
        c = self.volo.comandi
        if self.da_radio:                                           # gli stick veri arrivano così come sono: niente rampe
            for k in ("rollio", "beccheggio", "imbardata"):
                c[k] = self.da_radio.get(k, 0.0)
            if "gas" in self.da_radio:
                c["gas"] = self.da_radio["gas"] if self.volo.aereo.p.motore else 0.0
                if not self.volo.aereo.p.motore and "freni" not in self.radio.regola.interruttori:      # negli alianti lo stick del motore, tutto indietro, apre gli aerofreni
                    c["freni"] = 1.0 - self.da_radio["gas"]
            return
        voluto = dict(rollio=0.0, beccheggio=0.0, imbardata=0.0)
        for t in self.premuti:
            k, s = TASTI[t]
            if k == "gas":
                c["gas"] = float(np.clip(c["gas"] + 0.9 * dt * s, 0, 1)) if self.volo.aereo.p.motore else 0.0
            else:
                voluto[k] += s
        if self.presa is not None:
            voluto["rollio"], voluto["beccheggio"] = self.stick[:2]
        for k, x in voluto.items():
            lento = 0.5 if k == "beccheggio" else 1.0                # tenendo premuto il tasto si cabra per gradi
            passo = (12 if self.presa is not None else 3.2 * lento if x else 5.5) * dt
            c[k] = float(c[k] + np.clip(x - c[k], -passo, passo))

    def keyPressEvent(self, e):
        if e.key() in TASTI and not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            self.premuti.add(e.key())
            if self.pausa and self.volo and not self.volo.esito and not e.isAutoRepeat():
                self.avvia(True)
        elif e.key() in (Qt.Key_Q, Qt.Key_E) and not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            self.sposta(-1 if e.key() == Qt.Key_Q else 1)            # anche tenendo premuto
        elif e.key() in ZUMA and not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            self.ingrandisci(ZUMA[e.key()])                          # anche tenendo premuto
        elif e.isAutoRepeat() or self.volo is None:
            pass
        elif e.key() == Qt.Key_Space:
            self.vola()
        elif e.key() == Qt.Key_R:
            self.rilancia()
        elif e.key() == Qt.Key_C:
            self.camera, self.cam = (self.camera + 1) % len(CAMERE), None
            self.cambio()
        elif e.key() == Qt.Key_B:
            c = self.volo.comandi
            c["freni"] = 0.0 if c["freni"] else 1.0
        elif e.key() == Qt.Key_G:
            self.volo.carrello = "su" if self.volo.giu else "giù"
        elif e.key() == Qt.Key_T:
            self.volo.sgancia()
        elif e.key() == Qt.Key_F:
            f = list(self.volo.aereo.fasi())
            self.volo.imposta_fase(f[(f.index(self.volo.fase) + 1) % len(f)])
            self.cambio()
        else:
            return super().keyPressEvent(e)
        e.accept()

    def keyReleaseEvent(self, e):
        if e.key() in TASTI and not e.isAutoRepeat():
            self.premuti.discard(e.key())

    def vola(self):
        """Spazio e pulsante Vola: parte, si ferma, e a volo finito rilancia."""
        if self.volo and self.volo.esito:
            self.rilancia()
        else:
            self.avvia(self.pausa)

    def avvia(self, si=True):
        if si and self.volo and self.volo.esito:
            self.volo.lancia()
        self.pausa = not si
        self.resto = 0.0
        self._congela(si)
        self.cambio()

    def rilancia(self):
        if self.volo:
            self.volo.lancia()
            self.cam = None
            self.avvia(True)

    def mousePressEvent(self, e):
        self.setFocus()
        self.presa, self.stick[:] = e.position(), 0
        if self.pausa and self.volo and not self.volo.esito:
            self.avvia(True)

    def mouseMoveEvent(self, e):
        if self.presa is not None:
            d = e.position() - self.presa
            self.stick[:2] = np.clip([d.x() / 130, d.y() / 160], -1, 1)

    def mouseReleaseEvent(self, e):
        self.presa = None

    def wheelEvent(self, e):
        self.ingrandisci(1.0015 ** e.angleDelta().y())

    @property
    def zoom(self):
        """Ingrandimento della visuale in uso: ognuna ricorda il suo."""
        return self.zoomate[self.camera]

    def ingrandisci(self, k=None):
        """Moltiplica lo zoom per k; senza k torna a 1."""
        z = 1.0 if k is None else float(np.clip(self.zoom * k, *ZOOM))
        self.zoomate[self.camera] = 1.0 if abs(z - 1) < 0.02 else z
        self.cambio()
        self.update()

    # ------------------------------------------------------------ prospettiva
    def _insegue(self, voluta, ritardo):
        """Porta `cam` verso il punto voluto con un ritardo esatto, anche se i quadri non hanno tutti la stessa durata."""
        dt = self.trascorso
        if self.cam is None or self.meta is None:
            self.cam = voluta
        elif dt > 0:
            scia = (voluta - self.meta) / dt * ritardo
            self.cam = voluta - scia + (self.cam - self.meta + scia) * np.exp(-dt / ritardo)
        self.meta, self.trascorso = voluta, 0.0

    def _camera(self):
        """Posizione, assi (destra, su, avanti) e focale in pixel."""
        v, W, H = self.volo, self.width(), self.height()
        b = v.aereo.b
        if self.camera == 1:
            # Segue la prua con calma: copiandola, ogni scodinzolio muoverebbe tutto lo sfondo e il modello sembrerebbe senza peso. In verticale
            # la prua orizzontale quasi sparisce e non conta: la vista non si ribalta
            dt, giu = self.trascorso, v.R[:, 0] * [1, 1, 0]
            if self.cam is None or self.meta is None or np.linalg.norm(self.prua) < 0.05:
                self.prua = giu / max(np.linalg.norm(giu), 1e-3)
            elif dt > 0:
                self.prua = self.prua + (giu - self.prua) * (1 - np.exp(-dt / PRUA))
            d = self.prua / max(np.linalg.norm(self.prua), 1e-3)
            voluta = self.pos + d * 2.6 * b + [0, 0, 0.55 * b]
            self._insegue(voluta, RITARDO)
            C, mira, f = self.cam, self.pos + [0, 0, 0.1 * b], 0.95 * W * self.zoom
        else:
            if self.camera == 0:
                C = np.array([0.0, 0.0, float(v.aria.quota(0, 0)) + 1.7])
            else:                                                   # si sposta con il modello, sempre di lato
                C = self.pos + np.array([-3.2 * b, 0.0, 0.5 * b])
            # L'occhio insegue: con il modello sempre inchiodato al centro, contro il cielo sembrava fermo a qualunque velocità
            self._insegue(self.pos, OCCHIO)
            dist = np.linalg.norm(self.pos - C)
            # Da terra il pilota «zooma» con gli occhi: il modello non diventa mai un punto
            f = float(np.clip(0.18 * W * dist / b, 0.75 * W, 7 * W)) * self.zoom if self.camera == 0 else 0.9 * W * self.zoom
            resta = self.cam - self.pos                             # mai oltre un terzo dello schermo, nemmeno in un passaggio veloce e vicino
            mira = self.pos + resta / np.hypot(1, np.linalg.norm(resta) * f / (0.3 * H * dist))
        C = np.array([C[0], C[1], max(C[2], float(v.aria.quota(C[0], C[1])) + 0.5)])
        av = mira - C
        av = av / max(np.linalg.norm(av), 1e-6)
        dx = np.cross(av, [0, 0, 1.0])
        dx = dx / max(np.linalg.norm(dx), 1e-6)
        return C, np.stack([dx, np.cross(dx, av), av]), f

    def _sguardo(self):
        """Il pilota segue il modello con testa e corpo, senza girarsi più in fretta di una persona."""
        v, P = self.volo, self.pos - [0.0, 0.0, float(self.volo.aria.quota(0, 0)) + 1.6]
        verso, alto = float(np.arctan2(P[1], P[0])), float(np.arctan2(P[2], max(np.hypot(P[0], P[1]), 0.1)))
        dt, self.t_sguardo = v.t - self.t_sguardo, v.t
        if 0 <= dt < 1:
            manca = (verso - self.guarda[0] + np.pi) % (2 * np.pi) - np.pi
            verso = self.guarda[0] + float(np.clip(manca, -GIRO * dt, GIRO * dt))
        self.guarda = verso, alto

    def _proietta(self, P):
        Q = (np.asarray(P, float) - self.C) @ self.B.T
        w = Q[..., 2]
        k = self.f / np.maximum(w, 1e-3)
        return self.width() / 2 + Q[..., 0] * k, self.height() / 2 - Q[..., 1] * k, w

    # ------------------------------------------------------------ disegno
    def _dipingi(self, g):
        g.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        if self.volo is None:
            g.fillRect(self.rect(), QColor(CIELO))
            self._scritta(g, self.attesa or tr("Preparo il modello…"), "")
            return
        if not self._paesaggio():
            g.fillRect(self.rect(), QColor(CIELO))
            self._scritta(g, self.attesa or tr("Preparo il paesaggio…"), "")
            return
        # La fisica va a passi fissi: il tempo che avanza dall'ultimo passo si aggiunge qui, altrimenti lo sfondo tremerebbe
        self.pos = self.volo.pos + self.resto * self.volo.vel
        self.C, self.B, self.f = self._camera()
        dove = float((self.pos - self.C) @ self.B[2])                 # distanza del modello lungo la vista
        self._sguardo()
        self._mondo(g, W, H, dove)
        self._dietro_il_ciglio(g, self.volo.pos * [1, 1, 0] + [0, 0, float(self.volo.aria.quota(*self.volo.pos[:2]))], 0.3, self._ombra)
        self._scia(g)
        if self.volo.percorso:
            self._basi(g, self.volo)
        if self.volo.cavo:
            self._cavo(g, self.volo)
        self._dietro_il_ciglio(g, self.pos, 0.6 * self.volo.aereo.b, self._aereo)
        self.scenario.oggetti(g, W, H, self.C, self.B, self._proietta, self.f, a=dove, guarda=self.guarda)
        self._strumenti(g, W, H)
        v = self.volo
        if v.esito:
            self._scritta(g, v.esito, tr("Spazio per rilanciare"))
        elif self.pausa:
            self._scritta(g, tr("In pausa") if v.t > 0.1 else tr("Pronto al lancio"), tr("Spazio per volare, oppure trascina sul disegno"))
        elif v.a_terra and not v.volato and v.comandi["gas"] < 0.05:
            self._scritta(g, tr("Pronto al decollo"), tr("Tieni premuto W, poi ↓ per staccare"))

    def _paesaggio(self):
        """True se il paesaggio del luogo scelto è pronto; altrimenti lo prepara in secondo piano."""
        aria = self.volo.aria
        if self.scenario is None or self.scenario.luogo != aria.luogo:
            self.scenario = s = Scenario(aria)

            def fatto(_):
                s.finisci()
                self.update()
            self.calcoli.chiedi(s._prato, fatto, True)
        return self.scenario.pronto

    def _dietro_il_ciglio(self, g, P, raggio, disegna):
        """Chiama `disegna` lasciando fuori ciò che il pendio nasconde a chi guarda."""
        self.ciglio = c = self.scenario.ciglio(self.C, P, raggio)
        if c is False:
            return
        if c:
            g.save()
            g.setClipPath(self.scenario.sopra(c, self.width(), self.height(), self.B, self.f))
        disegna(g)
        if c:
            g.restore()

    def _mondo(self, g, W, H, dove):
        aria, q = self.volo.aria, self.scenario
        if self.pittore:
            q.cielo(g, W, H, self.B, self.f, self.volo.t, aria.vento)
            g.beginNativePainting()
            self.pittore.terreno(q, W, H, self.devicePixelRatioF(), self.C, self.B, self.f)
            g.endNativePainting()
        else:
            terreno = q.terreno(W, H, self.C, self.B, self.f)        # si calcola mentre si dipinge il cielo
            q.cielo(g, W, H, self.B, self.f, self.volo.t, aria.vento)
            terreno(g)
        q.oggetti(g, W, H, self.C, self.B, self._proietta, self.f, da=dove, guarda=self.guarda)
        if aria.luogo == "Termiche" and self.mostra_termiche:
            self._termiche(g, aria)
        self._dietro_il_ciglio(g, np.array([8.0, 12.0, float(aria.quota(8, 12)) + 1.5]), 1.5, lambda g: self._manica(g, aria))

    def _termiche(self, g, aria):
        """Dove l'aria sale salgono dei cerchi: nella realtà lo dicono solo gli uccelli."""
        a = np.linspace(0, 2 * np.pi, 25)
        for i, (_, _, R, f) in enumerate(aria.termiche):
            for k in range(4):
                h = (self.volo.t * f * 1.5 + 35 * k) % 140
                cx, cy = aria.centri(h, self.pos[:2])
                q = np.stack([cx[i] + 0.7 * R * np.cos(a), cy[i] + 0.7 * R * np.sin(a), 0 * a + h], 1)
                px, py, w = self._proietta(q)
                if w.min() > 1:
                    g.setPen(QPen(QColor(255, 255, 255, int(110 * (1 - h / 140))), 1.5))
                    g.setBrush(Qt.NoBrush)
                    g.drawPolyline(QPolygonF([QPointF(*q) for q in zip(px, py)]))
        g.setPen(Qt.NoPen)

    def _manica(self, g, aria):
        """Manica a vento accanto al pilota: si alza con la velocità."""
        z = float(aria.quota(8, 12))
        k = min(aria.vento / 9, 1)
        giu = np.array([k, 0, -np.sqrt(1 - k * k) if k < 1 else 0.0])
        P = np.array([[8, 12, z], [8, 12, z + 3], [8, 12, z + 3] + 1.4 * giu])
        x, y, w = self._proietta(P)
        if w.min() > 0.5:
            g.setPen(QPen(QColor("#5b6976"), 2))
            g.drawLine(QPointF(x[0], y[0]), QPointF(x[1], y[1]))
            g.setPen(QPen(QColor(STACCATO), float(np.clip(0.28 * self.f / w[1], 2, 40)), Qt.SolidLine, Qt.FlatCap))
            g.drawLine(QPointF(x[1], y[1]), QPointF(x[2], y[2]))

    def _basi(self, g, v):
        """Due paline per base, in fila: quando si vedono sovrapposte si è sul piano della base. Quella da raggiungere è colorata."""
        p = v.percorso
        for lato in (-1, 1):
            tocca = lato == p.verso if p.verso else True
            for x in (1.0, 14.0):
                z = float(v.aria.quota(x, lato * p.BASE))

                def palina(g, x=x, z=z, y=lato * p.BASE, colore=STACCATO if tocca and p.stato != "finito" else "#5b6976"):
                    px, py, w = self._proietta(np.array([[x, y, z], [x, y, z + 4.0], [x, y, z + 3.2]]))
                    if w.min() > 0.5:
                        g.setPen(QPen(QColor("#5b6976"), 2))
                        g.drawLine(QPointF(px[0], py[0]), QPointF(px[1], py[1]))
                        g.setPen(QPen(QColor(colore), float(np.clip(0.35 * self.f / w[1], 4, 30)), Qt.SolidLine, Qt.FlatCap))
                        g.drawLine(QPointF(px[1], py[1]), QPointF(px[2], py[2]))
                self._dietro_il_ciglio(g, np.array([x, lato * p.BASE, z + 2.0]), 2.0, palina)

    def _cavo(self, g, v):
        P = np.linspace(v.cavo.base, self.pos + v.R @ v.cavo.gancio, 24)
        x, y, w = self._proietta(P)
        g.setPen(QPen(QColor(40, 44, 50, 190), 1.4))
        for i in np.where((w[1:] > 0.5) & (w[:-1] > 0.5))[0]:
            g.drawLine(QPointF(x[i], y[i]), QPointF(x[i + 1], y[i + 1]))

    def _gara(self, g, W, p):
        """Tempo e tratti del percorso F3F, in alto a destra."""
        t = f"{n(p.tempo, 1 if p.stato != 'finito' else 2)} s"
        sotto = tr("entra da una base entro {} s", n(max(p.LANCIO - p.t, 0), 0)) if p.inizio is None else tr("percorso finito") if p.stato == "finito" else tr("entra da una base") if not p.verso else tr("tratto {} di {}", p.fatti + 1, p.TRATTI)
        if p.tratti:
            sotto += tr(" · ultimo {}", n(p.tratti[-1], 2))
        g.setPen(Qt.NoPen)
        g.setBrush(QColor(12, 28, 44, 165))
        g.drawRoundedRect(QRectF(W - 202, 12, 190, 54), 8, 8)
        g.setPen(QColor("white"))
        self._testo(g, W - 24, 38, t, 20, True, True)
        g.setPen(QColor(255, 255, 255, 170))
        self._testo(g, W - 24, 57, sotto, 12, False, True)

    def _ombra(self, g):
        v = self.volo
        a = v.aereo
        p, q = a.p, a.pos
        s = a.m.s_ala[a.pos[a.m.s_ala, 1] > 0]
        s = s[np.argsort(a.pos[s, 1])]
        y = np.concatenate([[0], q[s, 1], [a.b / 2]])
        ba = np.interp(y, q[s, 1], q[s, 0] - 0.25 * a.corda[s])
        bu = np.interp(y, q[s, 1], q[s, 0] + 0.75 * a.corda[s])
        ala = np.concatenate([np.stack([ba, y, 0 * y], 1), np.stack([bu, y, 0 * y], 1)[::-1], np.stack([bu, -y, 0 * y], 1), np.stack([ba, -y, 0 * y], 1)[::-1]])
        fus = np.array([[0, -0.02, 0], [0, 0.02, 0], [p.fus_lunghezza / 1000, 0.02, 0], [p.fus_lunghezza / 1000, -0.02, 0]])
        g.setPen(Qt.NoPen)
        alto = float(v.pos[2] - v.aria.quota(v.pos[0], v.pos[1]))
        # Il sole è inclinato: l'ombra cade spostata; salendo si sfuma e si allarga
        for forma, largo in ((ala, 1.0 + 0.012 * alto), (ala, 1.0), (fus, 1.0)):
            g.setBrush(QColor(18, 28, 16, int(np.clip(95 - 1.2 * alto, 26, 95) * (0.55 if largo > 1 else 1))))
            P = self.pos + ((forma - a.cg) * largo) @ v.R.T
            for _ in range(2):
                P = P - SOLE / SOLE[2] * (P[:, 2] - v.aria.quota(P[:, 0], P[:, 1]))[:, None]
            P[:, 2] += 0.02
            x, yy, w = self._proietta(P)
            if w.min() > 0.5:
                g.drawPolygon(QPolygonF([QPointF(*k) for k in zip(x, yy)]), Qt.WindingFill)

    def _scia(self, g):
        if not self.con_scia or len(self.volo.scia) < 3:
            return
        P = np.array(self.volo.scia)[::2]
        x, y, w = self._proietta(P)
        ok = (w > 1) & (self.scenario.coperto(self.C, P)[0] < 0)
        ok = ok[1:] & ok[:-1]
        g.setPen(QPen(QColor(255, 255, 255, 80), 1.4))
        g.drawLines([QLineF(*q) for q in np.stack([x[:-1], y[:-1], x[1:], y[1:]], 1)[ok].tolist()])

    def _aereo(self, g):
        v, a = self.volo, self.volo.aereo
        # Da lontano bastano poche facce
        lontano = np.linalg.norm(self.pos - self.C)
        velo = min(lontano / 1500, 0.3)                              # un velo d'aria sulle cose lontane
        spesso = float(np.clip(self.f * 0.004 / lontano, 0.4, 1.6))
        if self.pittore:
            return self._aereo_gpu(g, v, a, lontano, velo, spesso)
        M = self.M_rada if self.f * a.b / max(lontano, 0.1) < 260 else self.M if self.pausa else self.M_media
        F = (muovi(M, a, v.viste, v.alzo_freni) if v.st is not None else M.facce) / 1000
        if v.fless:
            if not hasattr(M, "piega"):
                M.piega = piega(M, a)
            F = F + (M.piega @ v.fless.x)[..., None] * [0, 0, 1.0]
        x, y, w = self._proietta(self.pos + (F - a.cg) @ v.R.T)
        if w.min() < 0.05:
            return
        # Dal mondo al corpo: le direzioni di chi guarda, del sole e dell'alto
        T = v.R.T
        n = np.cross(F[:, 2] - F[:, 0], F[:, 3] - F[:, 1]) * M.fuori[:, None]
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
        occhio = T @ (self.C - self.pos)
        verso = occhio / np.linalg.norm(occhio)
        facce_visibili = (n * (occhio + a.cg - F.mean(1))).sum(1) > -1e-4
        sole, alto = T @ SOLE, T @ np.array([0, 0, 1.0])
        col = colori_carico(a, v.st, M) if self.colora and v.st is not None else M.livrea
        diretta = np.clip(n @ sole, 0, 1)[:, None]
        cielo = (0.5 + 0.5 * n @ alto)[:, None]
        lucido = np.clip(n @ ((sole + verso) / np.linalg.norm(sole + verso)), 0, 1)[:, None] ** 45
        C = col * (0.72 * diretta * LUCE_SOLE + 0.42 * cielo * LUCE_CIELO + 0.20 * (1 - cielo) * LUCE_PRATO) + 120 * lucido * (diretta > 0)
        C = np.clip(C * (1 - velo) + 225 * velo, 0, 255)
        sotto = verso @ np.array([0, 0, 1.0]) < 0
        if not sotto:
            self._carrello(g, v, a)
        dipingi(g, M, x, y, -w, verso, alto, sole, None, F, spesso=spesso, luce=C, solo=facce_visibili)
        if sotto:
            self._carrello(g, v, a)
        self._elica(g, v, a)

    def _aereo_gpu(self, g, v, a, lontano, velo, spesso):
        """Il modello con la maglia fitta; ruote ed elica le dipinge QPainter, prima se il modello le copre."""
        if (self.pos - self.C) @ self.B[2] < 0.6 * a.b:
            return
        sotto = (v.R.T @ (self.C - self.pos))[2] < 0
        dietro = v.elica.c_e and not a.p.ventola and np.linalg.norm(self.pos + v.R @ v.elica.pos - self.C) > lontano + 0.3 * np.linalg.norm(v.elica.pos)      # di fianco sta davanti
        if not sotto:
            self._carrello(g, v, a)
        if dietro:
            self._elica(g, v, a)
        g.beginNativePainting()
        self.pittore.modello(self.M, a, v, self.pos, self.C, self.B, self.f, self.width(), self.height(),
                             colori_carico(a, v.st, self.M) if self.colora and v.st is not None else None, velo, spesso * self.devicePixelRatioF(), self.ciglio)
        g.endNativePainting()
        if sotto:
            self._carrello(g, v, a)
        if not dietro:
            self._elica(g, v, a)

    def _nel_mondo(self, P):
        """Punti in assi corpo rispetto al baricentro, portati sullo schermo."""
        v = self.volo
        return self._proietta(self.pos + np.asarray(P, float) @ v.R.T)

    def _elica(self, g, v, a):
        e = v.elica
        if not e.c_e or a.p.ventola:                                  # la ventola sta dentro la fusoliera
            return
        R, t = e.D / 2, np.linspace(0, 2 * np.pi, 33)
        cerchio = lambda r: e.pos + np.stack([0 * t, r * np.cos(t), r * np.sin(t)], 1)
        g.setPen(Qt.NoPen)
        if e.giri > 8:
            x, y, w = self._nel_mondo(cerchio(R))
            if w.min() > 0.05:
                g.setBrush(QColor(40, 44, 50, 42))
                g.drawPolygon(QPolygonF([QPointF(*q) for q in zip(x, y)]))
        if e.giri <= 8 and not e.ripiega or 0 < e.giri <= 8 or e.giri > 8:
            # Le pale; quando girano si vedono appena, in due posizioni
            for k in (0.0, 0.35, 0.7) if e.giri > 8 else (0.0,):
                c = e.angolo + k
                x, y, w = self._nel_mondo(e.pos + np.array([[0, -R * np.cos(c), -R * np.sin(c)], [0, R * np.cos(c), R * np.sin(c)]]))
                if w.min() > 0.05:
                    g.setPen(QPen(QColor(35, 38, 44, 70 if e.giri > 8 else 235), float(np.clip(0.09 * e.D * self.f / w[0], 1, 12)), Qt.SolidLine, Qt.RoundCap))
                    g.drawLine(QPointF(x[0], y[0]), QPointF(x[1], y[1]))
        g.setPen(Qt.NoPen)

    def _carrello(self, g, v, a):
        if not v.ruote or v.estratto < 0.03:
            return
        t = np.linspace(0, 2 * np.pi, 17)
        for i, P in enumerate(v.punti[v.tipo == "ruota"]):
            r = 0.032 if i < 2 else 0.018
            su = np.array([P[0], np.sign(P[1]) * 0.3 * abs(P[1]), -a.p.fus_altezza / 2600])
            c = su + (P + [0, 0, r] - su) * v.estratto                # il retrattile rientra nella fusoliera
            x, y, w = self._nel_mondo(np.stack([c, su]))
            if w.min() < 0.05:
                continue
            k = self.f / w[0]
            g.setPen(QPen(QColor(120, 128, 138), float(np.clip(0.005 * k, 1, 6)), Qt.SolidLine, Qt.RoundCap))
            g.drawLine(QPointF(x[0], y[0]), QPointF(x[1], y[1]))
            for raggio, colore in ((r, QColor(30, 32, 36)), (0.45 * r, QColor(190, 196, 204))):
                for lato in (-0.006, 0.006):
                    x, y, _ = self._nel_mondo(c + np.stack([raggio * np.cos(t), 0 * t + lato, raggio * np.sin(t)], 1))
                    g.setPen(Qt.NoPen)
                    g.setBrush(colore)
                    g.drawPolygon(QPolygonF([QPointF(*q) for q in zip(x, y)]))

    # ------------------------------------------------------------ strumenti
    def _testo(self, g, x, y, t, px=13, spesso=False, destra=False):
        f = QFont(self.font())
        f.setPixelSize(px)
        f.setBold(spesso)
        g.setFont(f)
        if destra:
            x -= g.fontMetrics().horizontalAdvance(t)
        g.drawText(QPointF(x, y), tr(t))
        return g.fontMetrics().horizontalAdvance(t)

    def _strumenti(self, g, W, H):
        s, v = self.volo.strumenti(), self.volo
        if not 0 <= v.t - self.vz[0] < 0.1:                           # dieci volte al secondo: di più non si legge
            self.vz = v.t, s["salita"], s["rollio"]
        _, salita, rollio = self.vz
        segno = lambda x, d: f"{'+' if round(x, d) > 0 else ''}{n(round(x, d) + 0.0, d)}"          # + 0.0 toglie il segno allo zero
        voci = [(tr("velocità"), f"{n(s['V'])} m/s"), (tr("quota"), f"{n(s['quota'], 0)} m"), (tr("variometro"), f"{segno(salita, 1)} m/s"), (tr("rollio"), f"{segno(rollio, 0)}°/s"), (tr("incidenza"), f"{n(s['alfa'])}°"), (tr("carico"), f"{n(s['n'])} g")]
        if v.freni > 0.02:
            voci.append((tr("butterfly") if v.con_farfalla else tr("aerofreni"), f"{n(100 * v.freni, 0)}%"))
        if v.estraibile:
            voci.append((tr("carrello"), tr(v.carrello) if v.estratto == float(v.giu) else tr("in moto")))
        if (v.flap_piu or v.miscele["snap"]) and v.ha_flap:
            voci.append((tr("flap"), f"{segno(v.flap + np.degrees(v.snap), 0)}°"))
        if v.cavo:
            voci += [(tr("cavo"), f"{n(v.cavo.tiro, 0)} N"), (tr("carico ala"), f"{n(100 * v.sforzo, 0)}%")]
        elif v.sgancio and v.t < v.sgancio.t + 8:
            voci.append((tr("sgancio a"), f"{n(v.sgancio.quota, 0)} m"))
        if v.percorso:
            self._gara(g, W, v.percorso)
        g.setPen(Qt.NoPen)
        g.setBrush(QColor(12, 28, 44, 165))
        f = QFont(self.font())
        f.setPixelSize(12)
        largo = max(166, 92 + max(QFontMetrics(f).horizontalAdvance(k) for k, _ in voci))      # i nomi tedeschi sono più lunghi
        g.drawRoundedRect(QRectF(12, 12, largo, 22 * len(voci) + 12), 8, 8)
        for i, (k, t) in enumerate(voci):
            y = 33 + 22 * i
            g.setPen(QColor(255, 255, 255, 170))
            self._testo(g, 24, y, k, 12)
            g.setPen(QColor("white"))
            self._testo(g, largo + 2, y, t, 14, True, True)
        # Vicinanza allo stallo: la striscia d'ala più carica
        q = float(np.clip(s["carico"], 0, 1.15))
        g.setPen(Qt.NoPen)
        g.setBrush(QColor(12, 28, 44, 165))
        y = 22 * len(voci) + 32
        g.drawRoundedRect(QRectF(12, y, 166, 40), 8, 8)
        if v.a_terra and s["V"] < 0.5 * v.aereo.r.Vs:                # fermo a terra l'incidenza non vuol dire nulla
            q, s["stallo_ala"] = 0.0, 0.0
        stalla = s["stallo_ala"] > 0.02
        dove = "" if s["dove"] is None else tr("RADICE") if s["dove"] < 0.35 else tr("METÀ") if s["dove"] < 0.65 else tr("PUNTA")
        g.setPen(QColor(STACCATO if stalla else "#ffffff"))
        self._testo(g, 24, y + 17, tr("STALLO {}% {}", n(100 * s['stallo_ala'], 0), dove) if stalla else tr("margine allo stallo"), 12, stalla)
        g.setPen(Qt.NoPen)
        g.setBrush(QColor(255, 255, 255, 60))
        g.drawRoundedRect(QRectF(24, y + 24, 142, 6), 3, 3)
        g.setBrush(QColor(STACCATO) if stalla else QColor("#f5923e") if q > 0.85 else QColor("#7fd6b4"))
        g.drawRoundedRect(QRectF(24, y + 24, 142 * min(q, 1), 6), 3, 3)
        # Stick e motore
        c, L = v.comandi, 62
        x0, y0 = W - L - 16, H - L - 16
        g.setBrush(QColor(12, 28, 44, 165))
        g.drawRoundedRect(QRectF(x0 - 28, y0 - 6, L + 38, L + 12), 8, 8)
        g.setPen(QPen(QColor(255, 255, 255, 60), 1))
        g.drawLine(QPointF(x0 + L / 2, y0 + 4), QPointF(x0 + L / 2, y0 + L - 4))
        g.drawLine(QPointF(x0 + 4, y0 + L / 2), QPointF(x0 + L - 4, y0 + L / 2))
        g.setPen(Qt.NoPen)
        g.setBrush(QColor("white"))
        g.drawEllipse(QPointF(x0 + L / 2 * (1 + 0.85 * c["rollio"]), y0 + L / 2 * (1 + 0.85 * c["beccheggio"])), 6, 6)
        g.setBrush(QColor("#f2a600"))
        g.drawEllipse(QPointF(x0 + L / 2 * (1 + 0.85 * c["imbardata"]), y0 + L - 1), 3.5, 3.5)
        if v.aereo.p.motore:
            g.setBrush(QColor(255, 255, 255, 60))
            g.drawRect(QRectF(x0 - 18, y0 + 2, 8, L - 4))
            g.setBrush(QColor("#7fd6b4"))
            h = (L - 4) * c["gas"]
            g.drawRect(QRectF(x0 - 18, y0 + L - 2 - h, 8, h))

    def _scritta(self, g, t, sotto):
        W, H = self.width(), self.height()
        f = QFont(self.font())
        f.setPixelSize(22)
        f.setBold(True)
        g.setFont(f)
        l = max(g.fontMetrics().horizontalAdvance(t) + 60, 330 if sotto else 0, QFontMetrics(self.font()).horizontalAdvance(sotto or "") + 40)
        R = QRectF(W / 2 - l / 2, H * (0.30 if W / 2 - l / 2 > 190 else 0.68) - 34,   # a finestra stretta sta sotto gli strumenti
                   l, 78 if sotto else 58)
        g.setPen(Qt.NoPen)
        g.setBrush(QColor(12, 28, 44, 190))
        g.drawRoundedRect(R, 10, 10)
        g.setPen(QColor("white"))
        g.drawText(R.adjusted(0, 8, 0, -30 if sotto else -8), Qt.AlignCenter, tr(t))
        if sotto:
            f.setPixelSize(13)
            f.setBold(False)
            g.setFont(f)
            g.drawText(R.adjusted(0, 42, 0, -8), Qt.AlignCenter, tr(sotto))


class Scena(_Scena, QWidget):
    """Disegno con il processore."""

    def paintEvent(self, _):
        g = QPainter(self)
        t = QPainterPath()
        t.addRoundedRect(QRectF(self.rect()), RAGGIO, RAGGIO)
        g.setRenderHint(QPainter.Antialiasing)
        g.setClipPath(t)
        self._dipingi(g)


class ScenaGPU(_Scena, QOpenGLWidget):
    """Disegno con la scheda grafica. Se rifiuta i programmi, `pittore` resta None e il terreno e il modello tornano al processore."""

    def __init__(self):
        super().__init__()
        self.setFormat(gpu.formato())

    def initializeGL(self):
        self.context().aboutToBeDestroyed.connect(self._spegni)      # succede anche quando il riquadro cambia finestra
        try:
            self.pittore = gpu.Pittore()
        except RuntimeError as e:
            print(tr("Simulatore senza scheda grafica:"), e, file=sys.stderr)

    def _spegni(self):
        if self.pittore:
            self.makeCurrent()
            self.pittore.chiudi()
            self.pittore = None
            self.doneCurrent()

    def paintGL(self):
        g = QPainter(self)
        self._dipingi(g)
        # Angoli tondi: ritagliare tutta la scena costerebbe molto di più
        t = QPainterPath()
        t.addRect(QRectF(self.rect()))
        t.addRoundedRect(QRectF(self.rect()), RAGGIO, RAGGIO)
        g.fillPath(t, QColor(FONDO))
        g.end()


class Simulatore(QWidget):
    cambiato = Signal(dict)

    def __init__(self):
        super().__init__()
        # Ogni versione è [risultati, modello, spostamento del baricentro in metri]
        self.r = self.a = self.ricordo = None
        self.calcoli, self.c_trim, self.c_peso = Calcoli(self), Calcoli(self), Calcoli(self)
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        sx = QWidget()
        v = QVBoxLayout(sx)
        v.setContentsMargins(0, 0, 0, 0)
        self.scena = s = ScenaGPU() if gpu.disponibile() else Scena()
        self.calcoli.fallito.connect(self._fallito)
        s.cambio = self._comandi
        w, q = riquadro(tr("Volo"))
        r = QHBoxLayout()
        self.b_vola, b = QPushButton(tr("Vola"), objectName="primario"), QPushButton(tr("Rilancia"))
        for x, f in ((self.b_vola, s.vola), (b, s.rilancia)):
            x.clicked.connect(f)
            x.clicked.connect(lambda *_: s.setFocus())
            x.setFocusPolicy(Qt.TabFocus)
            r.addWidget(x)
        q.addLayout(r)
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        self.luogo, self.part, self.pil, self.cam, self.fase, self.corse = (Scelta() for _ in range(6))
        self.luogo.addItems(LUOGHI)
        self.pil.addItems(PILOTAGGI)
        self.cam.addItems(CAMERE)
        self.corse.addItems(CORSE)
        self.corse.setToolTip(tr("Corsa dell'elevatore. Normali: poco oltre quella che porta l'ala allo stallo, come si regola sulla radio. Ampie: il 40% in più, per richiamate più strette. Piene: tutta quella meccanica; a stick a fondo l'ala stalla anche in velocità e l'energia della picchiata si perde. In Assistito contano solo tirando a fondo"))
        self.pil.setToolTip(tr("Assistito: lasciando i comandi il modello torna livellato; tirando a fondo cabra e stalla come quello vero. Stabilizzato: come un giroscopio, smorza soltanto. Diretto: solo il modello, senza aiuti"))
        for i, (t, c, f) in enumerate(((tr("Luogo"), self.luogo, self._aria), (tr("Partenza"), self.part, self._partenza), (tr("Pilotaggio"), self.pil, self._pilotaggio), (tr("Corse"), self.corse, self._pilotaggio), (tr("Visuale"), self.cam, self._camera), (tr("Fase"), self.fase, self._fase))):
            g.addWidget(QLabel(tr(t)), i, 0)
            g.addWidget(c, i, 1)
            c.activated.connect(f)
            c.activated.connect(lambda *_: s.setFocus())
        self.vento, self.turb = QSlider(Qt.Horizontal), QSlider(Qt.Horizontal)
        self.t_vento, self.t_turb = QLabel(), QLabel()
        for i, (e, c, mx, val, nome) in enumerate(((self.t_vento, self.vento, 12, 2, tr("Vento")), (self.t_turb, self.turb, 10, 2, tr("Turbolenza"))), 6):
            c.setRange(0, mx)
            c.setValue(val)
            c.setAccessibleName(nome)
            c.setFocusPolicy(Qt.TabFocus)
            c.valueChanged.connect(self._vento)
            g.addWidget(e, i, 0)
            g.addWidget(c, i, 1)
        r = QHBoxLayout()
        self.t_zoom = QPushButton("1,0×")
        meno, piu = QPushButton("−"), QPushButton("+")
        for x, k, nome, aiuto in ((meno, 1 / 1.25, tr("Allontana"), tr("Tasto −")), (self.t_zoom, None, tr("Zoom normale"), tr("Tasto 0")), (piu, 1.25, tr("Avvicina"), tr("Tasto +, oppure la rotella sul disegno"))):
            x.setAccessibleName(nome)
            x.setToolTip(f"{nome}. {aiuto}")
            x.setFocusPolicy(Qt.TabFocus)
            x.clicked.connect(lambda _=0, k=k: (s.ingrandisci(k), s.setFocus()))
            r.addWidget(x, 1)
        g.addWidget(QLabel(tr("Zoom")), 9, 0)
        g.addLayout(r, 9, 1)
        self.volume = QSlider(Qt.Horizontal)
        self.t_volume = QLabel()
        self.volume.setRange(0, 10)
        self.volume.setAccessibleName(tr("Volume"))
        self.volume.setFocusPolicy(Qt.TabFocus)
        self.volume.setToolTip(tr("Fruscio e sibilo dell'aria, motore e variometro. A zero il simulatore è muto"))
        self.volume.valueChanged.connect(self._volume)
        g.addWidget(self.t_volume, 8, 0)
        g.addWidget(self.volume, 8, 1)
        self.volume.setValue(5)
        q.addLayout(g)
        self.colora = QCheckBox(tr("Colora l'ala secondo lo stallo"), checked=False)
        self.colora.toggled.connect(lambda si: setattr(s, "colora", si))
        r = QHBoxLayout()
        self.c_scia, self.c_term = QCheckBox(tr("Scia"), checked=True), QCheckBox(tr("Mostra le termiche"), checked=True)
        self.c_scia.toggled.connect(lambda si: setattr(s, "con_scia", si))
        self.c_term.toggled.connect(lambda si: setattr(s, "mostra_termiche", si))
        r.addWidget(self.c_scia)
        r.addWidget(self.c_term)
        r.addStretch(1)
        self.c_vario = QCheckBox(tr("Variometro"))
        self.c_vario.setToolTip(tr("I toni di VarioS3: bip più acuti e fitti in salita oltre 0,2 m/s, tono continuo in discesa oltre 2 m/s"))
        self.c_vario.toggled.connect(lambda si: setattr(s, "con_vario", si))
        r.insertWidget(2, self.c_vario)
        q.addWidget(self.colora)
        q.addLayout(r)
        q.addWidget(QLabel(tr(AIUTO), objectName="nota", wordWrap=True))
        v.addWidget(w)
        w, q = riquadro(tr("Radiocomando"))
        self.t_radio, self.c_radio, self.b_radio = QLabel(objectName="nota", wordWrap=True), QCheckBox(tr("Vola con il radiocomando"), checked=True), QPushButton(tr("Canali e calibrazione…"))
        self.c_radio.toggled.connect(self._usa_radio)
        self.b_radio.clicked.connect(self._apri_radio)
        for x in (self.c_radio, self.b_radio):
            x.setFocusPolicy(Qt.TabFocus)
        for x in (self.t_radio, self.c_radio, self.b_radio):
            q.addWidget(x)
        s.collegato = self._collegato
        self._collegato()
        v.addWidget(w)
        v.addWidget(self._riquadro_miscele())
        v.addWidget(self._riquadro_voli())
        w, q = riquadro(tr("Baricentro in volo"))
        self.t_cg, self.c_cg = QLabel(wordWrap=True), QSlider(Qt.Horizontal)
        self.c_cg.setAccessibleName(tr("Baricentro in volo"))
        self.c_cg.setFocusPolicy(Qt.TabFocus)
        self.c_cg.setToolTip(tr("In mm dal bordo d'attacco alla radice. Il modello in aria cambia subito; il progetto no, finché non premi «Usa nel progetto»"))
        self.c_cg.valueChanged.connect(self._baricentro)
        self.c_cg.sliderReleased.connect(s.setFocus)
        self.fascia = Fascia(self.c_cg)
        s.sposta = lambda mm: self.c_cg.setValue(self.c_cg.value() + mm)
        self.c_comp = QCheckBox(tr("Ricompensa l'elevatore"), checked=True)
        self.c_comp.setToolTip(tr("Acceso: come se a ogni spostamento rifacessi il trim, e senti solo quanto il modello è stabile.\nSpento: il trim resta quello del baricentro di progetto, quindi il muso va su o giù"))
        self.c_comp.toggled.connect(self._compensa)
        for c in (self.t_cg, self.c_cg, self.fascia, self.c_comp):
            q.addWidget(c)
        r = QHBoxLayout()
        self.b_cg, self.b_cg0 = QPushButton(tr("Usa nel progetto")), QPushButton(tr("Torna al progetto"))
        self.b_cg.clicked.connect(self._usa_cg)
        self.b_cg0.clicked.connect(lambda: self.c_cg.setValue(self._mm()))
        for x in (self.b_cg, self.b_cg0):
            x.clicked.connect(lambda *_: s.setFocus())
            x.setFocusPolicy(Qt.TabFocus)
            x.setEnabled(False)
            r.addWidget(x)
        q.addLayout(r)
        q.addWidget(QLabel(tr("In «Assistito» l'elettronica nasconde quasi tutto: per sentire la differenza scegli «Diretto»."), objectName="nota", wordWrap=True))
        v.addWidget(w)
        w, q = riquadro(tr("Massa in volo"))
        self.t_massa, self.c_massa, self.n_massa = QLabel(wordWrap=True), QSlider(Qt.Horizontal), QLabel(objectName="nota", wordWrap=True)
        self.c_massa.setAccessibleName(tr("Massa in volo"))
        self.c_massa.setFocusPolicy(Qt.TabFocus)
        self.c_massa.setToolTip(tr("In più è zavorra sul baricentro, in meno una struttura più leggera. Il modello in aria cambia subito; il progetto no, finché non premi «Usa nel progetto»"))
        self.c_massa.valueChanged.connect(self._massa)
        self.c_massa.sliderReleased.connect(s.setFocus)
        for c in (self.t_massa, self.c_massa, self.n_massa):
            q.addWidget(c)
        r = QHBoxLayout()
        self.b_massa, self.b_massa0 = QPushButton(tr("Usa nel progetto")), QPushButton(tr("Torna al progetto"))
        self.b_massa.clicked.connect(lambda: self.cambiato.emit({"massa": float(self.a[3])}))
        self.b_massa0.clicked.connect(lambda: self._segna_massa(self.attiva[0].m.p.massa))
        for x in (self.b_massa, self.b_massa0):
            x.clicked.connect(lambda *_: s.setFocus())
            x.setFocusPolicy(Qt.TabFocus)
            x.setEnabled(False)
            r.addWidget(x)
        q.addLayout(r)
        v.addWidget(w)
        w, q = riquadro(tr("Confronta le modifiche"))
        q.addWidget(QLabel(tr("Modifica le dimensioni a sinistra mentre voli: il modello in aria si aggiorna. Memorizza una versione per alternarla con quella attuale."), objectName="nota", wordWrap=True))
        r = QHBoxLayout()
        self.b_mem, self.b_alt = QPushButton(tr("Memorizza questa")), QPushButton(tr("Vola con la memorizzata"), checkable=True)
        self.b_mem.clicked.connect(self._memorizza)
        self.b_alt.toggled.connect(self._alterna)
        for x in (self.b_mem, self.b_alt):
            x.clicked.connect(lambda *_: s.setFocus())
            x.setFocusPolicy(Qt.TabFocus)
            r.addWidget(x)
        q.addLayout(r)
        self.b_alt.setEnabled(False)
        self.t = Tabella(["", tr("Attuale"), tr("Memorizzata")])
        q.addWidget(self.t)
        v.addWidget(w)
        v.addStretch(1)
        a = scorri(sx)
        a.setFixedWidth(372)
        l.addWidget(a)
        l.addWidget(s, 1)
        self._vento()
        self._comandi()

    def _riquadro_miscele(self):
        w, q = riquadro(tr("Miscele della radio"))
        g = QGridLayout()
        g.setColumnStretch(0, 1)
        self.m_snap, self.m_diff, self.m_su, self.m_giu = Numero(0, 12, 1, 0, "°"), Numero(0, 70, 5, 0, "%"), Numero(0, 40, 5, 0, "°"), Numero(0, 70, 5, 0, "°")
        self.b_diff = QPushButton(tr("Consigliato"))
        self.b_diff.clicked.connect(self._diff_consigliato)
        self.b_diff.setToolTip(tr("Il rapporto della scheda Radio: quello che toglie l'imbardata contraria in volo lento"))
        self.m_farf = QCheckBox(tr("Butterfly per frenare"))
        self.m_farf.setToolTip(tr("Il comando degli aerofreni alza gli alettoni e abbassa i flap, con l'elevatore compensato. Per i modelli senza aerofreni a lama"))
        self.m_snap.setToolTip(tr("Flap che scendono mentre tiri, con gli alettoni se nel progetto li seguono: tutti quando l'elevatore arriva dove l'ala stalla"))
        self.m_diff.setToolTip(tr("Quanto scende di meno l'alettone che va in giù"))
        for i, (t, c, altro) in enumerate(((tr("Snap flap"), self.m_snap, None), (tr("Differenziale alettoni"), self.m_diff, self.b_diff))):
            g.addWidget(QLabel(tr(t)), i, 0)
            g.addWidget(c, i, 1)
            if altro:
                g.addWidget(altro, i, 2)
        g.addWidget(self.m_farf, 2, 0, 1, 3)
        for i, (t, c) in enumerate(((tr("Alettoni su"), self.m_su), (tr("Flap giù"), self.m_giu)), 3):
            g.addWidget(QLabel(tr(t)), i, 0)
            g.addWidget(c, i, 1)
        for c, t in ((self.m_snap, tr("Snap flap")), (self.m_diff, tr("Differenziale alettoni")), (self.m_su, tr("Butterfly, alettoni su")), (self.m_giu, tr("Butterfly, flap giù"))):
            c.setAccessibleName(tr(t))
            c.setMinimumWidth(76)
            c.valueChanged.connect(self._miscele)
        self.m_farf.toggled.connect(self._miscele)
        q.addLayout(g)
        self.n_miscele = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.n_miscele)
        self.c_diff = Calcoli(self)
        return w

    def _riquadro_voli(self):
        w, q = riquadro(tr("Registrazione e percorso F3F"))
        self.c_f3f = QCheckBox(tr("Percorso F3F cronometrato"))
        self.c_f3f.setToolTip(tr("Dieci tratti di 100 m tra due basi lungo il ciglio. Il tempo parte quando entri nel percorso, o 30 s dopo il lancio"))
        self.c_f3f.toggled.connect(self._f3f)
        self.t_voli, self.b_voli = QLabel(objectName="nota", wordWrap=True), QPushButton(tr("Confronta i voli…"))
        self.b_voli.clicked.connect(self._voli)
        for x in (self.c_f3f, self.b_voli):
            x.setFocusPolicy(Qt.TabFocus)
        for x in (self.c_f3f, self.t_voli, self.b_voli):
            q.addWidget(x)
        return w

    # ------------------------------------------------------------ miscele, percorso e voli
    def _miscele(self, *_):
        """Il modello in aria cambia subito; i valori si salvano nel progetto."""
        q = dict(snap=self.m_snap.value(), farfalla=self.m_farf.isChecked(), farf_al=self.m_su.value(), farf_fl=self.m_giu.value(), diff=self.m_diff.value())
        if self.scena.volo:
            self.scena.volo.miscele = dict(q)
        self._attiva_miscele()
        self.cambiato.emit({"miscele": q})

    def _mostra_miscele(self):
        q = self.scena.volo.miscele
        B = [QSignalBlocker(c) for c in (self.m_snap, self.m_diff, self.m_su, self.m_giu, self.m_farf)]
        for c, k in ((self.m_snap, "snap"), (self.m_diff, "diff"), (self.m_su, "farf_al"), (self.m_giu, "farf_fl")):
            c.setValue(q[k])
        self.m_farf.setChecked(bool(q["farfalla"]))
        del B
        self._attiva_miscele()

    def _attiva_miscele(self):
        """Solo le miscele che questo modello può avere; con la versione memorizzata si guardano e basta."""
        v = self.scena.volo
        if v is None:
            return
        p, mia = v.aereo.p, not self.b_alt.isChecked()
        lame = tratto_freni(p) is not None
        al = not v.di_timone and not p.senza_coda
        self.m_snap.setEnabled(mia and v.ha_flap and not p.senza_coda)
        for c in (self.m_diff, self.b_diff):
            c.setEnabled(mia and al)
        self.m_farf.setEnabled(mia and v.ha_flap and not v.di_timone and not lame)
        for c in (self.m_su, self.m_giu):
            c.setEnabled(self.m_farf.isEnabled() and self.m_farf.isChecked())
        self.n_miscele.setText(tr("Senza coda il butterfly alza gli elevoni e nessuno lo compensa: se il muso si alza o si abbassa, cambia «Alettoni su» di pochi decimi. Gli angoli di partenza li propone la scheda Flap interni.") if p.senza_coda and v.ha_flap else
                               tr("Senza coda gli elevoni fanno tutto: il butterfly richiede i flap interni.") if p.senza_coda else tr("Senza alettoni né flap non c'è niente da miscelare.") if v.di_timone else
                               tr("Il modello ha gli aerofreni: il butterfly non serve.") if lame else tr("Senza flap restano gli alettoni: conta solo il differenziale.") if not v.ha_flap else
                               tr("Restano salvate nel progetto. Il butterfly si apre con B, con lo stick del motore o con l'interruttore degli aerofreni; oltre 20° i flap sono una stima."))

    def _diff_consigliato(self):
        a = self.attiva[1] if self.attiva else None
        if a is not None:
            b = copy.copy(a)                                          # il calcolo azzera lo stato del modello: quello in volo non si tocca
            self.c_diff.chiedi(lambda: differenziale(b).rapporto, lambda k: self.m_diff.setValue(round(100 * (1 - k))))
        self.scena.setFocus()

    def _f3f(self, si):
        v = self.scena.volo
        if v is None:
            return
        v.percorso = Percorso() if si else None
        if si:
            self.luogo.setCurrentText("Pendio")
            self._aria()                                              # rilancia: il percorso riparte da capo
        self.scena.setFocus()

    def _racconta(self):
        """Che cosa c'è da confrontare e com'è andato l'ultimo traino."""
        v = self.scena.volo
        if v is None:
            return
        t = []
        if v.sgancio:
            s = v.sgancio
            t.append(tr("{}: sganciato a <b>{} m</b> dopo {} s, tiro massimo {} N, ala al <b>{}%</b> del carico di progetto.", s.tipo, n(s.quota, 0), n(s.t, 0), n(s.tiro, 0), n(100 * s.sforzo, 0)))
        gare = [q for q in v.voli if q.tempo]
        if gare:
            q = min(gare, key=lambda q: q.tempo)
            t.append(tr("F3F migliore: <b>{} s</b> con {}.", n(q.tempo, 2), q.nome))
        k = len(v.voli) + (v.registro.durata > 5)
        t.append(tr("Ogni volo si registra da solo; restano gli ultimi otto.") if not k else f"{tr('Un volo registrato') if k == 1 else tr("{} voli registrati", k)}.")
        self.t_voli.setText(" ".join(t))
        self.b_voli.setEnabled(k > 0)

    def _etichetta(self):
        """Nome della versione in volo, per riconoscerne la registrazione."""
        if self.attiva and self.scena.volo:
            r, _, dx, massa = self.attiva
            self.scena.volo.etichetta = tr("{}, {} g, CG {} mm", tr('Memorizzata') if self.b_alt.isChecked() else tr('Attuale'), n(massa, 0), n(1000 * (r.m.cg + dx), 0))

    def _voli(self):
        v = self.scena.volo
        self.scena.avvia(False)
        v.registro.nome = v.etichetta
        voli = [*v.voli, *([v.registro] if v.registro.durata > 5 else [])]
        if voli:
            r, _, _, massa = self.attiva
            DialogoVoli(self, voli, calcolata(r, massa), tr("la versione in volo ({} g)", n(massa, 0))).exec()
        self.scena.setFocus()

    def _partenze(self):
        """Le partenze possibili dipendono dal modello e dal luogo."""
        s, b, ex = self.scena, QSignalBlocker(self.part), self.part.currentText()
        self.part.clear()
        self.part.addItems(s.volo.partenze())
        self.part.setCurrentIndex(max(self.part.findText(ex), 0))
        s.volo.partenza = self.part.currentText()
        del b

    # ------------------------------------------------------------ comandi della scheda
    def _comandi(self):
        """Allinea pulsanti ed elenchi a quello che si è fatto da tastiera."""
        s = self.scena
        self.b_vola.setText(tr("Vola") if s.pausa or s.volo and s.volo.esito else tr("Pausa"))
        self.cam.setCurrentIndex(s.camera)
        if s.volo:
            self._racconta()
            self.pil.setCurrentText(s.volo.pilotaggio)
            self.corse.setCurrentText(s.volo.corse)
        self.t_zoom.setText(f"{n(s.zoom)}×")
        if s.volo:
            k = self.fase.findData(s.volo.fase)
            if k >= 0:
                self.fase.setCurrentIndex(k)

    def _collegato(self):
        """Stato del radiocomando. Alla prima volta che vola passa a «Diretto»: con gli stick veri gli aiuti nascondono il modello."""
        q = self.scena.radio
        if q.d is None:
            t = tr("Nessun radiocomando collegato. Con il cavo USB e la modalità joystick lo riconosco da solo.")
        elif not q.regola.pronta:
            t = tr("<b>{}</b> collegato: va calibrato una volta.", q.d.nome)
        else:
            t = tr("<b>{}</b> collegato. L'esponenziale è quello della radio, le corse quelle scelte qui sopra. ", q.d.nome) + (tr("Il primo pulsante rilancia. ") if q.primo_libero else "") + ("" if q.regola.interruttori else tr("Per fasi, pilotaggio e aerofreni assegna gli interruttori in «Canali e calibrazione…»."))
        self.t_radio.setText(tr(t))
        self.c_radio.setEnabled(q.d is not None and q.regola.pronta)
        if q.in_uso and not getattr(self, "_volato_radio", False) and self.scena.volo:
            self._volato_radio = True
            self.pil.setCurrentText(PILOTAGGI[2])
            self._pilotaggio()

    def _usa_radio(self, si):
        self.scena.radio.attivo = si
        self.scena.setFocus()
        self._collegato()

    def _apri_radio(self):
        self.scena.avvia(False)
        self.scena.radio.impegnato = True                           # mentre si assegnano, gli interruttori non comandano
        DialogoRadio(self, self.scena.radio).exec()
        self.scena.radio.impegnato = False
        self._collegato()
        self.scena.setFocus()

    def _aria(self, *_):
        v = self.scena.volo
        if v:
            v.aria = Aria(self.luogo.currentText(), self.vento.value(), self.turb.value() / 5)
            if self.luogo.currentText() == "Pendio" and self.vento.value() < 5:
                self.vento.setValue(7)                              # senza vento il pendio non porta
            if self.luogo.currentText() != "Pendio" and self.c_f3f.isChecked():
                self.c_f3f.setChecked(False)
            self._partenze()
            v.lancia()
            self.scena.cam = None

    def _partenza(self, *_):
        if self.scena.volo:
            self.scena.volo.partenza = self.part.currentText()
            self.scena.volo.lancia()
            self.scena.cam = None
            self.scena.avvia(False)

    def _vento(self, *_):
        self.t_vento.setText(tr("Vento {} m/s", self.vento.value()))
        self.t_turb.setText(tr("Turbolenza {}%", 10 * self.turb.value()))
        self.t_vento.setMinimumWidth(112)
        if self.scena.volo:
            self.scena.volo.aria.vento, self.scena.volo.aria.turbolenza = float(self.vento.value()), self.turb.value() / 5
            if self.scena.volo.aria.luogo == "Pendio":
                self.scena.volo.imposta_fase(self.scena.volo.fase)  # al pendio l'assetto segue il vento

    def _volume(self, x):
        self.t_volume.setText(tr("Suono {}%", 10 * x) if x else tr("Suono spento"))
        self.scena.suono.volume = x / 10

    def _pilotaggio(self, *_):
        if self.scena.volo:
            self.scena.volo.pilotaggio, self.scena.volo.corse = self.pil.currentText(), self.corse.currentText()

    def _camera(self, i):
        self.scena.camera, self.scena.cam = i, None
        self.t_zoom.setText(f"{n(self.scena.zoom)}×")

    def _fase(self, *_):
        if self.scena.volo:
            self.scena.volo.imposta_fase(self.fase.currentData())

    # ------------------------------------------------------------ modello
    def mostra(self, r):
        self.r = r
        self.calcoli.chiedi(lambda av: (r, _con_flessione(aereo_di(r, av))), self._pronto, True)

    def _fallito(self, t):
        if self.scena.volo is None:
            self.scena.attesa = t
            self.scena.update()

    def _pronto(self, q):
        r, a = q
        if r is not self.r:
            return
        self.a = [r, a, 0.0, r.m.p.massa]                             # risultati, modello, spostamento del baricentro [m], massa [g]
        if not self.b_alt.isChecked():
            self._monta(*self.a)
        self._tabella()

    @property
    def attiva(self):
        """La versione in volo: quella attuale o la memorizzata."""
        return self.ricordo if self.b_alt.isChecked() else self.a

    # ------------------------------------------------------------ baricentro
    def _mm(self):
        return int(round(1000 * self.attiva[0].m.cg))

    def _scala_cg(self):
        """Campo del cursore per la versione in volo, dal muso pesante a poco oltre il punto neutro."""
        r, _, dx, _ = self.attiva
        m, w, cg = r.m, r.m.w, self._mm()
        posto = lambda ms: int(1000 * (w.xba + (m.hn - ms) * w.cma))
        b = QSignalBlocker(self.c_cg)
        self.c_cg.setRange(min(posto(0.27), cg), max(posto(-0.05), cg))
        self.c_cg.setValue(cg + round(1000 * dx))
        del b
        self.fascia.mostra(r)
        self._scritta_cg()

    def _scritta_cg(self):
        r, _, dx, _ = self.attiva
        self.t_cg.setText(tr("Baricentro: <b>{} mm</b>, margine statico <b>{}%</b>", self.c_cg.value(), n(100 * (r.m.ms - dx / r.m.w.cma))))
        self.fascia.update()
        self.b_cg.setEnabled(dx != 0 and self.attiva is self.a)
        self.b_cg0.setEnabled(dx != 0)

    def _baricentro(self, *_):
        q = self.attiva
        if q is None or self.scena.volo is None:
            return
        q[2] = (self.c_cg.value() - self._mm()) / 1000
        self.scena.volo.sposta_cg(self._variante(q))
        self._scritta_cg()
        self._tabella()
        self._compensa()

    def _compensa(self, *_):
        """Il baricentro cambia subito; il nuovo trim richiede qualche decimo di secondo e arriva da un altro thread."""
        q, v = self.attiva, self.scena.volo
        if q is None or v is None:
            return
        chiave = (q[1], q[2] if self.c_comp.isChecked() else 0.0, q[3])
        self.c_trim.chiedi(lambda: (chiave, v.prepara(self._variante([None, *chiave]))), self._compensato)

    def _compensato(self, x):
        (a, dx, massa), pronto = x
        q, v = self.attiva, self.scena.volo
        if a is not q[1] or massa != q[3] or dx != (q[2] if self.c_comp.isChecked() else 0.0):
            return                                                    # intanto è cambiato ancora
        v.compensa(pronto)
        if v.t < 0.1 or self.scena.pausa and v.esito:
            v.lancia()

    def _usa_cg(self):
        r, _, dx, _ = self.a
        if r.p0.cg_auto:
            self.cambiato.emit({"ms": round(100 * (r.m.ms - dx / r.m.w.cma), 1)})
        else:
            self.cambiato.emit({"cg": float(self.c_cg.value())})

    # ------------------------------------------------------------ massa
    @staticmethod
    def _variante(q):
        """Il modello di una versione [r, a, dx, massa] con baricentro e massa scelti in volo."""
        _, a, dx, massa = q
        a = con_baricentro(a, dx)
        return con_massa(a, massa / 1000) if abs(massa / 1000 - a.massa) > 1e-6 else a

    def _segna_massa(self, g):
        """Porta il cursore a g grammi; il valore esatto resta anche se il cursore va a passi."""
        b = QSignalBlocker(self.c_massa)
        self.c_massa.setValue(round(g / self.passo_massa))
        del b
        self._massa(g=g)

    def _scala_massa(self):
        """Campo del cursore: da metà a due volte e mezza la massa del progetto."""
        p, g = self.attiva[0].m.p.massa, self.attiva[3]
        self.passo_massa = 1 if p < 300 else 5 if p < 1500 else 10
        b = QSignalBlocker(self.c_massa)
        self.c_massa.setRange(round(0.5 * p / self.passo_massa), round(2.5 * p / self.passo_massa))
        self.c_massa.setValue(round(g / self.passo_massa))
        del b
        self._scritta_massa()

    def _scritta_massa(self):
        r, _, _, g = self.attiva
        d = g - r.m.p.massa
        self.t_massa.setText(tr("Massa: <b>{} g</b>", n(g, 0)) + (f" ({'+' if d > 0 else ''}{n(d, 0)})" if abs(d) >= 0.5 else "") + tr(", carico alare <b>{} g/dm²</b>", n(g / (100 * r.m.w.S))))
        self.b_massa.setEnabled(abs(d) >= 0.5 and self.attiva is self.a)
        self.b_massa0.setEnabled(abs(d) >= 0.5)

        def conta():
            p = r.p0.copia()
            p.massa = g
            return r, g, analizza(p) if abs(d) >= 0.5 else r
        self.c_peso.chiedi(conta, self._pesato)

    def _pesato(self, x):
        """Che cosa cambia con questa massa, rispetto al progetto."""
        r, g, q = x
        if self.attiva is None or r is not self.attiva[0] or g != self.attiva[3]:
            return
        v = lambda a, b, d, u: f"<b>{n(b, d)}</b> {u}" if f"{a:.{d}f}" == f"{b:.{d}f}" else f"{n(a, d)} → <b>{n(b, d)}</b> {u}"
        self.n_massa.setText(tr("Stallo {} · caduta minima {} · efficienza {}a {}", v(r.Vs, q.Vs, 1, 'm/s'), v(r.caduta_min, q.caduta_min, 2, 'm/s'), v(r.LD_max, q.LD_max, 1, ''), v(r.V_eff, q.V_eff, 1, 'm/s')))

    def _massa(self, *_, g=None):
        q = self.attiva
        if q is None or self.scena.volo is None:
            return
        p = q[0].m.p.massa
        g = float(self.c_massa.value() * self.passo_massa) if g is None else g
        q[3] = p if abs(g - p) < 0.5 * self.passo_massa else g
        self.scena.volo.sposta_cg(self._variante(q))
        self._scritta_massa()
        self._tabella()
        self._compensa()

    def _monta(self, r, a, dx=0.0, massa=None):
        s = self.scena
        s.modello(r)
        if s.volo is None:
            s.volo = Volo(a, Aria(self.luogo.currentText(), self.vento.value(), self.turb.value() / 5))
            s.volo.gas_da_solo = True
            s.volo.lancia()
            self._pilotaggio()
        else:
            s.volo.monta(a)
            if not a.p.motore:
                s.volo.comandi["gas"] = 0.0
            if s.volo.t < 0.1 or s.pausa and s.volo.esito:
                s.volo.lancia()
        self._partenze()
        self._mostra_miscele()
        b = QSignalBlocker(self.fase)
        self.fase.clear()
        for k, g in a.fasi().items():
            self.fase.addItem(nome_fase(a.p, k) + ("" if a.p.senza_alettoni else tr(" (flap {}°)", n(g))), k)
        self.fase.setCurrentIndex(max(self.fase.findData(s.volo.fase), 0))
        self.fase.setEnabled(self.fase.count() > 1)
        del b
        self._scala_cg()
        self._scala_massa()
        if dx or massa not in (None, r.m.p.massa):
            s.volo.sposta_cg(self._variante([r, a, dx, massa or r.m.p.massa]))
            self._compensa()
        s.update()

    def _memorizza(self):
        if self.a:
            self.ricordo = list(self.a)
            self.b_alt.setEnabled(True)
            self._tabella()

    def _alterna(self, si):
        self._monta(*(self.ricordo if si else self.a))

    def _tabella(self):
        self._etichetta()

        def colonna(c):
            if c is None:
                return ["–"] * 8
            r, a, dx, massa = c
            return [f"{n(massa, 0)} g", tr("{} a {}", n(r.LD_max), n(r.V_eff)), f"{n(r.caduta_min, 2)} m/s", f"{n(r.Vs)} m/s", f"{n(rollio_pieno(r, aereo_di(r)), 0)}°/s", tr("{} mm", n(r.m.p.apertura, 0)), tr("{} mm", n(1000 * (r.m.cg + dx), 0)), f"{n(100 * (r.m.ms - dx / r.m.w.cma))}%"]
        nomi = (tr("Massa"), tr("Efficienza"), tr("Caduta minima"), tr("Stallo"), "Rollio", tr("Apertura"), tr("Baricentro"), tr("Margine statico"))
        self.t.riempi(list(zip(nomi, colonna(self.a), colonna(self.ricordo))))

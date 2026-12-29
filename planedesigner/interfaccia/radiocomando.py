"""Radiocomando o joystick nel simulatore: dai canali ai comandi, calibrazione guidata e finestra che mostra i canali dal vivo."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
from PySide6.QtCore import QRectF, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget

from ..lingua import tr
from ..calcolo.simulatore import CORSE, FLAP_MAX, PILOTAGGI
from . import hid
from .moduli import Scelta
from .tema import MODELLO, SERIE

# comando, nome, cosa fare per insegnarlo, obbligatorio
COMANDI = [("rollio", tr("Alettoni"), tr("Porta lo stick degli alettoni tutto a <b>destra</b> e tienilo lì"), True),
           ("beccheggio", tr("Elevatore"), tr("Tira lo stick dell'elevatore <b>verso di te</b> (cabra) e tienilo lì"), True),
           ("imbardata", tr("Direzionale"), tr("Porta lo stick del direzionale tutto a <b>destra</b> e tienilo lì"), False),
           ("gas", tr("Motore"), tr("Porta il motore al <b>massimo</b> e tienilo lì"), False)]
# funzione, nome, voci tra cui scegliere (None = le visuali del simulatore)
FUNZIONI = [("fase", tr("Fase di volo"), ["termica", "crociera", "veloce"]), ("pilotaggio", tr("Pilotaggio"), PILOTAGGI), ("corse", tr("Corse"), CORSE), ("freni", tr("Aerofreni o butterfly"), ["chiusi", "aperti"]),
            ("visuale", tr("Visuale"), None), ("vola", tr("Vola e pausa"), ["pausa", "vola"]), ("rilancia", tr("Rilancia"), ["rilancia"]),
            ("snap", tr("Snap flap"), ["spento", "acceso"]), ("cavo", tr("Sgancio del cavo"), ["sgancia"]), ("carrello", tr("Carrello retrattile"), ["su", "giù"])]
NULLA, SEGUENTE = "—", "la seguente"                                  # posizione che non cambia niente, pulsante che passa alla voce dopo
SOLO_SCATTO = ("vola", "rilancia", "cavo", "carrello")                                    # contano quando l'interruttore si muove, non finché resta lì
GIOCO = 0.05                                                          # quota di corsa attorno a metà in cui il potenziometro non dà flap
FERMO, DECISO = 0.12, 0.55                                            # movimento che si ignora e movimento che vale come risposta


def archivio() -> Path:
    return Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)) / "Plane Designer" / "radiocomando.json"


class Regolazione:
    """Quale asse muove cosa, per un controllo: {comando: dict(asse, basso, centro, alto)} con i valori grezzi (-1..1) agli estremi del comando."""

    def __init__(self, voci=None, interruttori=None):
        voci = dict(voci or {})
        salvati = voci.pop("interruttori", {})
        self.voci = {k: dict(v) for k, v in voci.items()}
        # {funzione: dict(bit o asse, posizioni, voci)}: `voci` dice che cosa fa ogni posizione
        self.interruttori = {k: dict(v) for k, v in (salvati if interruttori is None else interruttori).items()}

    @property
    def pronta(self):
        return all(k in self.voci for k, *_, serve in COMANDI if serve)

    def valori(self, assi) -> dict:
        """Comandi da -1 a 1 (gas da 0 a 1); mancano quelli non assegnati."""
        out = {}
        for k, v in self.voci.items():
            if v["asse"] >= len(assi):
                continue
            x, a, c, b = assi[v["asse"]], v["basso"], v["centro"], v["alto"]
            if k == "gas":
                out[k] = float(np.clip((x - a) / ((b - a) or 1), 0, 1))
            else:                                                     # le due metà a parte: il centro resta centro anche se le corse sono diverse
                lato = (x - c) / ((b - c) or 1)
                y = lato if lato >= 0 else -(x - c) / ((a - c) or -1)
                out[k] = float(np.clip(y, -1, 1)) if abs(y) > 0.004 else 0.0
        return out

    def posizioni(self, assi, segnali) -> dict:
        """{funzione: posizione} degli interruttori assegnati; None se la posizione non è tra quelle imparate."""
        return {k: posizione(q, assi, segnali) for k, q in self.interruttori.items()}

    def flap(self, assi):
        """Gradi di flap in più della fase secondo il potenziometro; None se non è assegnato. A metà corsa zero, con un piccolo gioco."""
        v = self.voci.get("flap")
        if not v or v["asse"] >= len(assi):
            return None
        y = self.valori(assi)["flap"]
        y = 0.0 if abs(y) < GIOCO else (y - np.copysign(GIOCO, y)) / (1 - GIOCO)
        return float(y * v["giu"] if y > 0 else -y * v["su"])

    def inverti(self, comando):
        v = self.voci.get(comando)
        if v:
            v["basso"], v["alto"] = v["alto"], v["basso"]


def carica(nome, dove=None) -> Regolazione:
    try:
        return Regolazione(json.loads((dove or archivio()).read_text("utf-8")).get(nome))
    except (OSError, ValueError, AttributeError):
        return Regolazione()


def salva(nome, r: Regolazione, dove=None):
    f = dove or archivio()
    try:
        tutto = json.loads(f.read_text("utf-8"))
    except (OSError, ValueError):
        tutto = {}
    tutto[nome] = {**r.voci, **(dict(interruttori=r.interruttori) if r.interruttori else {})}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(tutto, ensure_ascii=False, indent=1), "utf-8")


class Guida:
    """La calibrazione passo per passo, senza finestra: `leggi(assi)` a ogni lettura, `testo` dice cosa fare.

    Prima si muove tutto per conoscere le corse, poi si lasciano gli stick fermi (centro), infine si insegna un comando alla volta."""

    def __init__(self, n):
        self.n, self.passo = n, "corse"
        self.min, self.max = np.full(n, np.inf), np.full(n, -np.inf)
        self.riposo, self.conta, self.precedente = None, 0, None
        self.voci, self.i, self.libero = {}, 0, False

    @property
    def finita(self):
        return self.passo == "fine"

    @property
    def testo(self):
        if self.passo == "corse":
            return tr("Muovi <b>tutti gli stick</b> e il motore fino in fondo in ogni direzione, un paio di volte. Poi premi «Avanti».")
        if self.passo == "centro":
            return tr("Lascia gli stick <b>al centro</b> e porta il motore al <b>minimo</b>. Poi premi «Avanti».")
        if self.passo == "fine":
            return tr("Fatto. Muovi gli stick e controlla che le barre dei comandi vadano dalla parte giusta.")
        return COMANDI[self.i][2] + ("." if COMANDI[self.i][3] else tr(". Se non ce l'hai premi «Salta»."))

    @property
    def avanti(self):
        """Si va avanti con il pulsante; durante l'insegnamento il passo si chiude da solo."""
        return self.passo == "centro" or self.passo == "corse" and bool((self.max - self.min > 0.5).any())

    @property
    def salta(self):
        return self.passo == "impara" and not COMANDI[self.i][3]

    def leggi(self, assi):
        x = np.asarray(assi, float)
        self.ultimo = x
        self.min, self.max = np.minimum(self.min, x), np.maximum(self.max, x)
        if self.passo != "impara":
            return
        d = abs(x - self.riposo) / np.maximum(self.max - self.min, 0.2)      # quota della corsa trovata
        presi = [v["asse"] for v in self.voci.values()]
        d[presi] = 0
        if not self.libero:                                           # prima si aspetta che il comando di prima sia tornato a posto
            tutti = abs(x - self.riposo) / np.maximum(self.max - self.min, 0.2)
            ultimo = presi[-1:] if self.i and COMANDI[self.i - 1][0] != "gas" else []
            self.libero = not len(ultimo) or tutti[ultimo[0]] < FERMO
            return
        k = int(np.argmax(d))
        soglia = DECISO * (0.6 if self._centrato(k) else 1.0)
        self.conta = self.conta + 1 if d[k] > soglia and k == self.precedente else 0
        self.precedente = k
        if self.conta >= 12:                                          # tenuto fermo per circa un quinto di secondo
            su = x[k] > self.riposo[k]
            a, b = (self.min[k], self.max[k]) if su else (self.max[k], self.min[k])
            centro = self.riposo[k] if self._centrato(k) else (a + b) / 2
            self.voci[COMANDI[self.i][0]] = dict(asse=k, basso=float(a), centro=float(centro), alto=float(b))
            self._prossimo()

    def _centrato(self, k):
        """Lo stick a riposo sta circa a metà corsa; il motore sta a un estremo."""
        u = (self.riposo[k] - self.min[k]) / max(self.max[k] - self.min[k], 1e-6)
        return 0.25 < u < 0.75

    def _prossimo(self):
        self.i, self.conta, self.precedente, self.libero = self.i + 1, 0, None, False
        if self.i >= len(COMANDI):
            self.passo = "fine"

    def prosegui(self):
        """Pulsante «Avanti» o «Salta»."""
        if self.passo == "corse":
            self.passo = "centro"
        elif self.passo == "centro":
            self.riposo, self.passo = self.ultimo.copy(), "impara"
        elif self.salta:
            self._prossimo()


def opzioni(funzione) -> list:
    v = next(q[2] for q in FUNZIONI if q[0] == funzione)
    if v is None:
        from .simulatore import CAMERE
        return CAMERE
    return v


def posizione(q, assi, segnali):
    if "bit" in q:
        ora = [int(i < len(segnali) and segnali[i]) for i in q["bit"]]
        return q["posizioni"].index(ora) if ora in q["posizioni"] else None
    return int(np.argmin([abs(assi[q["asse"]] - x) for x in q["posizioni"]])) if q["asse"] < len(assi) else None


class Impara:
    """Riconosce un interruttore mentre lo si muove: `leggi(assi, segnali)` a ogni lettura, `esito` quando ha finito, `errore` se non va bene.

    Un interruttore può arrivare come uno o più segnali acceso/spento (tre posizioni = di solito due pulsanti) oppure come un asse che salta tra pochi valori.
    Prima si guarda che cosa cambia da solo, per non prenderlo per un interruttore; poi si annota ogni posizione in cui ci si ferma."""
    ASCOLTO, SOSTA, FINE, MASSIMO, SCATTO = 30, 6, 110, 6, 0.2        # letture (60 al secondo), posizioni, salto minimo di un asse

    def __init__(self, funzione, occupati=()):
        self.funzione, self.occupati = funzione, set(occupati)
        self.n, self.fermo, self.esito, self.errore = 0, 0, None, None
        self.ballerini, self.prima, self.riposo, self.stati, self.livelli = set(), None, None, [], {}

    @property
    def testo(self):
        if self.n < self.ASCOLTO:
            return tr("Un attimo, non toccare nulla…")
        if len(self.stati) > 1 or any(len(v) > 1 for v in self.livelli.values()):
            return tr("Lo vedo. Passa anche dalle altre posizioni, poi <b>fermati</b> due secondi.")
        return tr("Muovi l'interruttore in <b>tutte le posizioni</b>, fermandoti un istante in ognuna. Lascia fermi gli stick. Un pulsante basta premerlo una volta.")

    def leggi(self, assi, segnali):
        if self.esito or self.errore:
            return
        x, b = np.asarray(assi, float), [int(v) for v in segnali]
        self.n += 1
        if self.prima is None:
            self.prima, self.riposo = (x, b), x
            self.conta_b, self.conta_x = 0, np.zeros(len(x), int)
        if self.n <= self.ASCOLTO:
            self.ballerini |= {i for i, (u, v) in enumerate(zip(b, self.prima[1])) if u != v}
            self.prima = x, b
            if self.n == self.ASCOLTO:
                self.stati, self.livelli = [(b, self.n)], {i: [float(v)] for i, v in enumerate(x) if i not in self.occupati}
            return
        netto = lambda v: [0 if i in self.ballerini else u for i, u in enumerate(v)]
        uguali = netto(b) == netto(self.prima[1])
        self.conta_b = self.conta_b + 1 if uguali else 0
        self.conta_x = np.where(abs(x - self.prima[0]) < 0.02, self.conta_x + 1, 0)
        self.prima, self.fermo = (x, b), self.fermo + 1
        if not uguali:
            self.fermo = 0
        if self.conta_b == self.SOSTA and netto(b) != netto(self.stati[-1][0]):
            self.stati.append((b, self.n))
        for i, L in self.livelli.items():
            if self.conta_x[i] == self.SOSTA and abs(x[i] - L[-1]) > self.SCATTO:
                L.append(float(x[i]))
                self.fermo = 0
        mosso = len(self.stati) > 1 or any(len(v) > 1 for v in self.livelli.values())
        if mosso and self.fermo >= self.FINE:
            self._chiudi(netto)

    def _chiudi(self, netto):
        S = [netto(s) for s, _ in self.stati]
        bit = [i for i in range(len(S[0])) if len({s[i] for s in S}) > 1]
        if bit:
            P = []
            for s in S:
                if (q := [s[i] for i in bit]) not in P:
                    P.append(q)
            if len(P) == 3 and [0] * len(bit) in P:                   # tre posizioni con due pulsanti: quella in mezzo li ha spenti tutti e due
                P = [q for q in P if any(q)]
                P.insert(1, [0] * len(bit))
            molla = len(self.stati) == 3 and len(P) == 2 and self.stati[2][1] - self.stati[1][1] < 40
            q = dict(bit=bit, posizioni=P)
        else:
            i = max(self.livelli, key=lambda i: np.ptp(self.livelli[i]))
            P = []
            for v in self.livelli[i]:
                if all(abs(v - u) > self.SCATTO for u in P):
                    P.append(v)
            q, molla = dict(asse=i, posizioni=sorted(P)), False
        if not 2 <= len(P) <= self.MASSIMO:
            self.errore = tr("Ho visto troppe posizioni: sembra una manopola o si sono mossi più comandi insieme. Riprova muovendo solo l'interruttore.")
            return
        q["voci"] = self._voci(len(P), molla)
        self.esito = q

    def _voci(self, m, molla):
        """Che cosa fa ogni posizione, in partenza: poi si cambia nella finestra."""
        v = opzioni(self.funzione)
        if len(v) == 1:
            return [NULLA] + v * (m - 1)
        if molla:
            return [NULLA, SEGUENTE]
        if self.funzione == "fase" and m == 2:
            return ["crociera", "termica"]
        return [v[round(i * (len(v) - 1) / (m - 1))] for i in range(m)] if m <= len(v) or len(v) == 2 else [v[min(i, len(v) - 1)] for i in range(m)]


class ImparaManopola:
    """Riconosce il potenziometro dei flap: l'asse libero che si muove di più. Dove lo si lascia alla fine sono i flap tutti giù."""
    FERMA, LETTURE = 0.03, 90                                         # movimento che si ignora, letture da fermo per chiudere

    def __init__(self, occupati=()):
        self.funzione, self.occupati = "flap", set(occupati)
        self.min = self.max = self.ultimo = None
        self.fermo, self.esito, self.errore = 0, None, None

    @property
    def _corsa(self):
        d = self.max - self.min
        d[[i for i in self.occupati if i < len(d)]] = 0
        return d

    @property
    def testo(self):
        if self.min is not None and self._corsa.max() > 0.5:
            return tr("Lo vedo. Lascialo <b>fermo all'estremo</b> in cui vuoi i flap tutti giù.")
        return tr("Gira il potenziometro <b>da un estremo all'altro</b> e lascialo dove vuoi i flap tutti giù. Non toccare gli stick.")

    def leggi(self, assi, _segnali=()):
        if self.esito or self.errore:
            return
        x = np.asarray(assi, float)
        if self.min is None:
            self.min, self.max, self.ultimo = x.copy(), x.copy(), x
        self.min, self.max = np.minimum(self.min, x), np.maximum(self.max, x)
        d = self._corsa
        k = int(np.argmax(d))
        if d[k] < 0.5 or abs(x[k] - self.ultimo[k]) > self.FERMA:
            self.fermo, self.ultimo = 0, x
            return
        self.fermo += 1
        if self.fermo < self.LETTURE:
            return
        a, b = float(self.min[k]), float(self.max[k])
        u = (x[k] - a) / (b - a)
        if 0.1 < u < 0.9:
            self.errore = tr("Si è fermato a metà corsa. Riprova e lascialo a un estremo, quello dei flap tutti giù.")
            return
        a, b = (a, b) if u > 0.5 else (b, a)
        self.esito = dict(asse=k, basso=a, centro=(a + b) / 2, alto=b, su=-5, giu=15)


class Radiocomando:
    """Il controllo in uso dal simulatore: si collega e si scollega da solo."""

    def __init__(self, cerca=hid.cerca, dove=None):
        self.cerca, self.dove = cerca, dove
        self.d, self.regola, self.attivo = None, Regolazione(), True
        self.assi, self.pulsanti, self.dove_sono, self.impegnato = [], [], {}, False

    @property
    def in_uso(self):
        return bool(self.d and self.attivo and self.regola.pronta)

    def aggiorna(self) -> bool:
        """Cerca un controllo se non ce n'è uno. True se è cambiato qualcosa."""
        if self.d is not None:
            return False
        for d in self.cerca():
            if d.apri():
                self.d, self.regola, self.dove_sono = d, carica(d.nome, self.dove), {}
                self.leggi()
                return True
        return False

    def leggi(self) -> bool:
        """Legge i canali. False se non c'è un controllo o è stato scollegato."""
        if self.d is None:
            return False
        q = self.d.leggi()
        if q is None:
            self.d.chiudi()
            self.d, self.assi, self.pulsanti = None, [], []
            return False
        self.assi, self.pulsanti = q
        return True

    def comandi(self) -> dict:
        return self.regola.valori(self.assi) if self.in_uso and self.leggi() else {}

    def azioni(self) -> list:
        """[(funzione, voce, scatto)] degli interruttori, dopo `comandi`: scatto = l'interruttore si è appena mosso. Nulla mentre è aperta la finestra dei canali."""
        if not self.in_uso or self.impegnato:
            self.dove_sono = {}
            return []
        out = []
        for k, i in self.regola.posizioni(self.assi, self.pulsanti).items():
            if i is None:                                             # a metà tra due posizioni
                continue
            q, scatto = self.regola.interruttori[k], self.dove_sono.get(k, i) != i
            self.dove_sono[k] = i
            voce = q["voci"][i] if i < len(q["voci"]) else NULLA
            if voce != NULLA and (scatto or voce != SEGUENTE and k not in SOLO_SCATTO):
                out.append((k, voce, scatto))
        return out

    @property
    def primo_libero(self):
        """Il primo pulsante rilancia, finché non si sceglie altro."""
        return "rilancia" not in self.regola.interruttori and not any(0 in q.get("bit", ()) for q in self.regola.interruttori.values())

    def flap(self):
        """Gradi di flap chiesti dal potenziometro, dopo `comandi`. None se non è assegnato o se è aperta la finestra dei canali."""
        return self.regola.flap(self.assi) if self.in_uso and not self.impegnato else None

    def memorizza(self, regola):
        self.regola = regola
        if self.d:
            salva(self.d.nome, regola, self.dove)


class Barra(QWidget):
    """Valore di un canale (-1..1) o del gas (0..1)."""

    def __init__(self, colore=SERIE[0], da_zero=False):
        super().__init__()
        self.colore, self.da_zero, self.x = colore, da_zero, None
        self.setFixedHeight(16)
        self.setMinimumWidth(150)

    def metti(self, x):
        if x != self.x:
            self.x = x
            self.update()

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        g.setPen(Qt.NoPen)
        L, H = self.width(), self.height()
        g.setBrush(QColor(MODELLO[0]))
        g.drawRoundedRect(QRectF(0, 3, L, H - 6), 4, 4)
        if self.x is None:
            return
        zero, qui = (0.0, self.x * L) if self.da_zero else (L / 2, (self.x + 1) / 2 * L)
        g.setBrush(QColor(self.colore))
        g.drawRoundedRect(QRectF(min(zero, qui), 3, abs(qui - zero), H - 6), 3, 3)
        g.drawEllipse(QRectF(min(max(qui - 6, 0), L - 12), H / 2 - 6, 12, 12))


class Interruttori(QWidget):
    """Una riga per funzione: dove sta l'interruttore, che cosa fa ogni sua posizione, «Assegna» per insegnarlo."""

    def __init__(self, radio: Radiocomando):
        super().__init__()
        self.radio, self.impara, self.visti, self.righe = radio, None, None, {}
        l = QVBoxLayout(self)
        self.testo = QLabel(objectName="nota", wordWrap=True)
        self.testo.setMinimumHeight(48)
        l.addWidget(self.testo)
        self.g = QGridLayout()
        self.g.setColumnStretch(2, 1)
        for i, (k, nome, _) in enumerate(FUNZIONI):
            t, w, a, x = QLabel(objectName="nota"), QWidget(), QPushButton(tr("Assegna")), QPushButton(tr("Togli"))
            t.setMinimumWidth(130)
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            a.clicked.connect(lambda _=0, k=k: self._assegna(k))
            x.clicked.connect(lambda _=0, k=k: self._togli(k))
            for j, q in enumerate((QLabel(nome), t, w, a, x)):
                self.g.addWidget(q, i, j)
            a.setAutoDefault(False)
            x.setAutoDefault(False)
            self.righe[k] = NS(testo=t, posto=h, assegna=a, togli=x, scelte=[])
        self._riga_flap(len(FUNZIONI))
        l.addLayout(self.g)
        self.accesi = QLabel(objectName="nota", wordWrap=True)
        l.addWidget(self.accesi)
        l.addStretch(1)

    def _riga_flap(self, i):
        """Il potenziometro dei flap: quanti gradi in più della fase ai due estremi, e l'angolo di adesso."""
        t, w, a, x = QLabel(objectName="nota"), QWidget(), QPushButton(tr("Assegna")), QPushButton(tr("Togli"))
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        su, giu, inv, ora = QSpinBox(), QSpinBox(), QPushButton(tr("Inverti")), QLabel()
        su.setRange(-int(FLAP_MAX), 0)
        giu.setRange(0, int(FLAP_MAX))
        for q, k, nome in ((su, "su", "su"), (giu, "giu", "giù")):
            q.setSuffix("°")
            q.setToolTip(tr("Gradi di flap a questo estremo del potenziometro. Si sommano a quelli della fase di volo; a metà corsa restano quelli della fase."))
            q.valueChanged.connect(lambda g, k=k: self._corsa_flap(k, g))
            h.addWidget(QLabel(nome))
            h.addWidget(q)
        ora.setMinimumWidth(84)
        h.addWidget(ora)
        h.addStretch(1)
        h.addWidget(inv)
        a.clicked.connect(lambda: self._assegna("flap"))
        x.clicked.connect(self._togli_flap)
        inv.clicked.connect(self._inverti_flap)
        for q in (a, x, inv):
            q.setAutoDefault(False)
        for j, q in enumerate((QLabel(tr("Flap")), t, w, a, x)):
            self.g.addWidget(q, i, j)
        self.flap = NS(testo=t, posto=w, su=su, giu=giu, ora=ora, assegna=a, togli=x)

    def _corsa_flap(self, k, g):
        v = self.radio.regola.voci.get("flap")
        if v and v[k] != g:
            v[k] = g
            self.radio.memorizza(self.radio.regola)

    def _togli_flap(self):
        self.radio.regola.voci.pop("flap", None)
        self.radio.memorizza(self.radio.regola)

    def _inverti_flap(self):
        self.radio.regola.inverti("flap")
        self.radio.memorizza(self.radio.regola)

    def _nome(self, q):
        d = self.radio.d
        if "asse" in q:
            return tr("canale {}", q['asse'] + 1)
        nomi = getattr(d, "segnali", None) or [tr("pulsante {}", i + 1) for i in range(len(self.radio.pulsanti))]
        v = [nomi[i] if i < len(nomi) else tr("segnale {}", i + 1) for i in q["bit"]]
        return v[0] + "".join(", " + n.split()[-1] for n in v[1:])

    def _riempi(self):
        """Gli elenchi si rifanno solo quando cambia l'assegnazione."""
        v = self.radio.regola.voci.get("flap")
        self.flap.testo.setText(tr("canale {}", v['asse'] + 1) if v else tr("potenziometro"))
        self.flap.posto.setVisible(bool(v))
        self.flap.togli.setEnabled(bool(v))
        if v:
            self.flap.su.setValue(v["su"])
            self.flap.giu.setValue(v["giu"])
        for k, r in self.righe.items():
            for w in r.scelte:
                r.posto.removeWidget(w)
                w.hide()
                w.deleteLater()
            r.scelte, q = [], self.radio.regola.interruttori.get(k)
            r.testo.setText(self._nome(q) if q else tr("non assegnato"))
            r.togli.setEnabled(bool(q))
            v = opzioni(k)
            for i, voce in enumerate(q["voci"] if q else ()):
                w = Scelta()
                w.addItems([NULLA, *v, *([SEGUENTE] if len(v) > 1 else [])])
                w.setCurrentText(voce)
                w.activated.connect(lambda _=0, k=k, i=i, w=w: self._cambia(k, i, w.currentText()))
                r.posto.addWidget(w)
                r.scelte.append(w)

    def aggiorna(self, c_e):
        q = self.radio
        firma = q.d, repr(q.regola.interruttori), repr(q.regola.voci.get("flap"))
        if firma != self.visti:
            self.visti = firma
            self._riempi()
        if self.impara and not c_e:
            self.impara = None
        if self.impara:
            m = self.impara
            m.leggi(q.assi, q.pulsanti)
            self.testo.setText(f"<b>{next((n for k, n, _ in FUNZIONI if k == m.funzione), 'Flap')}.</b> {m.testo}")
            if m.esito:
                (q.regola.voci if m.funzione == "flap" else q.regola.interruttori)[m.funzione] = m.esito
                q.memorizza(q.regola)
                self.impara = None
            elif m.errore:
                self.avviso, self.impara = m.errore, None
        elif not c_e:
            self.testo.setText(tr("Collega il radiocomando per assegnare gli interruttori."))
        else:
            self.testo.setText(self.avviso or tr("Premi «Assegna» accanto a una funzione e muovi l'interruttore. Poi scegli che cosa fa ogni posizione: quella in cui si trova adesso ha il bordo colorato."))
        dove = q.regola.posizioni(q.assi, q.pulsanti) if c_e else {}
        for k, r in self.righe.items():
            r.assegna.setEnabled(c_e)
            r.assegna.setText(tr("Annulla la finestra") if self.impara and self.impara.funzione == k else tr("Assegna"))
            for i, w in enumerate(r.scelte):
                stile = f"QComboBox {{ border: 2px solid {SERIE[2]}; }}" if dove.get(k) == i else ""
                if w.styleSheet() != stile:
                    w.setStyleSheet(stile)
        self.flap.assegna.setEnabled(c_e)
        self.flap.assegna.setText(tr("Annulla la finestra") if self.impara and self.impara.funzione == "flap" else tr("Assegna"))
        g = q.regola.flap(q.assi) if c_e else None
        self.flap.ora.setText("" if g is None else tr("adesso {}°", format(g, "+.0f")).replace("-", "−").replace("+0", "0").replace("−0", "0"))
        nomi = getattr(q.d, "segnali", None) or [tr("pulsante {}", i + 1) for i in range(len(q.pulsanti))]
        self.accesi.setText(tr("Accesi adesso: {}. Se muovendo un interruttore qui non cambia nulla, e nemmeno nei canali, il radiocomando non lo trasmette al computer.", ', '.join(n for n, x in zip(nomi, q.pulsanti) if x) or tr('nessuno')) if c_e else "")

    avviso = ""

    def _assegna(self, k):
        self.avviso = ""
        r = self.radio.regola
        if self.impara and self.impara.funzione == k:
            self.impara = None
        elif k == "flap":                                             # non gli stick né gli interruttori già assegnati
            self.impara = ImparaManopola([v["asse"] for c, v in r.voci.items() if c != "flap"] + [q["asse"] for q in r.interruttori.values() if "asse" in q])
        else:
            self.impara = Impara(k, [v["asse"] for c, v in r.voci.items() if c != "fase"])

    def _togli(self, k):
        self.radio.regola.interruttori.pop(k, None)
        self.radio.memorizza(self.radio.regola)

    def _cambia(self, k, i, voce):
        self.radio.regola.interruttori[k]["voci"][i] = voce
        self.radio.memorizza(self.radio.regola)


class DialogoRadio(QDialog):
    """Canali dal vivo a sinistra, comandi ottenuti a destra e calibrazione guidata."""

    def __init__(self, padre, radio: Radiocomando):
        super().__init__(padre)
        self.setWindowTitle(tr("Radiocomando"))
        self.radio, self.guida, self.visto = radio, None, None
        l = QVBoxLayout(self)
        self.stato = QLabel(objectName="titolo")
        self.testo = QLabel(objectName="nota", wordWrap=True)
        self.testo.setMinimumHeight(44)
        l.addWidget(self.stato)
        l.addWidget(self.testo)
        self.schede, stick, self.inter = QTabWidget(), QWidget(), Interruttori(radio)
        self.schede.addTab(stick, tr("Stick e motore"))
        self.schede.addTab(self.inter, tr("Interruttori"))
        l.addWidget(self.schede, 1)
        principale, l = l, QVBoxLayout(stick)
        r = QHBoxLayout()
        self.sx, self.dx = QGridLayout(), QGridLayout()
        for q in (self.sx, self.dx):
            w = QVBoxLayout()
            w.addLayout(q)
            w.addStretch(1)
            r.addLayout(w, 1)
        r.setSpacing(28)
        l.addLayout(r)
        self.dx.addWidget(QLabel(tr("<b>Comandi</b>")), 0, 0, 1, 3)
        self.barre = {}
        for i, (k, nome, *_) in enumerate(COMANDI, 1):
            self.barre[k] = Barra(SERIE[2], k == "gas")
            b = QPushButton(tr("Inverti"))
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=0, k=k: self._inverti(k))
            for j, x in enumerate((QLabel(nome), self.barre[k], b)):
                self.dx.addWidget(x, i, j)
        l.addSpacing(8)
        self.canali = []
        l.addStretch(1)
        l = principale
        r = QHBoxLayout()
        self.b_guida, self.b_avanti, b = QPushButton(tr("Calibra"), objectName="primario"), QPushButton(tr("Avanti")), QPushButton(tr("Chiudi"))
        self.b_guida.clicked.connect(self._calibra)
        self.b_avanti.clicked.connect(self._prosegui)
        b.clicked.connect(self.accept)
        for x in (self.b_guida, self.b_avanti, b):
            x.setAutoDefault(False)
        r.addWidget(self.b_guida)
        r.addWidget(self.b_avanti)
        r.addStretch(1)
        r.addWidget(b)
        l.addLayout(r)
        self.setMinimumSize(800, 680)
        self.giro = QTimer(self, interval=16)
        self.giro.timeout.connect(self._passo)
        self.giro.start()
        self.attesa = 0
        self._passo()

    def _colonna(self):
        """Una barra per ogni canale del controllo collegato."""
        while self.sx.count():
            w = self.sx.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        self.canali = []
        d = self.radio.d
        self.sx.addWidget(QLabel(tr("<b>Canali dal vivo</b>")), 0, 0, 1, 3)
        for i, nome in enumerate(d.nomi if d else [], 1):
            q = Barra(), QLabel()
            q[1].setMinimumWidth(48)
            for j, x in enumerate((QLabel(f"{i}  {nome}"), *q)):
                self.sx.addWidget(x, i, j)
            self.canali.append(q)

    def _passo(self):
        r = self.radio
        self.attesa -= 1
        if r.d is None and self.attesa <= 0:
            self.attesa = 60
            r.aggiorna()
        c_e = r.leggi()
        if self.visto is not r.d or not self.sx.count():
            self.visto, self.guida = r.d, None
            self._colonna()
        if not c_e:
            self.stato.setText(tr("Nessun radiocomando collegato"))
            self.testo.setText(tr("Collegalo con il cavo USB e scegli sulla radio la modalità <b>joystick</b> (su EdgeTX e OpenTX compare all'inserimento del cavo). Lo riconosco da solo."))
        else:
            self.stato.setText(r.d.nome)
            for (b, t), x in zip(self.canali, r.assi):
                b.metti(x)
                t.setText(f"{100 * x:.0f}%")
            if self.guida:
                self.guida.leggi(r.assi)
                self.testo.setText(tr(self.guida.testo))
                if self.guida.finita:
                    voci, m = dict(self.guida.voci), r.regola.voci.get("flap")
                    if m and m["asse"] not in [v["asse"] for v in voci.values()]:      # il potenziometro resta, se non è diventato uno stick
                        voci["flap"] = m
                    r.memorizza(Regolazione(voci, r.regola.interruttori))
                    self.guida = None
            elif not r.regola.pronta:
                self.testo.setText(tr("Da calibrare: premi «Calibra» e segui le indicazioni. Serve una volta sola per ogni radio."))
            else:
                self.testo.setText(tr("Muovi gli stick e controlla che le barre dei comandi vadano dalla parte giusta: destra, cabra e motore al massimo riempiono verso destra."))
        self.inter.aggiorna(c_e)
        self.testo.setVisible(not c_e or self.guida is not None or not r.regola.pronta or self.schede.currentIndex() == 0)
        v = (Regolazione(self.guida.voci) if self.guida else r.regola).valori(r.assi) if c_e else {}
        for k, b in self.barre.items():
            b.metti(v.get(k))
        self.b_guida.setEnabled(c_e)
        self.b_guida.setText(tr("Ricomincia") if self.guida else tr("Calibra"))
        self.b_avanti.setVisible(self.guida is not None)
        if self.guida:
            self.b_avanti.setText(tr("Salta") if self.guida.passo == "impara" else tr("Avanti"))
            self.b_avanti.setEnabled(self.guida.avanti or self.guida.salta)

    def _calibra(self):
        self.schede.setCurrentIndex(0)
        self.guida = Guida(len(self.radio.assi))
        self.guida.leggi(self.radio.assi)

    def _prosegui(self):
        if self.guida:
            self.guida.prosegui()

    def _inverti(self, k):
        if not self.guida and k in self.radio.regola.voci:
            self.radio.regola.inverti(k)
            self.radio.memorizza(self.radio.regola)

    def done(self, x):
        self.giro.stop()
        super().done(x)

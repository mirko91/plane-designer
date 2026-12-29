"""Simulatore di volo a sei gradi di libertà sul modello a strisce di `volo.py`.

Mondo: x est, y nord, z in alto [m]. Assi corpo come in `volo.py`: x verso la coda, y a destra, z in alto.

Oltre alle forze stazionarie ci sono: ritardi del flusso (portanza, deflessione sulla coda, stallo dinamico), massa d'aria trascinata,
elica con inerzia, coppia, soffio, giroscopio e trazione asimmetrica, effetto suolo, gradiente di vento e raffiche diverse da una
semiala all'altra, vento che cambia forza e direzione, ala che flette e si torce, servi con ritardo e velocità finita, contatto elastico col terreno con attrito.
"""
from __future__ import annotations

import copy
from collections import deque
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import decimali, tr
from . import crociera, motore, stabilita
from .flessione import Flessione
from .fusoliera import carrello, elica, posto_ventola, prese, sezione
from .progetto import SPORTIVI
from .prestazioni import G0, tratti_mobili, tratto_alettoni, tratto_flap, tratto_freni
from .registro import Percorso, Registro
from .volo import Aereo, dove_stalla

DT = 1 / 200
LUOGHI = ["Pianura", "Termiche", "Pendio"]
PILOTAGGI = ["Assistito", "Stabilizzato", "Diretto"]
CORSE = ["Normali", "Ampie", "Piene"]                           # corsa dell'elevatore: `Volo.quota_corsa`
# Assistito: da dove l'aiuto comincia a lasciare il posto a chi pilota a dove lo lascia del tutto. Tirando cede già da metà corsa: più tardi il modello restava appeso
# a muso alto e lento, senza stallare, e poi stallava solo a stick quasi pieno
FONDO = 0.50, 0.80
FONDO_AL = 0.75, 0.98                                             # lo stesso per gli alettoni
PARTENZE = ["In volo", "Lancio a mano", "Da terra", "Verricello", "Elastico"]
COL_CAVO = PARTENZE[3:]
# Miscele della radio: gradi di snap flap a tutto cabra, butterfly (su gli alettoni, giù i flap), quota in meno della corsa in giù degli alettoni [%]
MISCELE = dict(snap=0.0, farfalla=False, farf_al=25.0, farf_fl=50.0, diff=0.0)
RITARDO = 5                                                         # passi tra stick e servo: 25 ms di trasmissione
SERVO = 8.0                                                         # velocità del servo [rad/s], circa 60° in 0,13 s
GANCIO = 0.06                                                       # gancio di traino davanti al baricentro, in corde medie
GIRO = 0.50                                                         # giroscopio sul direzionale dei modelli senza alettoni [comando per rad/s]


def _di_troppo(w, chiesta):
    """Parte di una rotazione che il pilota non ha chiesto. Se il modello gira meno del voluto è zero: l'elettronica smorza, non aggiunge comando."""
    return float(w - np.clip(w, min(chiesta, 0.0), max(chiesta, 0.0)))


def _ruota(w):
    """Matrice di rotazione da un vettore angolo (Rodrigues)."""
    a = float(np.linalg.norm(w))
    if a < 1e-12:
        return np.eye(3)
    k = w / a
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def _log(h):
    """Vento frenato dall'attrito col terreno: profilo logaritmico, 1 a 10 m d'altezza su erba."""
    return np.clip(np.log(h / 0.03 + 1) / np.log(10 / 0.03 + 1), 0, 1.35)


class Aria:
    """Terreno, vento, turbolenza e correnti ascendenti. Al pendio il vento è quello che si misura sul ciglio, a 2,5 m da terra."""
    CIMA = 40.0                                                     # dislivello del pendio [m]

    def __init__(self, luogo="Pianura", vento=0.0, turbolenza=0.3, seme=3):
        self.luogo, self.vento, self.turbolenza = luogo, float(vento), float(turbolenza)
        self.caso, self.caso_vento = np.random.default_rng(seme), np.random.default_rng(seme + 2)
        self.raffica, self.giro, self.t = np.zeros(3), np.zeros(3), 0.0
        self.strada = np.zeros(2)                                     # quanta strada ha fatto l'aria a 10 m da terra: le termiche vanno con lei [m]
        self.forza, self.lato = 1.0, 0.0                              # il vento vero va a ondate: forza (1 = quella scelta) e direzione [rad]
        self.sigma, self.scala = 0.0, 3.0                             # raffica verticale [m/s] e sua lunghezza [m] dov'è il modello
        c = np.random.default_rng(seme + 1)
        self.termiche = np.stack([c.uniform(-220, 260, 9), c.uniform(-240, 240, 9), c.uniform(24, 45, 9), c.uniform(1.3, 3.0, 9)], 1)

    def quota(self, x, y):
        """Altezza del terreno: piano, oppure un pendio di 40 m con il ciglio verso est. Il pilota sta sempre a quota zero."""
        if self.luogo != "Pendio":
            return 0.0 * np.asarray(x, float)
        t = np.clip((np.asarray(x, float) + 100) / 100, 0, 1)
        return self.CIMA * (t * t * (3 - 2 * t) - 1)

    def pendenza(self, x):
        if self.luogo != "Pendio":
            return 0.0
        t = np.clip((np.asarray(x, float) + 100) / 100, 0, 1)
        return self.CIMA * 6 * t * (1 - t) / 100

    @classmethod
    def _campo(cls):
        """Vento attorno al pendio per 1 m/s misurato sul ciglio: tabella (x, altezza dal terreno, [orizzontale, verticale]).

        Flusso potenziale che segue il terreno (pannelli di sorgenti). Lungo ogni linea di corrente l'aria conserva il freno preso a valle
        dall'attrito: così il campo non crea né perde aria. Il massimo della salita sta davanti e sopra il ciglio, e cala con la quota.
        """
        if not hasattr(cls, "_tabella"):
            suolo = cls("Pendio")
            fitti = np.linspace(-110, 10, 81)
            lontani = 10 + np.cumsum(1.5 * 1.09 ** np.arange(1, 45))
            xp = np.concatenate([-100 - lontani[::-1], fitti, lontani])
            P = np.stack([xp, suolo.quota(xp, 0)], 1)
            d = np.diff(P, axis=0)
            l = np.hypot(*d.T)
            t = d / l[:, None]
            n = np.stack([-t[:, 1], t[:, 0]], 1)

            def influenza(X):
                q = X[:, None] - P[None, :-1]
                a, b = (q * t).sum(2), (q * n).sum(2)
                u = np.log((a * a + b * b + 1e-12) / ((a - l) ** 2 + b * b + 1e-12)) / (4 * np.pi)
                v = (np.arctan2(b, a - l) - np.arctan2(b, a)) / (2 * np.pi)
                return u[..., None] * t + v[..., None] * n
            C = (P[:-1] + P[1:]) / 2
            sorgenti = np.linalg.solve((influenza(C + 1e-6 * n) * n[:, None]).sum(2), -n[:, 0])
            x, h = cls._X, cls._ALTO * np.expm1(np.arange(cls._NH) / cls._PASSO_H)
            X, H = np.meshgrid(x, np.maximum(h, 1.0), indexing="ij")
            z = suolo.quota(X, 0)
            W = np.concatenate([influenza(q).transpose(0, 2, 1) @ sorgenti for q in np.array_split(np.stack([X.ravel(), (z + H).ravel()], 1), 20)]).reshape(*X.shape, 2) + [1.0, 0]
            basso = h < 1.0                                           # rasente al terreno l'aria gli scorre lungo
            forza = np.linalg.norm(W[:, basso], axis=2)
            m = suolo.pendenza(x)[:, None]
            W[:, basso] = np.stack([forza / np.sqrt(1 + m * m), forza * m / np.sqrt(1 + m * m)], 2)
            portata = np.concatenate([np.zeros((len(x), 1)), np.cumsum((W[:, 1:, 0] + W[:, :-1, 0]) / 2 * np.diff(h), 1)], 1)
            W = W * _log(portata)[..., None]                          # la portata sotto un punto dice da che altezza arriva quell'aria
            i = int(np.argmin(abs(x)))
            cls._tabella = W / np.hypot(np.interp(2.5, h, W[i, :, 0]), np.interp(2.5, h, W[i, :, 1]))
        return cls._tabella

    _X, _ALTO, _NH, _PASSO_H = np.arange(-400.0, 401.0, 4.0), 0.3, 64, 8.6     # fino a circa 450 m d'altezza

    def pendio(self, x, h):
        """(orizzontale, verticale) del vento per 1 m/s sul ciglio, ad altezza h dal terreno."""
        T = self._campo()
        u = np.clip((x - self._X[0]) / 4.0, 0, len(self._X) - 1.001)
        v = np.clip(self._PASSO_H * np.log1p(h / self._ALTO), 0, self._NH - 1.001)
        i, j = u.astype(int), v.astype(int)
        a, b = (u - i)[:, None], (v - j)[:, None]
        W = (1 - a) * ((1 - b) * T[i, j] + b * T[i, j + 1]) + a * ((1 - b) * T[i + 1, j] + b * T[i + 1, j + 1])
        return W * (1 - 0.45 * self.dietro(x, h))[:, None]

    @staticmethod
    def dietro(x, h):
        """Quanto si è nell'aria lenta e rotta che ristagna sul pianoro, dietro il ciglio (0-1)."""
        t = np.clip((x - 5) / 25, 0, 1)
        return t * t * (3 - 2 * t) * np.exp(-np.maximum(x - 30, 0) / 60 - (h / 7) ** 2)

    def centri(self, h, presso=(0.0, 0.0)):
        """Centri delle termiche alla quota h. Il disegno si ripete ogni 600 m: di ognuna conta la copia più vicina al punto `presso`, così non finiscono mai e non saltano.

        Scorrono con l'aria e si inclinano di quanto il vento in alto è più forte: chi gira dentro viene portato via insieme a loro, non buttato fuori."""
        x = self.termiche[:, 0] + self.strada[0] + 0.35 * self.vento * np.asarray(h)[..., None] / self.termiche[:, 3]
        y = self.termiche[:, 1] + self.strada[1]
        vicina = lambda c, p: np.asarray(p)[..., None] + (c - np.asarray(p)[..., None] + 300) % 600 - 300
        return vicina(x, presso[0]), vicina(y, presso[1])

    def media(self, P):
        """Vento senza turbolenza nei punti P (n, 3)."""
        P = np.atleast_2d(P)
        h = np.maximum(P[:, 2] - self.quota(P[:, 0], P[:, 1]), 0.05)
        w = np.zeros((len(P), 3))
        w[:, 0] = self.vento * _log(h)
        if self.luogo == "Pendio":
            w[:, [0, 2]] = self.vento * self.pendio(P[:, 0], h)
        elif self.luogo == "Termiche":
            cx, cy = self.centri(h, (P[:, 0], P[:, 1]))
            r2 = ((P[:, [0]] - cx) ** 2 + (P[:, [1]] - cy) ** 2) / self.termiche[:, 2] ** 2
            z = h / 700
            quota = np.clip(2.1 * np.cbrt(z) * (1 - 1.1 * z), 0, None)      # profilo di Lenschow: forte a un terzo dello strato
            w[:, 2] += (self.termiche[:, 3] * (1 - 0.45 * r2) * np.exp(-r2)).sum(1) * quota - 0.12 * quota
            # L'aria che sale va rimpiazzata: in basso la termica la richiama da ogni lato, in alto la spinge fuori (conservazione della massa)
            zb = np.maximum(h, 3.0) / 700
            cresce = np.where(1.1 * zb < 1, 2.1 / 700 * (zb ** (-2 / 3) - 4.4 * zb ** (1 / 3)) / 3, 0.0)
            e = np.exp(-r2)
            fuori = -self.termiche[:, 3] * cresce[:, None] * (0.55 * (1 - e) + 0.45 * r2 * e) / np.maximum(2 * r2, 1e-6)       # per metro di distanza dal centro
            richiamo = (fuori * (P[:, [0]] - cx)).sum(1), (fuori * (P[:, [1]] - cy)).sum(1)
        lato = w[:, 0] * self.forza
        w[:, 0], w[:, 1] = lato * np.cos(self.lato), lato * np.sin(self.lato)
        if self.luogo == "Termiche":
            w[:, 0] += richiamo[0]
            w[:, 1] += richiamo[1]
        if self.luogo == "Pendio":
            w[:, 2] *= self.forza * np.cos(self.lato)               # sale solo la parte che investe il pendio di fronte
        return w

    def avanza(self, p, V, dt):
        """Turbolenza di Dryden a bassa quota nel punto p, per un modello che la attraversa a velocità V."""
        self.t += dt
        self.strada = self.strada + self.vento * self.forza * dt * np.array([np.cos(self.lato), np.sin(self.lato)])
        if self.turbolenza <= 0:
            self.raffica, self.giro, self.forza, self.lato = np.zeros(3), np.zeros(3), 1.0, 0.0
            return
        # Ondate di 10-20 secondi, quelle che si sentono in faccia sul campo
        a, b, d = dt / 12.0, dt / 18.0, self.caso_vento.standard_normal(2)
        self.forza = float(np.clip(self.forza + a * (1 - self.forza) + 0.18 * self.turbolenza * np.sqrt(2 * a) * d[0], 0.4, 1.7))
        self.lato = float(np.clip(self.lato * (1 - b) + 0.16 * self.turbolenza * np.sqrt(2 * b) * d[1], -0.6, 0.6))
        h = float(np.clip(p[2] - self.quota(p[0], p[1]), 1.0, 300))
        k = (0.177 + 0.0027 * h) ** 0.4
        sw = 0.1 * (1.0 + self.vento) * 2.2 * self.turbolenza         # anche senza vento l'aria di giornata è un po' mossa
        if self.luogo == "Termiche":
            sw += 0.5 * self.turbolenza * abs(float(self.media(p)[0, 2]))      # dentro la termica l'aria ribolle: raffiche di circa un sesto della salita con la turbolenza predefinita
        s = np.array([sw / k, sw / k, sw]) * min(1.0, 0.4 + h / 25)
        if self.luogo == "Pendio":
            # L'aria che risale un fianco pulito è più liscia che in pianura; dietro il ciglio invece ci sono i rotori
            s = s * (0.6 + 1.9 * float(self.dietro(np.array(p[0]), h)))
        L = np.array([h / k**3, h / k**3, h]).clip(3, 200)
        self.sigma, self.scala = float(s[2]), float(L[2])
        a = np.exp(-max(V, 2) * dt / L)
        self.raffica = a * self.raffica + np.sqrt(1 - a * a) * s * self.caso.standard_normal(3)

    def rotazione(self, V, b, dt):
        """Raffiche più piccole dell'apertura: fanno rollare, beccheggiare e imbardare [rad/s, assi corpo], secondo Dryden (MIL-F-8785C)."""
        if self.turbolenza <= 0:
            return self.giro
        s = self.sigma * 1.9 / np.sqrt(self.scala * b) * np.array([1.0, 0.5, 0.6])
        a = np.exp(-np.pi * max(V, 2) * dt / (4 * b))
        self.giro = a * self.giro + np.sqrt(1 - a * a) * s * self.caso.standard_normal(3)
        return self.giro


def a_flettere(a: Aereo) -> Flessione:
    """Flessibilità del modello con uno stato suo; i dati si calcolano una volta e restano nei risultati."""
    if getattr(a.r, "flessione", None) is None:
        a.r.flessione = Flessione(a)
    f = copy.copy(a.r.flessione)
    f.azzera()
    return f


class Elica:
    """Motore ed elica ricavati da spinta statica, passo e giri del progetto."""

    def __init__(self, a: Aereo):
        p = a.p
        self.c_e = bool(p.motore)
        self.giri, self.angolo = 0.0, 0.0                             # [giri/s]
        if not self.c_e:
            return
        self.n0 = p.elica_giri / 60
        T0, passo = p.spinta / 1000 * G0, p.elica_passo * 0.0254
        e = elica(p, a.rho)                                           # diametro e posto sono gli stessi del disegno
        self.D = e.D
        self.ct = T0 / (a.rho * self.n0**2 * self.D**4)
        self.J0 = max(passo / self.D * 1.15, 0.25)                    # avanzamento a spinta nulla
        self.cp = 0.55 * self.ct**1.5 / np.sqrt(np.pi / 8) / 0.55 + 0.012   # potenza ideale più attrito di pala
        self.I = 0.023 * self.D**4 + 0.25 * p.mot_massa / 1000 * 0.018**2   # inerzia di rotazione [kg m²]: elica in plastica (una 13 pollici pesa 45 g, raccolti a 0,45 raggi) e campana del motore
        # Motore elettrico: la coppia cala in proporzione ai giri fino a zero al regime a vuoto. A gas pieno e modello fermo dà i giri del progetto
        self.Q0 = a.rho * self.n0**2 * self.D**5 * self.cp / (2 * np.pi) * 1.05
        g = motore.gruppo(p)
        self.vuoto = max(g.kv * g.celle * motore.CELLA / 60, 1.08 * self.n0) if g.kv > 0 else 1.22 * self.n0
        self.ripiega = p.categoria == "Motoaliante"
        self.x = e.x_pale
        # Motore inclinato di un paio di gradi a destra e in giù, come si monta davvero: compensa soffio e coppia, e dando gas il muso non sale
        davanti = self.x < a.cg[0]
        destra, giu = np.radians([DESTRA, GIU.get(p.categoria, 1.0)]) if davanti and p.sportivo else (0.0, 0.0)
        self.asse = np.array([np.cos(destra) * np.cos(giu), -np.sin(destra), np.sin(giu)])
        self.pos = np.array([self.x, 0, e.z]) - a.cg
        dietro = a.pos[:, 0] - 0.2 * a.corda > self.x - 0.02
        r = np.hypot(a.pos[:, 1], a.pos[:, 2])
        R = 0.5 * self.D * 0.8                                        # il soffio si restringe
        self.bagnate = dietro * np.clip((R + a.ds / 2 - r) / a.ds, 0, 1)
        self.sviluppo = 1 + np.clip((a.pos[:, 0] - self.x) / np.hypot(a.pos[:, 0] - self.x, self.D / 2), 0, 1)   # il soffio accelera a valle

    def _freno(self, J):
        """Coppia dell'elica rispetto a quella da ferma; negativa quando è l'aria a farla girare."""
        return float(np.clip(1.05 - 0.7 * J / self.J0, -0.4, 1.1))

    def _gira(self, a, gas, v, dt):
        """Giri dall'equilibrio tra coppia del motore e dell'elica: in volo l'elica si scarica e il motore sale di giri; a gas chiuso fa da mulinello."""
        acceso = gas > 0.02
        if not acceso and (self.ripiega or self.giri < 2):
            self.giri *= np.exp(-dt / 0.15)                           # il freno del regolatore, o l'elica già ferma
            return
        k = self.Q0 / (self.vuoto - self.n0)
        Qm = min(k * (gas * self.vuoto - self.giri), 1.8 * self.Q0) if acceso else 0.0
        Qm = max(Qm, 0.0) - 0.03 * self.Q0                            # il regolatore non frena; restano gli attriti
        n = max(self.giri, 1.0)
        Qe = a.rho * n**2 * self.D**5 * self.cp / (2 * np.pi) * self._freno(max(v, 0.0) / (n * self.D))
        pende = (k * acceso + 2 * self.Q0 * n / self.n0**2) / (2 * np.pi * self.I)
        self.giri = max(self.giri + dt * (Qm - Qe) / (2 * np.pi * self.I) / (1 + dt * pende), 0.0)

    def regime(self, a, gas, v):
        """Giri [al secondo] a regime con il gas dato, a v m/s."""
        e = copy.copy(self)
        e.giri = gas * self.n0
        for _ in range(60):
            prima = e.giri
            e._gira(a, gas, v, 0.1)
            if abs(e.giri - prima) < 1e-3:
                break
        return e.giri

    def passo(self, a, gas, W, om, dt):
        """Forza e momento in assi corpo, e aria in più sulle strisce bagnate dal soffio."""
        if not self.c_e:
            return np.zeros(3), np.zeros(3), None
        self._gira(a, gas, float(W[0]), dt)
        self.angolo = (self.angolo + 2 * np.pi * self.giri * dt) % (2 * np.pi)
        v = float(W[0])
        if self.giri < 2:
            # Ferma: si ripiega sui motoalianti, altrimenti è un freno
            D = 0.0 if self.ripiega else 0.5 * a.rho * v * abs(v) * 0.055 * self.D**2
            return np.array([D, 0, 0]), np.zeros(3), None
        J = v / (self.giri * self.D)
        q = a.rho * self.giri**2 * self.D**4
        T = q * self.ct * float(np.clip(1 - J / self.J0, -0.6, 1.1))
        Q = q * self.D * self.cp / (2 * np.pi) * self._freno(J)
        A = np.pi / 4 * self.D**2
        va = max(v, 0.0)
        vi = -va / 2 + np.sqrt(max(va * va / 4 + T / (2 * a.rho * A), 0)) if T > 0 else 0.0
        F = -T * self.asse
        # Pala che scende: con incidenza o derapata la spinta si sposta di lato
        tipo = float(np.hypot(W[1], W[2]))
        lato = 0.09 * self.D * T * np.clip(np.array([W[2], W[1]]) / max(np.pi * self.giri * self.D * 0.35, 1), -1, 1)
        F[1:] += 0.12 * q * self.ct * W[1:] / max(np.pi * self.giri * self.D, 1) if tipo > 0 else 0
        # L'elica gira in senso orario vista da dietro (vettore verso il naso, -x): la reazione è opposta
        M = np.array([Q, 0, 0]) + np.array([0.0, lato[1], lato[0]]) + np.cross(self.pos, F)
        M -= np.cross(om, np.array([-self.I * 2 * np.pi * self.giri, 0, 0]))
        soffio = np.zeros((a.ns, 3))
        soffio[:, 0] = self.bagnate * vi * self.sviluppo
        # Il soffio ruota: sulla deriva arriva di lato
        giro = min(Q / max(a.rho * A * (va + vi) * (self.D / 3) ** 2, 1e-6), 60.0)
        soffio[:, 1] = self.bagnate * 0.5 * giro * a.pos[:, 2]
        soffio[:, 2] = -self.bagnate * 0.5 * giro * a.pos[:, 1]
        self.T, self.vi = T, vi
        return F, M, soffio


DESTRA, GIU = 2.0, {"Trainer / divertimento": 3.0}                 # inclinazione del motore [gradi], valori di montaggio consueti
SALE_VENTOLA, CALA_VENTOLA = 0.35, 0.55                                # [s] con cui una ventola segue il gas in su e in giù: stime


class Ventola(Elica):
    """Ventola intubata: spinta dal getto, che esce dietro. Niente soffio su ala e coda, e la coppia la raddrizzano le palette fisse del condotto."""

    def __init__(self, a: Aereo):
        p = a.p
        self.c_e, self.ripiega = True, False
        self.giri, self.angolo = 0.0, 0.0
        self.n0, self.D = p.elica_giri / 60, p.ventola_d / 1000
        self.T0, self.Ve, self.A = p.spinta / 1000 * G0, p.v_spinta, p.area_ventola
        self.I = 0.12 * p.mot_massa / 1000 * (self.D / 2) ** 2           # girante e rotore: circa un quarto della massa, raccolto a 0,7 raggi
        L, davanti = p.fus_lunghezza / 1000, posto_ventola(p)[0]
        self.x = L                                                    # la spinta nasce all'ugello, lungo l'asse
        self.pos = np.array([L, 0, float(sezione(p, 1.0)[2])]) - a.cg
        self.bocca = np.array([prese(p).x, 0, 0]) - a.cg               # l'aria entra dalle prese: lì perde la velocità di traverso
        self.davanti = davanti

    def regime(self, a, gas, v):
        return self.n0 * np.sqrt(np.clip(gas, 0, 1)) if gas > 0.02 else 0.0

    def passo(self, a, gas, W, om, dt):
        voluti = self.n0 * np.sqrt(np.clip(gas, 0, 1)) if gas > 0.02 else 0.0      # la spinta è in proporzione allo stick, come nel calcolo delle prestazioni
        self.giri += (voluti - self.giri) * (1 - np.exp(-dt / (SALE_VENTOLA if voluti > self.giri else CALA_VENTOLA)))
        self.angolo = (self.angolo + 2 * np.pi * self.giri * dt) % (2 * np.pi)
        v, k = float(W[0]), self.giri / self.n0
        self.T, self.vi = float(motore.spinta_ventola(self.T0, self.Ve, a.rho, self.A, k, v)), 0.0
        F = np.array([-self.T, 0.0, 0.0])
        portata = a.rho * self.A * self.Ve * k
        lato = np.array([0.0, W[1], W[2]]) * portata                  # aria raddrizzata lungo l'asse: spinge di lato all'altezza delle prese
        M = np.cross(self.pos, F) + np.cross(self.bocca, lato)
        M -= np.cross(om, np.array([-self.I * 2 * np.pi * self.giri, 0, 0]))
        return F + lato, M, None


def propulsore(a: Aereo):
    return Ventola(a) if a.p.ventola else Elica(a)


class Cavo:
    """Traino con verricello o elastico. Il cavo non ha peso né elasticità propria; ha la resistenza dell'aria, che per un cavo teso che ruota attorno al rocchetto vale un quarto al gancio.

    Verricello: motore che tira forte da fermo e meno quando il cavo corre. Elastico: 30 m di gomma tirata a tre volte la lunghezza, più il cavo."""

    def __init__(self, tipo, a: Aereo, gancio, partenza, verso):
        W = a.massa * G0
        self.tipo, self.gancio, self.t = tipo, gancio, 0.0
        self.verricello = tipo == COL_CAVO[0]
        self.L0, self.gomma = (150.0, 0.0) if self.verricello else (100.0, 60.0)
        self.base = np.array(partenza, float) + (self.L0 + self.gomma) * np.asarray(verso, float)
        self.base[2] = 0.2
        self.T0, self.v0 = (7.0 * W, 2.5 * a.Vrif) if self.verricello else (4.0 * W, 0.0)
        self.tiro = 0.0

    def forza(self, P, V, dt):
        """Tiro sul gancio in assi mondo [N] e direzione del cavo. P posizione del gancio, V sua velocità, vento compreso solo nella resistenza del cavo."""
        self.t += dt
        d = self.base - P
        L = max(float(np.linalg.norm(d)), 0.1)
        u = d / L
        if self.verricello:
            T = self.T0 * float(np.clip(1 - (V @ u) / self.v0, 0, 1.4)) * min(self.t / 0.4, 1.0)
        else:
            T = self.T0 * max(L - self.L0, 0.0) / self.gomma
        self.tiro = T
        traverso = V - (V @ u) * u
        return T * u - 0.25 * 0.5 * 1.2 * 1.1 * 0.0009 * L * np.linalg.norm(traverso) * traverso, u

    def finito(self, u, prua):
        """L'anello esce dal gancio quando il cavo tira all'indietro, quando è quasi in verticale o quando non tira più."""
        return self.t > 0.8 and (u @ prua < 0.10 or u[2] < -0.966 or self.tiro < 0.02 * self.T0)


CORSA_CARRELLO = 1.8                                                  # [s] per aprire o chiudere il carrello retrattile
STORTO = 0.06                                                         # differenza di portanza massima tra le semiali: costruzione, svergoli, sporco
FLAP_MAX = 20.0                                                       # [gradi] oltre, le tabelle dei profili non arrivano


class Volo:
    """Stato del modello in volo. I comandi vanno da -1 a 1: destra, cabra e muso a destra positivi; gas da 0 a 1."""

    def __init__(self, aereo: Aereo, aria: Aria | None = None):
        self.aria = aria or Aria()
        self.pilotaggio, self.partenza, self.corse = PILOTAGGI[0], PARTENZE[0], CORSE[0]
        self.comandi = dict(rollio=0.0, beccheggio=0.0, imbardata=0.0, gas=0.0, flap=0.0, freni=0.0)
        self.elastica = True                                         # ala che flette; False = rigida, come nei calcoli delle altre schede
        self.lineare = False                                         # True con il radiocomando: l'esponenziale lo mette la radio
        self.derivate = None                                         # accelerazioni del passo precedente
        self.registro, self.voli, self.etichetta, self.w_aria = Registro(), [], "", 0.0      # volo in corso, voli finiti, nome della versione, salita dell'aria [m/s]
        self.percorso, self.basi = None, 0                           # percorso F3F e quante basi sono state superate dal lancio
        self.snap_acceso = True
        self.storto = STORTO                                         # quale semiala stalla prima; a ogni lancio cambia lato
        self.cavo = self.sgancio = None                              # traino in corso; com'è finito l'ultimo
        self.flap_piu = 0.0                                          # [gradi] di flap in più della fase, dal potenziometro della radio
        self.estratto, self.giu = 1.0, True                          # carrello: quanto è fuori adesso, dove deve andare
        self.gas_da_solo = False                                     # True nella scheda: chi parte in volo con il gas chiuso lo trova già alla crociera
        self.crociera = True                                         # i modelli sportivi a motore si regolano in crociera; False = in planata, come nelle Prove di volo
        self.al0 = self.di0 = 0.0                                    # trim di alettoni e direzionale [gradi]: solo con il motore
        self.trim = 0.0                                              # [gradi] di elevatore, oltre a quello della fase di volo
        self.monta(aereo)
        self.lancia()

    def monta(self, aereo: Aereo):
        """Cambia modello senza interrompere il volo: posizione, velocità e assetto restano."""
        self.fless = a_flettere(aereo) if self.elastica else None
        self.derivate = None
        self.miscele = {**MISCELE, **aereo.p.miscele}
        self.aereo = self.regolato = a = aereo                        # `regolato`: quello per cui sono compensati i comandi
        self.fase = getattr(self, "fase", "crociera") if getattr(self, "fase", "crociera") in aereo.fasi() else "crociera"
        self.imposta_fase(self.fase)
        giri = getattr(getattr(self, "elica", None), "giri", 0.0)
        self.elica = propulsore(a)
        if self.elica.c_e:
            self.elica.giri = giri
        n, self.I = a.trascinata()
        self.massa = a.massa + n
        self.I_inv = np.linalg.inv(self.I)
        self._appoggi()
        self._regola()
        aereo.reset()
        if getattr(self, "st", None) is not None:                     # in volo: le strisce del nuovo modello partono dal moto attuale
            W = self.R.T @ (self.aria.media(self.pos)[0] + self.aria.raffica - self.vel)
            if np.linalg.norm(W) < 0.5:
                W = np.array([0.5, 0.0, 0.0])
            d, cd, _ = self._mobili()
            self.st = a.passo(W, self.om, d, giri=30, cd_piu=cd)

    def sposta_cg(self, aereo: Aereo):
        """Stesso modello con baricentro o massa diversi (`con_baricentro`, `con_massa`), a volo in corso. I comandi restano compensati come prima: per ricompensarli `compensa`."""
        a, prima = aereo, self.aereo
        d = a.cg - prima.cg
        a.memoria, a.rid, a.stacco = prima.memoria, prima.rid, prima.stacco                   # la scia e lo stallo in corso non ripartono da zero
        self.aereo, self.derivate = a, None
        self.elica = copy.copy(self.elica)
        if self.elica.c_e:
            self.elica.pos = self.elica.pos - d
            if self.aereo.p.ventola:
                self.elica.bocca = self.elica.bocca - d
        if self.fless and a.massa != prima.massa:                     # più peso, stessa ala: si piega di più
            x, v, t = self.fless.x, self.fless.v, self.fless.torto
            self.fless = Flessione(a)
            self.fless.x, self.fless.v, self.fless.torto = x, v, t
        self.pos = self.pos + self.R @ d                              # il modello resta dov'è: cambia il punto che si segue
        self.vel = self.vel + self.R @ np.cross(self.om, d)
        n, self.I = a.trascinata()
        self.massa = a.massa + n
        self.I_inv = np.linalg.inv(self.I)
        self._appoggi()

    def prepara(self, aereo: Aereo):
        """Calcola in anticipo, anche in un altro thread, gli assetti che servono a `compensa`. `aereo` non deve essere quello in volo."""
        aereo.stallo_equilibratore()
        for g in set(aereo.fasi().values()):
            self._assetto_volo(g, aereo)
        if self.ha_flap:
            aereo.incidenza_stallo(0.0)
        return aereo

    def compensa(self, aereo: Aereo):
        """Regola elevatore ed elettronica per il baricentro di `aereo`, che non è quello in volo: ha un suo stato."""
        self.regolato = aereo
        self.imposta_fase(self.fase)
        self._regola()

    def _regola(self):
        """Guadagni dell'elettronica: si adattano a quanto sono efficaci i comandi, altrimenti un delta corto oscillerebbe."""
        a = self.regolato
        A, E, _ = np.degrees(a.corse())
        f = lambda **k: a.statico(a.Vrif, self.alfa0, **k).M
        base = f(equilibratore=self.eq0)
        ar = 1.0 if self.di_timone else abs(f(equilibratore=self.eq0, alettoni=5.0)[0] - base[0]) / 5 * A / self.I[0, 0]      # [rad/s²] a tutto comando
        ab = abs(f(equilibratore=self.eq0 + 5.0)[1] - base[1]) / 5 * E / self.I[1, 1]
        # Comando che tiene un'incidenza diversa da quella regolata [quota per radiante]: chi va più veloce ne vuole meno e deve spingere, chi rallenta deve tirare
        s, giu = (a.statico(a.Vrif, x, equilibratore=self.eq0) for x in (self.alfa0, self.alfa0 - 2.0))
        self.tiene = max(float(giu.M[1] - s.M[1]) / np.radians(2.0), 0.0) / (ab * self.I[1, 1])
        # A Reynolds più alti la parte mobile rende di più: lo stesso momento vuole meno comando
        x = 3.0 * a.Vrif, self.alfa0 - 4.0
        svelto = abs(a.statico(*x, equilibratore=self.eq0 + 5.0).M[1] - a.statico(*x, equilibratore=self.eq0).M[1]) / 5 * E / self.I[1, 1] / 9
        self.rende_piu = max(svelto / ab, 1.0)
        self.sale_cl = max(float(s.CL - giu.CL) / np.radians(2.0), 1.0)
        if self.di_timone:
            self._regola_timone()
        # Corsa dell'elevatore come la regola un modellista: poco oltre quella che porta l'ala allo stallo, non tutta quella meccanica
        self.alfa_st, d = a.stallo_equilibratore()
        # In una richiamata il modello ruota e la coda frena la rotazione: serve altro comando, e senza contarlo il looping restava largo
        W = a.Vrif * np.array([np.cos(np.radians(self.alfa0)), 0.0, np.sin(np.radians(self.alfa0))])      # lo smorzamento si misura lontano dallo stallo
        q = min(a.rho * a.S * a.Vrif * a.statico(a.Vrif, self.alfa_st).CL / (2 * a.massa), 8.0)      # velocità di beccheggio al massimo della portanza
        frena = []
        for om in (0.0, q):
            a.reset()
            frena.append(a.forze(a.passo(W, np.array([0.0, om, 0.0]), a.deflessioni(), 300), np.array([0.0, om, 0.0]))[1][1])
        a.reset()
        # Non tutto: farebbe stallare a ogni strappo, perché in cima al looping si va più piano. Acrobatici e trainer si regolano per looping più stretti degli alianti
        d += (0.75 if a.p.categoria in SPORTIVI else 0.35) * max(frena[0] - frena[1], 0.0) / (ab * self.I[1, 1]) * E
        if self.in_crociera:                                          # alla velocità a cui vola davvero il comando rende di più: con la corsa giusta in planata stallava a ogni strappo
            d = crociera.corsa(a, self._crociera(self.comandi["flap"]), self.alfa_st)
        self.corsa_eq = float(min(d + 1.0, E) / E)                    # quota della corsa piena
        # Rotazioni che i comandi pieni danno da soli, per m/s d'aria: crescono con la velocità, e l'elettronica deve lasciarle fare
        if not self.di_timone:
            om = np.array([1.0, 0.0, 0.0])
            W = a.Vrif * np.array([np.cos(np.radians(self.alfa0)), 0.0, np.sin(np.radians(self.alfa0))])
            smorza = abs(a.forze(a.passo(W, om, a.deflessioni(equilibratore=np.radians(self.eq0)), 300), om)[1][0] - base[0])
            a.reset()
            self.p_pieno = abs(f(equilibratore=self.eq0, alettoni=A)[0] - base[0]) / max(smorza, 1e-6) / a.Vrif
        self.q_pieno = q / a.Vrif
        wr, wb = 9.0, 5.0                                             # prontezza voluta [rad/s]
        self.g_rol, self.d_rol = min(1.6, wr**2 / ar), min(0.25, 1.4 * wr / ar)
        self.g_bec, self.d_bec = min(2.2, wb**2 / ab), min(0.20, 1.4 * wb / ab)

    def _regola_timone(self):
        """Assistito senza alettoni: il direzionale comanda il rollio passando per derapata e diedro, circa mezzo secondo dopo.

        Correggere solo l'inclinazione alimenta il rollio olandese. Qui il direzionale guarda anche derapata, rollio e imbardata, con guadagni ottimi
        (regolatore lineare quadratico) sui moti di lato di `stabilita.linearizza`, servo e trasmissione compresi."""
        from scipy.linalg import solve_continuous_are
        a, V, flap = self.regolato, self.velocita_volo(), self.comandi["flap"]
        s = a.statico(V, self.alfa0, equilibratore=self.eq0, flap=flap)
        A = stabilita.linearizza(a, NS(V=V, alfa=np.radians(self.alfa0), eq=np.radians(self.eq0), gamma=-float(np.arctan2(s.R, s.L)), gas=0.0, flap=flap)).lat
        n, I = a.trascinata()
        su, giu = (a.statico(V, self.alfa0, equilibratore=self.eq0, direzionale=g * self.verso_dir, flap=flap) for g in (4.0, -4.0))
        M = np.linalg.solve(I, su.M - giu.M)
        B = np.array([(su.F - giu.F)[1] / (a.massa + n[1]), M[0], M[2], 0.0]) / np.radians(8.0)
        T = 0.02 + RITARDO * DT                                       # servo e trasmissione [s]
        A5 = np.block([[A, B[:, None]], [np.zeros((1, 4)), np.array([[-1 / T]])]])
        B5 = np.array([[0.0], [0], [0], [0], [1 / T]])
        # Scarti che valgono quanto tutto il direzionale: derapata, velocità di rollio e di imbardata, inclinazione
        peso = np.array([V * np.radians(12), 1.5, 1.0, G0 * np.sin(np.radians(25)), 1e3]) ** -2.0
        D = a.corse()[2]
        try:
            self.k_tim = (B5.T @ solve_continuous_are(A5, B5, np.diag(peso), np.array([[D**-2.0]])))[0] * D**2
            # Virata regolare per ogni m/s² di gravità lungo l'ala: derapata, rotazioni e direzionale che la tengono
            x = np.linalg.solve(np.column_stack([A[:, :3], B]), -A[:, 3])
            self.vir_tim = np.array([x[0], x[1], x[2], 1.0, x[3]])
        except np.linalg.LinAlgError:                                 # direzionale fisso o senza effetto sul rollio: lo stick lo muove e basta
            self.k_tim, self.vir_tim = np.zeros(5), np.array([0, 0, 0, 1.0, D / (G0 * np.sin(np.radians(35)))])

    def _timone(self, incl):
        """Direzionale [rad] che porta all'inclinazione voluta [rad] senza scodinzolare."""
        lato = -float(self.st.V[1]) if self.st is not None else 0.0
        voluto = self.vir_tim * G0 * np.sin(incl)
        ora = np.array([lato, self.om[0], self.om[2], -G0 * self.R[2, 1], self.surf[2]])
        return float(voluto[4] - self.k_tim @ (ora - voluto))

    def imposta_fase(self, fase):
        """Flap della fase di volo, con l'elevatore compensato come farebbe la radio."""
        self.fase, g = fase, self.aereo.fasi()[fase]
        self.V_fase = max(self.velocita_volo(), self.regolato.Vrif)
        self.comandi["flap"] = g
        self.alfa0, self.eq0 = self._assetto_volo(g)
        c = self._crociera(g) if self.in_crociera else None
        self.al0, self.di0 = (c.al, c.di) if c else (0.0, 0.0)
        if self.flap_piu and self.ha_flap:
            t = float(np.clip(g + self.flap_piu, -FLAP_MAX, FLAP_MAX))
            x, y = self._assetti_flap()
            self.comandi["flap"] = t
            self.alfa0, self.eq0 = (float(q + np.interp(t, x, c) - np.interp(g, x, c)) for q, c in zip((self.alfa0, self.eq0), y))

    @property
    def ha_flap(self):
        p = self.aereo.p
        return tratto_flap(p) is not None and tratto_flap(p) in tratti_mobili(p)

    @property
    def carrello(self):
        return "giù" if self.giu else "su"

    @carrello.setter
    def carrello(self, dove):
        """Apre o chiude il carrello retrattile; a terra non si chiude."""
        if self.estraibile and (dove == "giù" or not self.a_terra):
            self.giu = dove == "giù"

    @property
    def con_farfalla(self):
        """Il comando degli aerofreni apre il butterfly: solo se il modello non ha le lame."""
        return bool(self.miscele["farfalla"] and self.ha_flap and not self.di_timone and not tratto_freni(self.aereo.p))

    @property
    def snap(self):
        """Flap in più [rad] mentre si cabra: tutti quando l'elevatore arriva dove l'ala stalla."""
        g = self.miscele["snap"]
        if not g or not self.ha_flap or not self.snap_acceso:
            return 0.0
        corsa = self.corsa_eq * self.aereo.corse()[1]
        return float(np.radians(g) * np.clip(self.verso_eq * (self.surf[1] - np.radians(self.eq0 + self.trim) - self._freni_eq()) / corsa, 0, 1))

    def _mobili(self):
        """(deflessioni di ogni striscia per le forze, resistenza in più, deflessioni da disegnare) con le miscele della radio."""
        a = self.aereo
        d = a.deflessioni(self.surf[0], self.surf[1], self.surf[2] * self.verso_dir, np.radians(self.flap), self.miscele["diff"] / 100, self.snap)
        if self.con_farfalla and self.freni > 0:
            return a.farfalla(d, self.freni, *np.radians([self.miscele["farf_al"], self.miscele["farf_fl"]]))
        return d, 0.0, d

    def _freni_eq(self):
        """Elevatore [rad] che compensa il butterfly aperto, come la miscela che si regola sulla radio."""
        if not self.con_farfalla or self.freni <= 0 or self.aereo.p.senza_coda:   # senza coda sono gli elevoni in su a equilibrare: un errore si deve sentire
            return 0.0
        a, k = self.regolato, ("farfalla", self.miscele["farf_al"], self.miscele["farf_fl"])
        if not hasattr(a, "_veloci"):
            a._veloci = {}
        if k not in a._veloci:
            b, e = copy.copy(a), []
            for x in (0.0, 0.5, 1.0):
                b.aperto = x, *np.radians(k[1:])
                e.append(float(b.planata(None, 0.0)[1]))
            a._veloci[k] = np.array(e) - e[0]
        return float(np.radians(np.interp(self.freni, (0, 0.5, 1), a._veloci[k])))

    def imposta_flap(self, gradi):
        """Flap in più rispetto a quelli della fase [gradi], con l'elevatore compensato."""
        self.flap_piu = float(gradi)
        self.imposta_fase(self.fase)

    def _assetti_flap(self):
        """(angoli di flap, (alfa, elevatore) a ogni angolo) alla velocità di volo. Pochi angoli e poi si interpola: la manopola si muove di continuo."""
        a, V = self.regolato, self.velocita_volo()
        if not hasattr(a, "_veloci"):
            a._veloci = {}
        k = round(V * 2) / 2, "flap"
        if k not in a._veloci:
            b = copy.copy(a)                                          # quello in volo ha un suo stato, che il calcolo azzererebbe
            x = np.linspace(-FLAP_MAX, FLAP_MAX, 9)
            a._veloci[k] = x, np.array([b.planata(V, float(g))[:2] for g in x], float).T
        return a._veloci[k]

    def velocita_volo(self):
        """Velocità all'aria a cui si regola il modello: di solito quella di massima efficienza; al pendio di più, se serve per non farsi portare indietro."""
        if self.in_crociera:
            return crociera.velocita(self.aereo, self.fase)
        V = self.aereo.Vrif
        if self.aria.luogo != "Pendio":
            return V
        vento = self.aria.vento * float(self.aria.pendio(np.array([-20.0]), np.array([25.0]))[0, 0])
        return float(np.clip(1.25 * vento, V, 1.7 * V))

    @property
    def in_crociera(self):
        """Il modello è regolato in volo livellato a motore, non in planata."""
        return self.crociera and crociera.sua(self.aereo.p)

    def _crociera(self, flap, aereo=None):
        """Trim di crociera (`crociera.compensa`) per i flap della fase; ricorda i valori già calcolati."""
        a, V = aereo or self.regolato, self.velocita_volo()
        if not hasattr(a, "_veloci"):
            a._veloci = {}
        k = round(V * 2) / 2, flap, "crociera"
        if k not in a._veloci:
            a._veloci[k] = crociera.compensa(a, k[0], flap)
        return a._veloci[k]

    def _assetto_volo(self, flap, aereo=None):
        """(alfa, elevatore) alla velocità di volo; ricorda i valori già calcolati."""
        if self.in_crociera:
            c = self._crociera(flap, aereo)
            return c.alfa, c.eq
        a, V = aereo or self.regolato, self.velocita_volo()
        if V < 1.03 * a.Vrif:
            return a.assetto_base(flap)
        if not hasattr(a, "_veloci"):
            a._veloci = {}
        k = round(V * 2) / 2, flap
        if k not in a._veloci:
            a._veloci[k] = a.planata(*k)[:2]
        return a._veloci[k]

    # ------------------------------------------------------------ terreno
    def _appoggi(self):
        """Punti che possono toccare terra: ruote (se c'è il motore e non è un motoaliante), pancia, naso, coda, estremità alari."""
        a, p = self.aereo, self.aereo.p
        L, giu = p.fus_lunghezza / 1000, p.fus_altezza / 2000
        s = a.m.s_ala
        P, tipo = [], []
        self.ruote = p.con_ruote
        self.estraibile, self.cda_ruote = self.ruote and p.carrello_tipo == "Retrattile", 0.0
        if not self.estraibile:
            self.estratto, self.giu = 1.0, True
        if self.ruote:
            c = carrello(p)
            h, self.cda_ruote = c.h, c.cda
            if not c.triciclo:                                        # biciclo: ruote poco davanti al baricentro, ruotino in coda
                P += [[a.cg0[0] - 0.55 * h, y, -h] for y in (-0.14 * a.b, 0.14 * a.b)] + [[0.97 * L, 0, -giu - 0.015]]
            else:                                                     # triciclo, anche i jet
                P += [[a.cg0[0] + 0.35 * h, y, -h] for y in (-0.14 * a.b, 0.14 * a.b)] + [[0.12 * L, 0, -h * 0.97]]
            tipo += ["ruota"] * 3
        P += [[a.cg0[0] - 0.05 * L, 0, -giu], [a.cg0[0] + 0.12 * L, 0, -giu], [0, 0, 0], [L, 0, 0]]
        tipo += ["pancia", "pancia", "naso", "coda"]
        for i in (s[0], s[-1]):
            P.append(a.pos[i] + [0, np.sign(a.pos[i, 1]) * a.ds[i] / 2, 0])
            tipo.append("ala")
        self.punti, self.tipo = np.array(P, float) - a.cg, np.array(tipo)
        self.attrito = np.array([{"ruota": 0.05, "pancia": 0.45, "naso": 0.6, "coda": 0.4, "ala": 0.5}[t] for t in tipo])
        self.limite = np.array([{"ruota": 3.5, "pancia": 2.6, "naso": 2.0, "coda": 3.0, "ala": 3.0}[t] for t in tipo])

    @property
    def gancio(self):
        """Gancio di traino sotto la pancia, rispetto al baricentro [m]: davanti quanto basta perché il modello salga da solo senza sbandare."""
        giu = self.aereo.p.fus_altezza / 2000
        return np.array([self.aereo.cg0[0] - self.aereo.cg[0] - GANCIO * self.aereo.m.w.cma, 0.0, -giu - self.aereo.cg[2]])

    def _traino(self, dt):
        """Forza e momento del cavo in assi corpo."""
        c = self.cavo
        r = self.R @ c.gancio
        F, u = c.forza(self.pos + r, self.vel + np.cross(self.R @ self.om, r), dt)
        self.tiro_max = max(self.tiro_max, c.tiro)
        if c.finito(u, -self.R[:, 0]):
            self.sgancia()
            return np.zeros(3), np.zeros(3)
        F = self.R.T @ F
        return F, np.cross(c.gancio, F)

    def _terra(self, dt):
        """Forza e momento d'appoggio in assi corpo: molla e smorzatore verticali, attrito lungo il terreno."""
        r = self.punti @ self.R.T
        w = self.pos + r
        h = w[:, 2] - self.aria.quota(w[:, 0], w[:, 1])
        if self.estratto < 0.97:                                      # carrello chiuso o non ancora bloccato: si tocca con la pancia
            h[self.tipo == "ruota"] = 1.0
        tocca = np.where(h < 0)[0]
        self.a_terra = len(tocca) > 0
        if not len(tocca):
            return np.zeros(3), np.zeros(3)
        nn = np.array([-float(self.aria.pendenza(self.pos[0])), 0, 1.0])
        nn = nn / np.linalg.norm(nn)
        m = self.aereo.massa
        F, M = np.zeros(3), np.zeros(3)
        om = self.R @ self.om
        rotolo = -self.R[:, 0] - (-self.R[:, 0] @ nn) * nn
        rotolo /= max(np.linalg.norm(rotolo), 1e-6)
        sterzo = np.radians(25) * self.comandi["imbardata"] * (1 if self.punti[2, 0] < 0 else -1)     # il ruotino in coda gira al contrario di uno davanti
        gira = _ruota(-nn * sterzo) @ rotolo                          # la terza ruota segue il direzionale
        for i in tocca:
            v = self.vel + np.cross(om, r[i])
            vn = float(v @ nn)
            if -vn > self.limite[i]:
                self._fine(tr("Impatto a {} m/s: ha toccato {}", _num(np.linalg.norm(self.vel)), dict(ruota=tr('il carrello'), pancia=tr('la pancia'), naso=tr('il naso'), coda=tr('la coda'), ala=tr('una semiala'))[self.tipo[i]]))
                return np.zeros(3), np.zeros(3)
            N = max(m * (900 * min(-h[i], 0.05) - 28 * vn), 0.0)      # affonda circa 1 cm sotto il proprio peso
            vt = v - vn * nn
            if self.tipo[i] == "ruota":                               # rotola lungo il modello, striscia di traverso
                u = gira if i == 2 else rotolo
                avanti = float(vt @ u) * u
                trav = vt - avanti
                f = -0.05 * N * avanti / max(np.linalg.norm(avanti), 0.3) - 0.8 * N * trav / max(np.linalg.norm(trav), 0.5)
            else:
                f = -self.attrito[i] * N * vt / max(np.linalg.norm(vt), 0.3)
            f = f + N * nn
            F += f
            M += np.cross(r[i], f)
        if self.R[2, 2] < 0.1:
            self._fine(tr("Rovesciato a terra"))
        v = float(np.linalg.norm(self.vel))
        self.fermo = self.fermo + dt if v < 0.25 and self.comandi["gas"] < 0.05 else 0.0
        if self.fermo > 0.8 and self.volato:
            self._fine(tr("Atterrato, contatto a {} m/s in verticale", _num(self.discesa)))
        return self.R.T @ F, self.R.T @ M

    def _fine(self, testo):
        self.esito = testo
        self.vel, self.om = np.zeros(3), np.zeros(3)

    # ------------------------------------------------------------ partenza
    def partenze(self):
        """Il cavo serve agli alianti e in piano: dal pendio si lancia a mano."""
        no = ([] if self.ruote else ["Da terra"]) + (COL_CAVO if self.aereo.p.motore or self.aria.luogo == "Pendio" else [])
        return [k for k in PARTENZE if k not in no]

    def sgancia(self):
        """Lascia il cavo; `sgancio` ricorda com'è andata."""
        if self.cavo:
            self.sgancio = NS(tipo=self.cavo.tipo, t=self.t, quota=float(self.pos[2] - self.aria.quota(self.pos[0], self.pos[1])), V=float(np.linalg.norm(self.st.V)), tiro=self.tiro_max, sforzo=self.sforzo_max)
            self.cavo = None

    def archivia(self):
        """Mette da parte il volo registrato, se è durato abbastanza da dire qualcosa; restano gli ultimi otto."""
        q = self.registro
        if q.durata > 5:
            q.nome = self.etichetta or q.nome
            self.voli = [*self.voli, q][-8:]
        self.registro = Registro(self.etichetta)

    def lancia(self):
        a = self.aereo
        self.archivia()
        self.storto = -self.storto
        self.percorso, self.basi = Percorso() if self.percorso else None, 0
        modo = self.partenza if self.partenza in self.partenze() else PARTENZE[0]
        self.om, self.derivate = np.zeros(3), None
        self.t, self.esito, self.st, self.n = 0.0, "", None, 0
        self.fermo, self.discesa, self.a_terra, self.volato = 0.0, 0.0, False, modo != "Da terra"
        self.scia, self.memoria = deque(maxlen=400), deque(maxlen=1000)
        self.trim, self.cavo, self.sgancio, self.tiro_max, self.sforzo_max = 0.0, None, None, 0.0, 0.0
        self.giu = modo == "Da terra" or not self.estraibile
        self.estratto = float(self.giu)
        self.imposta_fase(self.fase)                                  # il vento può essere cambiato: la velocità di volo pure
        if self.gas_da_solo and modo == "In volo" and self.in_crociera and self.comandi["gas"] < 0.05:
            self.comandi["gas"] = self._crociera(self.comandi["flap"]).gas
        self.surf = np.radians([self.al0, self.eq0, self.di0])
        self.coda_comandi = deque([self.surf.copy()] * RITARDO, maxlen=RITARDO)
        self.flap = self.comandi["flap"]
        self.freni = self.comandi["freni"] = 0.0
        self.elica.giri = 0.0
        pendio, cavo = self.aria.luogo == "Pendio", modo in COL_CAVO
        dietro, destra = (np.array([1.0, 0, 0]), np.array([0, 1.0, 0])) if cavo or pendio and modo != "In volo" else (np.array([0, -1.0, 0]), np.array([1.0, 0, 0]))
        assi = np.stack([dietro, destra, np.array([0, 0, 1.0])], 1)   # verso nord; dal ciglio si lancia contro vento
        if modo == "Da terra":
            self.comandi["gas"] = 0.0
            r = self.punti[self.tipo == "ruota"]
            x1, z1, x2, z2 = r[0, 0], r[0, 2], r[2, 0], r[2, 2]
            th = np.arctan2(z2 - z1, x2 - x1) if x2 > x1 else np.arctan2(z1 - z2, x1 - x2)
            self.R = _ruota(destra * float(th)) @ assi                # appoggiato sulle tre ruote
            self.pos = np.array([12.0, 6.0, 0.0])
            q = self.punti[self.tipo == "ruota"] @ self.R.T
            self.pos[2] = -q[:, 2].min() - 0.005 + float(self.aria.quota(12.0, 6.0))
            self.vel = np.zeros(3)
        else:
            su = {"Pianura": 40.0, "Termiche": 60.0, "Pendio": 25.0}[self.aria.luogo] if modo == "In volo" else 1.9
            x, y = (-25.0, -60.0) if modo == "In volo" else (1.0, 1.5)
            self.pos = np.array([x, y, max(su, 0) + (0.0 if pendio else float(self.aria.quota(x, y)))])
            V = self.velocita_volo()
            vento = self.aria.media(self.pos)[0]
            if cavo:                                                  # col cavo già teso si lascia andare il modello con il muso in su
                g = np.radians(-20.0)
                self.vel = max(0.8 * V - vento[0], 3.0) * (-dietro * np.cos(g) - np.array([0, 0, np.sin(g)]))
                self.cavo = Cavo(modo, a, self.gancio, self.pos, -dietro)
            elif modo == "Lancio a mano":
                g = np.radians(-6.0)
                # Quanto riesce a dare un braccio, rispetto a terra. Controvento basta la spinta che manca alla velocità di volo
                spinta = min(9.0, max(1.05 * V - (vento[0] if pendio else 0.0), 2.0))
                self.vel = spinta * (-dietro * np.cos(g) - np.array([0, 0, np.sin(g)]))
                self.comandi["gas"] = 0.9 if a.p.motore else 0.0
                self.elica.giri = 0.9 * getattr(self.elica, "n0", 0.0) if a.p.motore else 0.0
            else:
                g = self._pendenza()
                if pendio:
                    # Lungo il ciglio con il muso verso il vento quanto basta a non farsi portare indietro
                    k = float(np.arcsin(np.clip(vento[0] / (V * np.cos(g)), 0, 1)))
                    assi = _ruota(np.array([0, 0, k])) @ assi
                    dietro, destra = assi[:, 0], assi[:, 1]
                self.vel = V * (-dietro * np.cos(g) - np.array([0, 0, np.sin(g)])) + vento
            # Il muso sta dove l'incidenza è quella di volo, rispetto all'aria e non al suolo
            q = self.vel - vento
            self.R = _ruota(destra * (float(np.arctan2(q[2], -q @ dietro)) + np.radians(self.alfa0))) @ assi
        if modo == "In volo" and a.p.motore and self.comandi["gas"] > 0:
            self.elica.giri = self.elica.regime(a, self.comandi["gas"], self.velocita_volo())
        a.reset()
        if self.fless:
            self.fless.azzera()
        self.salita = self.pronta = float(self.vel[2])                # velocità verticale smorzata: la prima dà il tono del variometro, la seconda, più svelta, il numero
        self.passo()

    def _pendenza(self):
        if self.comandi["gas"] > 0:
            return 0.0
        st = self.aereo.statico(self.velocita_volo(), self.alfa0, equilibratore=self.eq0, flap=self.comandi["flap"])
        return float(np.arctan2(st.R, st.L))

    # ------------------------------------------------------------ comandi
    def assetto(self):
        """(rollio, beccheggio, prua) in radianti; rollio positivo a destra, beccheggio positivo a cabrare."""
        avanti, destra, su = -self.R[:, 0], self.R[:, 1], self.R[:, 2]
        return np.arctan2(-destra[2], su[2]), np.arcsin(np.clip(avanti[2], -1, 1)), np.arctan2(avanti[0], avanti[1])

    def _servi(self):
        """Dallo stick alle deflessioni [rad], con l'eventuale aiuto dell'elettronica."""
        c, a = self.comandi, self.aereo
        al, eq, di = c["rollio"], c["beccheggio"], c["imbardata"]
        p, q, r = -self.om[0], self.om[1], -self.om[2]
        stick, libero, rolla = eq, 0.0, 0.0
        if not self.lineare:
            eq *= 0.6 + 0.4 * eq * eq                                 # esponenziale: attorno al centro il comando è più dolce
        eq *= self.quota_corsa
        if self.pilotaggio != PILOTAGGI[2]:
            va = np.linalg.norm(self.st.V if self.st is not None else self.vel)   # conta la velocità all'aria: col vento quella al suolo è un'altra
            k = min((a.Vrif / max(va, 5)) ** 2, 1.6)                  # più si va veloci, meno comando serve
            if self.pilotaggio == PILOTAGGI[0] and not (self.a_terra and self.ruote):
                rol, bec, _ = self.assetto()
                libero = float(np.clip((stick - FONDO[0]) / (FONDO[1] - FONDO[0]), 0, 1))
                libero, tira, gira = libero * libero * (3 - 2 * libero), eq, al
                rolla = float(np.clip((abs(al) - FONDO_AL[0]) / (FONDO_AL[1] - FONDO_AL[0]), 0, 1)) if not self.di_timone else 0.0
                rolla = rolla * rolla * (3 - 2 * rolla)
                # Incidenza che regge il peso a questa velocità: senza, l'elettronica cedeva e una picchiata si raddrizzava da sola
                CL0 = 2 * a.massa * G0 / (a.rho * a.S)                # per il quadrato della velocità
                Vt = self.V_fase
                meno = float(np.clip(CL0 * (max(np.cos(bec), 0.0) / max(va, 5) ** 2 - 1 / Vt**2) / self.sale_cl, -0.35, 0.05)) if not self.cavo else 0.0
                # A stick fermo la velocità in più torna quota, come in un modello regolato; con il motore ci pensa il gas
                fermo = np.clip(1 + 3 * min(stick, 0.0), 0, 1) if va > Vt else np.clip(1 - 3 * abs(stick), 0, 1)      # chi rallenta scende un po' di più, se non sta tirando
                rende = np.radians(35) * (1 - 0.5 * max(stick, 0.0)) * float(np.clip(va / Vt - 1, -0.15, 1) * fermo) * (1 - c["gas"]) if not self.cavo else 0.0
                scende = np.radians(29) * min(stick, 0.0) ** 3        # stick tutto avanti: picchiata a 45°
                avanti = np.radians(self.alfa0) + meno + rende + scende - 0.05 + 0.10 * c["gas"] + (np.radians(45) * min(self.cavo.t / 1.5, 1.0) * float(np.clip((va / a.Vrif - 1.05) / 0.35, 0, 1)) if self.cavo else 0.0)
                # Con molta velocità lo stick chiede una salita più ripida, e quella che il modello ha già non si toglie: spingere giù il muso butterebbe via la quota
                # che l'energia può ancora dare. Quando la velocità finisce l'aiuto torna a livellare
                avanti += np.radians(40) * max(stick, 0.0) * float(np.clip((va / Vt - 1.8) / 0.7, 0, 1))
                vivo = float(np.clip((va / Vt - 1.0) / 0.5, 0, 1) * np.clip(1 + 5 * stick, 0, 1) * np.clip((bec - np.radians(30)) / np.radians(15), 0, 1)) if not self.cavo else 0.0
                if self.di_timone:                                    # il rollio arriva dal diedro, in ritardo: si chiede meno inclinazione
                    al = k * self._timone(np.radians(35) * al) / a.corse()[2]
                else:
                    al = k**0.25 * self.g_rol * (np.radians(50) * al - rol * float(np.clip(2 * np.cos(bec), 0, 1)))      # più aria, più svelto: con k pieno rallentava
                manca = avanti + np.radians(16 + 12 * c["gas"]) * stick + 0.10 * abs(np.tan(np.clip(rol, -1, 1))) * (1 - vivo) - bec
                eq = k * self.g_bec * (manca if manca > 0 else (1 - vivo) * manca) + self.tiene * meno / float(np.interp(va / a.Vrif, (1, 3), (1, self.rende_piu)))
                if self.st is not None:                               # non lascia tirare fino allo stallo
                    V = self.st.V
                    oltre = float(np.arctan2(V[2], max(V[0], 0.1))) - np.radians(self.stallo_ora)
                    eq -= 3 * k * self.g_bec * max(oltre + np.radians(3), 0.0)
                    # Ad ala stallata prima si abbassa l'incidenza, poi si raddrizza: con il muso basso l'assetto chiederebbe ancora di tirare,
                    # e con le punte stallate gli alettoni a fondo corsa tenevano la tuttala a freccia in una serie di stalli senza fine
                    if oltre > 0:
                        eq = min(eq, -3 * k * self.g_bec * oltre)
                        al *= max(1 - oltre / np.radians(10), 0.2) if not self.di_timone else 1.0
                # A fondo corsa comanda chi pilota: sul rollio resta solo lo smorzamento, altrimenti in cima al looping raddrizzerebbe il modello
                eq *= float(np.clip(1 + 2 * self.R[2, 2], 0, 1))      # rovesciato, cabrare per alzare il muso lo abbasserebbe
                suo = max(libero, rolla)
                eq, al = (1 - suo) * eq + suo * tira, (1 - suo) * al + suo * gira
                di += 0.35 * (1 - rolla) * np.clip(al, -1, 1) if self.aereo.p.config == "Classica" and not self.di_timone else 0
            # Chi tiene lo stick indietro ad ala stallata vuole vedere lo stallo: il giroscopio non regge il muso e la semiala che cadono, come faceva tenendo il modello appeso
            cade = 0.0
            if self.st is not None and stick > 0:
                V = self.st.V
                cade = float(np.clip((np.arctan2(V[2], max(V[0], 0.1)) - np.radians(self.stallo_ora)) / np.radians(3), 0, 1) * np.clip(2 * stick - 0.5, 0, 1))
            if not self.di_timone:
                chiesto = c["rollio"] * self.p_pieno * va * (1.0 if self.pilotaggio == PILOTAGGI[1] else max(libero, rolla))
                al -= k * self.d_rol * (1 - cade) * _di_troppo(p, chiesto)         # il giroscopio toglie quello che non è stato chiesto, non il comando
            voluta = tira if self.pilotaggio == PILOTAGGI[0] and not (self.a_terra and self.ruote) else eq
            voluta = np.clip(voluta / max(self.corsa_eq, 0.05), -1, 1) * self.q_pieno * va * (1.0 if self.pilotaggio == PILOTAGGI[1] else max(libero, rolla))
            troppo = k * self.d_bec * _di_troppo(q, voluta)           # anche a fondo corsa: è lo smorzamento che a una tuttala manca
            eq -= troppo * (1 - cade) if troppo < 0 else troppo
            di -= (GIRO if self.di_timone else 0.06) * k * r
        if self.di_timone:                                            # come nei RES: lo stick degli alettoni muove il direzionale
            di, al = di + al, 0.0
        A, E, D = a.corse()
        return np.array([np.clip(np.radians(self.al0) + A * np.clip(al, -1, 1), -A, A), np.clip(np.radians(self.eq0 + self.trim) + self._freni_eq() + self.verso_eq * E * np.clip(eq, -1, 1), -E, E), np.clip(np.radians(self.di0) + D * np.clip(di, -1, 1), -D, D)])

    @property
    def quota_corsa(self):
        """Parte della corsa meccanica che si ha a stick a fondo. Ampie: il 40% in più delle normali, quanto un F3F regge a stick a fondo senza stallare in velocità."""
        return {CORSE[0]: self.corsa_eq, CORSE[1]: min(1.4 * self.corsa_eq, 1.0)}.get(self.corse, 1.0)

    @property
    def stallo_ora(self):
        """Incidenza di stallo [gradi] con i flap di adesso, snap compreso: più scendono, prima si stalla."""
        g = self.flap + np.degrees(self.snap)
        return self.alfa_st if not self.ha_flap or abs(g) < 0.25 else self.alfa_st + self.regolato.incidenza_stallo(g) - self.regolato.incidenza_stallo(0.0)

    @property
    def di_timone(self):
        """Modello senza alettoni: si vira con il direzionale."""
        return tratto_alettoni(self.aereo.p) is None

    @property
    def verso_eq(self):
        """Per cabrare l'elevatore va su in coda e negli elevoni, giù nel canard."""
        return 1.0 if self.aereo.p.config == "Canard" else -1.0

    @property
    def verso_dir(self):
        """Il segno del direzionale dipende dal verso con cui il reticolo descrive la deriva."""
        if not hasattr(self.aereo, "_verso_dir"):
            self.aereo._verso_dir = 1.0 if self.aereo.m.R.Cn[7] > 0 else -1.0
        return self.aereo._verso_dir

    # ------------------------------------------------------------ dinamica
    def passo(self, dt=DT):
        if self.esito:
            return
        a = self.aereo
        self.coda_comandi.append(self._servi())
        voluta = self.coda_comandi[0]
        d = (voluta - self.surf) * (1 - np.exp(-dt / 0.02))           # il servo rallenta arrivando
        mobili, vere = self._mobili(), self.freni if tratto_freni(a.p) else 0.0
        surf = self.surf                                              # le forze di questo passo sono quelle al suo inizio
        self.surf = surf + np.clip(d, -SERVO * dt, SERVO * dt)
        self.flap += float(np.clip(self.comandi["flap"] - self.flap, -15 * dt, 15 * dt))
        self.freni += float(np.clip((self.comandi["freni"] if tratto_freni(a.p) or self.con_farfalla else 0.0) - self.freni, -3 * dt, 3 * dt))      # un terzo di secondo da chiusi ad aperti
        # Aria: vento medio e turbolenza sul baricentro, differenze tra le strisce a parte
        aria = self.aria
        va = float(np.linalg.norm(self.st.V if self.st is not None else self.vel))
        aria.avanza(self.pos, va, dt)
        r = (a.pos - a.cg) @ self.R.T
        U = aria.media(np.concatenate([self.pos[None], self.pos + r]))
        self.w_aria = float(U[0, 2] + aria.raffica[2])
        W = self.R.T @ (U[0] + aria.raffica - self.vel)
        locale = (U[1:] - U[0]) @ self.R
        V = float(np.linalg.norm(W))
        F0, M0, soffio = self.elica.passo(a, self.comandi["gas"], W, self.om, dt)
        if self.estraibile:                                           # quello fisso è già nella resistenza del modello
            self.estratto = float(np.clip(self.estratto + (dt if self.giu else -dt) / CORSA_CARRELLO, 0, 1))
            F0 = F0 + 0.5 * a.rho * self.cda_ruote * self.estratto * np.linalg.norm(W) * W
        if soffio is not None:
            locale = locale + soffio
        fl = self.fless
        if fl:
            locale = locale + fl.aria(a, W, self.om)
        # Vicino al suolo i vortici d'estremità non si sviluppano: meno resistenza indotta e più portanza
        h = max(float(self.pos[2] - aria.quota(self.pos[0], self.pos[1])), 0.05)
        k = (16 * h / a.b) ** 2
        resta = k / (1 + k)
        CL = float((self.st.cl * a.area)[a.ala].sum() / a.S) if self.st is not None else 0.0
        suolo = (1 - resta) * CL / (np.pi * a.b**2 / a.S) if h < a.b else 0.0
        # La coda riceve meno aria deviata in basso: il muso tende a scendere e in atterraggio serve più comando
        scia = (1 - resta) * CL / a.pendenza_ala if h < a.b else 0.0
        d, cd, self.viste = mobili
        self.st = st = a.passo(W, self.om - aria.rotazione(V, a.b, dt), d, dt=dt, locale=locale, suolo=suolo, torto=fl.torto if fl else 0.0, freni=vere, scia=scia, cd_piu=cd, storto=self.storto)
        F, M, self.det = a.forze(st, self.om, 0.0, resta)
        g = np.array([0, 0, -G0]) @ self.R                            # gravità in assi corpo
        Ft, Mt = self._terra(dt)
        if self.esito:
            return
        if fl:
            fl.passo(a, st, self.det, Ft, dt)
        if self.cavo:
            Fc, Mc = self._traino(dt)
            Ft, Mt = Ft + Fc, Mt + Mc
        F, M = F + F0 + Ft, M + M0 + Mt
        self.sforzo = float((self.det.F @ [0, 0, 1.0])[a.ala].sum()) / (a.r.m.p.n_max * a.r.m.W)
        self.sforzo_max = max(self.sforzo_max, abs(self.sforzo))
        # L'aria trascinata resiste solo se cambia la velocità vista dal modello, non se la traiettoria curva
        curva = np.cross(self.om, self.R.T @ self.vel)
        acc = (F + a.massa * (g - curva)) / self.massa + curva
        self.acc = acc - g                                            # quello che sente un accelerometro a bordo
        # Secondo ordine (Adams-Bashforth): l'accelerazione si prolunga a metà passo con quella di prima. A terra no: le molle cambiano di colpo
        ora = self.R @ acc, self.I_inv @ (M - np.cross(self.om, self.I @ self.om))
        prima = ora if self.a_terra or self.derivate is None else self.derivate
        self.derivate = None if self.a_terra else ora
        om, vel = self.om, self.vel
        self.om = np.clip(om + dt * (1.5 * ora[1] - 0.5 * prima[1]), -30, 30)
        self.vel = vel + dt * (1.5 * ora[0] - 0.5 * prima[0])
        meta = 0.0 if self.a_terra else 0.5
        self.R = self.R @ _ruota((self.om + meta * (om - self.om)) * dt)
        da = float(self.pos[1])
        self.pos = self.pos + dt * (self.vel + meta * (vel - self.vel))
        self.salita += (float(self.vel[2]) - self.salita) * (1 - np.exp(-dt / 0.25))
        self.pronta += (float(self.vel[2]) - self.pronta) * (1 - np.exp(-dt / 0.08))
        self.t += dt
        self.n += 1
        if self.percorso and self.percorso.aggiorna(self.t, dt, da, float(self.pos[1])):
            self.basi += 1
            if self.percorso.stato == "finito":
                self.registro.tempo, self.registro.tratti = self.percorso.tempo, self.percorso.tratti
        if self.a_terra and not hasattr(self, "_toccava") or self.a_terra and not self._toccava:
            self.discesa = max(-float(self.vel[2]), 0.0)
        self._toccava = self.a_terra
        self.volato = self.volato or h > 1.5
        if self.n % 40 == 0:
            Q, T = np.linalg.qr(self.R)
            self.R = Q * np.sign(np.diag(T))
        if self.n % 10 == 0:
            self.memoria.append((self.t, self.pos[2] + V * V / (2 * G0), V))
            self.scia.append(self.pos.copy())
            self.registro.aggiungi(self)
        if not np.isfinite(self.pos).all() or not np.isfinite(self.om).all():
            self.pos = np.nan_to_num(self.pos)
            self._fine(tr("Volo interrotto: il calcolo è uscito dai limiti"))

    @property
    def alzo_freni(self):
        """Di quanto sono alzati gli aerofreni [rad]."""
        return float(np.radians(self.aereo.p.freni_gradi) * self.freni) if tratto_freni(self.aereo.p) else 0.0

    # ------------------------------------------------------------ strumenti
    def _carico(self):
        """Carico (cl / clmax) raggiunto da almeno il 5% dell'ala: la sola punta estrema non conta."""
        a, i = self.aereo, np.where(self.aereo.ala)[0]
        o = i[np.argsort(-self.st.carico[i])]
        s = np.cumsum(a.area[o]) / a.area[o].sum()
        return float(self.st.carico[o[np.searchsorted(s, 0.05)]])

    def strumenti(self):
        """Letture per il cruscotto: velocità all'aria [m/s], quota, salita, velocità di rollio [gradi/s, a destra positiva], salita compensata, efficienza, fattore di carico, stallo."""
        a, st = self.aereo, self.st
        v = float(np.linalg.norm(st.V))
        M = [m for m in self.memoria if m[0] > self.t - 2.5]
        vario = (M[-1][1] - M[0][1]) / (M[-1][0] - M[0][0]) if len(M) > 5 else 0.0
        vm = np.mean([m[2] for m in M]) if M else v
        ala, coda = a.ala, ~a.ala
        quota = lambda k: float((a.area[k] * st.distacco[k]).sum() / a.area[k].sum()) if k.any() else 0.0
        return dict(V=v, quota=float(self.pos[2] - self.aria.quota(self.pos[0], self.pos[1])), salita=self.pronta, rollio=-float(np.degrees(self.om[0])), vario=float(vario), LD=float(vm / -vario) if vario < -0.05 else None,
                    n=float(self.acc[2] / G0), alfa=float(np.degrees(np.arctan2(st.V[2], st.V[0]))), beta=float(np.degrees(np.arctan2(-st.V[1], st.V[0]))),
                    stallo_ala=quota(ala), dove=dove_stalla(a, st), stallo_coda=quota(coda), carico=self._carico(), surf=np.degrees(self.surf))


def _num(x):
    return decimali(f"{x:.1f}")

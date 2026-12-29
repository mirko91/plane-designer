"""Piani di coda: formule del PDF «Tail surface design».

I numeri di diapositiva citati nei commenti sono quelli stampati nel PDF.
Tutte le lunghezze sono in metri.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

# Dia 11: fattore Kf di Gilruth (NACA TR-711), per radiante
KF_X = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
KF = [0.115, 0.172, 0.344, 0.487, 0.688, 0.888, 1.146]


@dataclass
class Trapezio:
    """Superficie trapezoidale: apertura totale, corda radice, corda estremità."""
    b: float
    cr: float
    ct: float
    fr = 0.0                                                          # freccia: di quanto la punta sta più indietro [m]; la scrive `geometria_coda`

    @property
    def S(self): return self.b * (self.cr + self.ct) / 2
    @property
    def lam(self): return self.ct / self.cr
    @property
    def cma(self): return 2 / 3 * self.cr * (1 + self.lam + self.lam**2) / (1 + self.lam)
    @property
    def AR(self): return self.b**2 / self.S
    @property
    def u_cma(self):
        """Dove sta la CMA lungo l'apertura: con la freccia il 25% CMA resta fermo e la radice va avanti."""
        return (1 + 2 * self.lam) / (3 * (1 + self.lam))

    @classmethod
    def da_area(cls, S, AR, lam):
        b = np.sqrt(AR * S)
        cr = 2 * S / (b * (1 + lam))
        return cls(b, cr, lam * cr)

    # Forma lungo l'apertura; u = 0 alla radice, 1 all'estremità
    def corda(self, u): return self.cr + (self.ct - self.cr) * np.asarray(u, float)
    def ba(self, u):
        """Bordo d'attacco rispetto al 25% della CMA: qui la linea del 25% è dritta."""
        return -self.corda(u) / 4 + self.fr * (np.asarray(u, float) - self.u_cma)
    def stazioni(self, n):
        """Posizioni che bastano a descrivere la forma con tratti rettilinei."""
        return np.array([0.0, 1.0])


# Corda alla punta della pianta ellittica: l'ellisse vera si chiude a zero e non si può costruire
PUNTA = 0.10
_E = np.sqrt(1 - PUNTA**2)


@dataclass
class Ellisse(Trapezio):
    """Quarto di ellisse troncato dove la corda è il 10% di quella di radice.

    `rif` è la frazione di corda che resta su una linea dritta: con la cerniera dritta la parte mobile si può costruire.
    """
    rif: float = 0.25

    # Medie della corda e del suo quadrato, divise per la corda di radice
    MEDIA = (_E * PUNTA + np.arcsin(_E)) / (2 * _E)
    MEDIA2 = 1 - _E**2 / 3

    @property
    def S(self): return self.b * self.cr * self.MEDIA
    @property
    def cma(self): return self.cr * self.MEDIA2 / self.MEDIA
    @property
    def u_cma(self): return (1 - PUNTA**3) / (3 * _E**2) / self.MEDIA

    @classmethod
    def da_misure(cls, b, cr, rif):
        return cls(b, cr, PUNTA * cr, rif)

    @classmethod
    def da_area(cls, S, AR, rif):
        b = np.sqrt(AR * S)
        return cls.da_misure(b, S / (b * cls.MEDIA), rif)

    def corda(self, u): return self.cr * np.sqrt(1 - (_E * np.asarray(u, float)) ** 2)
    def ba(self, u):
        # Il 25% della CMA sta a rif * cr + (1/4 - rif) * cma dal bordo d'attacco di radice
        return self.rif * (self.cr - self.corda(u)) - self.rif * self.cr - (0.25 - self.rif) * self.cma + self.fr * (np.asarray(u, float) - self.u_cma)
    def stazioni(self, n):
        return np.append(np.sin(np.linspace(0, np.arcsin(_E), n))[:-1] / _E, 1.0)


@lru_cache(64)
def _spline(px, py):
    """Curva della corda a passo fine, medie di corda e quadrato della corda."""
    from .pianta import bezier
    u = 1 - (1 - np.linspace(0, 1, 6001)) ** 3                        # più fitto in punta, dove la curva gira
    c = np.maximum(bezier(px, py, u, 6001), 1e-3)
    return u, c, float(np.trapezoid(c, u)), float(np.trapezoid(c**2, u))


@dataclass
class Spline(Ellisse):
    """Corda secondo una curva di Bézier, come la pianta alare: `px`, `py` sono i punti di controllo in frazioni di semiapertura e di corda di radice."""
    px: tuple = (0, 0.5523, 1, 1)
    py: tuple = (1, 1, 0.5523, 0.10)

    @property
    def MEDIA(self): return _spline(self.px, self.py)[2]
    @property
    def MEDIA2(self): return _spline(self.px, self.py)[3]
    @property
    def u_cma(self):
        u, c, media, _ = _spline(self.px, self.py)
        return float(np.trapezoid(c * u, u)) / media

    @classmethod
    def da_curva(cls, b, rif, curva, cr=None, S=None):
        """Dalla corda di radice, oppure dalla superficie."""
        px, py = (tuple(map(float, v)) for v in curva)
        cr = cr or S / (b * _spline(px, py)[2])
        return cls(b, cr, cr * float(_spline(px, py)[1][-1]), rif, px, py)

    def corda(self, u): return self.cr * np.interp(np.asarray(u, float), *_spline(self.px, self.py)[:2])

    def stazioni(self, n):
        """Come nell'ala: a passo di bordo, con un quarto di giro che conta quanto un quarto di semiapertura."""
        u = _spline(self.px, self.py)[0]
        semi, c = self.b / 2, self.corda(u)
        L = np.zeros(len(u) - 1)
        giro = np.zeros(len(u) - 1)
        for k in (self.rif, 1 - self.rif):
            L = np.maximum(L, np.hypot(np.diff(u) * semi, k * np.diff(c)))
            giro += abs(np.diff(np.arctan2(k * np.diff(c), np.diff(u) * semi), prepend=0)) * (np.arange(len(L)) > 0)
        s = np.r_[0, np.cumsum(L + 0.25 * semi * giro / np.pi)]
        return np.interp(np.linspace(0, s[-1], n), s, u)


def pendenza(AR, tan_freccia=0.0, mach=0.0, eta=0.97):
    """Dia 10, punto 17: pendenza di portanza dCL/dalfa [1/rad]."""
    return 2 * np.pi * AR / (2 + np.sqrt((AR / eta) ** 2 * (1 + tan_freccia**2 - mach**2) + 4))


def volumi_corretti(vht, vvt, tipo, tutto_mobile):
    """Dia 4, punti 13-14: riduzioni per piano tutto mobile (12,5%) e coda a T (5%)."""
    if tutto_mobile:
        vht *= 0.875
    if tipo == "A T":
        vht, vvt = vht * 0.95, vvt * 0.95
    return vht, vvt


def aree(vht, vvt, S, cma, b, l):
    """Dia 2: Vht = l Sht / (c S), Vvt = l Svt / (b S)."""
    return vht * cma * S / l, vvt * b * S / l


def coda_a_v(Sh, Sv, gradi=0.0):
    """Superficie reale totale e diedro [gradi] di una coda a V.

    Si pareggia l'effetto aerodinamico della coda convenzionale: S cos²(d) = Sh, S sin²(d) = Sv, quindi S = Sh + Sv.
    Il pannello inclinato perde due volte: vede solo cos(d) dell'incidenza e solo cos(d) della sua forza è verticale.
    La dia 4, punto 15, pareggia le aree proiettate (cos, sin): il reticolo dà circa un terzo di stabilità direzionale in meno.
    Il diedro automatico è tenuto tra 30 e 50 gradi; con `gradi` lo si fissa.
    """
    d = np.arctan(np.sqrt(Sv / Sh))
    d = np.radians(gradi) if gradi else np.clip(d, np.radians(30), np.radians(50))
    return max(Sh / np.cos(d) ** 2, Sv / np.sin(d) ** 2), np.degrees(d)


def momento_fusoliera(x_rel, larghezza, lunghezza, S, cma):
    """Dia 11, punto 19: dCMb/dalfa [1/rad] della fusoliera (destabilizzante, > 0)."""
    return np.interp(x_rel, KF_X, KF) * larghezza**2 * lunghezza / (S * cma)


def punto_neutro(vht, Sht_S, a_w, a_t, AR, eta_t=0.9, cm_alfa_fus=0.0, h_nw=0.25):
    """Dia 10, punto 16: posizione del punto neutro in frazione di CMA."""
    deps = 2 * a_w / (np.pi * AR)                    # dia 11, punto 18
    at = a_t * (1 - deps) * eta_t
    a = a_w + at * Sht_S                             # pendenza del velivolo completo (dia 9)
    return h_nw - cm_alfa_fus / a + vht * at / a


def forbici(S, cma, l, a_w, a_t, AR, eta_t, cm_alfa_fus, ms, cm_ac, clmax, clt_max=0.8, v_rot=None, n=60):
    """Dia 12 e 17: Vht richiesto in funzione del baricentro."""
    v = np.linspace(0, 1.2, n)
    hn = punto_neutro(v, v * cma / l, a_w, a_t, AR, eta_t, cm_alfa_fus)
    # Limite anteriore: equilibrio a CLmax con la coda al massimo carico verso il basso (dia 9, CM = 0)
    h_ant = 0.25 - (cm_ac + v * clt_max) / clmax
    return dict(vht=v, neutro=hn, posteriore=hn - ms, anteriore=h_ant, rotazione=v_rot)


def vht_rotazione(passo, peso, q, S, cma, clt_max=0.8):
    """Dia 16: Vht minimo per ruotare al decollo con carrello triciclo."""
    return 0.08 * passo * peso / (q * S * cma) / clt_max

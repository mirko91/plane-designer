"""Volo di crociera dei modelli sportivi a motore: la velocità a cui li regola chi li pilota e i trim che li tengono dritti e livellati.

Un aliante si regola in planata. Un acrobatico, un jet o un warbird in planata non vola mai: si regola in volo livellato con il motore aperto a metà, su tutti e tre gli assi,
perché coppia, soffio e linea di spinta spostano anche rollio e direzione. Regolato alla massima efficienza, appena accelera cabrerebbe da solo.
"""
from __future__ import annotations

import copy
from types import SimpleNamespace as NS

import numpy as np

from .prestazioni import G0

QUOTA = 0.65                                                          # crociera rispetto alla velocità massima in volo livellato: stima, circa mezzo gas
LIMITI = 1.35, 2.6                                                    # e rispetto allo stallo
VICINO = 0.75                                                         # parte dell'incidenza tra crociera e stallo che la corsa normale raggiunge a regime
FASI = dict(termica=0.75, crociera=1.0, veloce=1.2)                   # velocità a cui si regola ogni fase, rispetto alla crociera


def sua(p) -> bool:
    """True se il modello si regola in crociera con il motore, non in planata."""
    return bool(p.motore and p.sportivo)


def massima(a) -> float:
    """Velocità massima in volo livellato [m/s], con la spinta usata nel resto del programma."""
    f, r = a.r.inviluppo, a.r
    k = np.isfinite(f.CD)
    x = np.linspace(r.Vs, max(a.p.v_spinta, 1.1 * r.Vs), 200)
    cd = np.interp(x, f.V[k], f.CD[k])                                # oltre l'ultima velocità calcolata il coefficiente non cambia quasi più
    ok = np.array([a.spinta(v, 1.0) for v in x]) >= cd * 0.5 * a.rho * x**2 * a.S
    return float(x[ok][-1]) if ok.any() else 1.5 * r.Vs


def velocita(a, fase="crociera") -> float:
    """Velocità [m/s] a cui è regolato il modello nella fase di volo."""
    k = a.Vrif / a.r.V_eff                                            # un modello più pesante vola tutto più svelto
    V = np.clip(QUOTA * massima(a) * FASI.get(fase, 1.0), LIMITI[0] * a.r.Vs * k, LIMITI[1] * a.r.Vs * k)
    return float(max(V, a.Vrif))


def compensa(a, V, flap=0.0) -> NS:
    """Volo dritto e livellato alla velocità V: incidenza, elevatore, alettoni, direzionale [gradi] e gas, con coppia e soffio dell'elica. Lavora su una copia."""
    from .simulatore import propulsore
    b, e = copy.copy(a), propulsore(a)
    W, fl = b.massa * G0, np.radians(flap)
    alfa, eq, _ = b.planata(V, flap)
    verso = 1.0 if b.m.R.Cn[7] > 0 else -1.0
    fisso = b.p.deriva_fissa

    def resto(u):
        al, q, gas, ale, tim, beta = u
        v = V * np.array([np.cos(al) * np.cos(beta), -np.sin(beta), np.sin(al) * np.cos(beta)])
        e.giri = e.regime(b, gas, float(v[0]))
        F0, M0, soffio = e.passo(b, gas, v, np.zeros(3), 0.0)
        b.reset()
        st = b.passo(v, np.zeros(3), b.deflessioni(ale, q, tim * verso, fl), 80, locale=soffio)
        F, M, _ = b.forze(st)
        F = F + F0 + W * np.array([np.sin(al), 0.0, -np.cos(al)])
        M = M + M0
        return np.array([F[0], F[2], M[1] / b.c, F[1], M[0] / b.b, M[2] / b.b]) / W

    T = max(float(b.statico(V, alfa, equilibratore=eq, flap=flap).R), 1e-3)
    # Gas di partenza: quello che pareggia la resistenza. Con il minimo l'elica frena soltanto, e da lì la ricerca non saprebbe da che parte andare
    g0, g1 = 0.05, 1.0
    for _ in range(12):
        g = (g0 + g1) / 2
        e.giri = e.regime(b, g, V)
        e.passo(b, g, np.array([V, 0.0, 0.0]), np.zeros(3), 0.0)
        g0, g1 = (g, g1) if e.giri < 2 or e.T < T else (g0, g)
    u = np.array([np.radians(alfa), np.radians(eq), (g0 + g1) / 2, 0.0, 0.0, 0.0])
    h, lim = np.array([4e-3, 4e-3, 0.02, 4e-3, 4e-3, 4e-3]), np.array([0.05, 0.1, 0.25, 0.1, 0.1, 0.05])
    r = resto(u)
    for _ in range(12):
        if abs(r).max() < 1e-4:
            break
        J = np.stack([(resto(u + np.eye(6)[k] * h[k]) - r) / h[k] for k in range(6)], 1)
        if fisso:
            J[:, 4], J[5, 4] = 0.0, 1.0                               # senza direzionale resta un po' d'imbardata: non si compensa
        d = np.linalg.lstsq(J, -r, rcond=None)[0]
        if fisso:
            d[4] = 0.0
        d *= min(1.0, 1 / max((abs(d) / lim).max(), 1e-9))
        u = u + d
        u[2] = np.clip(u[2], 0.05, 1.0)
        r = resto(u)
    A, E, D = b.corse()
    g = np.degrees
    return NS(V=float(V), alfa=float(g(u[0])), eq=float(g(np.clip(u[1], -E, E))), al=float(g(np.clip(u[3], -0.4 * A, 0.4 * A))), di=float(g(np.clip(u[4], -0.4 * D, 0.4 * D))),
              gas=float(u[2]), beta=float(g(u[5])), errore=float(abs(r).max()))


def corsa(a, t: NS, stallo) -> float:
    """Quanto elevatore [gradi], oltre a quello di crociera, porta l'ala vicino allo stallo in una richiamata alla velocità di crociera, con la coda che frena la rotazione.

    Vicino e non fino: dopo uno strappo l'incidenza va oltre quella a regime, e in velocità un modello a motore non cede, parte in un tonneau di scatto."""
    alfa = t.alfa + VICINO * (stallo - t.alfa)
    b, al = copy.copy(a), np.radians(alfa)
    W = t.V * np.array([np.cos(al), 0.0, np.sin(al)])
    q = b.rho * b.S * t.V * b.statico(t.V, alfa).CL / (2 * b.massa)
    om = np.array([0.0, q, 0.0])

    def M(e):
        b.reset()
        return float(b.forze(b.passo(W, om, b.deflessioni(equilibratore=np.radians(e)), 200), om)[1][1])
    x0, x1 = t.eq, t.eq + (6.0 if b.p.config == "Canard" else -6.0)
    m0, m1 = M(x0), M(x1)
    for _ in range(8):
        if abs(m1 - m0) < 1e-9:
            break
        x0, x1, m0 = x1, float(np.clip(x1 - m1 * (x1 - x0) / (m1 - m0), -40, 40)), m1
        m1 = M(x1)
        if abs(x1 - x0) < 0.05:
            break
    return abs(x1 - t.eq)

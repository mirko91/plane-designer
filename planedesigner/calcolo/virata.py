"""Volo in virata: salita in termica e virate strette, ricavate dalla polare in volo rettilineo.

A pari portanza, con inclinazione f il fattore di carico è n = 1/cos f: la velocità cresce con la radice di n, la caduta con n^1,5.
Non sono compresi il Reynolds un po' più alto e la resistenza dei comandi tenuti in virata.
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from .prestazioni import G0, Risultati

INCLINAZIONI = np.arange(5.0, 66.0, 1.0)


def _polare(r: Risultati):
    """Velocità, portanza, resistenza e caduta dell'inviluppo dei flap, solo dove l'ala vola con un margine del 5% sullo stallo."""
    f = r.inviluppo
    k = np.isfinite(f.CD) & (f.V >= 1.05 * r.Vs)
    return f.V[k], f.CL[k], f.CD[k], f.caduta[k]


def caduta_inclinato(r: Risultati, gradi):
    """(velocità, caduta) a inclinazione costante."""
    V, _, _, w = _polare(r)
    n = 1 / np.cos(np.radians(gradi))
    return V * np.sqrt(n), w * n**1.5


def cerchi(r: Risultati, raggi=None) -> NS:
    """Per ogni raggio la caduta minima, con la velocità e l'inclinazione che la danno."""
    V, _, _, w = _polare(r)
    f = np.radians(INCLINAZIONI)[:, None]
    n = 1 / np.cos(f)
    R, W, U = V**2 / (G0 * np.sin(f)), w * n**1.5, V * np.sqrt(n)
    raggi = np.linspace(np.ceil(R.min()), max(60.0, 4 * R.min()), 80) if raggi is None else np.asarray(raggi, float)
    out = np.full((3, len(raggi)), np.nan)
    for j, q in enumerate(raggi):
        # A ogni inclinazione la velocità che dà proprio quel raggio
        v = np.sqrt(q * G0 * np.sin(f[:, 0]))
        c = np.where((v >= V[0]) & (v <= V[-1]), np.interp(v, V, w), np.inf) * n[:, 0] ** 1.5
        i = int(np.argmin(c))
        if np.isfinite(c[i]):
            out[:, j] = c[i], v[i] * np.sqrt(n[i, 0]), INCLINAZIONI[i]
    return NS(R=raggi, caduta=out[0], V=out[1], gradi=out[2])


def ascendenza(R, forza, raggio):
    """Aria che sale [m/s] alla distanza R dal centro: a campana, `raggio` = dove resta il 37% della forza al centro."""
    return forza * np.exp(-((np.asarray(R) / raggio) ** 2))


def termica(r: Risultati, forza=2.0, raggio=25.0) -> NS:
    """Il cerchio che sale di più."""
    c = cerchi(r)
    netto = ascendenza(c.R, forza, raggio) - c.caduta
    i = int(np.nanargmax(netto))
    return NS(cerchi=c, netto=netto, R=float(c.R[i]), V=float(c.V[i]), gradi=float(c.gradi[i]), sale=float(netto[i]), giro=float(2 * np.pi * c.R[i] / c.V[i]))


def stretta(r: Risultati, V) -> NS:
    """Virata di 180° a velocità costante V, dal carico minimo a quello permesso da stallo e struttura (`n_max`)."""
    v, CL, CD, _ = _polare(r)
    o = np.argsort(CL)
    CL, CD = CL[o], CD[o]
    cl1 = r.m.W / (0.5 * r.m.rho * V**2 * r.m.w.S)
    n_st, n_str = (V / r.Vs) ** 2, r.m.p.n_max
    n = np.linspace(1.05, max(min(n_st, n_str), 1.06), 60)
    cd = np.interp(n * cl1, CL, CD)
    R = V**2 / (G0 * np.sqrt(n * n - 1))
    t = np.pi * R / V
    caduta = cd * 0.5 * r.m.rho * V**3 * r.m.w.S / r.m.W
    return NS(n=n, R=R, t=t, persa=caduta * t, n_stallo=n_st, n_struttura=n_str, limite="stallo" if n_st < n_str else "struttura")


def raggio_minimo(r: Risultati, V):
    """Raggio più stretto a ogni velocità, con stallo e struttura rispettati."""
    n = np.minimum((np.asarray(V) / r.Vs) ** 2, r.m.p.n_max)
    return np.where(n > 1.02, np.asarray(V) ** 2 / (G0 * np.sqrt(np.maximum(n * n - 1, 1e-6))), np.nan)

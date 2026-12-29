"""Ala flessibile in volo: flessione di ogni semiala (primo modo) e torsione statica, dalle rigidezze della scheda Struttura.

La flessione ha una sua dinamica: raffiche e richiamate piegano l'ala prima di spostare la fusoliera, e l'ala piegata ha più diedro.
La torsione segue subito il carico: a forte velocità gli alettoni girano l'ala dalla parte opposta e perdono effetto.
Le forme del modo sono prese rispetto al baricentro e agli assi medi, così la flessione non sposta né gira il modello da sola.
"""
from __future__ import annotations

import numpy as np

from .struttura import analizza_struttura

SMORZAMENTO = 0.03                                                # interno alla struttura, quota del critico
TORSIONE_MAX = np.radians(5.0)


class Flessione:
    """Dati fissi di un modello; lo stato (freccia delle due estremità e sua velocità) sta nel simulatore."""

    def __init__(self, a):
        st = analizza_struttura(a.r)
        s, m, p = st.s, a.m, a.p
        i = np.where(a.ala)[0]
        y = np.clip(abs(a.pos[i, 1]) - m.w.y0, 0, s.y[-1])
        lato = a.pos[i, 1] > 0
        EI, GJ = np.maximum(st.long.E * st.long.I, 1e-6), np.maximum(st.GJ, 1e-6)
        mu = p.densita_ala * a.leggero / 10 * s.c                             # massa per metro
        # Primo modo per iterazione: la freccia sotto le forze d'inerzia della forma precedente
        dy = s.y[1] - s.y[0]
        cum = lambda g: np.concatenate([[0], np.cumsum((g[1:] + g[:-1]) / 2 * dy)])
        cod = lambda g: cum(g[::-1])[::-1]
        f = (s.y / s.y[-1]) ** 2
        for _ in range(12):
            q = cum(cum(cod(cod(mu * f)) / EI))
            w2 = float(np.trapezoid(mu * f * f, s.y) / np.trapezoid(mu * f * q, s.y))
            f = q / q[-1]
        pend = np.gradient(f, s.y)
        self.freq = float(np.sqrt(w2)) / (2 * np.pi)
        ns, M = a.ns, a.massa
        self.forma, self.pend = np.zeros((2, ns)), np.zeros((2, ns))              # [sinistra, destra]: freccia per freccia unitaria all'estremità
        masse = np.zeros(ns)
        masse[m.s_ala] = p.densita_ala * a.leggero * 0.1 * a.area[m.s_ala] * m.fuori
        for k, dove in enumerate((~lato, lato)):
            j = i[dove]
            self.forma[k, j], self.pend[k, j] = np.interp(y[dove], s.y, f), np.interp(y[dove], s.y, pend) * (1 if k else -1)
        su = a.norm[:, 2]
        S = (self.forma * masse * su).sum(1)
        H = (self.forma * masse * su * a.pos[:, 1]).sum(1)
        Ix = a.trascinata()[1][0, 0]
        modale = np.array([np.trapezoid(mu * f * f, s.y)] * 2)
        self.K = np.diag(modale * w2)
        self.C = np.diag(2 * SMORZAMENTO * modale * np.sqrt(w2))
        self.base = S / M                                         # quanto scende la fusoliera per freccia unitaria
        self.giro = H / Ix
        self.moto = self.forma - np.outer(S / M, su) - np.outer(H / Ix, a.pos[:, 1] * su)     # spostamento lungo la normale, rispetto agli assi medi
        self.pend = self.pend - (H / Ix)[:, None] * a.ala
        aria = np.pi / 4 * a.rho * a.corda**2 * a.ds * a.ala
        self.M = np.diag(modale) - np.outer(S, S) / M - np.outer(H, H) / Ix + (self.moto * aria) @ self.moto.T
        # Torsione: rotazione di ogni striscia per momento unitario su ogni altra
        c = cum(1 / GJ)
        ci = np.interp(y, s.y, c)
        self.R = np.zeros((ns, ns))
        self.R[np.ix_(i, i)] = np.minimum(ci[:, None], ci[None]) * (lato[:, None] == lato[None])
        self.braccio = (np.interp(y, s.y, s.xp) if np.ndim(s.xp) else s.xp) - 0.25
        self.i = i
        self.azzera()

    def azzera(self):
        self.x, self.v = np.zeros(2), np.zeros(2)                 # freccia all'estremità [m] e velocità, sinistra e destra
        self.torto = 0.0

    def aria(self, a, W, om):
        """Vento in più sulle strisce perché l'ala si muove ed è piegata (strisce, 3)."""
        t = (W - np.cross(om, a.pos - a.cg)) * a.tang
        return -((self.v @ self.moto) + (self.x @ self.pend) * t.sum(1))[:, None] * a.norm

    def passo(self, a, st, det, F_fus, dt):
        """Avanza la flessione con le forze delle strisce; F_fus = forza del terreno in assi corpo. Implicito: regge anche ali rigidissime."""
        Q = self.moto @ (det.F * a.norm).sum(1) - self.base * F_fus[2]
        q = a.rho / 2 * st.vloc * a.area * 2 * np.pi * (1 - st.distacco)
        Ca = (self.moto * q) @ self.moto.T                        # smorzamento dell'aria: è già in Q, qui serve solo alla stabilità del passo
        A = self.M + dt * (self.C + Ca) + dt * dt * self.K
        self.v = self.v + np.linalg.solve(A, dt * (Q - self.C @ self.v - self.K @ (self.x + dt * self.v)))
        lim = 0.35 * a.b / 2
        x = np.clip(self.x + dt * self.v, -lim, lim)
        self.v = np.where(abs(x) >= lim, 0.0, self.v)
        self.x = x
        # Torsione attorno all'asse elastico: momento del profilo e portanza davanti all'asse
        i = self.i
        q = 0.5 * a.rho * st.vloc[i] ** 2 * a.area[i] * a.corda[i]
        m = np.zeros(a.ns)
        m[i] = q * (st.cm[i] + st.cl[i] * self.braccio)
        self.torto = self.torto + (1 - np.exp(-dt / 0.02)) * (np.clip(self.R @ m, -TORSIONE_MAX, TORSIONE_MAX) - self.torto)

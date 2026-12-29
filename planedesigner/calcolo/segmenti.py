"""Tratti rettilinei per il taglio a filo caldo.

Tra due centine il filo sta dritto: ogni tratto è un trapezio con la superficie rigata, e una pianta curva si può solo approssimare.
Qui i tratti sono il minor numero che resta entro uno scarto scelto: lunghi dove il contorno è quasi dritto, corti dove gira. I giunti
stanno poco fuori dalla curva, così l'errore si divide tra dentro e fuori invece di togliere materiale dappertutto.
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np


class _Forma:
    """Superficie vera campionata alle distanze Y [mm]; misura quanto se ne allontana una spezzata."""

    def __init__(self, Y, corda, ba, sezioni):
        """sezioni (stazioni, punti, 2): contorni a corda unitaria, già svergolati, da bordo d'uscita a bordo d'uscita."""
        self.Y, self.c, self.ba, self.U = (np.asarray(v, float) for v in (Y, corda, ba, sezioni))
        P = self.U * self.c[:, None, None]
        P[..., 0] += self.ba[:, None]
        t = np.gradient(P, axis=1)
        n = np.stack([-t[..., 1], t[..., 0]], 2) / np.maximum(np.hypot(t[..., 0], t[..., 1]), 1e-9)[..., None]
        # Distanza dalla superficie, non lungo la corda: in punta i bordi vanno quasi di traverso e contano meno
        self.n = n / np.sqrt(1 + (n * np.gradient(P, self.Y, axis=0)).sum(2) ** 2)[..., None]
        self.P = P
        self.bordi = np.stack([self.ba, self.ba + self.c])
        self.peso = 1 / np.sqrt(1 + np.gradient(self.bordi, self.Y, axis=1) ** 2)
        x = self.U[len(self.Y) // 2, :, 0]
        self.dentro = (x > 0.1) & (x < 0.97)                         # dorso e ventre, senza i bordi

    def corda_tesa(self, i, j):
        """Scarti con il filo teso tra i campioni i e j: (bordi, dorso e ventre)."""
        k = slice(i, j + 1)
        f = (self.Y[k] - self.Y[i]) / (self.Y[j] - self.Y[i])
        b = self.bordi[:, k] - (1 - f) * self.bordi[:, [i]] - f * self.bordi[:, [j]]
        P, n = self.P[k][:, self.dentro], self.n[k][:, self.dentro]
        d = (1 - f)[:, None, None] * P[0] + f[:, None, None] * P[-1] - P
        return float(abs(b * self.peso[:, k]).max()), float(abs((d * n).sum(2)).max())

    def scarti(self, nodi, bordi):
        """Distanza di ogni punto dalla superficie rigata sui nodi (indici), con i bordi (2, nodi) scelti: positiva = materiale in più."""
        Q = self.U[nodi] * (bordi[1] - bordi[0])[:, None, None]
        Q[..., 0] += bordi[0][:, None]
        i = np.clip(np.searchsorted(nodi, np.arange(len(self.Y)), side="right") - 1, 0, len(nodi) - 2)
        y = self.Y[nodi]
        f = ((self.Y - y[i]) / (y[i + 1] - y[i]))[:, None, None]
        sup = (((1 - f) * Q[i] + f * Q[i + 1] - self.P) * self.n).sum(2)
        B = np.stack([np.interp(self.Y, y, b) for b in bordi]) - self.bordi
        return sup, B * self.peso * [[-1], [1]]


def _dividi(F, forzati, tau, minimo):
    """(nodi, punta): i tratti più lunghi che stanno entro tau e il primo tratto della zona di punta, dove servirebbero tratti più corti di `minimo`."""
    out, fine, punta = [0], len(F.Y) - 1, None
    for a, b in zip(forzati, forzati[1:]):
        i = a
        while i < b:
            # Radice ed estremità restano sulla curva: lì l'errore si divide solo per 1,5
            def va(j):
                bordi, pelle = F.corda_tesa(i, j)
                return max(bordi / (1.5 if i == 0 or j == fine else 2), pelle) <= tau
            j = b
            if not va(b):
                corto = min(int(np.searchsorted(F.Y, F.Y[i] + minimo)), b)
                basso, alto = corto, b
                if va(corto):
                    while alto - basso > 1:
                        m = (basso + alto) // 2
                        basso, alto = (m, alto) if va(m) else (basso, m)
                elif b == fine and punta is None:
                    punta = len(out) - 1
                j = basso
                if F.Y[b] - F.Y[j] < minimo:                           # l'avanzo sarebbe troppo corto da tagliare
                    j = b
                    if b == fine and punta is None:
                        punta = len(out) - 1
            i = j
            out.append(i)
    return np.array(out), punta


def _giunti(F, nodi, punta):
    """Bordi d'attacco e d'uscita ai nodi che rendono minimo lo scarto più grande. La radice resta quella vera, e anche l'estremità se è dritta;
    se è tonda l'ultimo tratto sta tutto fuori dalla curva: il materiale in più si toglie, quello che manca no."""
    from scipy.optimize import linprog
    from scipy.sparse import coo_matrix, hstack, vstack
    N, M, y = len(nodi), len(F.Y), F.Y[nodi]
    s = np.clip(np.searchsorted(nodi, np.arange(M), side="right") - 1, 0, N - 2)
    f, r = (F.Y - y[s]) / (y[s + 1] - y[s]), np.arange(M)
    out = F.bordi[:, nodi].copy()
    if N < 3 and punta is None:
        return out
    buoni = np.arange(N - 1 if punta is None else punta)
    for k, fuori in enumerate((-1.0, 1.0)):
        v, w = F.bordi[k], F.peso[k]
        H = coo_matrix((np.r_[(1 - f) * w, f * w], (np.r_[r, r], np.r_[s, s + 1])), (M, N)).tocsr()
        E = coo_matrix((-np.ones(M), (r, s)), (M, N)).tocsr()         # scarto di ogni tratto; la colonna N-1 è il più grande dei tratti buoni
        n = len(buoni)
        tratti = coo_matrix((np.r_[np.ones(n), -np.ones(n)], (np.r_[np.arange(n), np.arange(n)], np.r_[buoni, np.full(n, N - 1)])), (n, N))
        A, b = [hstack([H, E]), hstack([-H, E]), hstack([coo_matrix((n, N)), tratti])], [v * w, -v * w, np.zeros(n)]
        limiti = [(None, None)] * N + [(0, None)] * N
        limiti[0] = (v[0], v[0])
        if punta is None:
            limiti[N - 1] = (v[-1], v[-1])
        else:
            u = s == N - 2
            A.append(hstack([-fuori * H[u], coo_matrix((int(u.sum()), N))]))
            b.append(-fuori * (v * w)[u])
        costo = np.r_[np.zeros(N), np.full(N - 1, 0.01), 1.0]          # prima il peggiore, poi ognuno per conto suo
        q = linprog(costo, vstack(A).tocsr(), np.concatenate(b), bounds=limiti, method="highs")
        if q.success:
            out[k] = q.x[:N]
    return out


def adatta(Y, corda, ba, sezioni, fissi=(), scarto=0.3, minimo=10.0) -> NS:
    """Il minor numero di tratti entro `scarto` [mm], nessuno più corto di `minimo` [mm].

    Y: distanze fitte con corda, bordo d'attacco e contorni veri; fissi: distanze in cui un giunto serve comunque (cambi di diedro).
    Restituisce nodi (indici in Y), corda e ba dei giunti, scarto raggiunto [mm]; se la punta è tonda, da che distanza (`y_punta`) e di quanto si scosta (`punta`).
    """
    F = _Forma(Y, corda, ba, sezioni)
    forzati = np.unique([0, *(int(abs(F.Y - v).argmin()) for v in fissi), len(F.Y) - 1])
    tau, meglio = scarto, None
    for _ in range(8):
        (nodi, punta), giu, su = _dividi(F, forzati, tau, minimo), 0.3 * tau, tau
        for _ in range(7):                                            # stesso numero di tratti, errore uguale in tutti
            m = (giu + su) / 2
            q, z = _dividi(F, forzati, m, minimo)
            if len(q) <= len(nodi) and (z is None) == (punta is None) and (z is None or z >= punta):
                su, nodi, punta = m, q, z
            else:
                giu = m
        b = _giunti(F, nodi, punta)
        sup, bordi = F.scarti(nodi, b)
        tutto = np.maximum(abs(sup).max(1), abs(bordi).max(0))
        k = len(F.Y) if punta is None else nodi[punta] + 1
        e = NS(nodi=nodi, corda=b[1] - b[0], ba=b[0], scarto=float(tutto[:k].max()), y_punta=None if punta is None else float(F.Y[nodi[punta]]),
               punta=0.0 if punta is None else float(tutto[k:].max()))
        if meglio is None or e.scarto < meglio.scarto:
            meglio = e
        if e.scarto <= scarto * 1.001:
            break
        tau *= max(0.75, min(0.95, scarto / e.scarto))
    return meglio

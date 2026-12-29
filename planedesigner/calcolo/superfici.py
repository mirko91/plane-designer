"""Superfici lisce di ala e piani di coda, descritte da poche B-spline: la base del file STEP.

Ogni sezione è una sola curva cubica che va dal bordo d'uscita del ventre a quello del dorso passando per il naso. La curvatura è continua ovunque, anche
al bordo d'attacco. Il parametro t vale la radice di x/c, positivo sul dorso: così il naso tondo viene esatto con pochi punti. Tutte le sezioni di
una superficie hanno gli stessi nodi, quindi basta unire i punti di controllo: dritti tra due sezioni di un trapezio, con una cubica nelle piante a curva.
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from .disegno import spigoli
from .esporta import posti_modello
from .pianta import posizioni_lisce

GRADO = 3
TOLLERANZA = 1e-4                                                     # scarto ammesso dal profilo, in frazioni di corda
TRATTI = 44                                                           # non più di tanti tratti di curva per sezione
STAZIONI = 34                                                         # sezioni che descrivono una pianta a curva


def _dati(q):
    """(t, z) dei punti del profilo, dal bordo d'uscita del ventre a quello del dorso."""
    c = q.coordinate
    i = int(np.argmin(c[:, 0]))
    t = np.sqrt(np.clip(c[:, 0], 0, 1))
    t[i + 1:] *= -1
    return t[::-1], c[::-1, 1]


def _scarto(dz, t, pend):
    """Da scarto in altezza a distanza dalla curva: sul naso, quasi verticale, contano poco."""
    return abs(dz) * abs(2 * t) / np.hypot(2 * t, pend)


def _nodi_pieni(K):
    return np.r_[[K[0]] * GRADO, K, [K[-1]] * GRADO]


def adatta(profili):
    """(nodi, z dei punti di controllo per ogni profilo, scarto massimo in corde). Aggiunge nodi solo dove la curva non segue abbastanza il profilo."""
    from scipy.interpolate import BSpline
    P = [_dati(q) for q in profili]
    lato = np.array([0, .06, .13, .22, .34, .5, .68, .85, 1])
    K, liscio = np.unique(np.r_[-lato, lato]), 1e-6
    while True:
        T = _nodi_pieni(K)
        m = len(T) - GRADO - 1
        g, D = np.array([T[i + 1:i + GRADO + 1].mean() for i in range(m)]), np.eye(m)
        for _ in range(3):                                            # contro le ondulazioni: si frena la derivata terza
            D, g = np.diff(D, axis=0) / np.maximum(np.diff(g), 1e-3)[:, None], (g[1:] + g[:-1]) / 2
        C, E = [], np.zeros(len(K) - 1)
        for t, z in P:
            A = np.vstack([BSpline.design_matrix(t, T, GRADO).toarray(), liscio * D])
            f = np.zeros(m)
            f[0], f[-1] = z[0], z[-1]                                 # il bordo d'uscita ha esattamente lo spessore chiesto
            f[1:-1] = np.linalg.lstsq(A[:, 1:-1], np.r_[z, np.zeros(len(D))] - A[:, [0, -1]] @ f[[0, -1]], rcond=None)[0]
            s = BSpline(T, f, GRADO)
            np.maximum.at(E, np.clip(np.searchsorted(K, t, side="right") - 1, 0, len(K) - 2), _scarto(s(t) - z, t, s(t, 1)))
            C.append(f)
        if E.max() <= TOLLERANZA or len(K) > TRATTI and liscio < 1e-7:
            return K, np.array(C), float(E.max())
        if len(K) > TRATTI:                                           # profilo con spigoli o molto irregolare: si dà più peso ai punti che alla dolcezza
            liscio /= 30
            continue
        j = int(np.argmax(E))
        v = (K[j] + K[j + 1]) / 2
        K = np.unique(np.r_[K, v, -v])


def _meta(K, segno):
    """Nodi di mezzo profilo, da 0 al bordo d'uscita, e matrice che dai punti di controllo della curva intera dà i suoi."""
    from scipy.interpolate import BSpline
    k = K[K >= 0]
    T, Ti = _nodi_pieni(k), _nodi_pieni(K)
    g = np.array([T[i + 1:i + GRADO + 1].mean() for i in range(len(T) - GRADO - 1)])
    return k, np.linalg.solve(BSpline.design_matrix(g, T, GRADO).toarray(), BSpline.design_matrix(segno * g, Ti, GRADO).toarray())


def _x_controllo(K):
    """Punti di controllo di x = t²: la curva lo riproduce esattamente."""
    T = _nodi_pieni(K)
    a = np.array([T[i + 1:i + GRADO + 1] for i in range(len(T) - GRADO - 1)])
    return (a[:, 0] * a[:, 1] + a[:, 0] * a[:, 2] + a[:, 1] * a[:, 2]) / 3


def _t_abs_t(K):
    """Punti di controllo di t|t|: uno spessore che cresce come x, uguale sopra e sotto e senza spigoli sul naso."""
    from scipy.interpolate import BSpline
    T = _nodi_pieni(K)
    g = np.array([T[i + 1:i + GRADO + 1].mean() for i in range(len(T) - GRADO - 1)])
    return np.linalg.solve(BSpline.design_matrix(g, T, GRADO).toarray(), g * abs(g))


def _ispessimento(s, z, minimo):
    """Quanto manca, da ogni lato e in corde, perché il bordo d'uscita della sezione arrivi a `minimo` mm."""
    return max(minimo / s.corda - (z[-1] - z[0]), 0) / 2


def gusci(r, bordo=0.4, n=STAZIONI) -> list:
    """Superfici del lato destro e delle derive. Ogni voce: nome, ala (bool), specchio (se esiste il lato sinistro), unibile (la radice sta in mezzeria),
    K nodi lungo il profilo, `pezzi`, `scarto` [mm] dai profili.

    Un pezzo = (V, W, g): punti di controllo V[apertura, profilo, xyz] con grado g e nodi W lungo l'apertura. Tra due pezzi c'è una piega vera.
    `bordo` [mm]: spessore minimo del bordo d'uscita, per i profili appuntiti.
    """
    from scipy.interpolate import make_interp_spline
    p, out = r.m.p, []
    y = posizioni_lisce(r.p0, n, spigoli(r.p0)) if r.p0.pianta == "Curva" else None
    for nome, S in posti_modello(r, n, y).items():
        if nome.endswith(("sinistra", "sinistro")):
            continue
        ala = nome.startswith("ala")
        voluto = p.bordo_ala if ala else p.bordo_coda
        minimo = min(bordo, voluto) if voluto > 0 else bordo          # più sottile solo se l'ha scelto l'utente: così resta costante
        unici = {id(s.prof): s.prof for s in S}
        K, C, e = adatta(list(unici.values()))
        C = dict(zip(unici, C))
        xc, tt, P = _x_controllo(K), _t_abs_t(K), []
        for s in S:
            z = C[id(s.prof)]
            z = z + _ispessimento(s, z, minimo) * tt
            P.append(s.nello_spazio(xc, z))
        P = np.array(P)
        curva = r.p0.pianta == "Curva" if ala else len(S) > 2         # coda ellittica: una sola superficie liscia
        pieghe = list(range(len(S)))
        if curva:
            y = np.array([s.s for s in S])
            pieghe = {0, len(S) - 1}
            if ala:
                h = np.diff([s.z for s in S]) / np.diff(y)
                pieghe |= {i + 1 for i in np.where(abs(np.diff(h)) > 1e-4)[0]} | {int(abs(y - v).argmin()) for v in spigoli(r.p0)}
            pieghe = sorted(pieghe)
        pezzi = []
        for a, b in zip(pieghe, pieghe[1:]):
            V = P[a:b + 1]
            # Lungo l'apertura si va a passo di bordo: all'estremità, dove il contorno gira, le sezioni non bastano a dire quanto si è avanzati
            L = np.linalg.norm(np.diff(V[:, [0, -1, V.shape[1] // 2]], axis=0), axis=2).max(1)
            v = np.r_[0, np.cumsum(L)]
            g = min(3, len(V) - 1)
            q = make_interp_spline(v / v[-1], V, k=g)
            pezzi.append((np.array(q.c), np.array(q.t), g))
        out.append(NS(nome=nome, ala=ala, specchio=nome.endswith(("destra", "destro")), unibile=bool(abs(P[0][:, 1]).max() < 1e-6), K=K, pezzi=pezzi, minimo=minimo, scarto=e * max(s.corda for s in S)))
    return out


def punti(g, nt=161, nv=40):
    """Punti fitti (tutti, lungo l'apertura x lungo il profilo, xyz) e normali di ogni pezzo, per misure e disegni."""
    from scipy.interpolate import BSpline
    t, out = np.sin(np.linspace(-1, 1, nt) * np.pi / 2), []
    for V, W, k in g.pezzi:
        s = BSpline(W, V, k)
        v = 1 - (1 - np.linspace(0, 1, nv)) ** 1.6 if k > 1 else np.linspace(0, 1, nv)      # più fitti in punta, dove il contorno gira
        T = _nodi_pieni(g.K)
        f = lambda A, d: np.moveaxis(BSpline(T, np.moveaxis(A, 1, 0), GRADO)(t, d), 0, 1)
        X, Xt, Xv = f(s(v), 0), f(s(v), 1), f(s(v, 1), 0)
        N = np.cross(Xt, Xv)
        out.append((X, N / np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-12)))
    return out


def controlla(r, G, n=90) -> dict:
    """Scarto massimo [mm] di ogni superficie dalla forma di progetto, misurato su sezioni e punti diversi da quelli usati per costruirla."""
    from scipy.spatial import cKDTree
    A, out = posti_modello(r, n, posizioni_lisce(r.p0, n) if r.p0.pianta == "Curva" else None), {}
    t = np.sin(np.linspace(-1, 1, 72) * np.pi / 2)
    for g in G:
        q = []
        for s in A[g.nome]:
            u, z = _dati(s.prof)
            k = np.append(True, np.diff(u) > 1e-9)
            z = np.interp(t, u[k], z[k])
            q.append(s.nello_spazio(t**2, z + _ispessimento(s, z, g.minimo) * t * abs(t)))
        q = np.array(q)
        if len(q) <= 12:                                              # tra due sezioni di un trapezio la forma è dritta
            q = np.concatenate([(1 - w) * q[:-1] + w * q[1:] for w in np.linspace(0, 1, 9)])
        F = punti(g, 241, 700)
        X, N = (np.concatenate([f[k].reshape(-1, 3) for f in F]) for k in (0, 1))
        q = q.reshape(-1, 3)
        i = cKDTree(X).query(q)[1]
        out[g.nome] = float(abs(((q - X[i]) * N[i]).sum(1)).max())
    return out

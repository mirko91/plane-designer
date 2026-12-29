"""Contorno dell'ala disegnato a mano con linee e curve.

Un tracciato è un elenco di nodi [x, y, nodo, tratto]: nodo è "liscio" o "angolo", tratto è "curva" o "linea" e vale per il
pezzo che parte dal nodo. Le x non tornano mai indietro. Le misure sono frazioni, così la forma segue le dimensioni del progetto.
"""
from __future__ import annotations

import numpy as np

LISCIO, ANGOLO, CURVA, LINEA = "liscio", "angolo", "curva", "linea"


def spezzata(nodi, tondo=(False, False), n=40):
    """Punti fitti del tracciato. tondo: il primo o l'ultimo nodo, se liscio, è un'estremità arrotondata (tangente verticale).

    Le pendenze sono quelle di PCHIP: la curva non supera mai i nodi e non cambia forma se un asse viene riscalato.
    """
    P = np.array([[q[0], q[1]] for q in nodi], float)
    d = np.diff(P, axis=0)
    dx = np.maximum(d[:, 0], 1e-9)
    p = d[:, 1] / dx
    m = len(P)
    pend = [None] * m                                                 # None = libera: il tratto parte verso il nodo vicino
    for i in range(1, m - 1):
        if nodi[i][2] == ANGOLO:
            continue
        if nodi[i - 1][3] == LINEA or nodi[i][3] == LINEA:            # una curva che segue una linea ne prende la direzione
            pend[i] = p[i - 1] if nodi[i - 1][3] == LINEA else p[i]
        elif p[i - 1] * p[i] <= 0:
            pend[i] = 0.0
        else:
            a, b = 2 * dx[i] + dx[i - 1], dx[i] + 2 * dx[i - 1]
            pend[i] = (a + b) / (a / p[i - 1] + b / p[i])
    out = [P[:1]]
    u = np.linspace(0, 1, n + 1)[1:, None]
    for k in range(m - 1):
        if nodi[k][3] == LINEA:
            out.append(P[k + 1:k + 2])
            continue
        t0 = k == 0 and tondo[0] and nodi[0][2] == LISCIO
        t1 = k == m - 2 and tondo[1] and nodi[-1][2] == LISCIO
        g = np.pi / 2 if t0 or t1 else 1.0                            # così un quarto d'ellisse viene quasi esatto
        a, b = pend[k], pend[k + 1]
        if a is None and b is None:
            a = b = p[k]
        elif a is None:
            a = 1.5 * p[k] - 0.5 * b
        elif b is None:
            b = 1.5 * p[k] - 0.5 * a
        T0 = np.array([0.0, g * d[k, 1]]) if t0 else g * dx[k] * np.array([1.0, a])
        T1 = np.array([0.0, g * d[k, 1]]) if t1 else g * dx[k] * np.array([1.0, b])
        h = 2 * u**3 - 3 * u**2 + 1, u**3 - 2 * u**2 + u, -2 * u**3 + 3 * u**2, u**3 - u**2
        out.append(h[0] * P[k] + h[1] * T0 + h[2] * P[k + 1] + h[3] * T1)
    Q = np.concatenate(out)
    Q[:, 0] = np.clip(np.maximum.accumulate(Q[:, 0]), P[0, 0], P[-1, 0])
    return Q


def valuta(nodi, x, tondo=(False, False)):
    Q = spezzata(nodi, tondo)
    return np.interp(x, Q[:, 0], Q[:, 1])


def ordina(nodi, passo=1e-3):
    """Nodi con x sempre crescenti di almeno `passo`."""
    N = sorted([list(q) for q in nodi], key=lambda q: q[0])
    for a, b in zip(N, N[1:]):
        b[0] = max(b[0], a[0] + passo)
    return N


def senza_curve(d):
    """Disegno senza tracciati: restano le immagini di sfondo."""
    return {k: v for k, v in d.items() if k not in ("ba", "bu")}


# ------------------------------------------------------------------ ala
# "ba" e "bu": bordi d'attacco e d'uscita; x = distanza dalla mezzeria / semiala, y = arretramento / corda di radice
TONDO_ALA = (False, True)


def ala_disegnata(p):
    return p.pianta == "Curva" and bool(p.pianta_dis.get("ba")) and bool(p.pianta_dis.get("bu"))


def spigoli(p):
    """Posizioni [mm] dove la pianta disegnata fa un angolo: lì la superficie liscia si interrompe."""
    if not ala_disegnata(p):
        return []
    return [q[0] * p.sezioni[-1].y for N in (p.pianta_dis["ba"], p.pianta_dis["bu"]) for i, q in enumerate(N[1:-1], 1) if q[2] == ANGOLO or LINEA in (q[3], N[i - 1][3])]


def bordi(p, x):
    """(bordo d'attacco, corda) in frazioni della corda di radice alle ascisse x (0-1)."""
    from .pianta import CORDA_MIN_PUNTA
    a, b = valuta(p.pianta_dis["ba"], x, TONDO_ALA), valuta(p.pianta_dis["bu"], x, TONDO_ALA)
    c = np.maximum(b - a, CORDA_MIN_PUNTA)
    return (a + b - c) / 2, c


def disegna_da_sezioni(p):
    """Tracciati che ricalcano l'ala attuale: trapezi con linee, ali a curva con curve."""
    s, b2 = p.sezioni, p.sezioni[-1].y
    if p.pianta == "Curva":
        from .pianta import geometria
        x = np.array([0, .25, .5, .72, .87, .955, .99, 1.0])
        c, a = geometria(p, x * b2)
        c, a = c / p.pianta_corda, a / p.pianta_corda
        f = lambda v: [[float(q), round(float(w), 5), LISCIO, CURVA] for q, w in zip(x, v)]
        return dict(ba=f(a), bu=f(a + c))
    cr = s[0].corda
    f = lambda g: [[q.y / b2, round(g(q) / cr, 5), ANGOLO, LINEA] for q in s]
    return dict(ba=f(lambda q: q.x_ba), bu=f(lambda q: q.x_ba + q.corda))


def applica_ala(p, ba, bu):
    """Scrive in p l'ala disegnata; i tracciati arrivano in mm. Le sezioni di progetto si spostano con l'apertura."""
    b2, x0 = max(ba[-1][0], bu[-1][0], 50.0), ba[0][1]
    cr = max(bu[0][1] - x0, 15.0)
    N = [ordina([[q[0] / b2, (q[1] - x0) / cr, q[2], q[3]] for q in v]) for v in (ba, bu)]
    for v in N:
        v[0][0], v[-1][0] = 0.0, 1.0
        for q in v:
            q[0], q[1] = round(float(q[0]), 6), round(float(q[1]), 6)
    k = b2 / p.sezioni[-1].y
    if abs(k - 1) > 1e-6:
        for s in p.sezioni:
            s.y = round(float(s.y * k), 2)
    p.pianta, p.pianta_corda = "Curva", round(float(cr), 2)
    p.pianta_dis = dict(p.pianta_dis, ba=N[0], bu=N[1])

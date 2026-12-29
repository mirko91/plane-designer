"""Esportazioni: profili .dat, centine e pianta in DXF, superfici STL, polare CSV."""
from __future__ import annotations

import csv
import struct
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import decimali, minuscola, pezzo, tr
from .asse import Asse
from .copertura import soletta
from .disegno import spigoli
from .fusoliera import PRESA, anelli, elica, larghezza, posizioni, prese, raggio, sagome, sezione
from .pianta import espandi, posizioni_lisce
from .prestazioni import Risultati, distanza_ali, distanza_coda, tratti_mobili
from .profili import carica, con_bordo


# ------------------------------------------------------------------ mesh
def anello(prof, corda, x, y, z, svergolo=0.0, su=(0, 1), n=40, t=None):
    """Contorno chiuso 3D [mm] di una sezione. su = direzione dello spessore nel piano (y, z). t = posizioni lungo la corda."""
    t = t if t is not None else (1 - np.cos(np.linspace(0, np.pi, n))) / 2
    c = prof.coordinate
    i = int(np.argmin(c[:, 0]))
    zs = np.interp(t, c[:i + 1][::-1, 0], c[:i + 1][::-1, 1])
    zi = np.interp(t, c[i:, 0], c[i:, 1])
    px, pz = np.concatenate([t[::-1], t[1:]]), np.concatenate([zs[::-1], zi[1:]])
    a = np.radians(svergolo)
    px, pz = (px - 0.25) * np.cos(a) + pz * np.sin(a) + 0.25, -(px - 0.25) * np.sin(a) + pz * np.cos(a)
    return np.stack([x + corda * px, y + corda * pz * su[0], z + corda * pz * su[1]], 1)


def solido(anelli):
    """Triangoli di un solido chiuso che passa per gli anelli (stesso numero di punti)."""
    A = np.array(anelli)
    m, n = A.shape[:2]
    t = []
    for i in range(m - 1):
        for j in range(n):
            k = (j + 1) % n
            t += [(A[i, j], A[i, k], A[i + 1, k]), (A[i, j], A[i + 1, k], A[i + 1, j])]
    for r, verso in ((A[0], 1), (A[-1], -1)):              # tappi a nastro tra dorso e ventre
        h = (n - 1) // 2
        q = [(r[h - i], r[h - i - 1], r[h + i + 1], r[h + i]) for i in range(h)]
        for a, b, c, d in q:
            t += [(a, b, c), (a, c, d)] if verso > 0 else [(a, c, b), (a, d, c)]
    T = np.array(t)
    area = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    T = T[area > 1e-9]
    if np.einsum("ij,ij->i", T[:, 0], np.cross(T[:, 1], T[:, 2])).sum() < 0:
        T = T[:, ::-1]
    return T


def stazioni(r: Risultati, n=None):
    """Sezioni dell'ala da esportare con profilo e quota z [mm]. Nelle ali a curva n dice circa quante sono, fitte dove il contorno gira, o a che distanze dalla mezzeria."""
    p, w = r.m.p, r.m.w
    if r.p0.pianta == "Curva" and n is not None:
        p = espandi(r.p0, n if isinstance(n, np.ndarray) else posizioni_lisce(r.p0, n, spigoli(r.p0)))
    s = p.sezioni
    return s, [con_bordo(carica(q.profilo, p.profili_personali), p.bordo_ala, q.corda) for q in s], np.interp([q.y for q in s], 1000 * w.y, 1000 * w.z)


def tratto_baionetta(p):
    """Dove passa la baionetta [mm dalla radice della semiala]: da entrambi i lati del giunto, senza superare la mezzeria. Negativo = dentro la fusoliera."""
    return max(p.bai_y - p.bai_l, -distanza_ali(p) / 2), p.bai_y + p.bai_l


def geometria_longherone(r: Risultati, n=30):
    """Dove stanno solette o tubo e baionetta della semiala destra [mm], per lo STEP e per l'anteprima.

    `st`: una riga per sezione con x e z dell'asse del profilo alla posizione del longherone, y, e le quote interne ai rivestimenti `su` e `giu`
    rispetto a z; tutte le y partono dalla radice della semiala, che sta a `y0` dalla mezzeria; `sp` = spessore di ogni soletta; `linea` = l'`Asse` in pianta, sempre dritto, e `fine` dove finisce. `pelle` = quanto stanno sotto la superficie, sopra e sotto. `tubi`: segmenti dritti (A, B), fin dove il profilo contiene il tubo. `bai`: estremi della baionetta.
    """
    p = r.m.p
    linea = Asse(r)
    st = []
    pelle = soletta(p)
    sez, prof, zz = stazioni(r, n)
    for i, s in enumerate(sez):
        c = prof[i].coordinate
        j = int(np.argmin(c[:, 0]))
        a = np.radians(s.svergolo)
        xp = 0.25 + (linea.frazione(s.y, s.corda, s.x_ba) - 0.25) / np.cos(a)      # sulla corda svergolata: in pianta resta sulla linea
        su, giu = np.interp(xp, c[:j + 1][::-1, 0], c[:j + 1][::-1, 1]) * s.corda, np.interp(xp, c[j:, 0], c[j:, 1]) * s.corda
        dz = -(xp - 0.25) * s.corda * np.sin(a)
        st.append((p.x_ala + s.x_ba + (0.25 + (xp - 0.25) * np.cos(a)) * s.corda, s.y, p.z_ala + zz[i] + dz, su - pelle[0], giu + pelle[1]))
    st = np.array(st, float)
    x, y, z, su, giu = st.T
    asse = np.column_stack([x, y, z + (su + giu) / 2])
    tubi = []
    if p.long_tipo == "Tubo":
        # Un tubo è dritto: va da una piega del diedro all'altra, fin dove il profilo lo contiene; se in mezzo uscirebbe, un pezzo per pannello
        curva = r.p0.pianta == "Curva"
        x_, y_, z_, su_, giu_, asse_ = x, y, z, su, giu, asse
        if abs(y - linea.fine).min() > 1e-6:                          # finisce tra due sezioni: lì serve un punto in più
            nuove = np.sort(np.append(y, linea.fine))
            x, z, su, giu = (np.interp(nuove, y, q) for q in (x, z, su, giu))
            asse, y = np.column_stack([np.interp(nuove, y, asse[:, j]) for j in range(3)]), nuove
        nodi = [k for k in range(len(y)) if y[k] <= linea.fine + 1e-6]
        fine = max((k for k in nodi if su[k] - giu[k] >= p.tubo_d), default=0) if curva else nodi[-1]
        q0 = r.p0.sezioni
        a_ = lambda v: sorted({min(k, fine) for k in nodi if any(abs(y[k] - w) < 1e-6 for w in v)})
        pannelli = a_([*(q.y for q in q0), linea.fine])
        pieghe = a_([0.0, *(q.y for e, q in zip(q0, q0[1:-1]) if abs(q.diedro - e.diedro) > 1e-6), min(q0[-1].y, linea.fine)])
        R = p.tubo_d / 2

        def entra(a, b):
            k = np.arange(a, b + 1)
            zc = np.interp(y[k], [y[a], y[b]], [asse[a, 2], asse[b, 2]]) - z[k]
            return bool((su[k] - zc >= R - 0.05).all() and (zc - giu[k] >= R - 0.05).all())
        for a, b in zip(pieghe, pieghe[1:]):
            tratto = [a, b] if entra(a, b) else [k for k in pannelli if a <= k <= b]
            tubi += [(len(tubi) + i, asse[u], asse[v]) for i, (u, v) in enumerate(zip(tratto, tratto[1:])) if min(su[u] - giu[u], su[v] - giu[v]) >= p.tubo_d]
        x, y, z, su, giu, asse = x_, y_, z_, su_, giu_, asse_
    # Baionetta: dritta, segue il diedro del pannello al giunto
    lungo = lambda v: asse[0] + (asse[1] - asse[0]) * v / y[1] if v < 0 else np.array([np.interp(v, y, asse[:, j]) for j in range(3)])
    bai = [lungo(v) for v in tratto_baionetta(p)]                     # dentro la fusoliera continua dritta
    return NS(y0=distanza_ali(p) / 2, x=x, y=y, z=z, su=su, giu=giu, sp=np.interp(y, [0, y[-1]], [p.long_sp_r, p.long_sp_e]), asse=asse, tubi=tubi, bai=bai, linea=linea, fine=linea.fine, pelle=pelle)


def gioco_baionetta(r: Risultati, G) -> float:
    """Spazio minimo [mm] tra la baionetta e ciò che la contiene: le due solette, oppure l'interno del tubo. Negativo = non entra."""
    p = r.m.p
    if p.long_tipo == "Tubo":
        return (min(p.tubo_di, p.tubo_d) - p.bai_d) / 2
    A, B = G.bai
    v = np.linspace(max(A[1], 0), min(B[1], G.y[-1]), 60)
    c = lambda q: np.interp(v, G.y, q)
    a = A[2] + (B[2] - A[2]) * (v - A[1]) / max(B[1] - A[1], 1e-9)
    return float(np.minimum(c(G.z + G.su - G.sp) - a, a - c(G.z + G.giu + G.sp)).min() - p.bai_d / 2)


class Posto:
    """Una sezione nello spazio: profilo, corda, bordo d'attacco (x, y, z) [mm], svergolo [gradi], direzione dello spessore `su` nel piano (y, z) e
    distanza `s` dalla radice lungo l'apertura."""

    def __init__(self, prof, corda, x, y, z, svergolo, su, s):
        self.prof, self.corda, self.x, self.y, self.z, self.svergolo, self.su, self.s = prof, float(corda), x, y, z, svergolo, su, float(s)

    def nello_spazio(self, x, z):
        """Punti 3D [mm] di coordinate del profilo (x, z) a corda unitaria: lo svergolo gira attorno al 25%."""
        a, c = np.radians(self.svergolo), self.corda
        u, v = (x - 0.25) * np.cos(a) + z * np.sin(a) + 0.25, -(x - 0.25) * np.sin(a) + z * np.cos(a)
        return np.stack([self.x + c * u, self.y + c * v * self.su[0], self.z + c * v * self.su[1]], 1)

    def anello(self, t=None):
        return anello(self.prof, self.corda, self.x, self.y, self.z, self.svergolo, self.su, t=t)


def posti_modello(r: Risultati, n=36, y=None) -> dict:
    """Sezioni di ogni superficie nello spazio, dalla radice all'estremità; x dal naso. `y` = distanze dalla mezzeria per le ali a curva, altrimenti n."""
    m, p, t = r.m, r.m.p, r.m.t
    sez, prof, zz = stazioni(r, n if y is None else y)
    # Alla radice la centina è verticale, dove il diedro cambia sta a metà tra i due pannelli: è un taglio obliquo, un po' più alto del profilo
    pan = np.arctan(np.diff(zz) / np.diff([s.y for s in sez]))
    inc = np.r_[0.0, (pan[1:] + pan[:-1]) / 2, pan[-1]]
    alto = 1 / np.cos(np.r_[pan, pan[-1]] - inc)
    parti, y0 = {}, distanza_ali(p) / 2
    for lato, sg in (("ala destra", 1), ("ala sinistra", -1)):
        parti[lato] = [Posto(q, s.corda, p.x_ala + s.x_ba, sg * (s.y + y0), p.z_ala + z, s.svergolo, (-sg * h * np.sin(a), h * np.cos(a)), s.y) for q, s, z, a, h in zip(prof, sez, zz, inc, alto)]
    for f in t.sup:
        q, y, z = f.q, 1000 * f.y, 1000 * f.z
        u = q.stazioni(n or 36)
        c, x = 1000 * q.corda(u), 1000 * (f.x_ca + q.ba(u))
        if f.ruolo == "v":
            parti[f.nome.lower()] = [Posto(m.profilo_coda(ci), ci, xi, y, z + 1000 * q.b * ui, 0, (1, 0), 1000 * q.b * ui) for ui, ci, xi in zip(u, c, x)]
            continue
        d, y0 = np.radians(f.diedro), distanza_coda(p, f) / 2
        # Il calettamento ruota tutto il piano attorno al 25% della CMA: le sezioni più arretrate scendono
        giu = (x + c / 4 - 1000 * f.x_ca) * np.sin(np.radians(r.calett))
        for lato, sg in (("destro", 1), ("sinistro", -1)):
            parti[f"{f.nome.lower()} {lato}"] = [Posto(m.profilo_coda(ci), ci, xi, sg * (y0 + si * np.cos(d) + gi * np.sin(d)), z + si * np.sin(d) - gi * np.cos(d), r.calett,
                                                       (-sg * np.sin(d), np.cos(d)), si) for si, ci, xi, gi in zip(500 * q.b * u, c, x, giu)]
    return parti


def anelli_modello(r: Risultati, n=36, corda=None) -> dict:
    """Tutte le parti del modello come liste di anelli [mm], x dal naso.

    corda = {"ala" | "h" | "v" | "vv": posizioni dei punti lungo la corda}, se non bastano quelle normali.
    """
    corda = corda or {}
    ruoli = {f.nome.lower(): f.ruolo for f in r.m.t.sup}
    ruolo = lambda nome: "ala" if nome.startswith("ala ") else ruoli.get(nome) or ruoli[nome.rsplit(" ", 1)[0]]
    return {nome: [s.anello(corda.get(ruolo(nome))) for s in S] for nome, S in posti_modello(r, n).items()}


def _fuori_fusoliera(p, A):
    """Porta sulla pelle della fusoliera i punti di A (stazioni, punti, 3) che stanno dentro. Restituisce il lato di uscita (y, z)."""
    t = np.clip(A[..., 0] / p.fus_lunghezza, 0, 1)
    a, b, zc, e = (np.reshape(v, A.shape[:2]) for v in sezione(p, t.ravel()))
    a, b = np.maximum(1000 * a, 1e-3), np.maximum(1000 * b, 1e-3)
    u, v = A[..., 1] / a, (A[..., 2] - 1000 * zc) / b
    lungo = (A[..., 0] >= 0) & (A[..., 0] <= p.fus_lunghezza)
    g = np.where(lungo, abs(u) ** e + abs(v) ** e - 1, 1.0)
    prima = np.zeros(A.shape[1], int)
    for j in range(A.shape[1]):
        k = np.where(g[:, j] < 0)[0]
        if len(k) and k[-1] < len(A) - 1:
            k = prima[j] = k[-1]
            A[:k + 1, j] = A[k, j] + (A[k + 1, j] - A[k, j]) * g[k, j] / (g[k, j] - g[k + 1, j])
    j = np.arange(A.shape[1])
    d = np.array([u[prima + 1, j].mean(), v[prima + 1, j].mean()])
    return d / (np.linalg.norm(d) or 1)


def maglie_modello(r: Risultati, n=36, passi=14, rada=False) -> list:
    """Ala e piani come facce [mm] divise lungo cerniere ed estremità delle parti mobili, per il disegno.

    Ogni voce ha nome, facce (k, 4, 3), mobile ("" se fissa, altrimenti il nome del comando) e tagli (k, 4): i lati delle facce,
    dal vertice i al successivo, che stanno sul contorno di una parte mobile. La parte dentro la fusoliera è tolta; `lato` è la
    direzione (y, z) in cui la superficie ne esce, `corda` la posizione delle facce lungo la corda (0-1), `apertura` quella lungo
    la semiala, `dorso` dice se stanno sopra. rada=True: poche facce, per le scene in movimento.
    """
    m, p, sup = r.m, r.m.p, r.m.t.sup
    nome_ala = lambda da: "flap" if abs(da - p.alettone_da / 100) > 1e-6 else "elevoni" if p.senza_coda else "alettoni"
    comandi = {"ala": (m.cerniere.h, [(nome_ala(a), a, b) for a, b in tratti_mobili(p)]),
               "v": (1 - p.dir_corda, [] if p.deriva_fissa else [("direzionale", 0.0, 1.0)]), "vv": (1 - p.eq_corda, [("equilibratore e direzionale", 0.0, 1.0)]),
               "h": (0.0 if p.tutto_mobile else 1 - p.eq_corda, [("stabilizzatore mobile" if p.tutto_mobile else "equilibratore", 0.0, 1.0)])}
    n1, n2 = (5, 2) if rada else (9, 5)
    lungo = lambda c: np.concatenate([c * (1 - np.cos(np.linspace(0, np.pi / 2, n1)[:-1])), np.linspace(c, 1, n2)]) if c > 0 else (1 - np.cos(np.linspace(0, np.pi, n1 + 4))) / 2
    corda = {k: lungo(c) for k, (c, _) in comandi.items()}
    sez = stazioni(r, n)[0]
    y = np.array([s.y for s in sez])
    parti = posti_modello(r, n)
    piani = [("ala", y / y[-1], y[-1], [k], distanza_ali(p)) for k in ("ala destra", "ala sinistra")]
    for f in sup:
        nome = f.nome.lower()
        piani.append((f.ruolo, f.q.stazioni(n), 1000 * f.q.b * (1 if f.ruolo == "v" else 0.5), [nome] if f.ruolo == "v" else [f"{nome} destro", f"{nome} sinistro"], distanza_coda(p, f)))
    out = []
    for ruolo, u, lungh, nomi, stacco in piani:
        c, tratti = comandi[ruolo]
        t = corda[ruolo]
        nt = len(t)
        # Gli anelli vanno dal bordo d'uscita sul dorso a quello sul ventre: j è il lato tra il punto j e il successivo
        x = np.concatenate([t[::-1], t[1:]])
        dietro = np.minimum(x, np.roll(x, -1)) >= c - 1e-9
        cern = np.isclose(x, c) & (c > 0)
        # All'attacco con la fusoliera stazioni fitte, per trovare bene dove la superficie ne esce
        attacco = np.linspace(0, min(0.8 * max(larghezza(p), p.fus_altezza) / lungh, 1), 4 if rada else 13)
        us = np.unique(np.round(np.concatenate([u, np.linspace(0, 1, passi + 1), [v for q in tratti for v in q[1:]], attacco]), 6))
        us = us[np.append(True, np.diff(us) > 1e-4)]
        i = np.clip(np.searchsorted(u, us, side="right") - 1, 0, len(u) - 2)
        w = ((us - u[i]) / (u[i + 1] - u[i]))[:, None, None]
        quote = None
        if ruolo == "ala":                                            # la cerniera è dritta: la sua quota di corda cambia, e si misura sulle sezioni disegnate, non su quelle del calcolo
            ba, cc = (np.interp(us, u, [getattr(s, k) for s in sez]) for k in ("x_ba", "corda"))
            quote = [lungo(float(v)) for v in np.clip((1000 * m.cerniere.x(us * m.w.semi) - ba) / cc, 0.4, 0.98)]
        if stacco:
            us = np.r_[us[:1], us]
        for nome in nomi:
            # Tra due sezioni la superficie è rigata a pari quota di corda: nessun errore
            if quote:
                A = np.array([(1 - q) * parti[nome][k].anello(v) + q * parti[nome][k + 1].anello(v) for k, q, v in zip(i, w, quote)])
            else:
                A = np.array([s.anello(t) for s in parti[nome]])
                A = (1 - w) * A[i] + w * A[i + 1]
            lato = _fuori_fusoliera(p, A)
            if stacco:                                                # la radice può restare fuori dalla fusoliera: si chiude con una facciata
                A = np.concatenate([(A[:1] + A[:1, ::-1]) / 2, A])
            B = np.roll(A, -1, axis=1)
            facce = np.stack([A[:-1], B[:-1], B[1:], A[1:]], 2)
            mobile = np.full(facce.shape[:2], "", dtype=object)
            tagli = np.zeros((*facce.shape[:2], 4), bool)
            for com, a, b in tratti:
                dentro = (us[:-1] > a - 1e-3) & (us[1:] < b + 1e-3)
                mobile[np.ix_(dentro, dietro)] = com
                tagli[np.ix_(dentro, np.roll(cern, -1), [1])] = True    # cerniera: vertici 1-2 oppure 3-0
                tagli[np.ix_(dentro, cern, [3])] = True
                for v in (a, b):
                    if 1e-3 < v < 1 - 1e-3:
                        tagli[np.ix_(np.isclose(us[:-1], v, atol=1e-3), dietro, [0])] = True
                        tagli[np.ix_(np.isclose(us[1:], v, atol=1e-3), dietro, [2])] = True
            xc = np.broadcast_to((x + np.roll(x, -1)) / 2, facce.shape[:2]).ravel()
            ap = np.broadcast_to(((us[1:] + us[:-1]) / 2)[:, None], facce.shape[:2]).ravel()
            dorso = np.broadcast_to(np.arange(len(x)) < nt - 1, facce.shape[:2]).ravel()
            out.append(NS(nome=nome, corda=xc, dorso=dorso, apertura=ap, facce=facce.reshape(-1, 4, 3), mobile=mobile.ravel(), tagli=tagli.reshape(-1, 4), lato=lato))
    return out


def anelli_fusoliera(p, ns=34, n=32):
    """Sezioni [mm] dal naso alla coda, più fitte sul naso."""
    t = posizioni(ns, 0.012 ** 1.6)
    A = 1000 * anelli(p, t, n)
    return list(np.concatenate([np.broadcast_to(t[:, None, None] * p.fus_lunghezza, (len(t), n, 1)), A], 2))


def maglia_elica(p, rho=1.225, rada=False):
    """Ogiva, piastra del muso ed elica bipala come facce (k, 4, 3) [mm], solo per il disegno; None senza motore."""
    e = elica(p, rho)
    if e is None:
        return None
    n = 12 if rada else 32
    y0, z0 = anelli(p, [e.t], n)[0].T
    muso = np.stack([np.full(n, e.x), y0, z0], 1)
    # Il giro dell'ogiva segue gli angoli del contorno, così la piastra non si attorciglia
    ang = np.arctan2(z0 - float(sezione(p, e.t)[2]), y0)
    s = np.linspace(0, 1, 5 if rada else 11)
    giri = [np.stack([np.full(n, e.x + e.verso * e.L * v), e.R * f * np.cos(ang), e.z + e.R * f * np.sin(ang)], 1) for v, f in zip(s, np.sqrt(1 - s ** 1.8))]
    A = np.array([muso, *giri])
    B = np.roll(A, -1, axis=1)
    F = np.stack([A[:-1], B[:-1], B[1:], A[1:]], 2)
    # Pale svergolate secondo il passo, inclinate di 30° perché si vedano da ogni lato
    u = np.linspace(0.8 * e.R / (e.D / 2), 1, 5 if rada else 15)
    r = u * e.D / 2
    corda = e.D * np.interp(u, [0, 0.2, 0.45, 0.75, 0.93, 1], [0.05, 0.06, 0.095, 0.08, 0.05, 0.018])
    beta = np.arctan2(e.passo, 2 * np.pi * r)
    pale = []
    for g in (np.radians(30), np.radians(210)):
        asse, giro = np.array([0, np.cos(g), np.sin(g)]), np.array([0, -np.sin(g), np.cos(g)])
        mezzo = 0.5 * corda[:, None] * (np.cos(beta)[:, None] * giro + np.sin(beta)[:, None] * np.array([1.0, 0, 0]))
        c = np.array([e.x_pale, 0, e.z]) + r[:, None] * asse
        P, Q = c - mezzo, c + mezzo
        pale.append(np.stack([P[:-1], Q[:-1], Q[1:], P[1:]], 1))
    return NS(piastra=1000 * F[0], ogiva=1000 * F[1:].reshape(-1, 4, 3), pale=1000 * np.concatenate(pale), elica=e)


def maglia_jet(p, rada=False):
    """Prese d'aria e ugello di un jet con ventola come facce (k, 4, 3) [mm], normali in fuori, solo per il disegno; None senza ventola.

    `pelle` sono le carenature, `buio` le aperture; `lato` dice da che parte della fusoliera escono."""
    if not p.ventola:
        return None
    q, L = prese(p), p.fus_lunghezza / 1000
    n, k = (5, 6) if rada else (12, 16)
    u, s = np.linspace(0, 1, n), np.linspace(-1, 1, k + 1)
    x = q.x + q.L * u
    su = q.sporge * (1 - u * u * (3 - 2 * u))[:, None] * (1 - s**4) + 2e-4      # rientra dolcemente nella fusoliera
    pelle, buio, lp, lb = [], [], [], []
    for y in (1, -1):
        c, f = np.cos(PRESA * s), np.sin(PRESA * s)
        R, z = raggio(p, (x / L)[:, None], c, f)
        P = lambda r: 1000 * np.stack([np.broadcast_to(x[:, None], r.shape), y * r * c, z + r * f], 2)
        G, S = P(R + su), P(R)[0]
        F = np.stack([G[:-1, :-1], G[1:, :-1], G[1:, 1:], G[:-1, 1:]], 2).reshape(-1, 4, 3)
        B = np.stack([S[:-1], G[0, :-1], G[0, 1:], S[1:]], 1)
        pelle.append(F if y > 0 else F[:, ::-1])
        buio.append(B[:, ::-1] if y > 0 else B)
        lp.append(np.tile([0.0, y, 0.0], (len(F), 1)))
        lb.append(np.tile([-0.3, y, 0.0], (len(B), 1)))
    # Ugello: il condotto rientra fino alla ventola, che si vede in fondo, con il cono al centro
    m = 12 if rada else 28
    y0, z0 = anelli(p, [1.0], m)[0].T
    zc = float(sezione(p, 1.0)[2])
    giro = lambda dx, r: 1000 * np.stack([np.full(m, L + dx), r * y0, zc + r * (z0 - zc)], 1)
    d = p.fus_trave / 1000
    for a, b in ((giro(0, 1.0), giro(-0.5 * d, 0.90)), (giro(-0.5 * d, 0.90), giro(-0.5 * d, 0.45)), (giro(-0.5 * d, 0.45), giro(-0.05 * d, 0.02))):
        F = np.stack([a, np.roll(a, -1, 0), np.roll(b, -1, 0), b], 1)
        N, C = np.cross(F[:, 2] - F[:, 0], F[:, 3] - F[:, 1]), F.mean(1) - 1000 * np.array([L + d, 0, zc])
        buio.append(F if (N * C).sum() < 0 else F[:, ::-1])            # si guarda da dietro
        lb.append(np.tile([1.0, 0.0, 0.0], (m, 1)))
    return NS(pelle=np.concatenate(pelle), buio=np.concatenate(buio), lato_pelle=np.concatenate(lp), lato_buio=np.concatenate(lb))


def solido_fusoliera(p):
    """Triangoli della fusoliera, chiusa con ventagli alle due estremità."""
    A = np.array(anelli_fusoliera(p, 60, 48))
    B = np.roll(A, -1, axis=1)
    lati = np.concatenate([np.stack([A[:-1], B[:-1], B[1:]], 2).reshape(-1, 3, 3), np.stack([A[:-1], B[1:], A[1:]], 2).reshape(-1, 3, 3)])
    tappi = [np.stack([np.broadcast_to(r.mean(0), r.shape)] + (([q, r]) if k else ([r, q])), 1) for k, (r, q) in enumerate(((A[0], B[0]), (A[-1], B[-1])))]
    T = np.concatenate([lati] + [t[:, ::-1] for t in tappi])
    return T if np.einsum("ij,ij->i", T[:, 0], np.cross(T[:, 1], T[:, 2])).sum() > 0 else T[:, ::-1]


def scrivi_stl(percorso, tri):
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n = n / np.linalg.norm(n, axis=1, keepdims=True)
    rec = np.zeros(len(tri), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n, tri
    Path(percorso).write_bytes(b"Plane Designer".ljust(80, b" ") + struct.pack("<I", len(tri)) + rec.tobytes())


def esporta_stl(r, cartella):
    """Un file per semiala e per ogni piano: solidi pieni da svuotare o affettare nello slicer."""
    out = []
    for nome, an in anelli_modello(r).items():
        f = Path(cartella) / f"{pezzo(nome).replace(' ', '_')}.stl"
        scrivi_stl(f, solido(an))
        out.append(f)
    out.append(Path(cartella) / f"{minuscola(tr('fusoliera'))}.stl")
    scrivi_stl(out[-1], solido_fusoliera(r.m.p))
    return out


# ------------------------------------------------------------------ DXF
class Dxf:
    def __init__(self):
        self.r = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]

    def linea(self, punti, strato="0", chiusa=False, colore=None):
        self.r += ["0", "POLYLINE", "8", strato, *(["62", str(colore)] if colore else []), "66", "1", "10", "0", "20", "0", "30", "0", "70", "1" if chiusa else "0"]
        for x, y in punti:
            self.r += ["0", "VERTEX", "8", strato, "10", f"{x:.4f}", "20", f"{y:.4f}", "30", "0"]
        self.r += ["0", "SEQEND", "8", strato]

    def testo(self, x, y, s, h=5):
        s = s.encode("ascii", "replace").decode()
        self.r += ["0", "TEXT", "8", "TESTO", "10", f"{x:.3f}", "20", f"{y:.3f}", "30", "0", "40", str(h), "1", s]

    def salva(self, f):
        Path(f).write_text("\n".join(self.r + ["0", "ENDSEC", "0", "EOF", ""]), encoding="utf-8")


def contorno_tra(s, profili, i, q, n=40):
    """Contorno [mm] tra le sezioni i e i + 1, alla frazione q. Si interpola in mm: la superficie è rigata e il bordo d'uscita resta costante."""
    A, B = (anello(profili[j], s[j].corda, 0, 0, 0, n=n)[:, [0, 2]] for j in (i, i + 1))
    return (1 - q) * A + q * B


def centina(s, profili, y):
    """Coordinate [mm] e corda della centina alla distanza y [mm] dalla mezzeria."""
    i = int(np.clip(np.searchsorted([q.y for q in s], y, side="right") - 1, 0, len(s) - 2))
    q = (y - s[i].y) / (s[i + 1].y - s[i].y)
    c = (1 - q) * s[i].corda + q * s[i + 1].corda
    return contorno_tra(s, profili, i, q), c


def esporta_dxf_centine(r, percorso, passo=60.0):
    """Centine in scala 1:1 (mm), incolonnate, a passo costante più quelle alle sezioni di progetto."""
    d = Dxf()
    sez, prof, _ = stazioni(r, 80)
    b2 = sez[-1].y
    ys = np.unique(np.round(np.concatenate([np.arange(0, b2, passo), [s.y for s in r.p0.sezioni]]), 1))
    y0 = 0.0
    for k, y in enumerate(ys):
        P, c = centina(sez, prof, y)
        alt = np.ptp(P[:, 1])
        d.linea(P + [0, y0 - P[:, 1].min()], tr("CENTINE"), True)
        d.testo(c + 8, y0 + alt / 3, tr("C{}  y={}  corda={}", k + 1, format(y, ".0f"), format(c, ".1f")))
        y0 += alt + 8
    d.salva(percorso)
    return len(ys)


def esporta_dxf_pianta(r, percorso):
    """Pianta 1:1: contorni, cerniere, baricentro e punto neutro (y a destra, naso in alto)."""
    p, w, t, d = r.m.p, r.m.w, r.m.t, Dxf()
    pt = lambda x, y: (y, -x)
    s, y0 = stazioni(r, 120)[0], distanza_ali(p) / 2
    for sg in (1, -1):
        ba = [pt(p.x_ala + q.x_ba, sg * (q.y + y0)) for q in s]
        bu = [pt(p.x_ala + q.x_ba + q.corda, sg * (q.y + y0)) for q in s]
        d.linea(ba + bu[::-1], tr("ALA"), True)
        for a, b in tratti_mobili(p):                                  # cerniera e i due tagli che chiudono la parte mobile
            y = np.linspace(a, b, 80) * s[-1].y
            x, c = (np.interp(y, [q.y for q in s], [getattr(q, k) for q in s]) for k in ("x_ba", "corda"))
            x, y = p.x_ala + np.concatenate([[x[0] + c[0]], 1000 * r.m.cerniere.x(y / 1000), [x[-1] + c[-1]]]), np.concatenate([y[:1], y, y[-1:]])
            d.linea([pt(*v) for v in zip(x, sg * (y + y0))], tr("CERNIERE"))
        for f in t.sup:
            if f.ruolo == "v":
                continue
            u = f.q.stazioni(60)
            c, x, y = 1000 * f.q.corda(u), 1000 * (f.x_ca + f.q.ba(u)), sg * (distanza_coda(p, f) / 2 + 500 * f.q.b * u * np.cos(np.radians(f.diedro)))
            P = [*zip(x, y), *zip((x + c)[::-1], y[::-1])]
            d.linea([pt(*v) for v in P], tr("CODA"), True)
    tt = np.linspace(0, 1, 60)
    a = sagome(p, tt)[0]
    d.linea([pt(q * p.fus_lunghezza, 1000 * v) for q, v in zip(tt, a)] + [pt(q * p.fus_lunghezza, -1000 * v) for q, v in zip(tt[::-1], a[::-1])], tr("FUSOLIERA"), True)
    for nome, xx in (("CG", r.m.cg), (tr("PN"), w.xba + r.m.hn * w.cma)):
        X = p.x_ala + 1000 * xx
        d.linea([pt(X, -25), pt(X, 25)], tr("BILANCIAMENTO"))
        d.testo(30, -X, nome)
    d.salva(percorso)


def esporta_csv(r, percorso):
    with open(percorso, "w", newline="") as f:
        s = csv.writer(f, delimiter=";")
        s.writerow([tr(t) for t in ("fase", "flap_gradi", "V_m_s", "CL", "CD", "CD_indotta", "CD_ala", "CD_coda", "CD_fusoliera", "CD_extra",
                    "efficienza", "caduta_m_s", "alfa_gradi", "elevatore_gradi", "stallo")])
        for nome, q in r.fasi.items():
            for i in range(len(q.V)):
                s.writerow([tr(nome), q.flap] + [decimali(f"{getattr(q, k)[i]:.5g}") for k in
                           ("V", "CL", "CD", "CDi", "CDala", "CDcoda", "CDfus", "CDextra", "LD", "caduta", "alfa", "eq")] + [tr("sì") if q.margine[i] <= 0 else tr("no")])

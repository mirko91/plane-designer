"""Parti mobili di ala e coda: dove sta la cerniera, che sezione hanno, quanto possono girare prima di toccare la parte fissa.

La cerniera sta sul dorso. Sotto, il fronte della parte mobile è smussato (`servi.smusso`) e davanti resta il gioco.
Le stesse regole valgono per le superfici separate dello STEP.
"""
from __future__ import annotations

import copy
from types import SimpleNamespace as NS

import numpy as np

from .esporta import anelli_modello, stazioni
from .prestazioni import Risultati, tratti_mobili, tratto_alettoni, tratto_freni
from .servi import PREDEFINITI, parte_ala, parte_coda, smusso

K = 40                                                                # punti per lato di una sezione
FERMO = 70.0                                                          # oltre non si cerca [gradi]


class Superficie:
    """Sezioni lungo l'apertura s [mm]: anelli dal bordo d'uscita sul dorso a quello sul ventre. Tra due anelli la superficie è dritta."""

    def __init__(self, nome, s, anelli, ruolo, cern, linea=None):
        self.linea = linea                                             # x [mm] della cerniera alla distanza s; senza, sta a `cern` della corda
        self.nome, self.s, self.A, self.ruolo, self.cern = nome, np.asarray(s, float), np.asarray(anelli, float), ruolo, cern
        self.b = float(self.s[-1])

    def anello(self, s):
        i = int(np.clip(np.searchsorted(self.s, s, side="right") - 1, 0, len(self.s) - 2))
        q = float(np.clip((s - self.s[i]) / (self.s[i + 1] - self.s[i]), 0, 1))
        return (1 - q) * self.A[i] + q * self.A[i + 1]

    def piano(self, s):
        """(origine, assi) del piano della sezione: il primo lungo la corda, il secondo lungo lo spessore."""
        A = self.anello(s)
        n = len(A) // 2
        d = A[:n + 1, 1:] - A[::-1][:n + 1, 1:]                       # dal ventre al dorso, a pari posizione lungo la corda
        d = d[int(np.argmax((d**2).sum(1)))]
        d = d / np.linalg.norm(d)
        return np.array([0.0, *A[n, 1:]]), np.array([1.0, 0, 0]), np.array([0, *d])

    def sagoma(self, s):
        """(x, dorso, ventre) nel piano della sezione; x dal naso del modello."""
        A, (o, e1, e2) = self.anello(s), self.piano(s)
        u, v = (A - o) @ e1, (A - o) @ e2
        n = len(A) // 2
        x = u[n] + ((u[0] + u[-1]) / 2 - u[n]) * (1 - np.cos(np.linspace(0, np.pi, K))) / 2
        return x, np.interp(x, np.maximum.accumulate(u[:n + 1][::-1]), v[:n + 1][::-1]), np.interp(x, np.maximum.accumulate(u[n:]), v[n:])

    def naso(self, s):
        A = self.anello(s)
        return float(A[len(A) // 2, 0])

    def corda(self, s):
        A = self.anello(s)
        return float((A[0, 0] + A[-1, 0]) / 2 - A[len(A) // 2, 0])

    def quote(self, s, u):
        """(dorso, ventre) alla distanza u dal naso del modello, nel piano della sezione."""
        x, su, giu = self.sagoma(s)
        return np.interp(u, x, su), np.interp(u, x, giu)

    def verso(self, s):
        """Direzione lungo l'apertura, perpendicolare alla sezione."""
        _, e1, e2 = self.piano(s)
        e3, d = np.cross(e1, e2), self.anello(self.s[-1]).mean(0) - self.anello(self.s[0]).mean(0)
        return e3 if e3 @ d > 0 else -e3

    def alza(self, s, P):
        o, e1, e2 = self.piano(s)
        return o + P[:, :1] * e1 + P[:, 1:] * e2

    def x_cerniera(self, s):
        """Distanza [mm] della cerniera dal naso del modello."""
        return float(self.linea(s)) if self.linea else self.naso(s) + self.cern * self.corda(s)

    def cerniera(self, s):
        """Punto sul dorso dove passa la cerniera, nello spazio [mm]."""
        u = self.x_cerniera(s)
        return self.alza(s, np.array([[u, self.quote(s, u)[0]]]))[0]


def superficie_ala(r: Risultati, n=36) -> Superficie:
    return Superficie("ala", [q.y for q in stazioni(r, n)[0]], anelli_modello(r, n)["ala destra"], "ala", r.m.cerniere.h,
                      lambda s: r.m.p.x_ala + 1000 * r.m.cerniere.x(s / 1000))


def superficie_coda(r: Risultati, f, anelli=None, n=20) -> Superficie:
    """Un piano di coda (voce di `m.t.sup`), lato destro se ne ha due."""
    p, v, nome = r.m.p, f.ruolo == "v", f.nome.lower()
    A = anelli if anelli is not None else anelli_modello(r, n)[nome if v else f"{nome} destro"]
    return Superficie(nome, 1000 * f.q.b * (1 if v else 0.5) * f.q.stazioni(n), A, f.ruolo, 1 - (p.dir_corda if v else p.eq_corda))


def _smusso(r, q, nome, a, b):
    """Il più piccolo degli smussi possibili tra a e b: dove la corda è corta non può superare metà della parte mobile."""
    su = [(float(np.subtract(*q.quote(s, q.x_cerniera(s)))), q.naso(s) + q.corda(s) - q.x_cerniera(s)) for s in np.linspace(a, b, 7)]
    return min(smusso(r.m.p, nome, h, c) for h, c in su)


def corsa(p, nome) -> float:
    """Corsa massima [gradi] di una parte mobile, come nella scheda Servi."""
    if nome in ("Alettone", "Elevone") and nome not in p.servi_leve:
        return float(p.alettone_gradi)
    return float(p.servi_leve.get(nome, PREDEFINITI[nome])[0])


def parti_mobili(r: Risultati) -> list:
    """Parti mobili del lato destro e della deriva: nome (come nella scheda Servi), q = Superficie, a e b [mm] lungo l'apertura, smusso e corsa [gradi],
    `scarto` = quanto la cerniera si scosta da una retta [mm], `piega` = dove [mm]."""
    p, t, out = r.m.p, r.m.t, []

    def voce(nome, q, a, b):
        s = np.linspace(a, b, 41)
        P = np.array([q.cerniera(v) for v in s])
        d = P - P.mean(0)
        u = np.linalg.svd(d, full_matrices=False)[2][0]               # la retta che passa più vicina a tutta la cerniera
        d = np.linalg.norm(d - np.outer(d @ u, u), axis=1)
        out.append(NS(nome=nome, q=q, a=a, b=b, smusso=_smusso(r, q, nome, a, b), corsa=corsa(p, nome), scarto=float(d.max()), piega=float(s[int(d.argmax())])))
    ala = superficie_ala(r)
    for a, b in tratti_mobili(p):
        voce(parte_ala(p, a), ala, a * ala.b, b * ala.b)
    visti = set()
    for f in t.sup:
        if f.ruolo in visti or (p.deriva_fissa if f.ruolo == "v" else p.tutto_mobile):      # due derive uguali; il piano tutto mobile gira su un perno
            continue
        visti.add(f.ruolo)
        q = superficie_coda(r, f)
        voce(parte_coda(f.ruolo, t.tipo), q, 0.0, q.b)
    return out


LAMA = 2.0                                                            # spessore disegnato della lama degli aerofreni [mm]


def aerofreno(r: Risultati):
    """L'aerofreno destro come le voci di `parti_mobili`, più `x0(s)` = dove sta la cerniera [mm] e la larghezza della lama; None se non c'è."""
    p, t = r.m.p, tratto_freni(r.m.p)
    if not t:
        return None
    q = superficie_ala(r)
    a, b = t[0] * q.b, t[1] * q.b
    x = [q.naso(s) + p.freni_pos / 100 * q.corda(s) for s in (a, b)]
    return NS(nome="Aerofreno", q=q, a=a, b=b, corsa=float(p.freni_gradi), larga=float(p.freni_corda), x0=lambda s: float(np.interp(s, (a, b), x)))


def lama(r: Risultati, n=12, k=3, alza=0.4):
    """Lama destra chiusa, appoggiata sul dorso [mm]: punti (n + 1, k + 1, 3) da radice a punta e dalla cerniera indietro, distanza di ognuno
    dalla cerniera e normale del dorso per ogni sezione. `alza`: quanto sta sopra la pelle, per il disegno. None senza aerofreni."""
    m = aerofreno(r)
    if m is None:
        return None
    P, N = [], []
    d = np.linspace(0, m.larga, k + 1)
    for s in np.linspace(m.a, m.b, n + 1):
        u = m.x0(s) + d
        P.append(m.q.alza(s, np.stack([u, m.q.quote(s, u)[0] + alza], 1)))
        N.append(m.q.piano(s)[2])
    return np.array(P), d, np.array(N)


def sezione_freno(m, s) -> NS:
    """Sezione alla distanza s [mm] con la lama nel suo incavo, come `sezione`; `vista` = centro e altezza dell'ingrandimento."""
    q = m.q
    x, su, giu = q.sagoma(s)
    h, f = m.x0(s), m.x0(s) + m.larga
    X = np.linspace(h, f, 12)
    dorso, ventre = q.quote(s, X)
    t = min(LAMA, 0.4 * float((dorso - ventre).min()))
    sopra, sotto = np.stack([X, dorso], 1), np.stack([X, dorso - t], 1)
    davanti, dietro = x < h - 1e-6, x > f + 1e-6
    pelle = lambda k, z: np.stack([x[k], z[k]], 1)
    fissa = np.concatenate([sopra[:1], pelle(davanti, su)[::-1], np.stack([x, giu], 1)[1:], pelle(dietro, su)[::-1], sopra[-1:], sotto[::-1]])
    return NS(fissa=fissa, mobile=np.concatenate([sopra, sotto[::-1]]), perno=sopra[0], s=s, corda=q.corda(s), x0=q.naso(s),
              vista=((h + 0.35 * m.larga, sopra[0, 1] + 0.25 * m.larga), 1.7 * m.larga))


def sezione(m, s, gioco=0.5, smussi=True) -> NS:
    """Sezione alla distanza s [mm]: contorni della parte fissa e di quella mobile a comando neutro, nel piano della sezione, e il punto di cerniera."""
    q = m.q
    x, su, giu = q.sagoma(s)
    h = q.x_cerniera(s)
    zs, zg = q.quote(s, h)
    t = np.tan(np.radians(m.smusso)) if smussi else 0.0
    k = x < h - 1e-6
    fissa = np.concatenate([[(h, zs)], np.stack([x[k], su[k]], 1)[::-1], np.stack([x[k], giu[k]], 1)[1:], [(h, zg)]])
    # Il fronte scende inclinato dal gioco, sul dorso, fino a dove incontra il ventre
    a = h + min(gioco, 0.45 * (x[-1] - h))
    za = float(np.interp(a, x, su))
    X = np.linspace(a, x[-1], 200)
    sotto = X[int(np.argmax(np.interp(X, x, giu) >= za - (X - a) / max(t, 1e-6)))] if t > 1e-6 else a
    zb = float(np.interp(sotto, x, giu))
    i, j = x > a + 1e-6, x > sotto + 1e-6
    mobile = np.concatenate([[(a, za)], np.stack([x[i], su[i]], 1), np.stack([x[j], giu[j]], 1)[::-1], [(sotto, zb)]])
    return NS(fissa=fissa, mobile=mobile, perno=np.array([h, zs]), s=s, corda=q.corda(s), x0=q.naso(s))


def gira(P, perno, gradi):
    """Punti girati attorno alla cerniera; gradi positivi = parte mobile in giù."""
    a = np.radians(gradi)
    u, v = (np.asarray(P, float) - perno).T
    return perno + np.stack([u * np.cos(a) + v * np.sin(a), v * np.cos(a) - u * np.sin(a)], 1)


def tocca(z, gradi) -> float:
    """Area [mm²] in cui la parte mobile, girata, entra in quella fissa: zero se è libera."""
    from shapely.geometry import Polygon
    return Polygon(z.fissa).buffer(0).intersection(Polygon(gira(z.mobile, z.perno, gradi)).buffer(0)).area


def libera(z) -> float:
    """Quanti gradi può scendere la parte mobile prima di toccare quella fissa (al massimo FERMO)."""
    soglia = 1e-3 * z.corda
    lo, hi = 0.0, FERMO
    if tocca(z, hi) <= soglia:
        return hi
    while hi - lo > 0.1:
        c = (lo + hi) / 2
        lo, hi = (c, hi) if tocca(z, c) <= soglia else (lo, c)
    return lo


def controllo(r, gioco=0.5, smussi=True, M=None) -> list:
    """Per ogni parte mobile: quanto deve poter scendere con tutti i comandi, quanto scende davvero prima di toccare, e se la cerniera è dritta."""
    out = []
    for m in M or parti_mobili(r):
        Z = [sezione(m, s, gioco, smussi) for s in np.linspace(m.a, m.b, 7)[1:-1]]
        serve = smusso(r.m.p, m.nome) - 4                             # comandi sommati, come nel calcolo dello smusso
        out.append(NS(parte=m, serve=serve, libera=min(libera(z) for z in Z), dritta=m.scarto <= max(1.5, 0.002 * (m.b - m.a))))
    return out


def striscia_di(a, m) -> int:
    """Striscia di `volo.Aereo` a metà della parte mobile: da lì si legge quanto è girata."""
    c = m.q.cerniera((m.a + m.b) / 2)
    d = np.linalg.norm(1000 * a.pos - c, axis=1) + 1e6 * (a.cern == 0)
    if m.q.ruolo == "ala":
        s = a.strisce_di(np.where(a.ala)[0], m.nome)
        return int(s[d[s].argmin()])
    return int(d.argmin())


def rollio_pieno(r, a=None) -> float:
    """Rollio [gradi/s] ad alettoni tutti da una parte, a `r.extra["V_rollio"]`: quello che si mostra. `r.extra["rollio"]` è la stima veloce degli
    ottimizzatori, senza la resa della parte mobile, e viene più alto. a: il modello a strisce, se c'è già. Il valore resta in `r`."""
    if getattr(r, "rollio_pieno", None) is None:
        if tratto_alettoni(r.m.p) is None:
            r.rollio_pieno = 0.0
        else:
            from .volo import Aereo
            a = copy.copy(a or getattr(r, "aereo", None)) or Aereo(r)
            r.rollio_pieno = abs(effetto(a, r.extra["V_rollio"], alettoni=r.m.p.alettone_gradi).rollio)
    return r.rollio_pieno


def effetto(a, V, alettoni=0.0, equilibratore=0.0, direzionale=0.0, flap=0.0, freni=0.0) -> NS:
    """Che cosa fanno i comandi [gradi] a velocità V [m/s] partendo dal volo equilibrato: velocità di rollio a regime [gradi/s], accelerazioni
    iniziali in beccheggio e imbardata [gradi/s²], fattore di carico e coefficienti."""
    alfa, eq, prima = a.planata(V)
    st = a.statico(V, alfa, 0.0, alettoni, eq + equilibratore, direzionale, flap, freni=freni / max(a.p.freni_gradi, 1.0))
    qSb = 0.5 * a.rho * V * V * a.S * a.b
    rollio = 0.0
    if alettoni:
        d = a.deflessioni(*np.radians([alettoni, eq + equilibratore, direzionale, flap]))
        W = V * np.array([np.cos(np.radians(alfa)), 0, np.sin(np.radians(alfa))])
        giro = np.sign(alettoni) * 0.05 * 2 * V / a.b
        a.reset()
        w = np.array([-giro, 0.0, 0.0])
        M = a.forze(a.passo(W, w, d, giri=300), w)[1]
        l0, l1 = st.Cl, -M[0] / qSb
        rollio = float(np.degrees(l0 / (l0 - l1) * giro)) * 0.75 if (l0 - l1) * giro > 0 else 0.0      # stessa efficacia degli alettoni del resto dell'app
    a.reset()
    I = np.diag(a.I)
    return NS(alfa=alfa, eq=eq, rollio=rollio, becca=float(np.degrees((st.M[1] - prima.M[1]) / I[1])), imbarda=float(np.degrees(-(st.M[2] - prima.M[2]) / I[2])),
              n=st.L / (a.massa * 9.80665), dCL=st.CL - prima.CL, dCD=st.CD - prima.CD, st=st)

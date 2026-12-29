"""Scansione dello stallo e campo di moto per la galleria del vento virtuale."""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from ..lingua import decimali, tr
from .avanzamento import nessuno
from .prestazioni import G0
from .volo import Aereo, apertura_distacco

EQUILIBRATORE = ["In equilibrio", "Neutro", "Tutto a cabrare", "Tutto a picchiare"]


# ------------------------------------------------------------------ stallo
def scansione(aereo: Aereo, flap=0.0, comando=EQUILIBRATORE[0], alfe=None, avanza=nessuno) -> NS:
    """Assetti a incidenza crescente, ognuno alla velocità di volo livellato, e primo punto che stalla su ogni superficie."""
    a, m = aereo, aereo.m
    alfe = np.arange(-4.0, 24.1, 1.0) if alfe is None else np.asarray(alfe, float)
    W, corsa = a.massa * G0, float(np.degrees(a.corse()[1]))
    su = 1.0 if a.p.config == "Canard" else -1.0                     # verso dell'elevatore che cabra
    fisso = {EQUILIBRATORE[1]: 0.0, EQUILIBRATORE[2]: su * corsa, EQUILIBRATORE[3]: -su * corsa}
    Vmin, Vmax = 0.8 * a.r.Vs, 3.0 * a.r.Vs
    V, stati, eq = Vmax, [], None
    for i, al in enumerate(alfe):
        avanza(i / len(alfe), tr("Prova di stallo"))
        for _ in range(3):
            st, eq = (a.statico(V, al, equilibratore=fisso[comando], flap=flap), fisso[comando]) if comando in fisso else a.equilibrio(V, al, flap, vicino=eq)
            nuova = float(np.clip(np.sqrt(2 * W / (a.rho * a.S * max(st.CL, 1e-3))), Vmin, Vmax))
            if abs(nuova - V) < 0.05:
                break
            V = nuova
        st.eq, st.distacco_x = eq, apertura_distacco(st)
        st.livellato = Vmin < V < Vmax
        stati.append(st)
    utili = np.ones(a.ns, bool)
    utili[m.s_ala] = m.utili
    if m.s_orizz is not None:
        utili[m.s_orizz] = m.utili_orizz
    CL = np.array([s.CL for s in stati])
    sup = []
    for nome, ids, lungo in superfici(a):
        ids = ids[utili[ids]]
        car = np.array([s.carico[ids] for s in stati])
        # Si parte dall'incidenza a cui la superficie è meno caricata: a sinistra c'è lo stallo rovescio
        i0 = int(np.argmin(car.max(1)))
        primo = None
        k = np.where(car[i0:].max(1) >= 1)[0]
        if len(k) and i0 + k[0] > 0:
            i = i0 + int(k[0])
            j = int(np.argmax(car[i]))
            c0, c1 = car[i - 1].max(), car[i].max()
            f = float(np.clip((1 - c0) / max(c1 - c0, 1e-9), 0, 1)) if i > i0 else 1.0
            mix = lambda u, v: float(u + f * (v - u))
            s0, s1 = stati[i - 1], stati[i]
            primo = NS(i=i, striscia=int(ids[j]), alfa=mix(alfe[i - 1], alfe[i]), V=mix(s0.V_ms, s1.V_ms), CL=mix(s0.CL, s1.CL), eta=float(lungo[ids[j]]), eq=mix(s0.eq, s1.eq))
        sup.append(NS(nome=nome, ids=ids, eta=lungo[ids], primo=primo, carico=car.max(1)))
    fino = int(np.argmax(CL))
    return NS(alfe=alfe, stati=stati, CL=CL, CD=np.array([s.CD for s in stati]), Cm=np.array([s.Cm for s in stati]), sup=sup, CLmax=float(CL[fino]),
              alfa_max=float(alfe[fino]), flap=flap, comando=comando)


def superfici(a: Aereo):
    """(nome, strisce, posizione lungo l'apertura da 0 a 1 per ogni striscia del modello)."""
    m, e = a.m, np.zeros(a.ns)
    e[m.s_ala] = abs(m.eta)
    out = [("Ala", np.asarray(m.s_ala), e)]
    for f, ids in zip(m.t.sup, a.i_coda):
        e[ids] = (a.pos[ids, 2] - f.z) / f.q.b if f.ruolo == "v" else np.hypot(a.pos[ids, 1], a.pos[ids, 2] - f.z) / (f.q.b / 2)
        out.append((f.nome, ids, e))
    return out


def sezioni_destre(a: Aereo) -> list[np.ndarray]:
    """Per l'ala e poi per il piano di coda (o canard), le strisce della metà destra dal centro alla punta; senza le derive."""
    out = []
    for _, ids, eta in superfici(a):
        ids = ids[(a.pos[ids, 1] > 0) & (abs(a.norm[ids, 2]) > 0.3)]
        if len(ids):
            out.append(ids[np.argsort(eta[ids])])
    return out


def nome_parte(aereo, i):
    """Superficie a cui appartiene la striscia i e posizione lungo la semiala (0-1)."""
    for nome, ids, eta in superfici(aereo):
        if i in ids:
            return nome, float(eta[i])


def carico_locale(a: Aereo, st, nome, apertura):
    """Carico (cl / clmax) e punto di distacco lungo una superficie, nominata come in `maglie_modello`."""
    x = apertura_distacco(st)
    for sup, ids, eta in superfici(a):
        base = sup.lower()
        if not nome.startswith(base):
            continue
        if nome.endswith(("destra", "destro")):
            ids = ids[a.pos[ids, 1] > 0]
        elif nome.endswith(("sinistra", "sinistro")):
            ids = ids[a.pos[ids, 1] < 0]
        o = ids[np.argsort(eta[ids])]
        return np.interp(apertura, eta[o], st.carico[o]), np.interp(apertura, eta[o], x[o]), np.interp(apertura, eta[o], np.sign(st.alfa - st.zero)[o])
    return 0 * apertura, 0 * apertura + 1, 0 * apertura + 1


def giudizio(s: NS, aereo: Aereo) -> list[str]:
    """Commento in parole sul punto di stallo."""
    it = lambda v, d=0: decimali(f"{v:.{d}f}").replace("-", "−")
    t, ala = [], s.sup[0]
    if ala.primo is None:
        return [tr("L'ala non stalla tra le incidenze provate.")]
    p = ala.primo
    t.append(tr("L'ala comincia a stallare al <b>{}% della semiala</b>, a {}° d'incidenza e {} m/s.", it(100 * p.eta), it(p.alfa, 1), it(p.V, 1)))
    if p.eta > 0.7:
        t.append(tr("Il distacco parte vicino all'estremità, dove il braccio di rollio è più lungo: il modello può cadere d'ala. Aiutano più svergolo negativo, una corda esterna più larga o un profilo di estremità più portante."))
    elif p.eta < 0.4:
        t.append(tr("Il distacco parte vicino alla radice: le estremità portano ancora e lo stallo avvisa."))
    else:
        t.append(tr("Il distacco parte a metà semiala e si allarga verso le estremità."))
    for q in s.sup[1:]:
        if q.nome.startswith("Deriva"):
            continue
        al_momento = 100 * float(np.interp(p.alfa, s.alfe, q.carico))
        canard = q.nome == "Canard"
        if q.primo and q.primo.alfa <= p.alfa:
            t.append(tr("{}: stalla <b>prima dell'ala</b>, a {}°, al {}% della semiapertura. ", q.nome, it(q.primo.alfa, 1), it(100 * q.primo.eta))
                     + (tr("È quello che si vuole da un canard: il muso si abbassa prima che l'ala stalli.") if canard else tr("Così si perde il controllo in beccheggio: serve una coda più grande o meno corsa.")))
        else:
            t.append(tr("{}: quando l'ala stalla lavora al {}% del suo massimo", q.nome, it(al_momento)) + (tr(". L'ala stalla per prima: su un canard è pericoloso, il muso si alza di colpo.") if canard else "."))
    return t


# ------------------------------------------------------------------ campo di moto attorno al modello
def circolazione(a: Aereo, st):
    """Intensità dei vortici del reticolo, per velocità unitaria, nello stato `st`."""
    return a.GJ @ (st.inc - st.rid) + a.G0 + a.GD @ st.defl


def velocita(a: Aereo, st, G, X):
    """Velocità dell'aria nei punti X (n, 3), in assi corpo e divisa per quella della galleria."""
    P = a.m.R._P
    A, B, X = P["A"].astype(np.float32), P["B"].astype(np.float32), np.asarray(X, np.float32)
    G = (G / (4 * np.pi)).astype(np.float32)
    rc2 = ((0.35 * a.ds[P["striscia"]]) ** 2 + 1e-6).astype(np.float32)   # nucleo dei vortici: i filetti passano tra una striscia e l'altra
    ax, ay, az = (X[:, None, k] - A[None, :, k] for k in range(3))
    bx, by, bz = (X[:, None, k] - B[None, :, k] for k in range(3))
    dx, dy, dz = (B - A).T
    na, nb = np.sqrt(ax * ax + ay * ay + az * az) + 1e-6, np.sqrt(bx * bx + by * by + bz * bz) + 1e-6
    cx, cy, cz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
    f = G * (dx * (ax / na - bx / nb) + dy * (ay / na - by / nb) + dz * (az / na - bz / nb)) / (cx * cx + cy * cy + cz * cz + rc2 * (dx * dx + dy * dy + dz * dz))
    # Vortici liberi, dritti verso valle
    ga, gb = -G * (1 + ax / na) / (ay * ay + az * az + rc2), G * (1 + bx / nb) / (by * by + bz * bz + rc2)
    v = np.stack([(cx * f).sum(1), (cy * f - ga * az - gb * bz).sum(1), (cz * f + ga * ay + gb * by).sum(1)], 1)
    return st.V / st.V_ms + v


def filetti(a: Aereo, st, n=26, righe=(-0.12, -0.04, 0.0, 0.04, 0.12), passi=72):
    """Linee di corrente: (linee, passi, 3) in assi corpo, velocità in ogni punto e oscillazione dietro le zone staccate."""
    from .fusoliera import raggio, sezione
    p, m = a.p, a.m
    L = p.fus_lunghezza / 1000
    e = st.V / st.V_ms
    y = np.linspace(-0.56, 0.56, n) * a.b
    zw = np.interp(abs(y) - m.w.y0, m.w.y, m.w.z) + p.z_ala / 1000
    c0 = m.w.c[0]
    X = np.array([[p.x_ala / 1000 + m.w.xca, yy, z + h * 2.2 * c0] for yy, z in zip(y, zw) for h in righe])
    lungo = max(L, a.b * 0.6) * 1.55
    monte = X[0, 0] + 0.30 * lungo - 0.1 * L
    X = X - e * (monte / max(e[0], 0.3))
    ds = lungo / passi
    G = circolazione(a, st)
    out, vel, prima = [X], [], None
    for _ in range(passi):
        v1 = velocita(a, st, G, X)
        v2 = v1 if prima is None else 1.5 * v1 - 0.5 * prima         # Adams-Bashforth: un solo calcolo del campo per passo
        prima = v1
        vel.append(np.linalg.norm(v2, axis=1))
        X = X + ds * v2 / np.maximum(np.linalg.norm(v2, axis=1), 0.2)[:, None]
        # Dentro la fusoliera l'aria non passa: il punto torna sulla pelle
        t = X[:, 0] / L
        k = np.where((t > 0.005) & (t < 1))[0]
        if len(k):
            zc = sezione(p, t[k])[2]
            y, z = X[k, 1], X[k, 2] - zc
            r = np.maximum(np.hypot(y, z), 1e-9)
            f = r / np.maximum(raggio(p, t[k], y / r, z / r)[0], 1e-4)
            d = (f < 1.05) & (r > 1e-6)
            X[k[d], 1] = y[d] * 1.05 / f[d]
            X[k[d], 2] = zc[d] + z[d] * 1.05 / f[d]
        out.append(X)
    vel.append(vel[-1])
    X = np.stack(out, 1)
    return X, np.stack(vel, 1), _scia(a, st, X)


def _scia(a: Aereo, st, X):
    """Quanto è turbolenta l'aria [m di oscillazione] lungo i filetti passati sopra una zona staccata. È un'indicazione, non un calcolo."""
    x_dist, T = apertura_distacco(st), np.zeros(X.shape[:2])
    for i in np.where(x_dist < 0.95)[0]:
        c, P, nn = a.corda[i], a.pos[i], a.norm[i]
        d = X - P
        lungo, alto = d[..., 0] / c + 0.25, (d @ nn) / c * np.sign(st.alfa[i] - st.zero[i])
        fianco = np.abs(d @ a.tang[i])
        sopra = (lungo > x_dist[i]) & (lungo < 1.15) & (alto > -0.12) & (alto < 0.32) & (fianco < 0.6 * a.ds[i])
        k = np.where(sopra.any(1))[0]
        if len(k):
            j0 = sopra[k].argmax(1)
            s = np.arange(X.shape[1])[None] - j0[:, None]
            passo = np.linalg.norm(X[0, 1] - X[0, 0])
            T[k] = np.maximum(T[k], np.where(s > 0, (1 - x_dist[i]) * c * 0.10 * np.minimum(s * passo / c, 1.6), 0))
    return T


def estremita(a: Aereo, st):
    """Vortici che si staccano dalle estremità: per ognuna circolazione [m²/s], punto di distacco, versi verso l'esterno e verso la portanza.

    La circolazione è quella massima della semiala (Kutta-Joukowski, Γ = V c cl / 2): arrotolandosi, la scia la raccoglie tutta.
    """
    G = 0.5 * st.vloc * a.corda * st.cl
    out = []
    for nome, ids, eta in superfici(a):
        ruolo = "v" if nome.startswith("Deriva") else "h"
        lati = [ids] if ruolo == "v" else [ids[a.pos[ids, 1] > 0], ids[a.pos[ids, 1] < 0]]
        for ii in lati:
            if len(ii) < 2:
                continue
            ii = ii[np.argsort(eta[ii])]
            k = ii[-1]
            fuori = a.pos[k] - a.pos[ii[-2]]
            fuori = a.tang[k] * np.sign(a.tang[k] @ fuori)
            G0 = float(G[ii][np.argmax(np.abs(G[ii]))])
            baricentro = float(np.clip((G[ii] * a.ds[ii]).sum() / G0 / a.ds[ii].sum(), 0.6, 1)) if abs(G0) > 1e-9 else 1.0
            out.append(NS(nome=nome, G=G0, P=a.pos[k] + fuori * a.ds[k] / 2 + [0.75 * a.corda[k], 0, 0], fuori=fuori, su=a.norm[k], corda=float((a.corda[ii] * a.ds[ii]).sum() / a.ds[ii].sum()),
                          semi=float(a.ds[ii].sum()), rientro=(1 - baricentro) * float(a.ds[ii].sum())))
    return out


def passo_vortice(v, V, r):
    """Metri percorsi dall'aria mentre fa un giro attorno al vortice, a distanza r dal centro (Lamb-Oseen)."""
    nucleo = 0.1 * v.corda
    giro = abs(v.G) / (2 * np.pi * r * r) * (1 - np.exp(-((r / nucleo) ** 2)))
    return 2 * np.pi * V / max(giro, 1e-9)


def vortici(a: Aereo, st, x_fine, fili=2, raggi=(0.09, 0.17, 0.28), passi=220):
    """Fili d'aria avvolti attorno ai vortici marginali: (linee, passi, 3) in assi corpo e circolazione di ogni linea.

    Asse e passo dell'elica vengono dal calcolo; quanto in fretta la scia si arrotola è una legge tipica, non calcolata.
    """
    X, forza = [], []
    G = circolazione(a, st)
    for v in estremita(a, st):
        lungo = x_fine - v.P[0]
        if lungo <= 0 or abs(v.G) < 1e-3 * st.V_ms * v.corda:
            continue
        # Asse del vortice: segue la velocità media dell'aria, quindi scende con la scia
        nodi, P = [v.P], v.P.copy()
        for _ in range(20):
            u = velocita(a, st, G, P[None])[0]
            P = P + lungo / 20 * u / max(np.linalg.norm(u), 0.2)
            nodi.append(P)
        nodi, s = np.array(nodi), np.linspace(0, lungo, passi)
        asse = np.stack([np.interp(s, np.linspace(0, lungo, 21), nodi[:, k]) for k in range(3)], 1)
        asse -= v.fuori * (v.rientro * (1 - np.exp(-s / (3 * v.semi))))[:, None]
        cresce = 1 - 0.6 * np.exp(-s / v.semi)                       # parte della circolazione già arrotolata
        for r in raggi:
            rr = r * v.corda * (0.25 + 0.75 * (1 - np.exp(-s / (1.5 * v.corda))))
            nucleo = 0.1 * v.corda
            giro = v.G * cresce / (2 * np.pi * rr * rr * st.V_ms) * (1 - np.exp(-((rr / nucleo) ** 2)))      # radianti per metro
            fase = np.concatenate([[0], np.cumsum((giro[1:] + giro[:-1]) / 2 * np.diff(s))])
            for k in range(fili):
                f = fase + 2 * np.pi * k / fili + 4 * r
                X.append(asse + rr[:, None] * (np.cos(f)[:, None] * v.fuori + np.sin(f)[:, None] * v.su))
                forza.append(v.G)
    return (np.array(X), np.array(forza)) if X else (np.zeros((0, passi, 3)), np.zeros(0))


# ------------------------------------------------------------------ sezione: flusso attorno al profilo
def corpo_con_scia(coordinate, alfa, distacco):
    """Contorno del profilo, chiuso a valle dalla zona separata se il flusso si stacca prima del bordo d'uscita.

    alfa in radianti; distacco = posizione lungo la corda (1 = attaccato). Restituisce (contorno, poligono della zona separata).
    """
    c = np.asarray(coordinate, float)
    if distacco > 0.97:
        return c, None
    i = int(np.argmin(c[:, 0]))
    sopra, sotto = c[:i + 1][::-1], c[i:]                             # dal bordo d'attacco verso quello d'uscita
    su, giu = (sopra, sotto) if alfa >= 0 else (sotto, sopra)
    k = max(int(np.searchsorted(su[:, 0], max(distacco, 0.015))), 2)
    k = min(k, len(su) - 2)
    S, d = su[k], su[k] - su[k - 1]
    d = d / np.linalg.norm(d)
    vento = np.array([np.cos(alfa), np.sin(alfa)])
    fine = (su[-1] + giu[-1]) / 2 + vento * (0.15 + 0.9 * (1 - distacco))
    m = d + vento
    ctrl = S + m / np.linalg.norm(m) * 0.45 * np.linalg.norm(fine - S)
    t = np.linspace(0, 1, 50)[:, None]
    bolla = (1 - t) ** 2 * S + 2 * t * (1 - t) * ctrl + t**2 * fine
    basso = giu[-1] + np.linspace(0, 1, 26)[1:-1, None] * (fine - giu[-1])
    lato_su = np.concatenate([su[:k], bolla])
    lato_giu = np.concatenate([giu, basso, fine[None]])
    corpo = np.concatenate([lato_su[::-1], lato_giu[1:]]) if alfa >= 0 else np.concatenate([lato_giu[::-1], lato_su[1:]])
    return corpo, np.concatenate([bolla, basso[::-1], su[k:][::-1]])


class FlussoProfilo:
    """Metodo a pannelli di Hess-Smith (sorgenti + circolazione): flusso ideale attorno al corpo, con la condizione di Kutta."""

    def __init__(self, contorno, alfa):
        P = np.asarray(contorno, float)
        P = P[np.append(True, np.hypot(*np.diff(P, axis=0).T) > 1e-6)]
        if np.sum(P[:-1, 0] * P[1:, 1] - P[1:, 0] * P[:-1, 1]) > 0:    # in senso orario: sotto, naso, sopra
            P = P[::-1]
        self.P, self.alfa = P, alfa
        d = np.diff(P, axis=0)
        self.l = np.hypot(*d.T)
        self.t = d / self.l[:, None]
        self.n = np.stack([-self.t[:, 1], self.t[:, 0]], 1)
        C = (P[:-1] + P[1:]) / 2
        U = np.array([np.cos(alfa), np.sin(alfa)])
        S, W = self._influenza(C + 1e-7 * self.n)
        N = len(C)
        A = np.zeros((N + 1, N + 1))
        A[:N, :N] = np.einsum("ijk,ik->ij", S, self.n)
        A[:N, N] = np.einsum("ijk,ik->i", W, self.n)
        k = [0, N - 1]
        A[N, :N] = np.einsum("ijk,ik->j", S[k], self.t[k])
        A[N, N] = np.einsum("ijk,ik->", W[k], self.t[k])
        b = np.append(-self.n @ U, -(self.t[k] @ U).sum())
        q = np.linalg.solve(A, b)
        self.q, self.g = q[:N], q[N]
        vt = np.einsum("ijk,ik,j->i", S, self.t, self.q) + np.einsum("ijk,ik->i", W, self.t) * self.g + self.t @ U
        self.C, self.cp = C, 1 - vt**2
        self.cl = 2 * abs(self.g) * self.l.sum() * (1 if (self.cp * self.l * self.n[:, 1]).sum() < 0 else -1)

    def _influenza(self, X):
        r = X[:, None] - self.P[None, :-1]
        x = (r * self.t).sum(2)
        y = (r * self.n).sum(2)
        r1, r2 = x**2 + y**2 + 1e-12, (x - self.l) ** 2 + y**2 + 1e-12
        u = np.log(r1 / r2) / (4 * np.pi)
        v = (np.arctan2(y, x - self.l) - np.arctan2(y, x)) / (2 * np.pi)
        S = u[..., None] * self.t + v[..., None] * self.n
        W = v[..., None] * self.t - u[..., None] * self.n
        return S, W

    def velocita(self, X):
        X = np.asarray(X, float)
        # Pannelli vicini hanno un vertice in comune: distanza e angolo si calcolano una volta per vertice, non due per pannello
        out = np.empty_like(X)
        a, b = self.q[:, None] * self.t - self.g * self.n, self.q[:, None] * self.n + self.g * self.t
        for i in range(0, len(X), 4000):
            x, y = (X[i:i + 4000, k, None] - self.P[None, :, k] for k in (0, 1))
            L, T = np.log(x * x + y * y + 1e-12), np.arctan2(y, x)
            v = np.diff(T, axis=1)
            v -= 2 * np.pi * np.rint(v / (2 * np.pi))                 # angolo sotto cui si vede il pannello: sempre meno di mezzo giro
            out[i:i + 4000] = (-np.diff(L, axis=1) @ a / 2 + v @ b) / (2 * np.pi)
        return out + [np.cos(self.alfa), np.sin(self.alfa)]


def sezione_in_galleria(a: Aereo, st, striscia):
    """Profilo di una striscia nelle condizioni in cui lavora: contorno con la parte mobile, incidenza efficace, distacco."""
    m = a.m
    d = float(np.degrees(st.defl[striscia]))
    if a.ala[striscia]:
        k = int(np.where(np.asarray(m.s_ala) == striscia)[0][0])
        prof = m.profili[m.i_sez[k] + (m.peso[k] > 0.5)]
        mossa = a.quota[striscia] > 0.5
    else:
        prof, mossa = next(q for q, ids in zip(m.prof_sup, m.sup_coda) if striscia in ids), True
    c = a.cern[striscia]
    co = prof.coordinate_flap(d, c) if mossa and abs(d) > 0.05 and c > 0 else prof.coordinate
    alfa = float(st.alfa[striscia])
    x = float(apertura_distacco(st)[striscia])
    Re = float(st.vloc[striscia] * a.corda[striscia] / m.nu)
    return NS(nome=prof.nome, contorno=np.asarray(co), alfa=alfa, distacco=x, Re=Re, cl=float(st.cl[striscia]), cd=float(st.cd[striscia]), clmax=float(st.clmax[striscia]),
              corda=float(a.corda[striscia]), flap=d if mossa else 0.0)


def campo_profilo(s: NS, nx=170, ny=96):
    """Velocità attorno alla sezione (corda = 1) su una griglia, con la zona separata a parte; vale 1 lontano."""
    corpo, bolla = corpo_con_scia(s.contorno, s.alfa, s.distacco)
    f = FlussoProfilo(corpo, s.alfa)
    x, y = np.linspace(-0.75, 2.35, nx), np.linspace(-0.88, 0.88, ny)
    # Il disegno tiene il vento orizzontale: la griglia ruota con il vento
    ca, sa = np.cos(s.alfa), np.sin(s.alfa)
    G = np.stack(np.meshgrid(x, y), -1).reshape(-1, 2)
    P = G @ np.array([[ca, sa], [-sa, ca]]) + [0.25, 0]
    v = f.velocita(P) @ np.array([[ca, -sa], [sa, ca]])
    gira = lambda q: (np.asarray(q) - [0.25, 0]) @ np.array([[ca, -sa], [sa, ca]])
    return NS(x=x, y=y, v=v.reshape(ny, nx, 2), profilo=gira(s.contorno), corpo=gira(corpo), bolla=None if bolla is None else gira(bolla), cp=f.cp, xcp=f.C[:, 0], sezione=s)

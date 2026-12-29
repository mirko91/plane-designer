"""Forma semplificata della fusoliera, tra il naso (t = 0) e la coda (t = 1): una forma tipo più lunghezza, larghezza, altezza e trave di coda.

Serve all'aerodinamica (resistenza, momento, interferenza con la coda) e al baricentro. Ogni sezione è una superellisse.
"""
from __future__ import annotations

from math import gamma
from functools import lru_cache
from types import SimpleNamespace as NS

import numpy as np

# t, larghezza / max, altezza / max, quota del centro / altezza max, esponente (2 = ellisse, 4+ = squadrata).
# «T» = diametro della trave di coda
FORME = {
    "Baccello e trave": [(0, 0, 0, 0, 2), (0.05, .58, .58, 0, 2), (0.14, .87, .87, 0, 2), (0.28, 1, 1, 0, 2), (0.42, .74, .74, 0, 2),
                         (0.56, .26, .26, 0, 2), (0.70, "T", "T", 0, 2), (1, "T", "T", 0, 2)],
    "Baccello con motore": [(0, .55, .47, 0, 2), (0.05, .72, .66, 0, 2), (0.14, .92, .90, 0, 2), (0.28, 1, 1, 0, 2), (0.42, .74, .74, 0, 2),
                            (0.56, .26, .26, 0, 2), (0.70, "T", "T", 0, 2), (1, "T", "T", 0, 2)],
    "Affusolata": [(0, 0, 0, 0, 2), (0.04, .55, .55, 0, 2), (0.13, .92, .92, 0, 2.2), (0.27, 1, 1, 0, 2.2), (0.48, .72, .72, 0, 2.2), (0.66, .38, .38, 0, 2),
                   (0.80, "T", "T", 0, 2), (1, "T", "T", 0, 2)],
    "Scatolata": [(0, .55, .50, 0, 2.5), (0.06, .75, .70, 0, 3), (0.18, 1, .95, 0, 4), (0.42, 1, 1, 0, 4), (0.7, .72, .68, .04, 4), (1, "T", "T", .08, 3)],
    # Alianti F3F / F3B: muso sottile e tondo, sezione quasi costante fino all'ala, trave conica
    "F3F": [(0, 0, 0, 0, 2), (0.03, .52, .50, -.02, 2), (0.09, .80, .78, -.02, 2), (0.18, .97, .96, 0, 2.2), (0.27, 1, 1, 0, 2.2), (0.40, .74, .80, .02, 2),
            (0.55, .46, .50, .03, 2), (0.75, .32, .34, .03, 2), (1, "T", "T", .03, 2)],
    # Acrobatici: cofano tondo dietro l'ogiva, capottina, dorso che scende; in coda stretta (T) ma ancora alta
    "Acrobatica": [(0, .60, .44, 0, 2), (0.05, .82, .60, -.02, 2.2), (0.15, .97, .75, -.03, 2.6), (0.27, 1, .87, .01, 3), (0.41, .96, 1, .06, 3),
                            (0.57, .78, .84, .04, 3), (0.80, .48, .60, .04, 3), (1, "T", .42, .04, 3)],
    # Aliante vero: muso ovale con la capottina, vita stretta dietro l'ala, trave sottile. Misurato sul tre viste dell'ASW 28 nel pieghevole del costruttore:
    # sezioni ellittiche; sotto ala, ruota e deriva, che coprono i contorni, le linee sono raccordate
    "Aliante in scala": [(0, 0, 0, -.125, 2), (0.012, .205, .211, -.121, 2), (0.027, .34, .343, -.112, 2), (0.052, .511, .512, -.096, 2), (0.09, .705, .716, -.078, 2),
                         (0.14, .885, .894, -.049, 2), (0.215, 1, 1, 0, 2), (0.29, .891, .925, .064, 2), (0.36, .752, .722, .089, 2), (0.43, .571, .533, .075, 2), (0.50, .449, .396, .048, 2),
                         (0.60, .350, .287, .018, 2), (0.72, .282, .224, -.014, 2), (0.86, "T", "T", -.04, 2), (1, "T", "T", -.055, 2)],
    # Jet con ventola: muso a punta, capottina, fianchi larghi dove stanno le prese d'aria, sezione piena fino alla ventola, ugello aperto in coda (T = suo diametro)
    "Jet EDF": [(0, 0, 0, -.10, 2), (0.03, .27, .23, -.10, 2), (0.10, .55, .50, -.07, 2), (0.20, .78, .80, 0, 2.2), (0.30, .93, 1, .05, 2.4), (0.42, 1, .98, .04, 2.6), (0.56, 1, .90, 0, 2.5),
                (0.70, .93, .83, 0, 2.3), (0.86, .76, .70, 0, 2), (1, "T", "T", 0, 2)],
    # Caccia a elica: cofano tondo dietro l'ogiva, capottina a goccia sul dorso (compresa nell'altezza), ventre pieno sotto l'ala, coda sottile e alta. Proporzioni medie, non di un aereo preciso
    "Warbird": [(0, .78, .46, -.02, 2), (0.04, .87, .53, -.03, 2.1), (0.10, .95, .61, -.04, 2.3), (0.22, 1, .70, -.04, 2.4), (0.29, 1, .86, .03, 2.3), (0.35, .99, 1, .08, 2.2), (0.43, .96, .97, .07, 2.2),
                (0.54, .86, .80, 0, 2.1), (0.68, .66, .60, 0, 2), (0.84, .42, .37, .06, 2), (1, "T", .17, .10, 2)],
    "Gondola": [(0, 0, 0, 0, 2), (0.06, .55, .55, 0, 2), (0.2, .9, .9, 0, 2.2), (0.4, 1, 1, 0, 2.2), (0.75, .7, .7, 0, 2.2), (1, "T", "T", 0, 2)],
}


RICALCATA = "Ricalcata"                                               # disegnata sopra un'immagine: le stazioni stanno in `Progetto.fus_dis`


# Forme prese da un aereo vero: nome, lunghezza [mm], e larghezza, altezza e trave in frazioni della lunghezza
IN_SCALA = {"Aliante in scala": NS(vero="ASW 28", lunghezza=6585, larghezza=0.1009, altezza=0.1229, trave=0.0215)}


def misure_in_scala(p):
    """Larghezza, altezza e trave [mm] che, con la lunghezza di adesso, danno le proporzioni dell'aereo vero; vuoto se la forma non viene da uno."""
    v = IN_SCALA.get(p.fus_forma)
    return {} if v is None else {f"fus_{k}": round(getattr(v, k) * p.fus_lunghezza, 1) for k in ("larghezza", "altezza", "trave")}


# Lunghezza / apertura tipica e scarto ammesso. Alianti: valore a 2 m d'apertura, vedi `lunghezza_consigliata`.
# Alianti e trainer sono confrontati con modelli in commercio (test_fusoliera.py); gli altri sono regole pratiche
LUNGHEZZE = {
    "Aliante da termica": (0.60, 0.12), "Aliante RES": (0.60, 0.08), "Aliante veloce / pendio": (0.60, 0.12), "Motoaliante": (0.60, 0.12), "Acrobatico": (0.95, 0.10),
    "Trainer / divertimento": (0.75, 0.10), "Warbird": (0.82, 0.08), "Jet EDF": (1.10, 0.12), "Tuttala": (0.27, 0.20), "Tuttala dritta": (0.447, 0.12),
    "Tuttala con deriva centrale": (0.45, 0.15), "Delta": (0.74, 0.15), "Canard": (0.83, 0.10),
}
ALIANTI = ("Aliante da termica", "Aliante RES", "Aliante veloce / pendio", "Motoaliante")


def lunghezza_consigliata(categoria, apertura, radice=0.0):
    """(minima, tipica, massima) in mm, arrotondate a 10 mm.

    Gli alianti grandi hanno l'ala più allungata: la corda cresce meno dell'apertura e basta una fusoliera in proporzione più corta.
    radice: corda alla radice [mm]; un delta deve almeno contenerla.
    """
    k, d = LUNGHEZZE[categoria]
    if categoria in ALIANTI:
        k *= (2000 / apertura) ** 0.4
    L = k * apertura
    if categoria == "Delta":
        L = max(L, 1.2 * radice)
    return tuple(max(50, 10 * round(q * L / 10)) for q in (1 - d, 1, 1 + d))


def tuttala(deriva):
    """Voce di LUNGHEZZE: la deriva centrale vuole una fusoliera che arrivi ben dietro l'ala."""
    return "Tuttala con deriva centrale" if deriva == "Centrale" else "Tuttala"


def consigliata(p):
    """Lunghezza consigliata per un progetto; se la configurazione è stata cambiata a mano, conta quella."""
    c = p.categoria
    if p.config == "Canard":
        c = "Canard"
    elif p.senza_coda:
        c = c if c in ("Delta", "Tuttala dritta") else tuttala(p.deriva_tipo)
    elif c in ("Canard", "Tuttala", "Tuttala dritta", "Delta"):
        c = "Trainer / divertimento" if p.motore else "Aliante da termica"
    return lunghezza_consigliata(c, p.apertura, p.sezioni[0].corda)


def cambia_lunghezza(p, L):
    """Allunga o accorcia la fusoliera spostando in proporzione ala, componenti e zavorra."""
    prima, k = p.fus_lunghezza, L / p.fus_lunghezza
    for c in p.componenti:
        # Conta lo spazio libero davanti e dietro: chi sta contro il naso o la coda ci resta
        libero = (L - c[3]) / (prima - c[3]) if c[3] < min(L, prima) else k
        c[2] = round((c[2] - c[3] / 2) * libero + c[3] / 2, 1)
    p.x_ala, p.zavorra_x, p.fus_lunghezza = round(p.x_ala * k, 1), round(p.zavorra_x * k, 1), float(L)


def stazioni(p):
    """Stazioni della forma tipo con le proporzioni del progetto: [t, larghezza, altezza, quota del centro, esponente]."""
    if p.fus_forma == RICALCATA and p.fus_dis.get("stazioni"):
        return [tuple(q) for q in p.fus_dis["stazioni"]]
    fw, fh = min(p.fus_trave / p.fus_larghezza, 1), min(p.fus_trave / p.fus_altezza, 1)
    return [(t, fw if w == "T" else max(w, fw) if t > 0.3 else w, fh if h == "T" else max(h, fh) if t > 0.3 else h, z, n) for t, w, h, z, n in FORME.get(p.fus_forma, FORME["Affusolata"])]


class Pchip:
    """Cubica a tratti che non oscilla (Fritsch-Carlson), una curva per colonna di y. Dà gli stessi valori di SciPy, che però
    impiega un terzo di secondo solo a caricarsi."""

    def __init__(self, x, y):
        h, m = np.diff(x)[:, None], np.diff(y, axis=0) / np.diff(x)[:, None]
        d = np.zeros_like(y)
        if len(x) == 2:
            d[:] = m
        else:
            w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
            su = m[1:] * m[:-1] > 0                                   # dove la pendenza cambia segno la tangente è piatta
            a, b = np.where(su, m[:-1], 1), np.where(su, m[1:], 1)
            d[1:-1] = np.where(su, (w1 + w2) / (w1 / a + w2 / b), 0)
            for i, h0, h1, m0, m1 in ((0, h[0], h[1], m[0], m[1]), (-1, h[-1], h[-2], m[-1], m[-2])):
                e = ((2 * h0 + h1) * m0 - h0 * m1) / (h0 + h1)
                e = np.where(np.sign(e) != np.sign(m0), 0, e)
                d[i] = np.where((np.sign(m0) != np.sign(m1)) & (abs(e) > 3 * abs(m0)), 3 * m0, e)
        t = (d[:-1] + d[1:] - 2 * m) / h
        self.x, self.c = x, (y[:-1], d[:-1], (m - d[:-1]) / h - t, t / h)

    def __call__(self, t):
        i = np.clip(np.searchsorted(self.x, t, "right") - 1, 0, len(self.x) - 2)
        s = (t - self.x[i])[..., None]
        a, b, c, d = (k[i] for k in self.c)
        return a + s * (b + s * (c + s * d))


@lru_cache(64)
def _curve(s):
    """Curve lungo la fusoliera per un elenco di stazioni. Costruirle costa molto più che leggerle: si ricordano."""
    s = np.array(s, float)
    # Si interpola il quadrato delle misure: il muso viene arrotondato e non a punta
    return Pchip(s[:, 0], np.stack([s[:, 1] ** 2, s[:, 2] ** 2, s[:, 3], s[:, 4]], 1))


def quota(p, t):
    """Quota [m] del centro delle sezioni. Non dipende dalle larghezze, quindi la usa anche chi deve ancora trovare la deriva."""
    return _curve(tuple(stazioni(p)))(np.clip(np.asarray(t, float), 0, 1))[..., 2] * p.fus_altezza / 1000


_derive = {}


def posto_deriva(p):
    """Dove sta, tra naso (0) e coda (1), la metà della corda di radice della deriva o della coda a V; None se le derive sono in punta all'ala."""
    k = (*(v for v in vars(p).values() if isinstance(v, (int, float, str))), *((s.y, s.corda, s.x_ba) for s in p.sezioni),
         str((p.pianta_x, p.pianta_y, p.pianta_dis.get("ba"), p.pianta_dis.get("bu"), p.fus_dis)))
    if k not in _derive:                                              # la chiedono centinaia di volte per ogni progetto
        from .pianta import espandi
        from .prestazioni import geometria_ala, geometria_coda
        f = next((f for f in geometria_coda(p, geometria_ala(espandi(p))).sup if f.ruolo in ("v", "vv") and abs(f.y) < 1e-6), None)
        if len(_derive) > 200:
            _derive.clear()
        _derive[k] = None if f is None else float(np.clip(1000 * (f.x_ca + float(f.q.ba(0)) + f.q.cr / 2) / p.fus_lunghezza, 0.05, 1))
    return _derive[k]


def posto_ala(p):
    """Dove sta, tra naso (0) e coda (1), la metà della corda di radice dell'ala."""
    return float(np.clip((p.x_ala + p.sezioni[0].corda / 2) / p.fus_lunghezza, 0.03, 0.97))


@lru_cache(64)
def _larghezze(s, ala, deriva, mezza, k_ala, k_der):
    """Quadrato della larghezza / massima della forma, con le larghezze volute all'ala (costante in proporzione lungo la corda) e alla deriva."""
    base = lambda t: np.sqrt(np.maximum(_curve(s)(np.asarray(t, float))[..., 0], 0))
    fa = k_ala / max(float(base(ala)), 1e-3) if k_ala else 1.0
    fd = k_der / max(float(base(deriva)), 1e-3) if k_der else 1.0
    limite = max(1.0, k_ala, k_der)                                   # allargando all'ala non deve nascere una pancia davanti
    nodi = {0.0: 1.0, 1.0: fd}
    for t in (max(ala - mezza, 0.6 * ala), min(ala + mezza, 0.5 * (ala + deriva)) if deriva > ala else min(ala + mezza, 0.5 * (ala + 1)), ala):
        nodi[t] = min(fa, limite / max(float(base(t)), 1e-3))
    nodi[deriva] = fd
    x = np.array(sorted(nodi))
    x = x[np.append(True, np.diff(x) > 1e-6)]
    fattore = Pchip(x, np.array([[nodi[v]] for v in x]))
    t = np.linspace(0, 1, 81)
    esatti = [v for v, k in ((ala, k_ala), (deriva, k_der)) if k]
    t = np.unique(np.concatenate([[v for v in t if v in (0, 1) or min(abs(v - q) for q in esatti) > 0.004], esatti]))
    largo = np.minimum(base(t) * fattore(t)[:, 0], limite)
    if k_ala:                                                         # stretta all'ala: dietro non si riallarga, se non per arrivare alla deriva
        fine = k_der or float(base(deriva))
        dietro = (t > ala) & (t <= deriva) if deriva > ala else t > ala
        largo = np.where(dietro, np.minimum(largo, max(k_ala, fine)), largo)
    return Pchip(t, largo[:, None] ** 2)


def _larga(p, t):
    """Quadrato della larghezza / `fus_larghezza` alle posizioni t; None se vale quella della forma."""
    deriva = posto_deriva(p) if p.fus_larg_deriva else None
    if not p.fus_larg_ala and deriva is None:
        return None
    ala, s = posto_ala(p), tuple(stazioni(p))
    if deriva is None:
        deriva, k_der = (posto_deriva(p) or 1.0), 0.0
    else:
        k_der = p.fus_larg_deriva / p.fus_larghezza
    if abs(deriva - ala) < 0.03:                                      # una sopra l'altra: conta l'ala
        deriva, k_der = 1.0, 0.0
    return _larghezze(s, ala, deriva, p.sezioni[0].corda / 2 / p.fus_lunghezza, p.fus_larg_ala / p.fus_larghezza, k_der)(t)[..., 0]


def larghezza_a(p, t):
    """Larghezza [mm] alla posizione t tra naso (0) e coda (1)."""
    return 2000 * float(sezione(p, t)[0])


def larghezza(p):
    """Larghezza massima vera [mm], che può essere quella voluta all'ala o alla deriva."""
    return p.fus_larghezza if not (p.fus_larg_ala or p.fus_larg_deriva) else 2000 * float(sezione(p, np.linspace(0, 1, 201))[0].max())


def sezione(p, t):
    """(semilarghezza, semialtezza, quota del centro) in metri ed esponente, alle posizioni t."""
    t = np.clip(np.asarray(t, float), 0, 1)
    q = _curve(tuple(stazioni(p)))(t)
    larga = _larga(p, t)
    a = np.sqrt(np.maximum(q[..., 0] if larga is None else larga, 0)) * p.fus_larghezza / 2000
    b = np.sqrt(np.maximum(q[..., 1], 0)) * p.fus_altezza / 2000
    return a, b, q[..., 2] * p.fus_altezza / 1000, q[..., 3]


def sagome(p, t):
    """(semilarghezza, quota del dorso, quota del ventre) [m]: i contorni visti dall'alto e di fianco."""
    a, b, z, _ = sezione(p, t)
    return a, z + b, z - b


def anelli(p, t, k=48):
    """Contorni (len(t), k, 2) [m] delle sezioni, y e z, dal basso in senso antiorario."""
    a, b, zc, e = sezione(p, np.atleast_1d(np.asarray(t, float)))
    out = np.empty((len(a), k, 2))
    for i in range(len(a)):
        y, z = contorno(max(a[i], 1e-7), max(b[i], 1e-7), e[i], k)
        out[i] = np.stack([y, z + zc[i]], 1)
    return out


def posizioni(n, inizio=0.0):
    """n posizioni lungo la fusoliera, fitte sul naso."""
    return np.linspace(max(inizio, 1e-9) ** (1 / 1.6), 1, n) ** 1.6


def misure(p, t):
    """(area, perimetro) [m², m] delle sezioni."""
    a, b, _, e = sezione(p, t)
    return area(a, b, e), perimetro(a, b, e)


def raggio(p, t, u, v):
    """(distanza [m] dal centro della sezione alla pelle lungo la direzione unitaria (u, v), quota del centro)."""
    a, b, zc, n = sezione(p, t)
    c, s = abs(u) / np.maximum(a, 1e-7), abs(v) / np.maximum(b, 1e-7)
    m = np.maximum(np.maximum(c, s), 1e-12)                          # si scala prima di elevare: con esponenti alti i numeri esplodono
    return 1 / (m * ((c / m) ** n + (s / m) ** n) ** (1 / n)), zc


def posto_ventola(p):
    """Inizio e fine della ventola in frazioni della fusoliera: dal suo componente, altrimenti dietro l'ala."""
    c = next((c for c in p.componenti if c[0].lower().startswith("ventola")), None)
    x, L = (c[2], c[3]) if c else (0.62 * p.fus_lunghezza, 0.9 * p.ventola_d)
    return tuple(float(np.clip((x + s * L / 2) / p.fus_lunghezza, 0, 1)) for s in (-1, 1))


PRESA = np.radians(50)                                              # mezza altezza delle prese d'aria, attorno alla mezzeria del fianco


def prese(p):
    """Prese d'aria sui fianchi, con la carenatura che finisce prima dell'ala: insieme hanno il 90% dell'area della ventola. x della bocca e lunghezza della carenatura [m], sporgenza [m] a metà altezza."""
    L = p.fus_lunghezza / 1000
    x = max(p.x_ala / 1000 - 0.085 * L, 0.08 * L)                    # subito davanti al bordo d'attacco (richiesta dell'utente)
    f = np.linspace(-PRESA, PRESA, 21)
    r = float(raggio(p, np.array([[x / L]]), np.cos(f), np.sin(f))[0].mean())
    # Falce larga 2 PRESA che va a zero ai bordi con (1 - s^4), media 0,8 e media del quadrato 0,711: area = PRESA (1,6 r h + 0,711 h²)
    A = 0.45 * p.area_ventola / PRESA
    return NS(x=x, L=max(p.x_ala / 1000 - 0.005 * L - x, 0.05 * L), sporge=float(np.sqrt((1.6 * r) ** 2 + 4 * 0.711 * A) - 1.6 * r) / (2 * 0.711))


def carrello(p) -> NS:
    """Ruote di un modello a motore: altezza della gamba dal centro della fusoliera [m], quante, area di resistenza a carrello aperto [m²].

    Ruote larghe un terzo del diametro con cd 0,5, gambe cilindriche con cd 1,1 (valori da manuale per ruote e tondini); misure tipiche, in proporzione alla radice cubica della massa."""
    giu = p.fus_altezza / 2000
    h = max(giu + 0.04, 0.0 if p.ventola else 0.5 * elica(p).D + 0.03)    # l'elica non deve toccare
    triciclo = p.config != "Classica" or p.ventola
    k = (p.massa / 1700) ** (1 / 3)
    n = 3.0 if triciclo else 2.15                                     # il ruotino in coda conta poco
    ruota, gamba = 0.5 * 0.064 * 0.022 * k**2, 1.1 * (0.008 if p.ventola else 0.005) * k * 1.15 * (h - giu)
    return NS(h=h, triciclo=triciclo, cda=n * (ruota + gamba))


def elica(p, rho=1.225):
    """Elica e ogiva di un modello a motore, in metri; None se il motore non c'è o è una ventola intubata.

    Se il diametro non è stato scelto nella scheda Motore è quello che dà la spinta statica ai giri indicati, con un ct tipico delle eliche da
    modello. L'ogiva continua il muso; se il muso è più sottile del mozzo parte da dove la fusoliera è larga abbastanza.
    """
    if not p.motore or p.ventola:
        return None
    D = p.elica_d * 0.0254 if p.elica_d > 0 else float(np.clip((p.spinta / 1000 * 9.80665 / (0.105 * rho * (p.elica_giri / 60) ** 2)) ** 0.25, 0.08, 1.2))
    verso = 1.0 if p.config == "Canard" else -1.0                    # da che parte punta l'ogiva: sui canard l'elica spinge
    t = np.linspace(0, 0.12, 49)
    t = 1 - t if verso > 0 else t
    a, b, z, _ = sezione(p, t)
    r = np.minimum(a, b)
    largo = r >= 0.05 * D
    i = int(np.argmax(largo)) if largo.any() else int(np.argmax(r))
    R = float(np.clip(r[i], 0.05 * D, 0.13 * D))
    x = float(t[i]) * p.fus_lunghezza / 1000
    L = max(2.1 * R, 1.3 * abs(float(t[i] - t[0])) * p.fus_lunghezza / 1000)   # copre la punta del muso
    return NS(D=D, verso=verso, x=x, z=float(z[i]), R=R, L=L, t=float(t[i]), x_pale=x + verso * 0.32 * L, passo=p.elica_passo * 0.0254)


def contorno(a, b, n, k=48):
    """Punti (y, z) della superellisse |y/a|^n + |z/b|^n = 1, dal basso in senso antiorario."""
    f = -np.pi / 2 + 2 * np.pi * np.arange(k) / k
    c, s = np.cos(f), np.sin(f)
    return a * np.sign(c) * np.abs(c) ** (2 / n), b * np.sign(s) * np.abs(s) ** (2 / n)


def area(a, b, n):
    n = np.asarray(n, float)
    return 4 * a * b * np.vectorize(lambda q: gamma(1 + 1 / q) ** 2 / gamma(1 + 2 / q))(n)


def perimetro(a, b, n, k=96):
    out = []
    for q in zip(np.atleast_1d(a), np.atleast_1d(b), np.atleast_1d(n)):
        y, z = contorno(*q, k)
        out.append(np.hypot(np.diff(y, append=y[0]), np.diff(z, append=z[0])).sum())
    return np.array(out)


def ci_sta(p, x, L, larg, alt, z, tondo=False):
    """True se un blocco L x larg x alt centrato in x (mm dal naso) e z sta dentro la parete."""
    t = np.linspace(x - L / 2, x + L / 2, 7) / p.fus_lunghezza
    if t[0] < 0 or t[-1] > 1:
        return False
    a, b, zc, n = sezione(p, t)
    a, b = 1000 * a - p.fus_parete, 1000 * b - p.fus_parete
    if (a <= 0).any() or (b <= 0).any():
        return False
    if tondo:
        return bool(np.all(larg / 2 <= a) and np.all(np.abs(z - 1000 * zc) + alt / 2 <= b))
    return all(np.all((larg / 2 / a) ** n + (np.abs(z + s * alt / 2 - 1000 * zc) / b) ** n <= 1.0) for s in (-1, 1))

"""Analisi completa: geometria, coda, baricentro, equilibrio, polare di velocità."""
from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import decimali, tr
from . import coda as K
from .pianta import espandi
from .avanzamento import nessuno, tratto
from .fusoliera import cambia_lunghezza, consigliata, larghezza, larghezza_a, misure, posto_ventola, quota, sezione
from .profili import carica, con_bordo
from .progetto import CATEGORIE, Progetto
from .vlm import CASI, Reticolo

G0 = 9.80665
FASI = ("termica", "crociera", "veloce")


def atmosfera(quota):
    """Densità e viscosità cinematica (ISA)."""
    T = 288.15 - 0.0065 * quota
    rho = 1.225 * (T / 288.15) ** 4.2559
    mu = 1.458e-6 * T**1.5 / (T + 110.4)
    return rho, mu / rho


# ------------------------------------------------------------------ geometria
def distanza_ali(p):
    """Spazio [mm] tra le radici delle due semiali: la larghezza della fusoliera all'ala, se l'utente la sceglie; altrimenti si toccano in mezzeria."""
    return max(float(p.fus_larg_ala), 0.0)


def distanza_coda(p, f):
    """Lo stesso per un piano di coda a due lati (voce di `sup`), se è attaccato alla fusoliera: a T e a croce sta sulla deriva."""
    attaccato = f.ruolo == "vv" or f.ruolo == "h" and p.config == "Classica" and p.coda_tipo not in ("A T", "A croce")
    return max(float(p.fus_larg_deriva), 0.0) if attaccato else 0.0


def geometria_ala(p: Progetto):
    """Superficie, CMA, allungamento e centro aerodinamico dell'ala, in metri (x dal BA di radice).

    `y` parte dalla radice della semiala e arriva a `semi`; `y0` = quanto la radice dista dalla mezzeria. Superficie, CMA e apertura comprendono il
    tratto dentro la fusoliera, con la corda di radice, perché lì la portanza continua; `S_ali` è quella delle sole semiali.
    """
    s = p.sezioni
    y = np.array([q.y for q in s]) / 1000
    c = np.array([q.corda for q in s]) / 1000
    x = np.array([q.x_ba for q in s]) / 1000
    d = np.radians([q.diedro for q in s])
    dy = np.diff(y)
    z = np.concatenate([[0], np.cumsum(np.tan(d[:-1]) * dy)])
    c0, c1, x0, x1 = c[:-1], c[1:], x[:-1], x[1:]
    S_ali = 2 * np.sum(dy * (c0 + c1) / 2)
    y0 = distanza_ali(p) / 2000
    if y0:                                                          # il tratto centrale è un rettangolo
        dy, c0, c1, x0, x1 = (np.r_[a, q] for a, q in ((y0, dy), (c[0], c0), (c[0], c1), (x[0], x0), (x[0], x1)))
    S = 2 * np.sum(dy * (c0 + c1) / 2)
    cma = 2 * np.sum(dy * (c0**2 + c0 * c1 + c1**2) / 3) / S
    xba = 2 * np.sum(dy * (2 * x0 * c0 + 2 * x1 * c1 + x0 * c1 + x1 * c0) / 6) / S
    semi = y[-1]
    b = 2 * (semi + y0)
    # Diedro equivalente: media pesata con il braccio (y) dei pannelli
    ed = 2 * np.sum(np.degrees(d[:-1]) * ((y[1:] + y0) ** 2 - (y[:-1] + y0) ** 2)) / (2 * (semi + y0) ** 2)
    k = x + c / 4
    return NS(y=y, c=c, x=x, z=z, S=S, cma=cma, xba=xba, b=b, AR=b * b / S, xca=xba + cma / 4,
              diedro_eq=ed, tan_fr=(k[-1] - k[0]) / (semi + y0), y0=y0, semi=semi, S_ali=S_ali)


def geometria_coda(p: Progetto, w):
    """Piani di coda, canard o derive. `sup` elenca ogni superficie con la sua posizione (metri dal naso)."""
    L = p.fus_lunghezza / 1000
    x0 = p.x_ala / 1000
    x_ala_ca = x0 + w.xca
    tipo = p.coda_tipo if p.config == "Classica" else p.config
    canard, senza = p.config == "Canard", p.senza_coda
    l = p.braccio * L
    vht, vvt = K.volumi_corretti(p.vht, p.vvt, tipo, p.tutto_mobile)
    # Deriva: insieme alla coda, centrale con braccio proprio, oppure divisa in due alle estremità dell'ala
    estremita = (canard or senza) and p.deriva_tipo == "Alle estremità"
    c_e = w.c[-1]
    if estremita:
        l_v = max(x0 + w.x[-1] + 0.45 * c_e - x_ala_ca, 0.03 * w.b)
    elif canard or senza:
        l_v = p.braccio_v * L
    else:
        l_v = max(l + (p.deriva_x / 1000 if tipo != "A V" else 0.0), 0.2 * l)
    nd = 2 if estremita else 1
    # Pianta ellittica o a spline: dritta la cerniera, o il 25% se il piano è tutto mobile e ruota attorno a un perno
    rif_h, rif_v = 0.25 if p.tutto_mobile and tipo != "A V" else 1 - p.eq_corda, 1 - p.dir_corda

    def pianta(forma, curva, rif, lam=1.0, S=None, AR=1.0, m=None):
        """Dalla superficie S, oppure dalle misure m = (apertura, corda di radice, corda di estremità) in mm."""
        b = np.sqrt(AR * S) if m is None else m[0] / 1000
        if forma == "Spline":
            return K.Spline.da_curva(b, rif, curva, S=S) if m is None else K.Spline.da_curva(b, rif, curva, cr=m[1] / 1000)
        if forma == "Ellittica":
            return K.Ellisse.da_area(S, AR, rif) if m is None else K.Ellisse.da_misure(b, m[1] / 1000, rif)
        return K.Trapezio.da_area(S, AR, lam) if m is None else K.Trapezio(b, m[1] / 1000, m[2] / 1000)
    orizz = lambda S: pianta(p.pianta_h, p.curva_h, rif_h, p.lam_h, S, p.ar_h)
    if p.coda_auto:
        Sh, Sv = K.aree(vht, vvt, w.S, w.cma, w.b, l)
        Sv *= l / l_v
        h = None if senza else orizz(Sh)
        v = pianta(p.pianta_v, p.curva_v, rif_v, p.lam_v, Sv / nd, p.ar_v)
    else:
        h = None if senza else pianta(p.pianta_h, p.curva_h, rif_h, m=(p.bh, p.crh, p.cth))
        v = pianta(p.pianta_v, p.curva_v, rif_v, m=(p.bv, p.crv, p.ctv))
    pan_v, diedro_v = None, 0.0
    if tipo == "A V":
        if p.coda_auto:
            Sreale, diedro_v = K.coda_a_v(Sh, Sv, p.diedro_vcoda)
            pan_v = orizz(Sreale)                                 # apertura misurata lungo i pannelli
        else:
            pan_v, diedro_v = h, p.diedro_vcoda or 37.0
            Sh, Sv = h.S * np.cos(np.radians(diedro_v)) ** 2, h.S * np.sin(np.radians(diedro_v)) ** 2
    else:
        Sh, Sv = (0.0 if senza else h.S), nd * v.S
    for q, gradi, semi in ((h, p.freccia_h, 0.5), (pan_v, p.freccia_h, 0.5), (v, p.freccia_v, 1.0)):
        if q is not None and gradi:
            q.fr = float(np.tan(np.radians(gradi)) * semi * q.b)
    x_cv = x_ala_ca + l_v
    x_ca = x_cv if senza else x_ala_ca - l if canard else x_ala_ca + l
    z = lambda x: float(quota(p, x / L))                     # l'asse della fusoliera può salire verso la coda
    sup, zt = [], z(x_ca)
    S_ = lambda nome, ruolo, q, x, y, zz, d=0.0: sup.append(NS(nome=nome, ruolo=ruolo, q=q, x_ca=x, y=y, z=zz, diedro=d))
    if tipo == "A V":
        S_("Coda a V", "vv", pan_v, x_ca, 0.0, zt, diedro_v)
    else:
        if not senza:
            zh = {"A T": v.b, "A croce": v.b * 0.45}.get(tipo, 0.0)
            S_("Canard" if canard else "Stabilizzatore", "h", h, x_ca, 0.0, zt + zh)
        if estremita:
            for nome, lato in (("Deriva destra", 1), ("Deriva sinistra", -1)):
                S_(nome, "v", v, x_cv, lato * w.b / 2, p.z_ala / 1000 + w.z[-1])
        else:
            S_("Deriva", "v", v, x_cv, 0.0, z(x_cv))
    return NS(tipo=tipo, l=l, l_v=l_v, h=h, v=v, pan_v=pan_v, diedro_v=diedro_v, Sh=Sh, Sv=Sv, n_derive=nd, sup=sup,
              vht=l * Sh / (w.cma * w.S), vvt=l_v * Sv / (w.b * w.S), x_ca=x_ca, x_cv=x_cv)


def tratto_flap(p):
    """Inizio e fine dei flap sulla semiala [0-1]; None se non ci sono. Non vanno mai oltre l'inizio degli alettoni. Senza coda ci sono solo con `flap_interni`."""
    a, b = p.flap_da / 100, min(p.flap_a, p.alettone_da) / 100
    return (a, b) if b > a and (p.flap_interni if p.senza_coda else not p.senza_alettoni) else None


def tratto_alettoni(p):
    """Inizio e fine di alettoni o elevoni sulla semiala [0-1]; None nei modelli che virano con il solo direzionale."""
    a, b = p.alettone_da / 100, p.alettone_a / 100
    return (a, b) if b > a and (p.senza_coda or not p.senza_alettoni) else None


def tratto_freni(p):
    """Inizio e fine degli aerofreni sulla semiala [0-1]; None se non ci sono."""
    return (p.freni_da / 100, p.freni_a / 100) if p.freni_a > p.freni_da and p.freni_corda > 0 else None


def tratti_mobili(p):
    """Tratti della semiala [0-1] con parte mobile. Il flap c'è solo se almeno una fase di volo lo usa; senza coda basta averlo scelto, serve anche solo per l'atterraggio."""
    t = [q] if (q := tratto_alettoni(p)) else []
    if (f := tratto_flap(p)) and (p.senza_coda or any((p.flap_termica, p.flap_crociera, p.flap_veloce))):
        t.insert(0, f)
    return [(a, b) for a, b in t if b > a]


def tratti_fasi(p):
    """Tratti della semiala [0-1] che si muovono con i flap delle fasi di volo: i flap e, se l'utente lo vuole (`alettoni_flap`), anche gli alettoni."""
    return [q for q in tratti_mobili(p) if p.alettoni_flap or q != tratto_alettoni(p)]


class Cerniere:
    """Cerniere di flap e alettoni in pianta: una retta sola dal primo flap all'ultimo alettone, perché una cerniera curva o a gomito non si può costruire.

    La retta è quella che più si avvicina a `flap_corda` lungo tutte le parti, senza scendere sotto `MINIMA` di quella profondità (in punta la parte
    diventerebbe una lama) né salire oltre `MASSIMA`. Solo se una retta unica lascerebbe un tratto troppo stretto o troppo profondo (`ACCETTATA`: bordo
    d'uscita con un gomito forte) ogni parte ha la sua; dove si toccano si incontrano. y, corda e x_ba nella stessa unità.
    """
    MINIMA, MASSIMA = 0.7, 1.6
    ACCETTATA = 0.45, 2.1
    LAMA = 0.95                                                       # dentro il profilo in ogni caso: oltre, vicino a una punta tonda, la retta uscirebbe dall'ala

    def __init__(self, p, y, corda, x_ba):
        self.y, self.c, self.ba = (np.asarray(v, float) for v in (y, corda, x_ba))
        self.h, fine = 1 - p.flap_corda / 100, self.y[-1]
        # Il flap conta anche se le fasi di volo non lo usano, così accenderlo non sposta gli alettoni
        T = [t for t in (tratto_flap(p), tratto_alettoni(p)) if t and t[1] - t[0] > 1e-3] or [(0.0, 1.0)]
        q = fine * np.unique(np.concatenate([np.linspace(a, b, 61) for a, b in T]))
        nodi = fine * np.unique(np.round([v for t in T for v in t], 6))
        self.nodi = nodi[[0, -1]]
        self.X = self._retta(q)
        if len(nodi) > 2:
            E = (1 - self.frazione(q)) / (1 - self.h)
            if E.min() < self.ACCETTATA[0] or E.max() > self.ACCETTATA[1]:
                una, self.nodi = (self.nodi, self.X), nodi
                self.X = self._retta(q)
                F = (1 - self.frazione(q)) / (1 - self.h)
                fuori = lambda e: max(self.MINIMA - e.min(), 0) + max(e.max() - self.MASSIMA, 0)
                if fuori(F) > 0.5 * fuori(E):                         # il gomito non serve a niente: è la punta a essere stretta
                    self.nodi, self.X = una

    def _retta(self, q):
        """Posizione della cerniera ai nodi, dalle ascisse q delle parti mobili."""
        c, ba = np.interp(q, self.y, self.c), np.interp(q, self.y, self.ba)
        A = np.stack([np.interp(q, self.nodi, e) for e in np.eye(len(self.nodi))], 1)
        k, E = 1 / np.sqrt(c), 1 - self.h
        voluta = (ba + self.h * c) * k
        # (peso, limite, verso): minimi quadrati, con un peso forte dove si supera un limite
        limiti = [(100.0, (ba + c * (1 - self.MINIMA * E)) * k, 1), (100.0, (ba + c * (1 - self.MASSIMA * E)) * k, -1), (3000.0, (ba + c * self.LAMA) * k, 1)]
        A = A * k[:, None]

        def costo(X):
            x = A @ X
            return ((x - voluta) ** 2).sum() + sum(P**2 * (np.maximum(v * (x - L), 0) ** 2).sum() for P, L, v in limiti)
        X = np.linalg.lstsq(A, voluta, rcond=None)[0]
        for _ in range(60):                                           # Newton: il costo è convesso, il passo si dimezza finché scende
            x = A @ X
            attivi = [(P, L, v * (x - L) > 0) for P, L, v in limiti]
            M = np.concatenate([A, *(P * A[i] for P, _, i in attivi)])
            d = np.linalg.lstsq(M, np.concatenate([voluta, *(P * L[i] for P, L, i in attivi)]), rcond=None)[0] - X
            prima, passo = costo(X), 1.0
            while passo > 1e-4 and costo(X + passo * d) > prima:
                passo /= 2
            if passo <= 1e-4 or abs(d).max() < 1e-9 * self.y[-1]:
                break
            X = X + passo * d
        return X

    def x(self, y):
        """Posizione della cerniera; oltre le parti mobili la retta prosegue."""
        y, N, X = np.asarray(y, float), self.nodi, self.X
        prima, dopo = (X[1] - X[0]) / (N[1] - N[0]), (X[-1] - X[-2]) / (N[-1] - N[-2])
        return np.interp(y, N, X) + np.minimum(y - N[0], 0) * prima + np.maximum(y - N[-1], 0) * dopo

    def frazione(self, y):
        """Parte di corda davanti alla cerniera."""
        return np.clip((self.x(y) - np.interp(y, self.y, self.ba)) / np.interp(y, self.y, self.c), 0.4, 0.96)

    def corda_mobile(self, y):
        """Quanto è profonda la parte mobile, nell'unità di y."""
        return (1 - self.frazione(y)) * np.interp(y, self.y, self.c)


def _passi_cerniera(cern, h, passo=0.04):
    """Le polari con flap si calcolano solo a cerniere distanti `passo`, a partire da quella di riferimento, e in mezzo si interpola.
    Restituisce coppie (cerniera, peso di ogni striscia); con la cerniera a percentuale costante ce n'è una sola."""
    u = (np.asarray(cern) - h) / passo
    u = np.where(abs(u - np.rint(u)) < 1e-3, np.rint(u), u)
    i = np.floor(u)
    return [(float(np.clip(h + j * passo, 0.3, 0.97)), np.where(i == j, 1 - (u - i), 0) + np.where(i + 1 == j, u - i, 0)) for j in np.unique(np.r_[i, i[u > i] + 1])]


def appoggio_deriva(p, t):
    """Frazione della corda di radice della deriva centrale che poggia sulla fusoliera (senza coda)."""
    s = t.sup[0]
    ba = s.x_ca + float(s.q.ba(0))
    return float(np.clip((p.fus_lunghezza / 1000 - ba) / s.q.cr, 0, 1))


def braccio_deriva(p):
    """Braccio più lungo con cui la deriva centrale finisce entro la coda della fusoliera; se non ci sta, quello che sporge meno."""
    q = p.copia()
    w = geometria_ala(espandi(q))
    fine = []
    for l in np.arange(0.02 * w.b, p.fus_lunghezza / 1000, 0.002):
        q.braccio_v = 1000 * l / p.fus_lunghezza
        s = geometria_coda(q, w).sup[0]
        fine.append((s.x_ca + float(s.q.ba(0)) + s.q.cr - p.fus_lunghezza / 1000, q.braccio_v))
    dentro = [b for e, b in fine if e <= 0]
    return round(max(dentro) if dentro else min(fine)[1], 3)


def monta_deriva(p, tipo):
    """Cambia il tipo di deriva. Senza coda adatta anche la fusoliera dietro l'ala: ala e componenti restano dove sono."""
    p.deriva_tipo = tipo
    if not p.senza_coda:
        return
    tipica = consigliata(p)[1]
    if tipo == "Centrale":
        p.fus_lunghezza = float(max(p.fus_lunghezza, tipica))
        p.braccio_v = braccio_deriva(p)
    else:
        p.fus_lunghezza = float(min(p.fus_lunghezza, max(tipica, round(p.x_ala + 1.05 * p.sezioni[0].corda))))
    forme = ("Gondola", "Affusolata")
    if p.fus_forma in forme:
        p.fus_forma = forme[tipo == "Centrale"]


def cambia_config(p, config):
    """Cambia configurazione. Da senza coda la coda parte da zero: servono volumi, braccio e una fusoliera che ci arrivi, altrimenti i piani hanno area nulla."""
    prima, p.config = p.config, config
    if config == prima or p.senza_coda or p.vht > 0:
        return
    c = CATEGORIE["Canard" if config == "Canard" else "Trainer / divertimento" if p.motore else "Aliante da termica"]
    p.vht, p.vvt, p.braccio = c["vht"], max(p.vvt, c["vvt"]), c["braccio"]
    if p.fus_forma == "Gondola":
        p.fus_forma = "Affusolata"
    L = consigliata(p)[1]
    if L > p.fus_lunghezza:
        cambia_lunghezza(p, float(L))
    if config == "Canard":                                          # il canard sta davanti: l'ala va indietro
        p.x_ala, p.braccio_v = max(p.x_ala, round(p.fus_lunghezza - 1.3 * p.sezioni[0].corda, 1)), 0.185


def radice_coda(p):
    """(bordo d'attacco, corda) alla radice del piano che poggia in fondo alla fusoliera [mm]; None con le derive alle estremità dell'ala."""
    t = geometria_coda(p, geometria_ala(espandi(p)))
    sup = [f for f in t.sup if abs(f.y) < 1e-6 and f.nome != "Canard" and not (f.ruolo == "h" and t.tipo in ("A T", "A croce"))]
    if not sup:
        return None
    f = max(sup, key=lambda f: f.x_ca + float(f.q.ba(0)) + f.q.cr)
    return 1000 * (f.x_ca + float(f.q.ba(0))), 1000 * f.q.cr


def appoggio_coda(p):
    """Frazione della corda di radice della coda che sta sopra la fusoliera; negativa se la coda è staccata, oltre 1 se la fusoliera la supera."""
    c = radice_coda(p)
    return None if c is None else (p.fus_lunghezza - c[0]) / c[1]


def allinea_coda(p, L):
    """Porta la fusoliera a L [mm] lavorando solo dietro l'ala: ala, piani di coda e bracci in mm restano dove sono."""
    L = round(float(max(L, p.x_ala + 0.5 * p.sezioni[0].corda)), 1)
    prima, d = p.fus_lunghezza, L - p.fus_lunghezza
    p.braccio, p.braccio_v = p.braccio * prima / L, p.braccio_v * prima / L
    for c in p.componenti:
        if c[2] - c[3] / 2 >= p.x_ala + p.sezioni[0].corda:           # quelli in coda la seguono
            c[2] = round(c[2] + d, 1)
    p.fus_lunghezza = L


def deriva_nell_elica(p, t=None):
    """Di quanti mm la deriva centrale entra nel giro dell'elica spingente, che sta subito dietro la fusoliera; 0 se è libera."""
    if not p.motore or p.ventola or p.config != "Canard" or p.deriva_tipo == "Alle estremità":
        return 0.0
    t = t or geometria_coda(p, geometria_ala(espandi(p)))
    s = next(f for f in t.sup if f.ruolo == "v")
    return max(1000 * (s.x_ca + float(s.q.ba(0)) + s.q.cr) - p.fus_lunghezza, 0.0)


def libera_elica(p):
    """Allunga la fusoliera quanto basta perché l'elica spingente giri dietro il timone."""
    if (d := deriva_nell_elica(p)) > 0:
        allinea_coda(p, p.fus_lunghezza + d + 3)


def segui_coda(p, ex):
    """Dopo una modifica della pianta alare (da `ex` a `p`) la coda si sposta con il 25% CMA: la fusoliera la segue.

    La fine della fusoliera resta alla stessa distanza dal bordo d'uscita della coda. Restituisce True se è cambiata.
    """
    pianta = lambda q: [(s.y, s.corda, s.x_ba) for s in q.sezioni] + [q.pianta] + ([q.pianta_corda, q.pianta_x, q.pianta_y, q.pianta_rif, q.pianta_rif_e, q.pianta_freccia, q.piega_x, q.piega_y, q.pianta_dis.get("ba"), q.pianta_dis.get("bu")] if q.pianta == "Curva" else [])
    pianta_ = lambda q: (pianta(q), distanza_ali(q))
    altro = lambda q: (q.fus_lunghezza, q.braccio, q.braccio_v, q.config, q.coda_tipo, q.deriva_tipo)
    if pianta_(p) == pianta_(ex) or altro(p) != altro(ex) or p.verifica() or ex.verifica():
        return False
    a, b = radice_coda(ex), radice_coda(p)
    if b is None or a is None:
        return False
    d = sum(b) - sum(a)
    if abs(d) < 0.05:
        return False
    allinea_coda(p, p.fus_lunghezza + d)
    return True


def _stazioni(y_sez, n):
    """Bordi delle strisce sulla semiala: sezioni di progetto + infittimento verso l'estremità."""
    b = y_sez[-1]
    base = b * np.sin(np.linspace(0, np.pi / 2, n + 1))
    tieni = [q for q in base if np.min(abs(np.asarray(y_sez) - q)) > 0.35 * b / n]
    return np.unique(np.concatenate([y_sez, tieni]))


def _simmetrica(y, *campi):
    return np.concatenate([-y[:0:-1], y]), *[np.concatenate([q[:0:-1], q]) for q in campi]


# ------------------------------------------------------------------ modello
class Modello:
    """Reticolo + tabelle polari di un progetto, per una fase di volo (deflessione flap)."""

    def __init__(self, p: Progetto, n=16, nc=5, curva=False):
        self.p = p
        self.w = w = geometria_ala(p)
        self.t = t = geometria_coda(p, w)
        self.rho, self.nu = atmosfera(p.quota)
        self.W = p.massa / 1000 * G0
        self.profili = [con_bordo(carica(s.profilo, p.profili_personali), p.bordo_ala, s.corda) for s in p.sezioni]
        self.coda_base = carica(p.profilo_coda, p.profili_personali)
        # Il bordo d'uscita ha spessore costante in mm: per le polari di ogni piano di coda basta la corda media
        self.prof_sup = [self.profilo_coda(1000 * f.q.cma) for f in t.sup]
        self.cerniere = Cerniere(p, w.y, w.c, w.x)
        x0 = p.x_ala / 1000
        z0 = p.z_ala / 1000
        svr = np.radians([s.svergolo for s in p.sezioni])

        # Ali a curva: strisce regolari, senza seguire le sezioni fitte (passi irregolari sporcano la resistenza indotta)
        ys = w.semi * np.sin(np.linspace(0, np.pi / 2, n + 5)) if curva else _stazioni(w.y, n)
        f = lambda v: np.interp(ys, w.y, v)
        Y, X, Z, C, TW = _simmetrica(ys, x0 + f(w.x), z0 + f(w.z), f(w.c), f(svr))
        # Semiali distanziate: la prima striscia di ogni lato arriva in mezzeria, perché dentro la fusoliera la portanza continua. Una striscia centrale
        # a parte, sottile, manderebbe i suoi vortici contro la coda e il punto neutro salterebbe da una larghezza all'altra
        Y = Y + np.sign(Y) * w.y0
        ym = (Y[1:] + Y[:-1]) / 2
        ym = np.sign(ym) * np.maximum(abs(ym) - w.y0, 1e-6)          # distanza dalla radice della semiala, con il segno del lato
        self.i_sez = np.clip(np.searchsorted(w.y, abs(ym), side="right") - 1, 0, len(w.y) - 2)
        self.peso = np.clip((abs(ym) - w.y[self.i_sez]) / np.diff(w.y)[self.i_sez], 0, 1)
        self.eta = ym / w.semi
        # Nell'ultimo 5% di una punta arrotondata il calcolo per profili non vale: non decide lo stallo
        self.utili = abs(self.eta) < 0.95 if curva else np.ones(len(ym), bool)

        def pend(k, a, b):
            i, q = self.i_sez[k], self.peso[k]
            z = lambda s: (self.profili[s].linea_media(b) - self.profili[s].linea_media(a)) / (b - a)
            return (1 - q) * z(i) + q * z(i + 1) - (TW[k] + TW[k + 1]) / 2

        R = self.R = Reticolo()
        self.s_ala = R.aggiungi(X, Y, Z, C, pend, nc)
        e = abs(self.eta)
        al = tratto_alettoni(p) or (2.0, 2.0)                         # senza alettoni nessuna striscia
        self.in_alettone = (e >= al[0]) & (e <= al[1])
        # Quota di ogni striscia che si muove nelle fasi di volo, da 0 a 1
        y0, y1 = ((g(abs(Y[:-1]), abs(Y[1:])) - w.y0) / w.semi for g in (np.minimum, np.maximum))
        lati = self.cerniere.nodi[[0, -1]]
        self.cern = self.cerniere.frazione(np.clip(abs(ym), *lati))   # di ogni striscia dell'ala
        self.passi_cern = _passi_cerniera(self.cern, self.cerniere.h)
        self.bordi = y0, y1                                          # delle strisce, in frazioni della semiala: negativo = dentro la fusoliera
        self.fuori = (y1 - np.maximum(y0, 0)) / (y1 - y0)             # parte di striscia che esce dalla fusoliera
        self.parte_flap = sum(np.clip(np.minimum(y1, b) - np.maximum(y0, a), 0, None) for a, b in tratti_fasi(p)) / (y1 - y0)
        # comando positivo = rollio a destra: alettone sinistro giù, destro su
        R.comando("alettoni", self.s_ala[self.in_alettone], self.cern[self.in_alettone], -np.sign(ym[self.in_alettone]))
        self._coda(R, t, x0)
        R.risolvi(w.S, w.cma, w.b, x0 + w.xca)
        self._stabilita()

    def profilo_coda(self, corda):
        """Profilo dei piani di coda dove la corda è `corda` [mm]."""
        return con_bordo(self.coda_base, self.p.bordo_coda, corda)

    def _coda(self, R, t, x0):
        p = self.p
        piatto = lambda *a: 0.0
        n = 7
        strisce = lambda q: q.stazioni(n + 1) if isinstance(q, K.Ellisse) else np.linspace(0, 1, n + 1)
        cern_e, cern_d = 1 - p.eq_corda, 1 - p.dir_corda
        self.sup_coda, self.s_orizz = [], None
        for f in t.sup:
            q = f.q
            if f.ruolo == "v":
                u = strisce(q)
                ids = R.aggiungi(f.x_ca + q.ba(u), 0 * u + f.y, f.z + u * q.b, q.corda(u), piatto, 4)
                if not p.deriva_fissa:
                    R.comando("direzionale", ids, cern_d)
            else:
                u = strisce(q)
                Y, C, X = _simmetrica(u * q.b / 2, q.corda(u), f.x_ca + q.ba(u))
                d = np.radians(f.diedro)
                # Linea media del profilo solo per il canard, che lavora sempre in portanza
                k = self.coda_base.linea_media
                curva = (lambda _, a, b: float(k(b) - k(a)) / (b - a)) if t.tipo == "Canard" else piatto
                ids = R.aggiungi(X, Y * np.cos(d), f.z + abs(Y) * np.sin(d), C, curva, 4)
                R.comando("coda", ids, 0.0)
                R.comando("equilibratore", ids, 0.0 if p.tutto_mobile else cern_e)
                if f.ruolo == "vv":
                    R.comando("direzionale", ids, cern_e, np.sign((Y[1:] + Y[:-1]) / 2))
                self.s_orizz, self.prof_orizz = ids, self.prof_sup[len(self.sup_coda)]
                # Canard a punta tonda: l'ultimo 10% dell'apertura (circa il 5% della superficie, a Re bassissimi) non decide lo stallo
                self.utili_orizz = abs(Y[1:] + Y[:-1]) / q.b < 0.90 if isinstance(q, K.Ellisse) else np.ones(len(ids), bool)
            self.sup_coda.append(ids)
        if p.senza_coda:                                            # elevoni: stesse superfici degli alettoni
            R.comando("equilibratore", self.s_ala[self.in_alettone], self.cern[self.in_alettone])

    def _stabilita(self):
        p, w, t, R = self.p, self.w, self.t, self.R
        L = p.fus_lunghezza / 1000
        xr = (p.x_ala / 1000 + w.c[0] / 4) / L
        self.cm_fus = K.momento_fusoliera(xr, larghezza(p) / 1000, L, w.S, w.cma)
        # Punto neutro dal reticolo (+ fusoliera) e dalle formule del PDF, in frazioni di CMA
        self.hn = 0.25 - (R.Cm[1] + self.cm_fus) / R.CL[1]
        self.a_w = K.pendenza(w.AR, w.tan_fr)
        self.a_t = 0.0 if t.tipo == "Senza coda" else K.pendenza(t.pan_v.AR if t.tipo == "A V" else t.h.AR)
        self.eta_t = 1.0 if t.tipo in ("A T", "Canard") else 0.9
        if t.tipo in ("Canard", "Senza coda"):                      # stessa formula, senza deflessione della scia dell'ala
            a = self.a_w + self.a_t * t.Sh / w.S
            self.hn_pdf = float(0.25 - self.cm_fus / a - t.vht * self.a_t / a)
        else:
            self.hn_pdf = float(K.punto_neutro(t.vht, t.Sh / w.S, self.a_w, self.a_t, w.AR, self.eta_t, self.cm_fus))
        if p.cg_auto:
            self.h = self.hn - p.ms / 100
        else:
            self.h = (p.cg / 1000 - w.xba) / w.cma
        self.ms = self.hn - self.h
        self.cg = w.xba + self.h * w.cma
        self.dx = (self.h - 0.25)                                    # braccio CG rispetto al 25% CMA
        self.Cm_cg = R.Cm + R.CL * self.dx
        self.Cm_cg[1] += self.cm_fus
        # Direzionale: deriva dal reticolo, fusoliera con volume (corpo snello, fattore 0.9)
        tt = np.linspace(0, 1, 80)
        a, b, _, _ = sezione(p, tt)
        aree, giri = misure(p, tt)
        self.vol_fus = float(np.trapezoid(aree, tt)) * L
        dA = giri * np.hypot(np.gradient(tt * L), np.gradient((a + b) / 2))
        self.S_bagn = float(np.sum(dA))
        self.x_guscio = float(np.sum(dA * tt * L) / self.S_bagn)
        self.fin = L / np.sqrt(larghezza(p) * p.fus_altezza / 1e6)
        self.Cn_beta = R.Cn[4] + R.CY[4] * self.dx * w.cma / w.b - 0.9 * 2 * self.vol_fus / (w.S * w.b)


def cd_fusoliera(m: Modello, V):
    """CD riferito all'ala: attrito turbolento su area bagnata con fattore di forma."""
    Re = V * m.p.fus_lunghezza / 1000 / m.nu
    cf = 0.455 / np.log10(Re) ** 2.58
    ff = 1 + 60 / m.fin**3 + m.fin / 400
    return cf * ff * m.S_bagn / m.w.S


def cd_carrello(m: Modello):
    """CD del carrello fisso. Quello retrattile in volo è chiuso: lo apre solo il simulatore."""
    from .fusoliera import carrello
    return carrello(m.p).cda / m.w.S if m.p.con_ruote and m.p.carrello_tipo == "Fisso" else 0.0


def analizza_fase(m: Modello, V, gradi_flap, calett, avanza=nessuno):
    """Resistenze lungo le velocità V per una posizione dei flap. calett = calettamento coda [rad]."""
    p, w, R = m.p, m.w, m.R
    V = np.asarray(V, float)
    q = 0.5 * m.rho * V**2
    CL = m.W / (q * w.S)
    base = np.zeros(len(CASI))
    base[0], base[2] = 1.0, calett
    if p.senza_coda:
        gradi_flap = 0.0                                             # il bordo d'uscita serve già all'equilibrio
    g_fl, CL_fl, Cm_fl = _caso_flap(m, gradi_flap)
    Mx = np.array([[R.CL[1], R.CL[3]], [m.Cm_cg[1], m.Cm_cg[3]]])
    noto = np.stack([CL - R.CL @ base - CL_fl, 0 * CL - m.Cm_cg @ base - Cm_fl])
    alfa, eq = np.linalg.solve(Mx, noto)
    gs = R.gs @ base + g_fl                                        # circolazione costante (strisce)
    gam = gs[:, None] + R.gs[:, 1:2] * alfa + R.gs[:, 3:4] * eq     # (strisce, V)
    CDi = np.einsum("iv,ij,jv->v", gam, R.D, gam)
    s = R.strisce
    cl = 2 * gam / s["corda"][:, None]
    Re = V * s["corda"][:, None] / m.nu
    peso = (s["corda"] * s["ds"] / w.S)[:, None]
    ia = m.s_ala
    kw = dict(ncrit=p.ncrit)
    cd = np.zeros_like(cl)
    clmax = np.zeros((len(ia), len(V)))
    for j, prof in enumerate(m.profili):
        avanza(j / (len(m.profili) + 1), tr("Calcolo il modello"))             # quasi tutto il tempo va nelle polari
        pj = np.where(m.i_sez == j, 1 - m.peso, 0) + np.where(m.i_sez + 1 == j, m.peso, 0)
        k = pj > 0
        if k.any():
            # Dove si muove solo una parte della striscia il profilo è una media tra quello con flap e quello neutro
            f = m.parte_flap[k, None] if gradi_flap else 1.0
            casi = [(f * (q[k, None] if gradi_flap else 1.0), gradi_flap, c) for c, q in (m.passi_cern if gradi_flap else m.passi_cern[:1])]
            for quota, g, c in (*casi, (1 - f, 0.0, 0.75)):
                if np.any(quota > 0):
                    cd[ia[k]] += pj[k, None] * quota * prof.cd_da_cl(cl[ia[k]], Re[ia[k]], **kw, flap=g, cerniera=c)
                    clmax[k] += pj[k, None] * quota * prof.cl_limiti(Re[ia[k]], **kw, flap=g, cerniera=c)[1]
    if p.senza_coda:
        _elevoni(m, np.degrees(eq), cl, Re, cd, clmax)
    kwt = dict(ncrit=min(p.ncrit, 7))                               # coda nella scia: aria più turbolenta
    for ids, prof in zip(m.sup_coda, m.prof_sup):
        cd[ids] = prof.cd_da_cl(cl[ids], Re[ids], **kwt)
    CDp_ala = (cd[ia] * peso[ia]).sum(0)
    idc = np.concatenate(m.sup_coda)
    CDp_coda = (cd[idc] * peso[idc]).sum(0)
    CDf = cd_fusoliera(m, V)
    CDx = (CDp_ala + CDp_coda + CDf) * p.resistenza_extra / 100 + cd_carrello(m)
    CD = CDi + CDp_ala + CDp_coda + CDf + CDx
    marg = marg_ala = (clmax - cl[ia])[m.utili].min(0)
    marg_can = None
    if m.t.tipo == "Canard":
        k = m.s_orizz
        marg_can = (m.prof_orizz.cl_limiti(Re[k], **kwt)[1] - cl[k])[m.utili_orizz].min(0)
        marg = np.minimum(marg_ala, marg_can)
    return NS(V=V, CL=CL, CD=CD, CDi=CDi, CDala=CDp_ala, CDcoda=CDp_coda, CDfus=CDf, CDextra=CDx, LD=CL / CD,
              caduta=CD / CL * V, alfa=np.degrees(alfa), eq=np.degrees(eq), cl=cl[ia], Re=Re[ia], clmax=clmax,
              margine=marg, marg_ala=marg_ala, marg_can=marg_can, D=CD * q * w.S, flap=gradi_flap)


def _elevoni(m, eq, cl, Re, cd, clmax):
    """Corregge cd e clmax delle strisce con elevone: la deflessione cambia il profilo, non solo la portanza."""
    griglia = np.array([-16.0, -12, -8, -4, 0, 4, 8, 12])
    e = np.clip(eq, griglia[0], griglia[-1] - 1e-6)
    i = np.clip(np.searchsorted(griglia, e, side="right") - 1, 0, len(griglia) - 2)
    f = (e - griglia[i]) / 4
    for j, prof in enumerate(m.profili):
        pj = np.where(m.i_sez == j, 1 - m.peso, 0) + np.where(m.i_sez + 1 == j, m.peso, 0)
        k = np.where((pj > 0) & m.in_alettone)[0]
        if not len(k):
            continue
        ids = m.s_ala[k]
        for g in np.unique(np.concatenate([i, i + 1])):
            q = np.where(i == g, 1 - f, 0) + np.where(i + 1 == g, f, 0)
            for c, passo in m.passi_cern:
                z = passo[k, None]
                if not griglia[g] or not np.any(z > 0):
                    continue
                kw = dict(ncrit=m.p.ncrit, flap=float(griglia[g]), cerniera=c)
                k0 = dict(kw, flap=0.0)
                cd[ids] += pj[k, None] * q * z * (prof.cd_da_cl(cl[ids], Re[ids], **kw) - prof.cd_da_cl(cl[ids], Re[ids], **k0))
                clmax[k] += pj[k, None] * q * z * (prof.cl_limiti(Re[ids], **kw)[1] - prof.cl_limiti(Re[ids], **k0)[1])


def _caso_flap(m: Modello, gradi):
    """Contributo del flap simmetrico (metodo di sovrapposizione sulla stessa matrice)."""
    ns = len(m.R.strisce["corda"])
    if not gradi:
        return np.zeros(ns), 0.0, 0.0
    if not hasattr(m, "_flap_unit"):
        m._flap_unit = m.R.caso_extra(m.s_ala, m.cern, m.parte_flap)
    g, CL, Cm = m._flap_unit
    d = np.radians(gradi)
    return g * d, CL * d, (Cm + CL * m.dx) * d


def calettamento(m: Modello, V):
    """Calettamento della coda che lascia l'elevatore a zero alla velocità V con flap neutro."""
    R = m.R
    CL = m.W / (0.5 * m.rho * V**2 * m.w.S)
    if m.p.senza_coda:                                               # nessun piano da calettare: equilibrano gli elevoni
        M = np.array([[R.CL[1], R.CL[3]], [m.Cm_cg[1], m.Cm_cg[3]]])
        return 0.0, np.linalg.solve(M, [CL - R.CL[0], -m.Cm_cg[0]])[0]
    M = np.array([[R.CL[1], R.CL[2]], [m.Cm_cg[1], m.Cm_cg[2]]])
    alfa, i = np.linalg.solve(M, [CL - R.CL[0], -m.Cm_cg[0]])
    return i, alfa


@dataclass
class Risultati:
    m: Modello
    fasi: dict
    inviluppo: NS
    Vs: float
    CLmax: float
    V_eff: float
    LD_max: float
    V_min: float
    caduta_min: float
    calett: float
    alfa_prog: float
    p0: Progetto = None                                             # progetto come lo vede l'utente
    avvisi: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)


def _stallo(f):
    """Velocità più bassa a cui nessuna striscia supera il clmax locale."""
    ok = f.margine > 0
    if ok.all():
        return f.V[0], f.CL[0]
    if not ok.any():
        return f.V[-1], f.CL[-1]
    i = int(np.argmax(ok))
    if i == 0:
        return f.V[0], f.CL[0]
    a = -f.margine[i - 1] / (f.margine[i] - f.margine[i - 1])
    V = f.V[i - 1] + a * (f.V[i] - f.V[i - 1])
    return V, f.CL[i] * (f.V[i] / V) ** 2


def _picco(x, y):
    """Massimo con interpolazione parabolica: rende l'obiettivo regolare per l'ottimizzatore."""
    i = int(np.nanargmax(y))
    if 0 < i < len(y) - 1 and np.isfinite(y[i - 1:i + 2]).all():
        a, b, c = np.polyfit(x[i - 1:i + 2] - x[i], y[i - 1:i + 2], 2)
        if a < 0:
            d = np.clip(-b / (2 * a), x[i - 1] - x[i], x[i + 1] - x[i])
            return float(x[i] + d), float(c + b * d + a * d * d)
    return float(x[i]), float(y[i])


def analizza(p: Progetto, n=16, nv=60, veloce=False, avanza=nessuno) -> Risultati:
    err = p.verifica()
    if err:
        raise ValueError(" ".join(err))
    p0, p = p, espandi(p)                                           # ali a curva: sezioni fitte per il calcolo
    m = Modello(p, n=n, curva=p0.pianta == "Curva")
    V1 = np.sqrt(2 * m.W / (m.rho * m.w.S))                        # velocità a CL = 1
    V = V1 * np.geomspace(0.72, 5.6 if p.ventola else 4.2 if p.motore else 3.6, nv)
    # Calettamento riferito a CL = 0.6 (alianti) o 0.3 (acrobatici/trainer)
    Vp = V1 / np.sqrt(0.3 if p.sportivo else 0.6)
    calett, alfa_p = calettamento(m, Vp)
    if p.senza_coda or not tratti_fasi(p):
        gradi = dict(termica=0.0, crociera=0.0, veloce=0.0)
    else:
        gradi = dict(termica=p.flap_termica, crociera=p.flap_crociera, veloce=p.flap_veloce)
    fasi, visti, diverse = {}, {}, len(set(gradi.values()))
    for k in FASI:
        if gradi[k] not in visti:
            visti[gradi[k]] = analizza_fase(m, V, gradi[k], calett, tratto(avanza, 0.1 + 0.8 * len(visti) / diverse, 0.1 + 0.8 * (len(visti) + 1) / diverse))
        fasi[k] = visti[gradi[k]]
    # Inviluppo: a ogni velocità la posizione di flap migliore, solo dove l'ala non è stallata
    F = list(visti.values())
    CD = np.array([np.where(f.margine > 0, f.CD, np.inf) for f in F])
    ib = CD.argmin(0)
    cdm = CD.min(0)
    CL = F[0].CL
    with np.errstate(divide="ignore", invalid="ignore"):
        inv = NS(V=V, CD=cdm, LD=np.where(np.isfinite(cdm), CL / cdm, np.nan),
                 caduta=np.where(np.isfinite(cdm), cdm / CL * V, np.nan), CL=CL, flap=np.array([f.flap for f in F])[ib])
    Vs, CLmax = min((_stallo(f) for f in F), key=lambda q: q[0])
    if not np.isfinite(cdm).any():
        raise ValueError(tr("L'ala risulta stallata a ogni velocità: controlla massa, corde e profili."))
    (Ve, LDm), (Vc, wm) = _picco(V, inv.LD), _picco(V, -inv.caduta)
    r = Risultati(m, fasi, inv, Vs, CLmax, Ve, LDm, Vc, -wm, np.degrees(calett), np.degrees(alfa_p), p0)
    if not veloce:
        _extra(r)
        _avvisi(r)
    return r


def _extra(r: Risultati):
    m, p, w, t = r.m, r.m.p, r.m.w, r.m.t
    e = r.extra
    e["carico"] = p.massa / (w.S * 100)
    # Stabilità a spirale (criterio di Blaine Rawdon): B = braccio/apertura * diedro equivalente / CL
    CLt = m.W / (0.5 * m.rho * r.V_min**2 * w.S)
    e["B"] = t.l_v / w.b * w.diedro_eq / CLt
    # Rollio stazionario: efficacia viscosa degli alettoni 0.75 rispetto al reticolo
    V = r.V_eff if not p.motore else max(r.V_eff, 1.8 * r.Vs)
    clp = m.R.Cl[5]                                                 # per p con V = 1
    pr = -0.75 * m.R.Cl[6] * np.radians(p.alettone_gradi) / clp * V if clp else 0
    e["rollio"], e["V_rollio"] = abs(np.degrees(pr)), V
    if p.motore:
        Vp = p.v_spinta
        T = np.maximum(p.spinta / 1000 * G0 * (1 - r.inviluppo.V / Vp), 0)
        D = np.where(np.isfinite(r.inviluppo.CD), r.inviluppo.CD * 0.5 * m.rho * r.inviluppo.V**2 * w.S, np.nan)
        ecc = T - D
        e["T"], e["D"], e["Vp"] = T, D, Vp
        sal = ecc * r.inviluppo.V / m.W
        ok = np.isfinite(ecc)
        e["salita"] = float(np.nanmax(sal))
        if (ecc[ok] > 0).any():
            i = np.where(ok & (ecc > 0))[0][-1]
            e["Vmax"] = float(np.interp(0, [-ecc[i], -ecc[i + 1]], [r.inviluppo.V[i], r.inviluppo.V[i + 1]])
                              if i + 1 < len(ecc) and np.isfinite(ecc[i + 1]) else r.inviluppo.V[i])
        e["sp"] = p.spinta / p.massa


def _it(v, d=1):
    return decimali(f"{v:.{d}f}")


class Avviso(str):
    """Frase di avviso; `rimedio` nomina la correzione automatica che si può provare (vedi rimedi.py), "" se non c'è."""
    rimedio = ""

    def __new__(cls, testo, rimedio=""):
        q = super().__new__(cls, testo)
        q.rimedio = rimedio
        return q


def elevoni_massimi(p) -> float:
    """Gradi di elevoni alla massima efficienza oltre i quali la resistenza pesa. Senza freccia solo loro equilibrano l'ala, e il margine statico serve a smorzare il beccheggio."""
    return 7.0 if p.categoria == "Tuttala dritta" else 5.0


def elevoni_crociera(r) -> float:
    """Elevoni [gradi] alla massima efficienza, negativi in su."""
    f = r.fasi["crociera"]
    return float(f.eq[int(np.argmin(abs(f.V - r.V_eff)))])


def _avvisi(r: Risultati):
    m, p, w, t = r.m, r.m.p, r.m.w, r.m.t
    a = r.avvisi
    L = p.fus_lunghezza / 1000
    if p.senza_coda and p.deriva_tipo == "Centrale" and (q := appoggio_deriva(p, t)) < 0.6:
        a.append(Avviso(tr("Deriva centrale: solo il {}% della radice poggia sulla fusoliera. Allunga la fusoliera o cambia il braccio della deriva.", format(100 * q, ".0f")), "appoggio"))
    for s in t.sup:
        naso = s.x_ca + float(s.q.ba(0))
        d = naso - L
        if d > 0.02 and abs(s.y) < 1e-6:
            a.append(tr("{}: cade {} mm oltre la fine della fusoliera. Allunga la fusoliera, avanza l'ala o riduci il braccio.", s.nome, format(1000 * d, ".0f")))
        if naso < 0:
            a.append(tr("{}: sporge {} mm davanti al naso. Riduci il braccio o arretra l'ala.", s.nome, format(-1000 * naso, ".0f")))
    if (d := deriva_nell_elica(p, t)) > 0.5:
        a.append(tr("{}: sporge {} mm dietro la fusoliera e l'elica la tocca. Porta la fusoliera ad almeno {} mm, oppure usa una deriva più snella o le winglet.", next(f.nome for f in t.sup if f.ruolo == 'v'), format(d, ".0f"), format(p.fus_lunghezza + d + 1, ".0f")))
    fc = r.fasi["crociera"]
    if t.tipo == "Canard":
        i = int(np.argmin(abs(fc.V - r.Vs)))
        if fc.marg_ala[i] < fc.marg_can[i] + 0.03:
            a.append(tr("L'ala stalla insieme o prima del canard: il muso può alzarsi di colpo. Avanza il baricentro, riduci il canard o usa un profilo con clmax più alto sull'ala."))
    if p.senza_coda:
        e, dritta = elevoni_crociera(r), p.categoria == "Tuttala dritta"
        if abs(e) > elevoni_massimi(p):                               # meno margine statico li abbasserebbe, ma il beccheggio non si smorza più
            testo = tr("Elevoni a {}° alla massima efficienza: molta resistenza. ", _it(e))
            a.append(Avviso(testo + tr("Serve un profilo più autostabile") + ("." if dritta else tr(" o più svergolo negativo con freccia.")), "elevoni") if e < 0 else
                     testo + tr("Serve un profilo meno autostabile") + ("." if dritta else tr(" o meno svergolo negativo.")))
    if m.ms < 0:
        a.append(tr("Baricentro dietro il punto neutro: il modello è instabile in beccheggio."))
    elif m.ms < 0.02:
        a.append(tr("Margine statico {}%: sotto il 2% indicato nel PDF come minimo tipico.", _it(100 * m.ms)))
    if abs(m.hn - m.hn_pdf) > 0.08:
        a.append(tr("Punto neutro: reticolo {}% CMA, formule del PDF {}%. Prova prima con il baricentro più avanzato dei due.", format(100 * m.hn, ".0f"), format(100 * m.hn_pdf, ".0f")))
    if m.Cn_beta < 0.02:
        a.append(Avviso(tr("Stabilità direzionale bassa (Cnβ = {}/rad): valuta una deriva più grande.", _it(m.Cn_beta, 3)), "deriva"))
    if not p.motore and not p.senza_coda and w.diedro_eq > 0 and r.extra["B"] < 3:
        a.append(tr("Stabilità a spirale bassa (B = {}): ", _it(r.extra['B'])) + (tr("senza alettoni in virata tende a stringere: aggiungi diedro o riduci la deriva.") if p.senza_alettoni else tr("in virata serviranno gli alettoni.")))
    if tratto_alettoni(p) is None:
        if p.deriva_fissa:
            a.append(tr("Senza alettoni e con la deriva fissa il modello non può virare: togli la spunta «Deriva fissa»."))
        elif w.diedro_eq < 5:
            a.append(tr("Diedro equivalente {}°: senza alettoni è poco, il direzionale farebbe scivolare il modello più che inclinarlo. Nei RES è di 11-12°.", _it(w.diedro_eq)))
    if (q := tratto_freni(p)):
        dietro = 1000 * float(min(np.interp(v * w.semi, w.y, w.c) for v in q)) * (1 - p.freni_pos / 100) - p.freni_corda
        if dietro < (50 if p.categoria == "Aliante RES" else 5):
            a.append(tr("Aerofreni: tra la lama e il bordo d'uscita restano {} mm", format(dietro, ".0f")) + (tr(", nei RES ne servono almeno 50.") if p.categoria == "Aliante RES" else ".") + tr(" Spostali in avanti o falli più stretti."))
    if p.categoria == "Aliante RES" and p.apertura > 2000.5:
        a.append(tr("Apertura {} mm: nella classe RES il massimo è 2000.", format(p.apertura, ".0f")))
    f = r.fasi["termica"]
    i = int(np.argmin(abs(f.V - r.Vs)))
    j = int(np.argmin(np.where(m.utili, (f.clmax - f.cl)[:, i], np.inf)))
    if abs(m.eta[j]) > 0.75:
        a.append(Avviso(tr("Lo stallo parte al {}% della semiala, vicino all'estremità: ", format(100 * abs(m.eta[j]), ".0f")) + (tr("adatta i profili lungo l'ala (Ala > Profili), ") if p.config == "Classica" and not p.sportivo else "") + tr("aggiungi svergolo negativo o allarga la corda esterna."), "stallo"))
    # Nelle ali a curva la punta è solo un raccordo: conta la corda al 95% della semiala
    c_e = p.sezioni[-1].corda if r.p0.pianta != "Curva" else float(np.interp(0.95 * w.semi, w.y, w.c)) * 1000
    ReT = r.V_min * c_e / 1000 / m.nu
    if ReT < 40000:
        a.append(tr("Reynolds all'estremità {}k a bassa velocità: sotto 40k le polari calcolate sono poco affidabili.", format(ReT / 1000, ".0f")))
    # Bordo d'uscita grosso rispetto alla corda; le punte tonde non contano
    c_h = [1000 * float(f.q.corda(0.9 if isinstance(f.q, K.Ellisse) else 1.0)) for f in t.sup]
    for nome, T, c in (("dell'ala", p.bordo_ala, c_e), (tr("dei piani di coda"), p.bordo_coda, min(c_h, default=np.inf))):
        if T / c > 0.02:
            a.append(tr("Bordo d'uscita {}: {} mm sono il {}% della corda all'estremità ({} mm). Sopra il 2% la resistenza cresce in fretta: assottiglialo.", nome, _it(T), _it(100 * T / c), format(c, ".0f")))
    if p.carrello > 0:
        q = 0.5 * m.rho * (1.1 * r.Vs) ** 2
        v = K.vht_rotazione(p.carrello / 1000, m.W, q, w.S, w.cma)
        if v > t.vht:
            a.append(tr("Rotazione al decollo: serve Vht ≥ {}, ora è {}.", _it(v, 2), _it(t.vht, 2)))
    if p.ventola and (q := min(larghezza_a(p, t) for t in posto_ventola(p))) < (c := 1.10 * p.ventola_d + 2 * p.fus_parete):
        a.append(tr("Ventola da {} mm: con il suo condotto vuole {} mm e la fusoliera lì ne ha {}. Allarga la fusoliera o usa una ventola più piccola.", format(p.ventola_d, ".0f"), format(c, ".0f"), format(q, ".0f")))
    if p.motore and "Vmax" not in r.extra:
        a.append(tr("La spinta non basta per il volo livellato a nessuna velocità."))


def dati_forbici(r: Risultati):
    """Curve del diagramma a forbice (dia 17)."""
    m, w, t = r.m, r.m.w, r.m.t
    # momento dell'ala attorno al suo 25% CMA a portanza nulla
    R = m.R
    ia = 0
    cm_ac = float(R.CmS[ia, 0] - R.CmS[ia, 1] / R.CLs[ia, 1] * R.CLs[ia, 0])
    d = K.forbici(w.S, w.cma, t.l, m.a_w, m.a_t, w.AR, m.eta_t, m.cm_fus, m.p.ms / 100, cm_ac, r.CLmax)
    d["cm_ac"] = cm_ac
    return d

"""Dal ricalco di una foto o di un trittico al progetto: immagini in scala, contorni di fusoliera, ala e piani di coda, masse e baricentro.

Lo stato del ricalco è un dizionario semplice, salvato in `Progetto.ricalco`:
- "viste": {"pianta", "fianco"} -> {file, quad, lati, naso, coda, a, b, mm}: punti in pixel dell'immagine (raddrizzata, se c'è `quad`) e `mm` distanza vera tra a e b;
- "tracce": contorni in mm, con i nodi di `disegno.py`. "ala" e "h": {ba, bu} con (distanza dalla mezzeria, x dal naso); "v": {ba, bu} con (quota sull'asse, x dal naso);
  "lato": semilarghezza della fusoliera; "su", "giu": dorso e ventre; "ala_z": la corda di radice vista di fianco;
- il resto sono le scelte e le misure scritte dall'utente (`nuovo`).
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .avanzamento import nessuno, tratto
from .disegno import ANGOLO, CURVA, LINEA, LISCIO, TONDO_ALA, applica_ala, disegna_da_sezioni, ordina, spezzata, valuta
from .fusoliera import RICALCATA, Pchip, quota, sagome
from .progetto import Progetto, Sezione, esempio

TONDO_FUS = (True, False)
SEZIONI_FUS = {"Tonda": 2.0, "Arrotondata": 2.6, "Squadrata": 4.0}       # esponente della superellisse
POCO = 0.03                                                          # scarto [corda di radice] sotto cui un piano di coda resta un trapezio


# ------------------------------------------------------------------ immagini
def omografia(quad, lati):
    """Matrice 3x3 che porta i quattro punti `quad` [px], in giro, sugli spigoli di un rettangolo largo e alto `lati`."""
    w, h = lati
    A, b = [], []
    for (x, y), (u, v) in zip(quad, ((0, 0), (w, 0), (w, h), (0, h))):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    try:
        return np.append(np.linalg.solve(np.array(A, float), np.array(b, float)), 1.0).reshape(3, 3)
    except np.linalg.LinAlgError:
        raise ValueError(tr("I quattro punti sono allineati: mettili sugli spigoli del rettangolo.")) from None


def convesso(quad):
    """I punti girano sempre dalla stessa parte e nessuno sta su un lato."""
    P = np.array(quad, float)
    a, b = np.roll(P, -1, 0) - P, np.roll(P, -2, 0) - np.roll(P, -1, 0)
    s = (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / np.maximum(np.hypot(*a.T) * np.hypot(*b.T), 1e-9)
    return bool((s > 0.02).all() or (s < -0.02).all())


def raddrizza(I, quad, lati, massimo=2600):
    """(immagine senza prospettiva, pixel per mm). I: matrice (h, w, canali); vale solo per ciò che sta sul piano del rettangolo.

    Si tiene tutto quello che si vede, fino a otto volte il rettangolo: verso l'orizzonte l'immagine si allungherebbe senza fine."""
    if not convesso(quad):
        raise ValueError(tr("I quattro punti devono seguire gli spigoli del rettangolo in giro, senza incrociarsi."))
    H = omografia(quad, lati)
    h, w = I.shape[:2]
    P = np.array(quad, float)
    x, y = np.meshgrid(np.linspace(0, w - 1, 41), np.linspace(0, h - 1, 41))
    segno = np.sign((H @ np.append(P.mean(0), 1))[2])
    Q = H @ np.stack([x.ravel(), y.ravel(), np.ones(x.size)])
    ok = Q[2] * segno > 1e-9                                          # oltre l'orizzonte non c'è niente da vedere
    U = (Q[:2, ok] / Q[2, ok]).T
    lati = np.array(lati, float)
    a, b = np.maximum(U.min(0), -4 * lati), np.minimum(U.max(0), 5 * lati)
    lungo = np.hypot(*(np.roll(P, -1, 0) - P).T)
    s = min(float((lungo / np.array([lati[0], lati[1], lati[0], lati[1]])).mean()), massimo / float((b - a).max()))
    n, m = (np.maximum(np.ceil((b - a) * s), 2)).astype(int)
    u, v = np.meshgrid(a[0] + (np.arange(n) + 0.5) / s, a[1] + (np.arange(m) + 0.5) / s)
    K = np.linalg.inv(H)
    d = K[2, 0] * u + K[2, 1] * v + K[2, 2]
    d = np.where(abs(d) < 1e-12, 1e-12, d)
    px, py = (K[0, 0] * u + K[0, 1] * v + K[0, 2]) / d, (K[1, 0] * u + K[1, 1] * v + K[1, 2]) / d
    dentro = (px >= 0) & (px <= w - 1) & (py >= 0) & (py <= h - 1) & ((H[2, 0] * px + H[2, 1] * py + H[2, 2]) * segno > 0)
    px, py = np.where(dentro, px, 0), np.where(dentro, py, 0)
    i, j = np.minimum(py.astype(int), h - 2), np.minimum(px.astype(int), w - 2)
    f, g = (py - i)[..., None], (px - j)[..., None]
    F = I.astype(np.float32)
    out = (F[i, j] * (1 - g) + F[i, j + 1] * g) * (1 - f) + (F[i + 1, j] * (1 - g) + F[i + 1, j + 1] * g) * f
    return np.where(dentro[..., None], out, 0).round().astype(np.uint8), s


def scala(v):
    """Millimetri per pixel di una vista."""
    return v["mm"] / max(float(np.hypot(*(np.array(v["b"], float) - v["a"]))), 1e-6)


def lunghezza(S):
    """Lunghezza della fusoliera [mm]: dalla vista in pianta, altrimenti da quella di fianco se ha una scala sua; 0 se non si sa."""
    for nome in ("pianta", "fianco"):
        v = S["viste"].get(nome)
        if v and v.get("mm"):
            return float(np.hypot(*(np.array(v["coda"], float) - v["naso"]))) * scala(v)
    return 0.0


def matrice(S, vista, quadro):
    """Da pixel a mm del tavolo da disegno: [[a, b, c], [d, e, f]].

    quadro: "ala" (u = distanza dalla mezzeria, v = x dal naso), "fus" (u = x, v = di lato) oppure "fianco" (u = x, v = quota). None se la vista non c'è."""
    v = S["viste"].get(vista)
    if not v:
        return None
    naso, coda = np.array(v["naso"], float), np.array(v["coda"], float)
    L = float(np.hypot(*(coda - naso)))
    if L < 1:
        return None
    k = (lunghezza(S) or (S["tracce"]["su"][-1][0] if S["tracce"] else L)) / L                                       # la lunghezza della fusoliera è la stessa in tutte le viste
    d = (coda - naso) / L
    e = np.array([d[1], -d[0]])                                       # con questo verso l'immagine gira ma non si specchia
    if quadro == "fianco" and e[1] > 0:                               # naso a destra: si specchia, il dorso deve restare in alto
        e = -e
    righe = (e, d) if quadro == "ala" else (d, e)
    return [[float(k * q[0]), float(k * q[1]), float(-k * q @ naso)] for q in righe]


# ------------------------------------------------------------------ stato e contorni di partenza
def nuovo(categoria="Trainer / divertimento"):
    """Stato vuoto con le scelte tipiche della categoria."""
    p = esempio(categoria)
    s = p.sezioni
    esterni = [(a.y, b.y - a.y, a.diedro) for a, b in zip(s[1:], s[2:]) if a.diedro > s[0].diedro]
    esterno = NS(y=esterni[0][0], diedro=round(sum(l * d for _, l, d in esterni) / sum(l for _, l, _ in esterni), 1)) if esterni else None
    return dict(nome="", categoria=categoria, coda=p.coda_tipo, angolo_v=37.0, deriva=p.deriva_tipo, apertura=p.apertura, massa=0.0, viste={}, tracce={}, sezione="Arrotondata",
                profili=[s[0].profilo, s[-1].profilo], svergolo=s[-1].svergolo - s[0].svergolo, diedro=s[0].diedro, diedro_e=esterno.diedro if esterno else 0.0,
                diedro_da=round(100 * esterno.y / s[-1].y) if esterno else 0.0, cg=0.0, batteria=0.0)


def _tipico(S, corda=0.0):
    """Modello tipico della categoria con apertura, lunghezza e massa di quello ricalcato."""
    from .consiglia import crea, stima_misure
    c, m = stima_misure(S["categoria"], S["apertura"])
    return crea(S["categoria"], S["apertura"], corda or c, S["massa"] or m, nome=S["nome"], pianta=None if S["categoria"] == "Tuttala" else "Sezioni", coda=S["coda"], angolo_v=S["angolo_v"] if S["coda"] == "A V" else 0.0,
                deriva=S["deriva"], dimensiona_tutto=False, lunghezza=lunghezza(S), assesta=False)


def prepara(S):
    """Contorni pronti da ricalcare. Se cambia il tipo di modello si riparte da quelli tipici; se cambia solo la scala, quelli già fatti la seguono."""
    chiave = [S["categoria"], S["coda"], S["deriva"]]
    L = lunghezza(S)
    if S["tracce"] and S.get("chiave") == chiave:
        k = L / S["tracce"]["su"][-1][0] if L else 1.0
        if abs(k - 1) > 1e-6:
            S["tracce"] = {n: scalati(v, k) for n, v in S["tracce"].items()}
        return
    S["tracce"], S["chiave"] = iniziali(S), chiave


def scalati(N, k):
    return {n: scalati(v, k) for n, v in N.items()} if isinstance(N, dict) else [[q[0] * k, q[1] * k, q[2], q[3]] for q in N]


def _trapezio(q, x_ca, semi, base=0.0, fino=None):
    """Contorno di un piano di coda che comincia a `base` ed è lungo `semi` [mm]; fino: dove prolungare la radice, in linea retta."""
    u0 = 0.0 if fino is None else (fino - base) / semi
    f = lambda k: [[base + u * semi, 1000 * (x_ca + (1 - u) * v0 + u * v1), ANGOLO, LINEA] for v0, v1 in [[float(q.ba(w) + k * q.corda(w)) for w in (0.0, 1.0)]] for u in (u0, 1.0)]
    return dict(ba=f(0), bu=f(1))


def iniziali(S):
    """Contorni della forma tipica, già in scala: pochi nodi da trascinare sull'immagine."""
    from .prestazioni import geometria_ala, geometria_coda
    from .pianta import espandi
    p = _tipico(S)
    N, b2, cr = disegna_da_sezioni(p), p.sezioni[-1].y, p.sezioni[0].corda
    T = {"ala": {k: [[q[0] * b2, p.x_ala + q[1] * cr, q[2], q[3]] for q in v] for k, v in N.items()}}
    T.update(_nodi_fus(p))
    T["ala_z"] = [[x, float(p.z_ala), ANGOLO, LINEA] for x in (T["ala"]["ba"][0][1], T["ala"]["bu"][0][1])]
    for f in geometria_coda(p, geometria_ala(espandi(p))).sup:
        if f.ruolo == "v":
            T["v"] = _trapezio(f.q, f.x_ca, 1000 * f.q.b, 1000 * f.z, None if in_punta(S) else 0.0)
        else:
            T["h"] = _trapezio(f.q, f.x_ca, 500 * f.q.b * np.cos(np.radians(f.diedro)))
    # I nodi di radice partono dal fianco della fusoliera (dal dorso per la deriva)
    for k, contorno in (("ala", "lato"), ("h", "lato"), ("v", "su")):
        if k in T and not (k == "v" and in_punta(S)):
            u = float(np.max(valuta(T[contorno], np.linspace(T[k]["ba"][0][1], T[k]["bu"][0][1], 20), TONDO_FUS)))
            if u > 1:
                _fino_al_fianco(T[k], u)
    return T


def prolungato(N):
    """Bordi {ba, bu} portati in linea retta fino a zero (mezzeria, o asse della fusoliera per la deriva): si ricalca solo la parte che si vede."""
    out = {}
    for k, v in N.items():
        v = ordina(v)
        if v[0][0] > 1e-6:
            Q = spezzata(v, TONDO_ALA)
            y = float(Q[0, 1] - Q[0, 0] * (Q[1, 1] - Q[0, 1]) / (Q[1, 0] - Q[0, 0]))
            v = [[0.0, y, ANGOLO, LINEA], *(v[1:] if v[0][3] == LINEA else v)]
        out[k] = v
    return out


def interi(S):
    """Contorni completi, con ala e coda prolungate dentro la fusoliera. Le derive in punta all'ala cominciano dove comincia il contorno."""
    return {k: prolungato(v) if k in ("ala", "h") or (k == "v" and not in_punta(S)) else v for k, v in S["tracce"].items()}


def _fino_al_fianco(N, u):
    """Il contrario di `prolungato`: la radice va al fianco della fusoliera, dove l'immagine la fa vedere."""
    if all(v[0][3] == LINEA and u < 0.9 * v[1][0] for v in N.values()):
        for v in N.values():
            v[0][:2] = [u, v[0][1] + (v[1][1] - v[0][1]) * (u - v[0][0]) / (v[1][0] - v[0][0])]


def _nodi_fus(p, scarto=0.03, massimo=11):
    """Nodi dei tre contorni della fusoliera: si aggiungono dove la curva si scosta di più dalla forma, fino a `scarto` volte l'altezza."""
    f = np.linspace(0, 1, 201)
    vere = [1000 * np.asarray(q) for q in sagome(p, f)]
    i = [0, 8, 28, 60, 100, 150, 200]
    while True:
        N = {k: [[float(f[j] * p.fus_lunghezza), float(v[j]), LISCIO, CURVA] for j in i] for k, v in zip(("lato", "su", "giu"), vere)}
        d = np.max([np.abs(valuta(q, f * p.fus_lunghezza, TONDO_FUS) - v) for q, v in zip(N.values(), vere)], 0)
        d[[j for j in range(201) if min(abs(j - k) for k in i) < 6]] = 0   # nodi troppo vicini non si afferrano
        if d.max() < scarto * p.fus_altezza or len(i) >= massimo:
            return N
        i = sorted([*i, int(d.argmax())])


def in_punta(S):
    """Le derive stanno alle estremità dell'ala: il loro contorno comincia dove comincia davvero, non dall'asse della fusoliera."""
    return esempio(S["categoria"]).config != "Classica" and S["deriva"] == "Alle estremità"


def servono(S):
    """Contorni che il tipo di modello richiede, nell'ordine in cui si disegnano."""
    senza = esempio(S["categoria"]).senza_coda
    return ["ala", "fus", *(() if senza else ("h",)), *(() if S["coda"] == "A V" and not senza else ("v",))]


# ------------------------------------------------------------------ dai contorni al progetto
def _dritta(N):
    return all(q[3] == LINEA for v in N.values() for q in v[:-1])


def superficie(N):
    """(superficie di tutte e due le metà [dm²], corda media [mm]) di un contorno {ba, bu}."""
    b = max(N["ba"][-1][0], N["bu"][-1][0])
    u = np.linspace(0, b, 2001)
    m = float(np.trapezoid(np.maximum(valuta(N["bu"], u, TONDO_ALA) - valuta(N["ba"], u, TONDO_ALA), 0), u)) / b
    return 2 * m * b / 1e4, m


def _ala(p, S):
    """Contorno, diedro, svergolo e profili dell'ala. Se i bordi sono tutti dritti restano sezioni trapezie, facili da ritoccare."""
    N = S["tracce"]["ala"]
    ba, bu = (ordina(N[k]) for k in ("ba", "bu"))
    b2, x0 = max(ba[-1][0], bu[-1][0]), ba[0][1]
    y = {0.0, 1.0}
    if S["diedro_e"] and 0 < S["diedro_da"] < 100:
        y.add(S["diedro_da"] / 100)
    if _dritta(N):
        for q in sorted(q[0] / b2 for v in (ba, bu) for q in v[1:-1]):
            if min(abs(q - v) for v in y) > 0.01:
                y.add(q)
    elif len(y) == 2:
        y.add(0.55)                                                   # un punto in più per profili e svergolo
    a, u = (np.interp(np.array(sorted(y)) * b2, [q[0] for q in v], [q[1] for q in v]) for v in (ba, bu))
    p.sezioni = [Sezione(round(q * b2, 1), round(max(float(e - d), 5.0), 1), round(float(d - x0), 1), S["diedro_e"] if S["diedro_e"] and q >= S["diedro_da"] / 100 - 1e-6 else S["diedro"], round(S["svergolo"] * q, 2),
                         S["profili"][0] if q < 0.6 else S["profili"][1]) for q, d, e in zip(sorted(y), a, u)]
    p.sezioni[-1].diedro = 0.0
    p.x_ala = round(float(x0), 1)
    p.pianta_dis = {}
    if T := matrice(S, "pianta", "ala"):                               # l'immagine resta sotto l'ala nella scheda Disegno, che misura dal bordo d'attacco di radice
        p.pianta_dis["img"] = {**{k: v for k, v in S["viste"]["pianta"].items() if k in ("file", "quad", "lati")}, "op": 0.6, "T": [T[0], [*T[1][:2], T[1][2] - float(x0)]]}
    if _dritta(N):
        p.pianta = "Sezioni"
        return
    applica_ala(p, ba, bu)
    from .pianta import aggiorna
    aggiorna(p)


def _fusoliera(p, S):
    T, L = S["tracce"], S["tracce"]["su"][-1][0]
    n = SEZIONI_FUS[S["sezione"]]
    nodi = {q[0] / L for k in ("lato", "su", "giu") for q in T[k]}
    t = np.array(sorted({0, 0.004, 0.012, 0.025, 0.045, *np.linspace(0.07, 1, 24).round(4), *(round(v, 4) for v in nodi)}))
    t = t[np.append(True, np.diff(t) > 0.003)]
    t[-1] = 1.0
    w = 2 * np.maximum(valuta(T["lato"], t * L, TONDO_FUS), 0)
    su, giu = (valuta(T[k], t * L, TONDO_FUS) for k in ("su", "giu"))
    h = np.maximum(su - giu, 0)
    w[1:], h[1:] = np.maximum(w[1:], 2), np.maximum(h[1:], 2)
    W, H = float(w.max()), float(h.max())
    p.fus_dis = dict(stazioni=[[round(float(v), 5) for v in q] + [n] for q in zip(t, w / W, h / H, (su + giu) / 2 / H)])
    p.fus_forma, p.fus_lunghezza, p.fus_larghezza, p.fus_altezza = RICALCATA, round(float(L), 1), round(W, 1), round(H, 1)
    p.fus_larg_ala = p.fus_larg_deriva = 0.0
    p.fus_trave = round(float(min(np.interp(0.85, t, w), np.interp(0.85, t, h))), 1)
    p.fus_parete = round(min(p.fus_parete, 0.12 * min(W, H)), 2)
    p.z_ala = round(float(T["ala_z"][0][1]), 1)


def _piano(N, rif, apre=1.0, da=0.0):
    """Piano di coda che ricalca meglio il contorno: trapezio con freccia oppure curva della corda con la cerniera dritta.

    rif: frazione di corda davanti alla cerniera; apre: lunghezza vera / lunghezza vista (pannelli a V); da: dove comincia il piano, quello che c'è prima è dentro la fusoliera. Misure in mm."""
    from scipy.optimize import least_squares
    from .coda import Spline, Trapezio
    ba, bu = N["ba"], N["bu"]
    b = max(ba[-1][0], bu[-1][0]) - da
    if b < 10:
        raise ValueError(tr("Un piano di coda è troppo corto: controlla il suo contorno."))
    u = np.linspace(0, 1, 121)
    d, e = (np.interp(da + u * b, *spezzata(Q, TONDO_ALA).T) for Q in (ba, bu))
    c = np.maximum(e - d, 1.0)

    def posa(q):
        """Posizione del 25% CMA e freccia [mm]: ai minimi quadrati sulla metà della corda."""
        m = (d + e) / 2 - (q.ba(u) + q.corda(u) / 2)
        f, x = np.polyfit(u, m, 1, w=np.sqrt(c))
        return float(x + f * q.u_cma), float(f)
    k = np.polyfit(u, c, 1)
    q = Trapezio(b, float(k[1]), float(max(k[0] + k[1], 0.05 * k[1])))
    x, f = posa(q)
    S = float(np.trapezoid(c, u)) * b
    forma, curva = "Trapezia", None
    if np.sqrt(np.mean((q.corda(u) - c) ** 2)) > POCO * c[0]:
        s = lambda v: Spline(b, v[2] * c[0], v[1] * c[0], rif, (0.0, float(v[0]), 1.0, 1.0), (1.0, 1.0, float(v[1]), max(float(v[3]), 0.05)))
        o = least_squares(lambda v: s(v).corda(u) / c[0] - c / c[0], [0.55, 0.6, 1.0, 0.15], bounds=([0.02, 0.05, 0.6, 0.05], [0.98, 1.3, 1.4, 1.0]), diff_step=1e-3)
        q = s(o.x)
        forma, curva = "Spline", [[round(v, 4) for v in q.px], [round(v, 4) for v in q.py]]
        x, f = posa(q)
    k = S / (q.S or 1)                                                # la superficie è quella ricalcata
    return NS(forma=forma, curva=curva, b=b * apre, cr=q.cr * k, ct=(q.ct if curva is None else q.py[-1] * q.cr) * k, x=x, freccia=float(np.degrees(np.arctan2(f, b * apre))))


def _coda(p, S):
    from .pianta import espandi
    from .prestazioni import geometria_ala
    T = S["tracce"]
    p.coda_auto = False
    w = geometria_ala(espandi(p))
    ca, L = p.x_ala + 1000 * w.xca, p.fus_lunghezza
    a_v = p.config == "Classica" and p.coda_tipo == "A V"
    if "h" in servono(S):
        q = _piano(T["h"], 0.25 if p.tutto_mobile and not a_v else 1 - p.eq_corda, 1 / np.cos(np.radians(p.diedro_vcoda or 37)) if a_v else 1.0)
        p.pianta_h, p.bh, p.crh, p.cth, p.freccia_h = q.forma, round(2 * q.b, 1), round(q.cr, 1), round(q.ct, 1), round(q.freccia, 1)
        p.curva_h = q.curva or p.curva_h
        braccio = (ca - q.x if p.config == "Canard" else q.x - ca) / L
        if braccio < 0.1:
            raise ValueError(tr("Il piano orizzontale è troppo vicino all'ala: controlla il contorno e le posizioni di naso e coda."))
        p.braccio = braccio
    if "v" in servono(S):
        N = T["v"]
        # Il contorno parte dall'asse naso-coda, la deriva dal centro della fusoliera in quel punto
        z0 = N["ba"][0][0] if in_punta(S) else 1000 * float(quota(p, np.clip((N["ba"][0][1] + N["bu"][0][1]) / 2 / L, 0, 1)))
        q = _piano(N, 1 - p.dir_corda, da=z0)
        p.pianta_v, p.bv, p.crv, p.ctv, p.freccia_v = q.forma, round(q.b, 1), round(q.cr, 1), round(q.ct, 1), round(q.freccia, 1)
        p.curva_v = q.curva or p.curva_v
        if p.config == "Classica":
            p.deriva_x = round(q.x - ca - p.braccio * L, 1)
        elif p.deriva_tipo == "Centrale":
            p.braccio_v = max((q.x - ca) / L, 0.03)
    p.vht, p.vvt = (lambda t: (round(float(t.vht), 3) if not p.senza_coda else p.vht, round(float(t.vvt), 4)))(_t(p))


def _t(p):
    from .pianta import espandi
    from .prestazioni import geometria_ala, geometria_coda
    return geometria_coda(p, geometria_ala(espandi(p)))


def automatica(p):
    """Coda ricalcata -> coda dimensionata dai volumi, con le stesse superfici: solo così l'ottimizzazione può cambiarla."""
    if p.coda_auto:
        return p
    q, t = p.copia(), _t(p)
    q.coda_auto = True
    if t.pan_v is not None or t.h is not None:
        h = t.pan_v or t.h
        q.ar_h, q.lam_h = round(float(h.AR), 3), round(float(h.lam), 3)
    q.ar_v, q.lam_v = round(float(t.v.AR), 3), round(float(t.v.lam), 3)
    if t.pan_v is not None:
        q.diedro_vcoda = round(float(t.diedro_v), 1)
    for _ in range(3):
        n = _t(q)
        if not q.senza_coda:
            q.vht *= t.Sh / n.Sh
        q.vvt *= t.Sv / n.Sv
    q.vht, q.vvt = round(q.vht, 4), round(q.vvt, 5)
    return q


def _masse(p, S):
    """Pesi stimati portati alla massa vera; la batteria va dove dà il baricentro misurato, o quello consigliato se non è stato misurato."""
    from .masse import bilancio
    from .missione import equilibra
    from .prestazioni import analizza
    bat = next((c for c in p.componenti if "batteria" in c[0].lower()), None)
    if bat and S["batteria"] > 0:
        bat[1] = float(S["batteria"])
    b = bilancio(analizza(p, veloce=True))
    fissa = float(S["batteria"]) if bat else 0.0
    k = (p.massa - fissa) / max(b.massa - fissa, 1.0)
    if k <= 0.05:
        raise ValueError(tr("La batteria pesa quasi quanto tutto il modello: controlla le masse."))
    for a in ("densita_ala", "densita_coda", "densita_fus"):
        setattr(p, a, round(getattr(p, a) * k, 2))
    for c in p.componenti:
        if c is not bat or not fissa:
            c[1] = round(c[1] * k, 1)
    if not S["cg"]:
        return equilibra(p)
    if bat:
        b = bilancio(analizza(p, veloce=True))
        x = bat[2] + (p.x_ala + S["cg"] - b.x) * b.massa / bat[1]
        bat[2] = round(float(np.clip(x, bat[3] / 2, p.fus_lunghezza - bat[3] / 2)), 1)
    return p


def controlla(S):
    """Errori che impediscono di creare il modello, in parole semplici."""
    T, e = S["tracce"], []
    for k in servono(S):
        if k == "fus":
            if np.any(valuta(T["su"], np.linspace(0.02, 1, 60) * T["su"][-1][0], TONDO_FUS) <= valuta(T["giu"], np.linspace(0.02, 1, 60) * T["su"][-1][0], TONDO_FUS)):
                e.append(tr("Il dorso della fusoliera passa sotto il ventre."))
            continue
        nome = dict(ala="Ala", h="Piano orizzontale", v="Deriva")[k]
        if max(q[-1][0] for q in T[k].values()) < (100 if k == "ala" else 20):
            e.append(tr("{}: il contorno è troppo corto, controlla i nodi in punta.", nome))
        elif superficie(T[k])[1] < 8:
            e.append(tr("{}: i due bordi quasi si toccano.", nome))
    return e


def progetto(S) -> Progetto:
    """Progetto con la forma ricalcata, i componenti tipici della categoria e il baricentro consigliato."""
    tracce, S = S["tracce"], {**S, "tracce": interi(S)}
    e = controlla(S)
    if e:
        raise ValueError("\n".join(e))
    S = {**S, "apertura": 2 * max(S["tracce"]["ala"][k][-1][0] for k in ("ba", "bu"))}
    p = _tipico(S, superficie(S["tracce"]["ala"])[1])
    if S["coda"] == "A V" and p.config == "Classica":
        p.diedro_vcoda = float(S["angolo_v"])
    xa = p.x_ala
    _ala(p, S)
    _fusoliera(p, S)
    _coda(p, S)
    for c in p.componenti:                                            # quelli legati all'ala la seguono, gli altri restano in proporzione alla fusoliera
        if abs(c[2] - xa) < 0.5 * p.sezioni[0].corda:
            c[2] = round(float(np.clip(c[2] + p.x_ala - xa, c[3] / 2, p.fus_lunghezza - c[3] / 2)), 1)
    p.flap_tipici()
    p.cg_auto = True
    if p.verifica():
        raise ValueError("\n".join(p.verifica()))
    p = _masse(p, S)
    if S["cg"] or S["massa"]:
        p.misure = dict(p.misure, **({"cg": float(S["cg"])} if S["cg"] else {}), **({"totale": float(S["massa"])} if S["massa"] else {}))
    p.ricalco = {**S, "tracce": tracce}
    return p


def modello(S, missione=None, avanza=nessuno):
    """NS(ricalcato, progetto, ottimo, mobili): il modello com'è e, con una missione, quello ottimizzato a partire dalla sua forma."""
    from .consiglia import ridimensiona
    p = progetto(S)
    if not missione:
        return NS(ricalcato=p, progetto=ridimensiona(p, avanza), ottimo=None, mobili=None)
    from .missione import ottimizza_missione
    from .ottimizza_mobili import ottimizza_mobili
    o = ottimizza_missione(automatica(p), missione, tratto(avanza, 0.0, 0.7))
    m = ottimizza_mobili(o.progetto, avanza=tratto(avanza, 0.7, 0.9), missione=missione)
    q = m.progetto
    q.misure = {}                                                     # il baricentro misurato è quello del modello di partenza
    return NS(ricalcato=p, progetto=ridimensiona(q, tratto(avanza, 0.9, 1.0)), ottimo=o, mobili=m)

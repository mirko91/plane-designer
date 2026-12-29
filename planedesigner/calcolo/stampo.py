"""Semistampi di ala e piani di coda in negativo, come solidi STEP: labbro da carteggiare, canale per la resina, fori di chiusura e sedi per i tubi di rinforzo.

La superficie è coricata sul banco: radice e punta alla stessa quota, fondo piano e parallelo al banco. Ogni semistampo nasce direttamente dalle superfici di
`superfici.py`, senza ritagliare un blocco: in ogni stazione si scrive il contorno chiuso della sezione (fondo, fianchi, flange, labbro, cavità, canale) con i
punti di controllo della superficie, e le facce sono quelle tra una stazione e l'altra. I bordi in comune coincidono, la cavità è esatta.
I plug (`plug=True`) sono il complemento degli stampi: stessa superficie di contatto, con il materiale dall'altra parte e la mezza ala in rilievo sul piano di divisione.
Lo stampo laminato sopra esce quindi uguale a quello in STEP: dove lo stampo ha il canale il plug ha un cordone, al posto del labbro un solco; i fori di chiusura attraversano la base, per infilarci spine o viti cerate.
Il semistampo superiore si costruisce come inferiore della superficie capovolta. Assi: x verso il bordo d'uscita, y dalla radice alla punta, z in alto [mm].
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from ..lingua import maiuscola, pezzo, tr
from . import step as X
from . import superfici as Q
from .avanzamento import nessuno, tratto
from .prestazioni import _it, distanza_coda

LATI = ["Destra", "Sinistra", "Entrambe"]
META = ["Inferiore e superiore", "Solo inferiore", "Solo superiore"]
POSA = ["Aperti sul banco", "Chiusi, uno sull'altro"]
TUBI = ["Tondo", "Rettangolare"]
RADICE = ["Aperta, da rifilare", "Chiusa, pezzo finito"]
DIVISIONE = ["Intero", "Pezzi uguali", "Pezzi a misura"]
FORI_PLUG = ["Fori passanti", "Nessuno"]                              # nei plug, dove lo stampo ha i fori di chiusura
PEZZO_MINIMO = 30.0                                                   # un ultimo pezzo più corto non vale la stampa [mm]
PIANO = 0.03                                                          # scarto entro cui la divisione si porta esattamente in piano [mm]
SPESSORE_MINIMO = 5.0
PARETE = 2.0                                                          # materiale attorno ai tubi e ai fori [mm]
PREDEFINITI = dict(lati=LATI[0], meta=META[0], posa=POSA[0], bordo=0.4, spessore=15.0, flangia=30.0, chiusa=RADICE[0], radice=15.0,
                   labbro_l=3.0, labbro_h=1.0, canale_d=4.0, canale_dist=0.0, fori_d=6.0, fori_passo=80.0, fori_dist=15.0,
                   tubi_n=3, tubi_tipo=TUBI[0], tubi_d=8.0, tubi_l=10.0, tubi_h=8.0, tubi_gioco=0.3, tubi_da=20.0, tubi_a=70.0, divisione=DIVISIONE[0], tronco=250.0,
                   base=15.0, fori_plug=FORI_PLUG[0])          # solo nei plug
CODA = dict(spessore=12.0, base=12.0, flangia=25.0, labbro_l=2.0, canale_d=3.0, fori_d=5.0, fori_passo=60.0, fori_dist=12.0, tubi_n=2, tubi_d=6.0, tubi_da=25.0, tubi_a=65.0)          # corde più piccole
COLORE = dict(inferiore=(0.44, 0.70, 0.95), superiore=(0.95, 0.68, 0.45))
RETTA = np.array([0.0, 0.0, 1.0, 1.0])


def superfici(r) -> list:
    """Superfici di cui si può fare lo stampo: l'ala e i piani di coda del modello, senza il lato."""
    return list(dict.fromkeys(["ala", *(X._nome(f.nome.lower(), "u") for f in r.m.t.sup if not f.nome.lower().endswith(("sinistra", "sinistro")))]))


def unico(r, nome) -> bool:
    """Lo stabilizzatore della coda a T è un pezzo solo appoggiato sulla deriva: senza distanza tra i due lati lo stampo va da punta a punta."""
    f = next((f for f in r.m.t.sup if f.ruolo == "h" and f.nome.lower() == nome), None)
    return f is not None and r.m.t.tipo == "A T" and distanza_coda(r.m.p, f) == 0


def scelte(p, nome="ala") -> NS:
    """Scelte salvate nel progetto per una superficie, completate con quelle di partenza."""
    salvate = {k: v for k, v in p.stampi.get(nome, {}).items() if k in PREDEFINITI}
    if "divisione" not in salvate and "tronco" in salvate:            # progetti di prima: contava solo la lunghezza, 0 = intero
        lungo = salvate.pop("tronco")
        salvate |= dict(divisione=DIVISIONE[1], tronco=lungo) if lungo > 0 else {}
    return NS(**{**PREDEFINITI, **(CODA if nome != "ala" else {}), **salvate})


# ------------------------------------------------------------------ la superficie coricata
def _corica(r, bordo, nome):
    """Punti di controllo della superficie (lato destro) con radice e punta alla stessa quota e corda di radice orizzontale, e matrici dei due mezzi profili.

    Vale anche per una deriva: si corica su un fianco e `giu` è la pelle che finisce sotto."""
    g = next(g for g in Q.gusci(r, bordo) if X._nome(g.nome, "u") == nome)
    kk, su = Q._meta(g.K, 1)
    giu = Q._meta(g.K, -1)[1]
    pezzi = [(np.array(V), W, gw) for V, W, gw in g.pezzi]
    mezzo = lambda R: (su[0] @ R + (R[0] + R[-1]) / 2) / 2            # centro della corda
    R, o = pezzi[0][0][0], su[0] @ pezzi[0][0][0]
    ex = (R[0] + R[-1]) / 2 - o
    ex /= np.linalg.norm(ex)
    d = mezzo(pezzi[-1][0][-1]) - mezzo(R)
    intero = unico(r, nome)
    ey = np.array([0.0, 1.0, 0.0]) if intero else d - (d @ ex) * ex
    ey /= np.linalg.norm(ey)
    ez = np.cross(ex, ey)
    pezzi = [((V - o) @ np.array([ex, ey, ez]).T, W, gw) for V, W, gw in pezzi]
    # La faccia di punta diventa verticale: con più diedri resterebbe inclinata di qualche grado e tratterrebbe il pezzo
    V = pezzi[-1][0]
    V[-1, :, 1] = mezzo(V[-1])[1]
    _in_piano([V for V, _, _ in pezzi], su[0])
    if (su @ pezzi[0][0][0])[:, 2].mean() < (giu @ pezzi[0][0][0])[:, 2].mean():
        su, giu = giu, su
    meta = {"inferiore": tr("metà inferiore"), "superiore": tr("metà superiore")}
    if abs(ey[2]) > 0.9:                                              # deriva: le due metà sono i fianchi; se sono due, esterno e interno valgono anche per l'altra
        destro = "inferiore" if ez[1] < 0 else "superiore"
        a, b = (tr("lato esterno"), tr("lato interno")) if g.specchio else (tr("lato destro"), tr("lato sinistro"))
        meta = {k: a if k == destro else b for k in meta}
    if intero:                                                        # da qui in poi è una superficie sola che comincia dalla punta sinistra
        semi = V[-1, 0, 1]
        for q, _, _ in pezzi:
            q[..., 1] += semi
        pezzi[0][0][0, :, 1] = semi
        pezzi = [(q[::-1] * [1, -1, 1] + [0, 2 * semi, 0], W[-1] - W[::-1], gw) for q, W, gw in pezzi[::-1]] + pezzi
    return NS(pezzi=pezzi, U=Q._nodi_pieni(kk), su=su, giu=giu, nome=nome if intero else g.nome, specchio=g.specchio and not intero, meta=meta, unico=intero)


def _in_piano(pezzi, naso):
    """Toglie gli scarti di pochi micron tra bordo d'attacco e bordo d'uscita, così le flange sono piani veri e il CAD le vede come una faccia sola.

    La correzione è lineare lungo la corda, quindi la pelle si sposta al massimo di `PIANO`. Con lo svergolo gli scarti sono veri e restano."""
    LE = [naso @ V for V in pezzi]
    M = [(V[:, 0] + V[:, -1]) / 2 for V in pezzi]
    L, B = np.concatenate(LE), np.concatenate(M)
    dy, dz = abs(B - L)[:, 1:].max(0)
    a_zero = max(abs(L[:, 2]).max(), abs(B[:, 2]).max()) < PIANO
    for V, l, m in zip(pezzi, LE, M):
        t = (V[..., 0] - l[:, None, 0]) / (m - l)[:, None, 0]         # 0 al bordo d'attacco, 1 al bordo d'uscita
        if dy < PIANO:
            V[..., 1] -= t * (m - l)[:, None, 1]
        if a_zero:
            V[..., 2] -= l[:, None, 2] + t * (m - l)[:, None, 2]
        elif dz < PIANO:
            V[..., 2] -= t * (m - l)[:, None, 2]


def _obliquo(P, W, g):
    """1 / cos della freccia locale di una linea, a ogni punto di controllo: le misure sono perpendicolari alla linea, non lungo x."""
    from scipy.interpolate import BSpline
    u = np.array([W[i + 1:i + g + 1].mean() for i in range(len(P))])
    d = BSpline(W, P, g)(u, 1)
    return np.clip(np.hypot(1, d[:, 0] / np.maximum(abs(d[:, 1]), 1e-9)), 1, 2.5)


def _retta(P, davanti):
    """(a, b): retta x = a + b y che lascia tutti i punti dietro (o davanti) e fa il blocco più piccolo."""
    from scipy.optimize import linprog
    s = 1 if davanti else -1
    m = (P[:, 1].min() + P[:, 1].max()) / 2
    q = linprog([-s, -s * m], A_ub=s * np.column_stack([np.ones(len(P)), P[:, 1]]), b_ub=s * P[:, 0], bounds=[(None, None)] * 2)
    if q.status:
        raise X.ErroreStep(tr("Non riesco a trovare i fianchi dello stampo per questa pianta."))
    return q.x


def _parallela(P, d):
    """Linea a distanza d dalla spezzata P (x, y): d > 0 verso il bordo d'uscita."""
    t = np.gradient(P, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    return P + d * np.column_stack([t[:, 1], -t[:, 0]])


def _curva3(P):
    """Punti di controllo della cubica C2 che passa per i punti (n, xyz), a passo uguale, e i suoi nodi."""
    from scipy.interpolate import make_interp_spline
    s = make_interp_spline(np.linspace(0, 1, len(P)), P, k=3)
    return s.c, s.t


# ------------------------------------------------------------------ progetto: misure e controlli, senza OpenCascade
def progetta(r, s: NS, nome="ala", plug=False) -> NS:
    """Forma, fori, tubi e tagli dello stampo, o del plug, di una voce di `superfici`. `errori` vuoto = si può costruire; `serve` = spessore minimo perché i tubi abbiano parete sufficiente."""
    from scipy.interpolate import BSpline
    D, errori, avvisi = _corica(r, s.bordo, nome), [], []
    R, h_tubo = s.canale_d / 2, s.tubi_d if s.tubi_tipo == TUBI[0] else s.tubi_h
    l_tubo = (s.tubi_d if s.tubi_tipo == TUBI[0] else s.tubi_l) + s.tubi_gioco
    h_tubo += s.tubi_gioco
    if (s.base if plug else s.spessore) < SPESSORE_MINIMO:
        errori.append(tr("Lo spessore {} non può scendere sotto {} mm.", tr('della base') if plug else tr('sotto il punto più profondo'), _it(SPESSORE_MINIMO, 0)))
    kL = [_obliquo(np.einsum("j,wjx->wx", D.su[0], V), W, g) for V, W, g in D.pezzi]
    kT = [_obliquo((V[:, 0] + V[:, -1]) / 2, W, g) for V, W, g in D.pezzi]
    for k in (kL, kT):                                                # dove due pezzi si toccano il valore è uno solo, altrimenti i bordi non coincidono
        for a, b in zip(k, k[1:]):
            a[-1] = b[0] = (a[-1] + b[0]) / 2
    alto_bu = max(float(abs(V[:, -1, 2] - V[:, 0, 2]).max()) for V, _, _ in D.pezzi) / 2
    canale = R > 0
    if canale and s.canale_dist <= 0 and alto_bu > 0.8 * R:
        errori.append(tr("Il canale è troppo piccolo per un bordo d'uscita di {} mm: serve un diametro di almeno {} mm.", _it(2 * alto_bu), _it(2.6 * alto_bu)))
    # Linee in pianta: bordo d'attacco e margine esterno del canale
    v = np.linspace(0, 1, 161)
    ba, bu, fine = [], [], []
    for (V, W, g), k in zip(D.pezzi, kT):
        M, hb = (V[:, 0] + V[:, -1]) / 2, abs(V[:, -1, 2] - V[:, 0, 2]) / 2
        ba.append(BSpline(W, np.einsum("j,wjx->wx", D.su[0], V), g)(v))
        bu.append(BSpline(W, M, g)(v))
        F = M.copy()
        F[:, 0] += k * _largo_canale(s, hb)
        fine.append(BSpline(W, F, g)(v))
    ba, bu, fine = (np.concatenate([q[0], *(z[1:] for z in q[1:])]) for q in (ba, bu, fine))
    semi = float(D.pezzi[-1][0][-1, 0, 1])
    chiusa = D.unico or s.chiusa == RADICE[1]                         # da punta a punta le estremità sono due punte
    y0, y1 = -(s.flangia if chiusa else s.radice), semi + s.flangia
    lati = []
    for L, d, davanti in ((ba, -s.flangia, True), (fine, s.flangia, False)):
        P = _parallela(L[:, :2], d)
        agg = [[L[-1, 0] + d, y1], [L[0, 0] + d, y0]]
        P = np.vstack([P, agg])
        lati.append(np.array([P[:, 0].min() if davanti else P[:, 0].max(), 0.0]) if D.unico else _retta(P, davanti))      # simmetrico: fianchi paralleli
    # Quote: la pelle dei due semistampi, capovolta quella superiore
    skin = {}
    for meta, A, segno in (("inferiore", D.giu, 1), ("superiore", D.su, -1)):
        P = []
        for V, W, g in D.pezzi:
            S = np.einsum("ij,wjx->iwx", A, V * [1, 1, segno])
            P.append(np.moveaxis(BSpline(W, np.moveaxis(BSpline(D.U, S, Q.GRADO)(np.linspace(0, 1, 90) * D.U[-1]), 1, 0), g)(np.linspace(0, 1, 60)), 0, 0))
        P = np.concatenate(P)                                         # (stazioni, lungo il profilo, xyz)
        zM = (bu * [1, 1, segno])[:, 2]
        giu = min(float(P[..., 2].min()), float(zM.min()) - R)       # punto più profondo della cavità, più sporgente del plug
        fondo = giu - s.spessore
        trattiene = float((P[:, :1, 0] - P[..., 0]).max())
        if trattiene > 0.05:
            avvisi.append(tr("{}, {}, trattiene il bordo d'attacco di {} mm: riduci lo svergolo.", tr('Il plug') if plug else tr('Lo stampo'), D.meta[meta], _it(trattiene, 2)))
        cima = max(float(ba[:, 2].max() * 1 if segno > 0 else (-ba[:, 2]).max()), float(zM.max()))
        if plug:                                                      # il materiale sta sopra: `fondo` è la faccia che appoggia sul banco
            fondo = max(cima, float(P[..., 2].max()), *((segno * ba[:, 2] + s.labbro_h) if s.labbro_l > 0 else ())) + s.base
        skin[meta] = NS(P=P, segno=segno, A=A, fondo=fondo, cima=cima, alto=fondo - giu if plug else cima - fondo, verso=-1 if plug else 1)
    # Tubi: dritti, in piano, alla stessa quota da un capo all'altro
    n, tubi = int(s.tubi_n), []
    f = np.linspace(s.tubi_da, s.tubi_a, n) / 100 if n > 1 else np.array([(s.tubi_da + s.tubi_a) / 200])
    # Paralleli tra loro: la direzione è quella della linea che sta alla posizione media, dalla radice alla punta
    k0 = len(ba) // 2 if D.unico else 0                               # posizioni sulla corda di radice, che nello stampo unico è in mezzo
    x0, media = ba[k0, 0] + f * (bu[k0, 0] - ba[k0, 0]), f.mean() if n else 0.5
    verso = (ba[-1, 0] + media * (bu[-1, 0] - ba[-1, 0]) - ba[0, 0] - media * (bu[0, 0] - ba[0, 0])) / semi
    x_tubo = lambda i, y: x0[i] + verso * y
    serve = max(s.base, h_tubo + 2 * PARETE if n else 0) if plug else s.spessore
    # Piano di divisione oltre la punta e, se è chiusa, oltre la radice: con il ventre concavo sta più in basso della pelle
    w = np.linspace(0, 1, 60)[:, None]
    piani = np.concatenate([(ba[k] * (1 - w) + bu[k] * w) * [1, 0, 1] + [0, y, 0] for k, yy in ((-1, (semi, y1)), *(((0, (y0, 0.0)),) if chiusa else ())) for y in yy])
    for i in range(n):
        obl = float(np.hypot(1, (x_tubo(i, semi) - x_tubo(i, 0)) / semi))
        tubi.append(NS(a=float(x_tubo(i, y0)), b=float(x_tubo(i, y1)), l=l_tubo, h=h_tubo, obl=obl))
        for q in () if plug else skin.values():
            zc = q.fondo + PARETE + h_tubo / 2
            C = np.concatenate([q.P.reshape(-1, 3), piani * [1, 1, q.segno], *([np.column_stack([bu[:, 0] + (fine[:, 0] - bu[:, 0]) * w, bu[:, 1], q.segno * bu[:, 2] - R * np.sin(np.pi * w)]) for w in np.linspace(0, 1, 9)] if canale else [])])
            dx = abs(C[:, 0] - x_tubo(i, C[:, 1])) / obl
            if s.tubi_tipo == TUBI[0]:                                # quota minima della cavità sopra il tubo, a ogni distanza di lato
                e = np.sqrt(np.clip((l_tubo / 2 + PARETE) ** 2 - dx**2, 0, None))
            else:
                e = np.full(len(dx), h_tubo / 2 + PARETE)
            sopra = dx < l_tubo / 2 + PARETE
            if sopra.any():
                serve = max(serve, s.spessore + float((zc + e - C[:, 2])[sopra].max()))
    if n and serve > (s.base if plug else s.spessore) + 0.01:
        serve = float(np.ceil(10 * serve - 1e-6) / 10)
        errori.append(tr("I tubi non ci stanno {} con {} mm di parete: serve uno spessore di almeno {} mm, oppure tubi più piccoli.", tr('nella base') if plug else tr('sotto la cavità'), _it(PARETE, 0), _it(serve)))
    if n:
        largo = tubi[0].obl * l_tubo + PARETE
        if n > 1 and np.diff(x0).min() < largo:
            errori.append(tr("I tubi sono troppo vicini: riducine il numero o la misura, oppure allarga l'intervallo."))
        for y, dove in ((y0, tr("alla radice")), (y1, tr("in punta"))):
            if x_tubo(0, y) - (lati[0][0] + lati[0][1] * y) < largo - l_tubo / 2 or lati[1][0] + lati[1][1] * y - x_tubo(n - 1, y) < largo - l_tubo / 2:
                errori.append(tr("I tubi escono dal fianco {} {}: stringi l'intervallo oppure allarga la flangia.", tr('del plug') if plug else tr('dello stampo'), dove))
    lungo = y1 - y0
    m = int(np.ceil(lungo / s.tronco - 1e-6)) if s.divisione != DIVISIONE[0] and s.tronco > 0 else 1
    passo = s.tronco if s.divisione == DIVISIONE[2] else lungo / m
    tagli = [float(y0 + passo * i) for i in range(1, m)]
    if m > 1 and not n:
        avvisi.append(tr("Senza tubi di rinforzo i pezzi non hanno nulla che li allinei."))
    if tagli and y1 - tagli[-1] < PEZZO_MINIMO:
        avvisi.append(tr("L'ultimo pezzo è lungo solo {} mm: cambia la misura, oppure scegli pezzi uguali.", _it(y1 - tagli[-1], 0)))
    # Fori di chiusura: gli stessi nei due semistampi
    fori, d = [], s.fori_d
    if d > 0:
        if s.fori_dist < s.labbro_l * (s.labbro_h > 0) + d / 2 + 1:
            errori.append(tr("I fori toccano il labbro: la distanza deve essere almeno {} mm.", _it(s.labbro_l + d / 2 + 1)))
        if s.flangia < s.fori_dist + d / 2 + PARETE:
            errori.append(tr("I fori escono dalla flangia: serve una flangia di almeno {} mm.", _it(s.fori_dist + d / 2 + PARETE)))

        def libero(x, y):
            return (y0 + (d / 2 + PARETE if chiusa else d) <= y <= y1 - d / 2 - PARETE and all(abs(y - t) > d / 2 + PARETE for t in tagli)
                    and all(abs(x - x_tubo(i, y)) / tubi[i].obl > (l_tubo + d) / 2 + PARETE for i in range(n)))
        persi = 0
        for L, dist in ((ba, -s.fori_dist), (fine, s.fori_dist)):
            P = _parallela(L[:, :2], dist)
            S = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
            quanti = max(int(np.ceil((S[-1] - 2 * d) / s.fori_passo)), 1) + 1
            for t in np.linspace(d, S[-1] - d / 2, quanti):
                for e in sorted(np.arange(-s.fori_passo * 0.45, s.fori_passo * 0.45, 1.0), key=abs):
                    if not 0 <= t + e <= S[-1]:
                        continue
                    x, y = (float(np.interp(t + e, S, P[:, j])) for j in (0, 1))
                    if libero(x, y) and all(np.hypot(x - a, y - b) > 1.5 * d for a, b in fori):
                        fori.append((x, y))
                        break
                else:
                    persi += 1
        for i, y in ((-1, semi + s.fori_dist), *(((0, -s.fori_dist),) if chiusa else ())):         # anche oltre la punta e, se è chiusa, oltre la radice
            c = float(bu[i, 0] - ba[i, 0])
            quanti = max(int(c / s.fori_passo), 1)
            for u in (np.arange(quanti) + 0.5) / quanti:
                for e in sorted(np.arange(-0.4, 0.41, 0.04) / quanti, key=abs):
                    x = float(ba[i, 0] + (u + e) * c)
                    if libero(x, y) and all(np.hypot(x - a, y - b) > 2 * d for a, b in fori):
                        fori.append((x, y))
                        break
        if persi:
            avvisi.append(tr("{} fori di chiusura non hanno posto tra tubi e tagli e sono stati saltati.", persi))
    # Faccia di radice chiusa: è quella vera dell'ala, quindi con il diedro è inclinata rispetto al banco
    piega = float(np.degrees(np.arctan2(*(D.pezzi[0][0][0][:, k] @ (D.su - D.giu)[len(D.su) // 2] for k in (1, 2)))))
    note = []
    if chiusa and abs(piega) > 0.2:
        note.append(tr("La faccia di radice è inclinata di {}° per il diedro: sforma {} sollevandolo dalla punta.", _it(abs(piega)), tr('lo stampo') if plug else tr('il pezzo')))
    angoli = [(lati[i][0] + lati[i][1] * y, y) for i, y in ((0, y0), (0, y1), (1, y1), (1, y0))]
    x = [q[0] for q in angoli]
    P = NS(s=s, D=D, nome=nome, plug=plug, che="plug" if plug else "stampo", kL=kL, kT=kT, lati=lati, semi=semi, y0=y0, y1=y1, ba=ba, bu=bu, fine=fine, skin=skin, tubi=tubi, tagli=tagli, fori=fori, angoli=angoli,
              errori=errori, avvisi=avvisi, note=note, chiusa=chiusa, piega=piega, serve=serve, misure=(lungo, max(x) - min(x), {k: q.alto for k, q in skin.items()}))
    if plug and s.fori_plug == FORI_PLUG[1]:
        P.fori = []
    return P


def _largo_canale(s, hb):
    """Dal bordo d'uscita al margine esterno del canale, in perpendicolare."""
    R = s.canale_d / 2
    if R <= 0:
        return 0 * hb
    return s.canale_dist + 2 * R if s.canale_dist > 0 else R * (1 + np.sqrt(np.clip(1 - (hb / R) ** 2, 0, 1)))


# ------------------------------------------------------------------ contorno di una stazione
def _contorni(P, nome, S, O, kL, kT):
    """Contorno chiuso di un semistampo a una stazione, come tratti (punti di controllo, nodi, grado) consecutivi dal fondo davanti in senso orario.

    S = pelle di questo semistampo, O = l'altra. Restituisce tre liste: contorno con la cavità, contorno oltre la radice o la punta, dove la
    divisione è piana dal bordo d'attacco al bordo d'uscita, a filo delle flange ai lati, e chiusura del labbro."""
    s, q, U = P.s, P.skin[nome], P.D.U
    LE, giu, M = S[0], S[-1], (S[-1] + O[-1]) / 2
    x = lambda i, y: P.lati[i][0] + P.lati[i][1] * y
    pt = lambda *v: np.array(v, float)
    retto = lambda a, b: (np.stack([a, b]), RETTA, 1)
    fuori = LE - [s.labbro_l * kL, 0, 0]
    labbro = s.labbro_h > 0 and s.labbro_l > 0
    su = pt(0, 0, s.labbro_h)
    davanti = pt(x(0, LE[1]), LE[1], LE[2])
    basso = lambda A: pt(A[0], A[1], q.fondo)
    R, coda, a = s.canale_d / 2, [], M
    stretto = R > 0 and s.canale_dist <= 0                            # il canale parte dallo spigolo della pelle: è tangente al bordo d'uscita
    if R > 0:
        f0 = float(np.arcsin(min(max(M[2] - giu[2], 0) / R, 0.95))) if stretto else 0.0
        c0 = M[0] + kT * (R * np.cos(f0) + s.canale_dist * (not stretto))
        t = np.linspace(f0, np.pi, 13)
        A = np.column_stack([c0 - kT * R * np.cos(t), np.full(13, M[1]), M[2] - R * np.sin(t)])
        if stretto:
            A[0] = giu
        else:
            coda.append(retto(M, A[0]))
        C, T = _curva3(A)
        coda.append((C, T, 3))
        a = A[-1]
    dietro = pt(x(1, a[1]), a[1], a[2])
    coda += [retto(a, dietro), retto(dietro, basso(dietro)), retto(basso(dietro), basso(davanti))]
    testa = [retto(basso(davanti), davanti), retto(davanti, fuori)] if labbro else [retto(basso(davanti), davanti), retto(davanti, LE)]
    cordolo = [retto(fuori, fuori + su), retto(fuori + su, LE + su), retto(LE + su, LE)] if labbro else []
    pelle, mezzo = (S, U, Q.GRADO), retto(giu, M)
    ala = testa + cordolo + [pelle] + ([] if stretto else [mezzo]) + coda
    oltre = testa + ([retto(fuori, LE)] if labbro else []) + [retto(LE, M)] + ([retto(M, giu)] if stretto else []) + coda
    return ala, oltre, cordolo + [retto(fuori, LE)] if labbro else None


def sezione(P, nome, y):
    """Contorno (x, z) del semistampo a y mm dalla radice, per il disegno; z come nell'ala, quindi capovolto per quello superiore."""
    from scipy.interpolate import BSpline
    q, D = P.skin[nome], P.D
    y = float(np.clip(y, 0, P.semi))
    i = next((i for i, (V, _, _) in enumerate(D.pezzi) if y <= D.su[0] @ V[-1, :, 1] + 1e-9), len(D.pezzi) - 1)
    V, W, g = D.pezzi[i]
    s = BSpline(W, V * [1, 1, q.segno], g)
    v = np.linspace(0, 1, 201)
    v = float(np.interp(y, (s(v) @ np.eye(3)[1]) @ D.su[0], v))
    altra = D.su if q.segno > 0 else D.giu
    k = [float(BSpline(W, z[i], g)(v)) for z in (P.kL, P.kT)]
    out = []
    for C, U, h in _contorni(P, nome, q.A @ s(v), altra @ s(v), *k)[0]:
        out.append(C if h == 1 else BSpline(U, C, h)(np.linspace(0, 1, 60) ** (2 if h == Q.GRADO and len(C) != 13 else 1) * U[-1]))
    A = np.concatenate(out)
    return np.column_stack([A[:, 0], q.segno * A[:, 2]])


def _sposta_y(tratti, y, P):
    """Lo stesso contorno in un'altra stazione, lungo y: i fianchi seguono le loro rette."""
    out = []
    n = len(tratti)
    for i, (C, U, g) in enumerate(tratti):
        C = C.copy()
        for j, q in enumerate(C):
            for k in (0, 1):
                if abs(q[0] - (P.lati[k][0] + P.lati[k][1] * q[1])) < 1e-9 and (i in (0, 1) and k == 0 or i >= n - 3 and k == 1 or i == n - 1 and k == 0):
                    q[0] = P.lati[k][0] + P.lati[k][1] * y
                    break
            q[1] = y
        out.append((C, U, g))
    return out


def _tra(righe, W, gw):
    """Facce tra contorni di stazioni successive: `righe` = un contorno per ogni punto di controllo lungo l'apertura."""
    return [_faccia(np.stack([q[j][0] for q in righe], 1), righe[0][j][1], righe[0][j][2], W, gw) for j in range(len(righe[0]))]


def _faccia(A, U, gu, W, gw):
    """Se i punti di controllo stanno su un piano la faccia è un piano vero, che si può unire a quelle accanto; altrimenti è la superficie B-spline."""
    Z = A.reshape(-1, 3) - A.mean((0, 1))
    if gu == Q.GRADO or abs(Z @ np.linalg.svd(Z, full_matrices=False)[2][2]).max() > 1e-7:
        return X._faccia(A, U, gu, W, gw)
    return _piana([(A[:, 0], U, gu), (A[-1], W, gw), (A[:, -1], U, gu), (A[0], W, gw)])


def _piana(tratti):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    f = BRepBuilderAPI_MakeFace(X._filo(*[X._curva(*q) for q in tratti]), True)
    if not f.IsDone():
        raise X.ErroreStep(tr("Non riesco a chiudere un'estremità dello stampo."))
    return f.Face()


def _pareti(S, U, LE, M):
    """Parete tra cavità e flangia piana a un'estremità: le zone tra la pelle e la retta LE-M, e i punti in cui la pelle attraversa la retta.

    Con il ventre concavo una parte della pelle sta oltre il piano: lì la parete guarda dall'altra parte, quindi ogni zona è una faccia a sé."""
    from scipy.interpolate import BSpline
    from scipy.optimize import brentq
    b, retto = BSpline(U, S, Q.GRADO), lambda a, b: (np.stack([a, b]), RETTA, 1)
    sopra = lambda u: b(u)[..., 2] - LE[2] - (b(u)[..., 0] - LE[0]) * (M[2] - LE[2]) / (M[0] - LE[0])
    u = np.linspace(0, 1, 2001)[1:] ** 2 * U[-1]
    d = sopra(u)
    tagli = [float(brentq(sopra, u[i], u[i + 1])) for i in np.nonzero(d[:-1] * d[1:] < 0)[0]]
    nodi, punti = [0.0, *tagli, float(U[-1])], [LE, *(b(q) for q in tagli), M]
    zone = [[(S, U, Q.GRADO, (p, q)), *([retto(S[-1], M)] if i == len(tagli) else []), retto(punti[i], punti[i + 1])] for i, (p, q) in enumerate(zip(nodi, nodi[1:]))]
    return zone, punti


def _grezzo(P, nome):
    """Semistampo senza fori, come inferiore: solido chiuso."""
    q, D, facce = P.skin[nome], P.D, []
    altra = D.su if q.segno > 0 else D.giu
    prima = ultima = None
    for (V, W, gw), kL, kT in zip(D.pezzi, P.kL, P.kT):
        V = V * [1, 1, q.segno]
        S, O = np.einsum("ij,wjx->wix", q.A, V), np.einsum("ij,wjx->wix", altra, V)
        righe = [_contorni(P, nome, a, b, k, t) for a, b, k, t in zip(S, O, kL, kT)]
        facce += _tra([z[0] for z in righe], W, gw)
        prima, ultima = prima or (*righe[0], S[0], O[0]), (*righe[-1], S[-1], O[-1])
    for (ala, oltre, cordolo, s, o), y, piana in ((prima, P.y0, P.chiusa), (ultima, P.y1, True)):
        capo = ala
        if piana:                                                     # oltre l'estremità la divisione è piana: la chiude la parete tra cavità e flangia
            zone, punti = _pareti(s, D.U, s[0], (s[-1] + o[-1]) / 2)
            i = next(i for i, (C, _, g) in enumerate(oltre) if g == 1 and np.array_equal(C[0], punti[0]) and np.array_equal(C[1], punti[-1]))
            capo = [*oltre[:i], *((np.stack(z), RETTA, 1) for z in zip(punti, punti[1:])), *oltre[i + 1:]]
            facce += [_piana(z) for z in (*zone, cordolo) if z]
        fine = _sposta_y(capo, y, P)
        facce += _tra([fine, capo] if y < 0 else [capo, fine], RETTA, 1) + [_piana(fine)]
    s = X._cuci(facce, f"{P.che}, {D.meta[nome]}")
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    u = ShapeUpgrade_UnifySameDomain(s, True, True, False)
    u.Build()
    z = X._solidi(u.Shape())
    return z[0] if len(z) == 1 and abs(X.volume(z[0]) - X.volume(s)) < 1e-4 * X.volume(s) else s


def _attrezzi(P, nome):
    """(cilindri dei fori, sedi dei tubi, volume che i tubi devono togliere)."""
    s, q = P.s, P.skin[nome]
    if not P.plug:
        fori = [X._cilindro((x, y, q.fondo - 1), (x, y, q.cima + s.labbro_h + 30), s.fori_d) for x, y in P.fori]
    else:
        fori = [X._cilindro((x, y, z - 5), (x, y, q.fondo + 1), s.fori_d) for (x, y), z in zip(P.fori, _quote(P, nome))]
    tubi, tolto = [], 0.0
    zc = q.fondo + PARETE if q.verso > 0 else q.fondo - PARETE - P.tubi[0].h if P.tubi else 0.0
    for t in P.tubi:
        v = (t.b - t.a) / (P.y1 - P.y0)
        a, b = P.y0 - 10, P.y1 + 10
        xa, xb = t.a - 10 * v, t.b + 10 * v
        if s.tubi_tipo == TUBI[0]:
            tubi.append(X._cilindro((xa, a, zc + t.h / 2), (xb, b, zc + t.h / 2), t.l))
            tolto += np.pi / 4 * t.l**2 * t.obl * (P.y1 - P.y0)
        else:
            m = t.l / 2 * t.obl
            tubi.append(X._loft([X._poligono([(x - m, y, zc), (x + m, y, zc), (x + m, y, zc + t.h), (x - m, y, zc + t.h)]) for x, y in ((xa, a), (xb, b))], True))
            tolto += t.l * t.h * t.obl * (P.y1 - P.y0)
    return fori, tubi, tolto


def _togli(s, attrezzi, atteso, che):
    """Taglio con controllo: un solido solo, valido, e il volume tolto deve essere quello atteso (OpenCascade a volte salta un taglio senza dirlo)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.collections import List_TopoDS_Shape
    if not attrezzi:
        return s
    V = X.volume(s)
    for tolleranza in (0.0, 1e-3, 5e-3):
        A, B = List_TopoDS_Shape(), List_TopoDS_Shape()
        A.Append(s)
        for q in attrezzi:
            B.Append(q)
        o = BRepAlgoAPI_Cut()
        o.SetArguments(A)
        o.SetTools(B)
        o.SetFuzzyValue(tolleranza)
        o.Build()
        z = X._solidi(o.Shape())
        if len(z) == 1 and BRepCheck_Analyzer(z[0]).IsValid() and abs(V - X.volume(z[0]) - atteso) < 0.03 * atteso + 1:
            return z[0]
    raise X.ErroreStep(tr("Non riesco a ricavare {}: cambiane di poco posizione o misura.", che))


def _tronchi(s, P):
    """Lo stampo diviso con piani perpendicolari all'apertura, dalla radice alla punta."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Splitter
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.collections import List_TopoDS_Shape
    from OCP.gp import gp_Dir, gp_Pln, gp_Pnt
    if not P.tagli:
        return [s]
    A, B = List_TopoDS_Shape(), List_TopoDS_Shape()
    A.Append(s)
    for y in P.tagli:
        B.Append(BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(0, y, 0), gp_Dir(0, 1, 0)), -5e3, 5e3, -5e3, 5e3).Face())
    o = BRepAlgoAPI_Splitter()
    o.SetArguments(A)
    o.SetTools(B)
    o.Build()
    z = X._solidi(o.Shape())
    V = X.volume(s)
    if len(z) != len(P.tagli) + 1 or abs(sum(map(X.volume, z)) - V) > 1e-3 * V or not all(BRepCheck_Analyzer(q).IsValid() for q in z):
        raise X.ErroreStep(tr("Non riesco a dividere {} in tronchi: cambia di poco la lunghezza dei pezzi.", tr('il plug') if P.plug else tr('lo stampo')))
    return sorted(z, key=lambda q: _centro(q)[1])


def _centro(s):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(s, g, 1e-3)
    c = g.CentreOfMass()
    return c.X(), c.Y(), c.Z()


def _muovi(s, dx=0.0, dy=0.0, dz=0.0, specchio=None):
    """Specchio rispetto a x, y o z = 0, poi spostamento."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
    if specchio:
        t = gp_Trsf()
        t.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*[float(k == specchio) for k in "xyz"])))
        s = BRepBuilderAPI_Transform(s, t, True).Shape()
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(float(dx), float(dy), float(dz)))
    return X._orienta(X._solidi(BRepBuilderAPI_Transform(s, t, True).Shape())[0])


def costruisci(P: NS, avanza=nessuno) -> list:
    """Elenco (nome, solido, colore) secondo le scelte: semistampi, semiali, tronchi e posa."""
    if P.errori:
        raise X.ErroreStep(P.errori[0])
    X._occ()
    s, out = P.s, []
    quali = ["inferiore", "superiore"] if s.meta == META[0] else ["inferiore" if s.meta == META[1] else "superiore"]
    largo = P.misure[1] + 40
    xm = min(q[0] for q in P.angoli)
    for i, nome in enumerate(quali):
        av = tratto(avanza, i / len(quali), (i + 1) / len(quali))
        av(0, maiuscola(P.D.meta[nome]))
        z = _grezzo(P, nome)
        fori, tubi, tolto = _attrezzi(P, nome)
        av(0.3, tr("Fori, {}", P.D.meta[nome]))
        z = _togli(z, fori, _volume_fori(P, nome), tr("i fori di chiusura"))
        av(0.55, tr("Sedi dei tubi, {}", P.D.meta[nome]))
        z = _togli(z, tubi, tolto, tr("le sedi dei tubi"))
        av(0.8, tr("Tronchi e posa, {}", P.D.meta[nome]))
        pezzi, q = _tronchi(z, P), P.skin[nome]
        for lato in "ds" if P.D.specchio and s.lati == LATI[2] else "s" if P.D.specchio and s.lati == LATI[1] else "d":
            for j, a in enumerate(pezzi):
                if P.plug:                                            # base sul banco e ala in alto: quello superiore è già dritto, l'altro si gira attorno a y
                    a = _muovi(a, specchio="z", dz=q.fondo)
                    if nome == "inferiore":
                        a = _muovi(a, specchio="x", dx=2 * xm + largo + P.misure[1])
                elif s.posa == POSA[0]:                               # fondo sul banco: quello superiore è già capovolto, si gira attorno a y
                    a = _muovi(a, dz=-q.fondo) if nome == "inferiore" else _muovi(a, specchio="x", dx=2 * xm + largo + P.misure[1], dz=-q.fondo)
                elif nome == "superiore":
                    a = _muovi(a, specchio="z")
                if lato == "s":
                    a = _muovi(a, specchio="y", dy=2 * P.y0 - 40 if s.lati == LATI[2] else 0)
                out.append((f"{tr(P.che)} {pezzo(X._nome(P.D.nome, lato))}, {P.D.meta[nome]}" + (tr(" {} di {}", j + 1, len(pezzi)) if len(pezzi) > 1 else ""), a, COLORE[nome]))
    return out


def _volume_fori(P, nome):
    """Volume che i fori tolgono."""
    q, s = P.skin[nome], P.s
    return np.pi / 4 * s.fori_d**2 * sum(abs(z - q.fondo) for z in _quote(P, nome))


def _quote(P, nome):
    """Quota della flangia a ogni foro: è quella del bordo vicino, oltre radice e punta quella del piano tra bordo d'attacco e bordo d'uscita."""
    q, out = P.skin[nome], []
    for x, y in P.fori:
        if y < 0 or y > P.semi:
            a, b = (L[0 if y < 0 else -1] for L in (P.ba, P.bu))
            if a[0] < x < b[0]:
                out.append(q.segno * float(np.interp(x, (a[0], b[0]), (a[2], b[2]))))
                continue
        L = P.ba if x < np.interp(y, P.ba[:, 1], (P.ba[:, 0] + P.bu[:, 0]) / 2) else P.fine
        out.append(q.segno * float(np.interp(y, L[:, 1], L[:, 2])))
    return out


def esporta(r, s: NS, percorso, avanza=nessuno, nome="ala", plug=False) -> int:
    """Scrive gli stampi, o i plug, in un solo file STEP. Restituisce il numero di pezzi."""
    out = costruisci(progetta(r, s, nome, plug), tratto(avanza, 0.0, 0.92))
    X.scrivi(out, percorso, avanza)
    return len(out)

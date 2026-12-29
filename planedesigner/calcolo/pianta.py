"""Pianta alare a curva continua: ellittica, sovraellittica o qualunque curva di Bézier.

Il metodo è quello di PlanformCreator2 (https://github.com/jxjo/PlanformCreator2, licenza MIT, © jxjo): la corda è una
curva di Bézier normalizzata su semiapertura e corda di radice; una linea di riferimento, dritta o piegata, dice quanta
corda sta davanti e quanta dietro. Con il riferimento sulla cerniera, la cerniera esce dritta. Il codice è scritto da zero:
di PlanformCreator2 riprende il metodo e i nomi dei campi del formato .pc2. Attribuzione e licenza MIT in NOTICE.md.
"""
from __future__ import annotations

import json
from functools import lru_cache
from math import comb
from pathlib import Path

import numpy as np

from ..lingua import tr
from .disegno import ala_disegnata, bordi, senza_curve
from .profili import carica, leggi_dat
from .progetto import Progetto, Sezione

# Punti di controllo (x = posizione / semiala, y = corda / corda di radice)
# Ellisse un po' più piena in punta: i due punti di controllo (x1, y2) che bastano alla tuttala dritta per non stallare prima in punta, e oltre i quali non sembra più un'ellisse
TONDA = 0.65, 0.75
CURVE = {
    "Ellittica": ([0, 0.5523, 1, 1], [1, 1, 0.5523, 0.10]),
    "Sovraellittica F3B / F3F": ([0, 0.55, 1, 1], [1, 1, 0.584, 0.10]),
    "Rettangolare con punta tonda": ([0, 0.80, 1, 1], [1, 1, 0.80, 0.15]),
    "Rastremata tonda": ([0, 0.40, 1, 1], [1, 0.90, 0.50, 0.12]),
}
ELLITTICHE = ("Ellittica", "Sovraellittica F3B / F3F")
CORDA_MIN_PUNTA = 0.05                                 # frazione della corda di radice


def bezier(px, py, x, n=1201):
    """y della curva alle ascisse x; prima del punto iniziale la linea è dritta dalla radice (x = 0, y = 1)."""
    px, py = np.asarray(px, float), np.asarray(py, float)
    m = len(px) - 1
    t = 1 - (1 - np.linspace(0, 1, n)) ** 2             # più fitto verso la punta, dove la curva è verticale
    B = np.stack([comb(m, i) * t**i * (1 - t) ** (m - i) for i in range(m + 1)], 1)
    X, Y = np.maximum.accumulate(B @ px), B @ py
    if px[0] > 0:
        X, Y = np.concatenate([[0], X]), np.concatenate([[1], Y])
    return np.interp(x, X, Y)


def piu_punti(x, y):
    """Un punto di controllo in più senza cambiare la curva di Bézier (elevazione di grado)."""
    m = len(x)
    su = lambda v: [v[0]] + [round(i / m * v[i - 1] + (1 - i / m) * v[i], 5) for i in range(1, m)] + [v[-1]]
    return su(x), su(y)


def meno_punti(x, y):
    """Un punto in meno: gli altri si riadattano alla curva attuale, ai minimi quadrati."""
    m, t, out = len(x) - 1, np.linspace(0, 1, 60), []
    B = lambda g: np.stack([comb(g, i) * t**i * (1 - t) ** (g - i) for i in range(g + 1)], 1)
    for v in (x, y):
        c, N = B(m) @ v, B(m - 1)
        mezzo = np.linalg.lstsq(N[:, 1:-1], c - N[:, 0] * v[0] - N[:, -1] * v[-1], rcond=None)[0]
        out.append([v[0], *np.round(mezzo, 5).tolist(), v[-1]])
    return np.clip(np.maximum.accumulate(out[0]), 0, 1).tolist(), np.maximum(out[1], CORDA_MIN_PUNTA).tolist()


def corda_norm(p: Progetto, x):
    if ala_disegnata(p):
        return bordi(p, x)[1]
    return np.maximum(bezier(p.pianta_x, p.pianta_y, x), 1e-3)


def geometria(p: Progetto, y):
    """Corda e bordo d'attacco [mm] alle distanze y [mm] dalla mezzeria."""
    b2 = p.sezioni[-1].y
    x = np.clip(np.asarray(y, float) / b2, 0, 1)
    if ala_disegnata(p):
        a, c = bordi(p, x)
        return p.pianta_corda * c, p.pianta_corda * a
    c = p.pianta_corda * corda_norm(p, x)
    r = p.pianta_rif / 100 + (p.pianta_rif_e - p.pianta_rif) / 100 * x
    piega = bezier(p.piega_x, p.piega_y, x) if len(p.piega_x) > 2 else 0 * x
    rif = p.pianta_corda * (p.pianta_rif / 100 + piega) + np.tan(np.radians(p.pianta_freccia)) * x * b2
    return c, rif - r * c


def aggiorna(p: Progetto):
    """Riporta corda e bordo d'attacco calcolati sulle sezioni di progetto."""
    if p.pianta == "Curva":
        c, x = geometria(p, [s.y for s in p.sezioni])
        for s, ci, xi in zip(p.sezioni, c, x):
            s.corda, s.x_ba = round(float(ci), 2), round(float(xi), 2)


def forma_coda(p: Progetto):
    """Forma dei piani di coda che va con l'ala, da PIANTE_CODA; None se l'ala è disegnata o a curva libera: si lascia quella che c'è."""
    if p.pianta != "Curva":
        return "Trapezia"
    if ala_disegnata(p):
        return None
    uguali = lambda a, b: len(a) == len(b) and np.allclose(a, b)
    nome = next((k for k, (x, y) in CURVE.items() if uguali(x, p.pianta_x) and uguali(y, p.pianta_y)), None)
    return None if nome is None else "Ellittica" if nome in ELLITTICHE else "Trapezia"


def forme_coda(forma, coda_tipo):
    """Forma di piano orizzontale e deriva. Nella coda a T la deriva resta trapezia: in punta deve reggere lo stabilizzatore."""
    return forma, "Trapezia" if coda_tipo == "A T" else forma


def coda_come_ala(p: Progetto, prima: Progetto):
    """Quando l'ala diventa ellittica lo diventa anche la coda, e viceversa. Solo al cambio di tipo: dopo, la scelta dell'utente resta."""
    f = forma_coda(p)
    if f is None and prima.pianta != "Curva" and not ala_disegnata(p):
        f = "Ellittica"                                               # da sezioni a una curva ritoccata a mano
    if p.config != "Classica" or f is None or f == forma_coda(prima):
        return False
    from .coda import Ellisse, Trapezio
    nuove = forme_coda(f, p.coda_tipo)
    for a, b, cr, ct, v in (("pianta_h", "bh", "crh", "cth", nuove[0]), ("pianta_v", "bv", "crv", "ctv", nuove[1])):
        if getattr(p, a) in (v, "Spline"):                             # la spline l'ha disegnata l'utente: non si tocca
            continue
        if not p.coda_auto:                                           # misure scritte a mano: stessa apertura e superficie
            m = [getattr(p, k) for k in (b, cr, ct)]
            S = {"Trapezia": Trapezio(*m).S, "Ellittica": Ellisse.da_misure(m[0], m[1], 0.5).S}
            for k in (cr, ct):
                setattr(p, k, round(getattr(p, k) * S[getattr(p, a)] / S[v], 1))
        setattr(p, a, v)
    return True


def da_sezioni(p: Progetto):
    """Curva di partenza con la stessa superficie dell'ala a sezioni attuale."""
    s = p.sezioni
    S = sum((b.y - a.y) * (a.corda + b.corda) / 2 for a, b in zip(s, s[1:]))
    x = np.linspace(0, 1, 2001)
    f = corda_norm(p, x)
    p.pianta_corda = round(S / (s[-1].y * float((f[1:] + f[:-1]).sum() / 2 / 2000)), 1)


@lru_cache(64)
def _posizioni(px, py, n):
    """Ascisse a uguale sviluppo della curva: le sezioni si infittiscono dove la corda cala in fretta."""
    x = 1 - (1 - np.linspace(0, 1, 4001)) ** 2
    y = bezier(px, py, x)
    s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), 0.6 * np.diff(y)))])
    return np.interp(np.linspace(0, s[-1], n), s, x)


def _posizioni_disegno(p, n):
    """Come `_posizioni` per l'ala disegnata: contano entrambi i bordi e ogni spigolo resta una sezione."""
    x = 1 - (1 - np.linspace(0, 1, 2001)) ** 2
    a, c = bordi(p, x)
    s = np.concatenate([[0], np.cumsum(np.sqrt(np.diff(x) ** 2 + 0.36 * (np.diff(a) ** 2 + np.diff(a + c) ** 2)))])
    spigoli = [q[0] for v in (p.pianta_dis["ba"], p.pianta_dis["bu"]) for i, q in enumerate(v) if q[2] == "angolo" or q[3] == "linea" or i and v[i - 1][3] == "linea"]
    # Sezioni quasi sovrapposte non servono al calcolo e rovinano i solidi: vince lo spigolo, e tra due spigoli vicini il primo
    fissi = [0.0]
    for q in sorted(spigoli):
        if 0.002 < q - fissi[-1] and q < 0.998:
            fissi.append(float(q))
    fissi = np.array(fissi + [1.0])
    x = np.interp(np.linspace(0, s[-1], n), s, x)
    return np.unique(np.concatenate([fissi, x[np.abs(x[:, None] - fissi).min(1) > 0.004]]))


def espandi(p: Progetto, n=None) -> Progetto:
    """Progetto equivalente a sezioni fitte, usato da calcolo ed esportazioni.

    n: quante sezioni, oppure le distanze esatte [mm] dalla mezzeria (vedi `posizioni_lisce`). Le sezioni di progetto restano tutte; tra l'una e l'altra profilo e svergolamento sono interpolati.
    """
    if p.pianta != "Curva":
        return p
    q = p.copia()
    b2 = p.sezioni[-1].y
    ys = np.array([s.y for s in p.sezioni])
    if isinstance(n, np.ndarray):
        base = None
    elif ala_disegnata(p):
        base = _posizioni_disegno(p, max(n or p.pianta_n, 2)) * b2
    else:
        base = _posizioni(tuple(p.pianta_x), tuple(p.pianta_y), max(n or p.pianta_n, 2)) * b2
    # Nell'ultimo tratto la punta va a corda piccola: basta il passo già fitto della curva
    tieni = [] if base is None else [v for v in base if np.min(abs(ys - v)) > 0.25 * b2 / max(n or p.pianta_n, 2) or v > 0.93 * b2 and np.min(abs(ys - v)) > 0.004 * b2]
    Y = n if base is None else np.unique(np.concatenate([ys, tieni]))
    c, x = geometria(p, Y)
    sv = np.interp(Y, ys, [s.svergolo for s in p.sezioni])
    sez = []
    for v, ci, xi, w in zip(Y, c, x, sv):
        i = int(np.clip(np.searchsorted(ys, v, side="right") - 1, 0, len(ys) - 1))
        a = p.sezioni[i]
        if i == len(ys) - 1 or abs(v - a.y) < 1e-9 or a.profilo == p.sezioni[i + 1].profilo:
            nome = a.profilo
        else:
            nome = f"{a.profilo}|{p.sezioni[i + 1].profilo}|{(v - a.y) / (ys[i + 1] - a.y):.4f}"
        sez.append(Sezione(float(v), float(ci), float(xi), a.diedro if v < b2 else 0.0, float(w), nome))
    q.sezioni, q.pianta = sez, "Sezioni"
    return q


def posizioni_lisce(p: Progetto, n, fissi=()):
    """Circa n distanze [mm] a passo uguale lungo i bordi d'attacco e d'uscita: fitte dove il contorno gira. Passano per le sezioni di progetto e per `fissi`."""
    b2 = p.sezioni[-1].y
    y = b2 * (1 - (1 - np.linspace(0, 1, 6001)) ** 4)                 # fittissime in punta, dove i bordi vanno quasi per il lungo
    c, a = geometria(p, y)
    passo = np.maximum(*(np.hypot(np.diff(y), np.diff(q)) for q in (a, a + c)))
    # Dove i bordi girano servono più sezioni: un quarto di giro conta come un quarto della semiala
    giro = sum(abs(np.diff(np.unwrap(np.arctan2(np.diff(q), np.diff(y))), prepend=0)) for q in (a, a + c))
    giro[0] = 0
    L = np.r_[0, np.cumsum(passo + 0.25 * b2 * giro / np.pi)]
    k = np.unique(np.interp([*(s.y for s in p.sezioni), *fissi], y, L))
    k = k[np.append(True, np.diff(k) > 1)]
    k[-1] = L[-1]
    v = np.concatenate([np.linspace(u, w, max(3, round(n * (w - u) / L[-1])) + 1)[:-1] for u, w in zip(k, k[1:])] + [L[-1:]])
    out = np.interp(v, L, y)
    for q in [s.y for s in p.sezioni]:
        out[int(abs(out - q).argmin())] = q                           # esatte, senza l'errore dell'interpolazione
    return out


def confronto_ellisse(p: Progetto, x):
    """Corda normalizzata di un'ellisse perfetta."""
    return np.sqrt(np.clip(1 - np.asarray(x, float) ** 2, 0, 1))


def efficienza_pianta(eta, carico):
    """Fattore di Oswald della sola ala dalla distribuzione di portanza (1 = ellittica, Prandtl)."""
    th = np.linspace(0, np.pi, 801)
    y = np.cos(th)
    o = np.argsort(eta)
    G = np.interp(y, np.concatenate([[-1], np.asarray(eta)[o], [1]]), np.concatenate([[0], np.asarray(carico)[o], [0]]))
    A = np.array([np.trapezoid(G * np.sin(k * th), th) for k in range(1, 12)])
    return float(1 / (np.arange(1, 12) * (A / A[0]) ** 2).sum())


# ---------------------------------------------------------------- PlanformCreator2
def leggi_pc2(percorso, p: Progetto) -> tuple[Progetto, list[str]]:
    """Applica al progetto l'ala di un file .pc2. Restituisce anche le note su ciò che non si può trasferire."""
    d = json.loads(Path(percorso).read_text(encoding="utf-8"))
    if d.get("pc2_version", 1) < 2 or "chord_distribution" not in d:
        raise ValueError(tr("Questo file è di una vecchia versione: aprilo e salvalo di nuovo con PlanformCreator2."))
    q, note = p.copia(), []
    b2, cr = float(d["halfspan"]), float(d["chord_root"])
    cd, rif, linea = d["chord_distribution"], d.get("chord_reference", {}), d.get("reference_line", {})
    r0 = rif["py"][0] if "py" in rif else rif.get("p0y", 0.75)
    r1 = rif["py"][-1] if "py" in rif else rif.get("p1y", 0.75)
    if len(rif.get("py", [])) > 2:
        note.append(tr("Il riferimento della corda a più punti è stato ridotto ai valori di radice ed estremità."))
    q.pianta_corda, q.pianta_rif, q.pianta_rif_e, q.pianta_freccia = cr, 100 * r0, 100 * r1, float(d.get("sweep_angle", 0))
    q.piega_x, q.piega_y = list(linea.get("px", [0, 1])), list(linea.get("py", [0, 0]))
    curva = cd.get("chord_style") != "Trapezoid"
    q.pianta_dis = senza_curve(q.pianta_dis)
    if curva:
        x = cd.get("px", [0, cd.get("p1x", 0.5), 1, 1])
        y = cd.get("py", [1, cd.get("p1y", 1), cd.get("p2y", 0.8), cd.get("p3y", 0.05)])
        q.pianta, q.pianta_x, q.pianta_y = "Curva", [float(v) for v in x], [float(v) for v in y]
        if q.pianta_y[-1] < CORDA_MIN_PUNTA:
            note.append(tr("La corda alla punta è stata portata dal {} al {}% della radice: più stretta non si calcola bene.", format(100 * q.pianta_y[-1], ".0f"), format(100 * CORDA_MIN_PUNTA, ".0f")))
            q.pianta_y[-1] = CORDA_MIN_PUNTA
    else:
        q.pianta = "Sezioni"
    fine = np.linspace(0, 1, 4001)
    cn = bezier(q.pianta_x, q.pianta_y, fine) if curva else None
    sez, cerniere, prec = [], [], p.sezioni[0].profilo
    # Svergolamento interpolato tra le sezioni che lo definiscono, diedro ereditato dall'interno
    W = [w for w in d.get("wingSections", []) if not w.get("is_for_panels")]
    punti = {int(i): float(v) for i, v in linea.get("points", []) if 0 < int(i) < len(W) - 1}
    pos = []
    for w in W:
        if w.get("xn") is not None:
            pos.append(float(w["xn"]))
        else:
            pos.append(float(np.interp(-w["cn"], -cn, fine)))
    tw = [(x, w["twist"]) for x, w in zip(pos, W) if w.get("twist") is not None]
    if not tw or tw[0][0] > 0:
        tw = [(0.0, 0.0)] + tw
    ordine = np.argsort(pos)
    diedro, xt = 0.0, []
    for i in ordine:
        w, x = W[i], pos[i]
        diedro = float(w.get("dihedral", diedro) or 0) if w.get("dihedral") is not None else diedro
        if w.get("airfoil"):
            f = Path(percorso).parent / str(w["airfoil"]).split("/")[-1]
            cand = [f] + list(Path(percorso).parent.glob(f"*/{f.name}"))
            f = next((c for c in cand if c.is_file()), None)
            try:
                if f:
                    nome, co = leggi_dat(f)
                    prec = Path(f.name).stem[:24]
                    q.profili_personali[prec] = co.tolist()
                    carica(prec, q.profili_personali)
                else:
                    raise ValueError
            except Exception:
                note.append(tr("Il profilo {} non si trova accanto al file: ho lasciato {}.", Path(str(w['airfoil'])).name, prec))
        if w.get("hinge_cn"):
            cerniere.append(float(w["hinge_cn"]))
        c = cr * (float(np.interp(x, fine, cn)) if curva else float(w.get("cn") or np.nan))
        r = r0 + (r1 - r0) * x
        xt.append(c)
        sez.append(Sezione(round(x * b2, 1), c, cr * r0 + np.tan(np.radians(q.pianta_freccia)) * x * b2 - r * c, diedro,
                           float(np.interp(x, [t[0] for t in tw], [t[1] for t in tw])), prec))
    if not curva:                                           # nei trapezi le sezioni senza corda propria stanno sulla retta
        c = np.array(xt)
        sp = sorted([(0.0, 0.0), (1.0, 0.0)] + [(pos[i], v) for i, v in punti.items()])
        spx, spy = [a for a, _ in sp], [b for _, b in sp]
        ok, X = np.isfinite(c), np.array([s.y for s in sez]) / b2
        for s, ci, x in zip(sez, np.interp(X, X[ok], c[ok]), X):
            s.corda, s.x_ba = float(ci), cr * (r0 + float(np.interp(x, spx, spy))) + np.tan(np.radians(q.pianta_freccia)) * x * b2 - (r0 + (r1 - r0) * x) * float(ci)
    sez[-1].diedro = 0.0
    q.sezioni = sez
    if not any(s.diedro for s in sez) and any(s.diedro for s in p.sezioni):
        note.append(tr("Il file non contiene diedro: impostalo nella tabella delle sezioni."))
    if cerniere:
        q.flap_corda = round(100 * (1 - float(np.mean(cerniere))), 1)
        if np.ptp(cerniere) > 0.005:
            note.append(tr("La profondità dei flap varia lungo l'ala: ho usato il valore medio, {}% della corda.", format(q.flap_corda, ".0f")))
    q.nome = d.get("wing_name", q.nome)
    if d.get("mass"):
        q.massa = float(d["mass"]) * (1000 if float(d["mass"]) < 100 else 1)
    aggiorna(q)
    return q, note


def scrivi_pc2(percorso, p: Progetto):
    """Salva l'ala come progetto PlanformCreator2 (.pc2) e i profili accanto, in «airfoils»."""
    from .prestazioni import Cerniere
    from .profili import scrivi_dat
    if ala_disegnata(p):                                    # PlanformCreator2 non ha contorni liberi: si salvano sezioni fitte
        p = p.copia()
        ex = p.sezioni
        c, x = geometria(p, ys := np.unique(np.concatenate([_posizioni_disegno(p, 14) * ex[-1].y, [s.y for s in ex]])))
        ys = [v for i, v in enumerate(ys) if i in (0, len(ys) - 1) or v - ys[i - 1] > 1 and ys[-1] - v > 1]
        c, x = geometria(p, ys)
        vicina = lambda v: max((s for s in ex if s.y <= v + 1e-6), key=lambda s: s.y)
        p.sezioni = [Sezione(float(v), float(a), float(b), vicina(v).diedro, float(np.interp(v, [s.y for s in ex], [s.svergolo for s in ex])), vicina(v).profilo) for v, a, b in zip(ys, c, x)]
        p.pianta = "Sezioni"
    f = Path(percorso)
    cart = f.parent / f"{f.stem}_airfoils"
    cart.mkdir(exist_ok=True)
    b2 = p.sezioni[-1].y
    ex = espandi(p).sezioni
    linea = Cerniere(p, *([getattr(s, k) for s in ex] for k in ("y", "corda", "x_ba")))
    curva = p.pianta == "Curva"
    cr = p.pianta_corda if curva else p.sezioni[0].corda
    W = []
    for i, s in enumerate(p.sezioni):
        a = carica(s.profilo, p.profili_personali)
        scrivi_dat(cart / f"{a.nome}.dat", a.nome, a.coordinate)
        w = dict(xn=round(s.y / b2, 6), hinge_cn=round(float(linea.frazione(s.y)), 4), flap_group=2 if s.y / b2 >= p.alettone_da / 100 else 1, airfoil=f"{cart.name}/{a.nome}.dat")
        if not curva:
            w |= dict(cn=round(s.corda / cr, 6), defines_cn=True)
        if i:
            w["twist"] = round(s.svergolo - p.sezioni[0].svergolo, 1)
        if i < len(p.sezioni) - 1:
            w["dihedral"] = round(s.diedro, 1)
        W.append(w)
    d = dict(pc2_version=5, wing_name=p.nome, description="Creato con Plane Designer", fuselage_width=p.fus_larg_ala or p.fus_larghezza, halfspan=b2, chord_root=cr)
    if curva:
        d |= dict(sweep_angle=p.pianta_freccia, chord_distribution=dict(chord_style="Bezier", px=p.pianta_x, py=p.pianta_y),
                  chord_reference=dict(p0y=p.pianta_rif / 100, p1y=p.pianta_rif_e / 100), reference_line=dict(px=p.piega_x, py=p.piega_y))
    else:
        # Freccia media sulla linea del 25%; gli scarti delle sezioni intermedie diventano una linea spezzata
        k = [(s.y / b2, (s.x_ba + 0.25 * s.corda - 0.25 * cr) / cr) for s in p.sezioni]
        fr = k[-1][1] * cr / b2
        d |= dict(sweep_angle=float(np.degrees(np.arctan(fr))), chord_distribution=dict(chord_style="Trapezoid"), chord_reference=dict(p0y=0.25, p1y=0.25),
                  reference_line=dict(points=[[i, round(y - k[-1][1] * x, 6)] for i, (x, y) in enumerate(k) if 0 < i < len(k) - 1]))
    d |= dict(wingSections=W, flaps=dict(hinge_equal_ref_line=False))
    f.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")

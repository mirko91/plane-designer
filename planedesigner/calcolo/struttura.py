"""Verifica strutturale di massima dell'ala: longherone, baionetta, torsione, divergenza e flutter.

Modello a trave incastrata alla radice. La flessione è affidata al solo longherone, la torsione a rivestimento, nucleo
e tubo: due scelte prudenti. I valori dei materiali sono tipici e ribassati; quelli veri dipendono dal lotto e dall'incollaggio.
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np
from scipy.linalg import eigh

from ..lingua import tr
from .asse import Asse
from .copertura import copertura, soletta
from .prestazioni import G0, Risultati
from .servi import velocita_verifica

# E [GPa], tensione di lavoro a rottura per flessione/compressione [MPa], G [GPa], densità [kg/m³]
MATERIALI = {
    "Carbonio pultruso": (120, 700, 4.0, 1550),
    "Carbonio unidirezionale laminato": (100, 450, 4.0, 1500),
    "Vetro unidirezionale": (38, 350, 3.5, 1900),
    "Abete / pino": (10, 35, 0.6, 450),
    "Compensato di betulla": (9, 35, 0.7, 680),
}
BAIONETTE = {"Acciaio armonico": (205, 1300), "Carbonio pieno": (120, 700), "Alluminio 7075": (71, 450), "Alluminio 6061 / 6082": (69, 250), "Vetro pieno": (38, 400)}
RIVESTIMENTI = {"Nessuno o pellicola": 0.0, "Balsa": 0.15, "Compensato di betulla": 0.7, "Vetro ±45°": 7.0, "Carbonio ±45°": 25.0, "PLA / PETG": 0.8}  # G [GPa]
NUCLEI = {"Vuoto o centine": 0.0, "EPS": 0.003, "XPS": 0.006, "Rohacell / Airex": 0.02}                                                        # G [GPa]
TIPI = ["Solette + anima", "Tubo"]


def _sagoma(prof):
    """Spessore t(x), area e sviluppo del profilo a corda unitaria."""
    c = prof.coordinate
    i = int(np.argmin(c[:, 0]))
    x = np.linspace(0, 1, 201)
    t = np.interp(x, c[:i + 1][::-1, 0], c[:i + 1][::-1, 1]) - np.interp(x, c[i:, 0], c[i:, 1])
    return x, np.maximum(t, 0), c


def _sezioni(r: Risultati, n=60):
    """Grandezze dell'ala lungo il pannello, da radice a estremità (SI)."""
    m, p, w = r.m, r.m.p, r.m.w
    y = np.linspace(0, w.semi, n + 1)
    c = np.interp(y, w.y, w.c)
    linea = Asse(r)
    fr = [float(linea.frazione(1000 * a, 1000 * b, 1000 * x)) for a, b, x in zip(w.y, w.c, w.x)]
    nome = ("t", "A", "S", "Ad", "Sd", "J", "cm")
    v = {k: [] for k in nome}
    for q, xp in zip(m.profili, fr):
        x, t, co = _sagoma(q)
        d = np.hypot(np.diff(co[:, 0]), np.diff(co[:, 1]))
        ant = (co[1:, 0] + co[:-1, 0]) / 2 <= xp
        dx = x[1] - x[0]
        v["t"].append(np.interp(xp, x, t))
        v["A"].append(t.sum() * dx)
        v["S"].append(d.sum())
        v["Ad"].append(t[x <= xp].sum() * dx)
        v["Sd"].append(d[ant].sum() + np.interp(xp, x, t))
        v["J"].append((t**3).sum() * dx / 3)                          # torsione di un solido sottile
        a = q.polare(np.array([0.0]), 2e5, p.ncrit)
        v["cm"].append(float(a["cm"][0]))
    g = {k: np.interp(y, w.y, v[k]) for k in nome}
    xs = np.interp(y, w.y, fr)
    # Dove si verifica il longherone: non nell'ultimo decimo di semiala né oltre la sua fine
    k = slice(0, max(min(n - 5, int((1000 * y <= linea.fine + 1e-6).sum())), 2))
    return NS(y=y, c=c, xp=xs, k=k, pelle=sum(soletta(p)) / 1000, cop=copertura(p, 1000 * y, xs), **g)


def carichi(r: Risultati, s):
    """Taglio [N] e momento flettente [N·m] su una semiala al fattore di carico n_max, tolto il peso dell'ala."""
    m, p, w = r.m, r.m.p, r.m.w
    f = r.fasi["crociera"]
    i = int(np.argmin(abs(f.V - r.Vs)))
    eta = m.eta * w.semi
    d = eta > 0
    lp = np.interp(s.y, eta[d], (f.cl[d, i] * m.R.strisce["corda"][m.s_ala][d]))
    lp *= np.where(s.y > eta[d][-1], np.sqrt(np.clip((w.semi - s.y) / (w.semi - eta[d][-1]), 0, 1)), 1)
    dy = s.y[1] - s.y[0]
    integra = lambda q: (np.sum(q) - (q[0] + q[-1]) / 2) * dy
    lp = lp / integra(lp) * p.n_max * m.W / 2
    s.portanza = lp                                                   # [N/m] a pieno carico
    ala = 0.7 * min(p.densita_ala * w.S_ali * 100, 0.8 * p.massa) / 1000 * G0      # alleggerimento prudente: solo il 70% del peso dell'ala
    q = lp - s.c / integra(s.c) * p.n_max * ala / 2
    cum = lambda g: np.concatenate([np.cumsum(((g[1:] + g[:-1]) / 2 * dy)[::-1])[::-1], [0]])
    T = cum(q)
    return q, T, cum(T)


def longherone(p, s, T, M):
    """Rigidezza, tensioni e margini lungo l'apertura."""
    E, sig, G, rho = MATERIALI[p.long_mat]
    h = s.t * s.c - s.pelle                         # altezza disponibile tra i rivestimenti
    if p.long_tipo == "Tubo":
        D, d = p.tubo_d / 1000, min(p.tubo_di, p.tubo_d - 0.2) / 1000
        I = np.full_like(h, np.pi / 64 * (D**4 - d**4))
        sigma = M * D / 2 / I / 1e6
        area, entra, sp_ric, anima = np.pi / 4 * (D**2 - d**2), h >= D, None, None
        GJ = np.full_like(h, 2 * I[0] * G * 1e9)
    else:
        b = p.long_larg / 1000
        t = np.interp(s.y, [0, s.y[-1]], [p.long_sp_r, p.long_sp_e]) / 1000
        g = np.maximum(h - t, 1e-4)                                   # distanza tra i baricentri delle solette
        I = b * t * g**2 / 2 + b * t**3 / 6
        sigma = M * (g + t) / 2 / I / 1e6
        area, entra, GJ = 2 * b * t, h > 2.5 * t, np.zeros_like(h)
        S = sig * 1e6 / p.sic_strutt
        # M = S b t (h - t) -> spessore richiesto
        disc = h**2 - 4 * M / (S * b)
        sp_ric = np.where(disc > 0, (h - np.sqrt(np.maximum(disc, 0))) / 2, np.nan) * 1000
        anima = T / g                                                 # flusso di taglio nell'anima [N/m]
    massa = 2 * np.sum((area * rho * np.ones_like(h))[:-1]) * (s.y[1] - s.y[0]) * 1000
    with np.errstate(divide="ignore"):
        marg = np.where(sigma > 0, sig / p.sic_strutt / np.maximum(sigma, 1e-9), np.inf)
    return NS(E=E * 1e9, sig=sig, I=I, sigma=sigma, margine=marg, h=h, entra=entra, sp_ric=sp_ric, anima=anima, GJ=GJ, massa=massa, k=s.k)


def _freccia(s, M, EI):
    dy = s.y[1] - s.y[0]
    k = M / EI
    th = np.concatenate([[0], np.cumsum((k[1:] + k[:-1]) / 2 * dy)])
    return np.concatenate([[0], np.cumsum((th[1:] + th[:-1]) / 2 * dy)])


def baionetta(p, s, T, M):
    """Tondo pieno: flessione al giunto e pressione nella sede."""
    E, sig = BAIONETTE[p.bai_mat]
    y0 = p.bai_y / 1000
    Mg, Tg, h = (float(np.interp(y0, s.y, q)) for q in (M, T, s.t * s.c - s.pelle))
    d, L = p.bai_d / 1000, p.bai_l / 1000
    sigma = 32 * Mg / (np.pi * d**3) / 1e6
    d_min = (32 * Mg * p.sic_strutt / (np.pi * sig * 1e6)) ** (1 / 3) * 1000
    q = 6 * Mg / L**2 + 4 * Tg / L                                    # carico lineare massimo all'imbocco della sede
    return NS(M=Mg, sigma=sigma, margine=sig / p.sic_strutt / max(sigma, 1e-9), d_min=d_min, h=h * 1000, entra=h * 1000 > p.bai_d + 1,
              pressione=q / d / 1e6, reazione=1.5 * Mg / L + Tg)


def rigidezza_torsionale(p, s, long):
    """GJ [N·m²]: cella chiusa (Bredt) + nucleo pieno + tubo. Restituisce anche l'asse elastico in frazione di corda."""
    G, ts = RIVESTIMENTI[p.riv_mat] * 1e9, p.rivestimento / 1000
    k = s.cop.stato                                                   # 2 ala chiusa intera, 1 solo cassone, 0 aperta: la pellicola non conta
    A = np.where(k == 2, s.A, s.Ad) * s.c**2
    S = np.where(k == 2, s.S, s.Sd) * s.c
    GJ = (k > 0) * G * 4 * A**2 * ts / S + NUCLEI[p.nucleo] * 1e9 * s.J * s.c**4 + long.GJ
    asse = float((np.where(k == 2, 0.36, 0.6 * s.xp + 0.08) * s.c**2).sum() / (s.c**2).sum())
    return np.maximum(GJ, 1e-3), asse


# ---------------------------------------------------------------- aeroelasticità
def _theodorsen(k):
    k = np.maximum(k, 1e-6)
    from scipy.special import hankel2
    a, b = hankel2(1, k), hankel2(0, k)
    return a / (a + 1j * b)


def aeroelastica(L, EI, GJ, m, Icg, corda, asse, cg, rho, cla=2 * np.pi, Vmax=200.0, ne=16, modi=5):
    """Divergenza e flutter flesso-torsionale di una semiala incastrata (elementi finiti + teoria delle strisce, metodo p-k).

    EI, GJ, m (massa per metro), Icg (inerzia baricentrica per metro) e corda sono funzioni di y.
    """
    le = L / ne
    ng = 3 * (ne + 1)                                                 # h, pendenza, torsione per nodo
    gp = np.array([-np.sqrt(0.6), 0, np.sqrt(0.6)])
    wg = np.array([5, 8, 5]) / 9
    Kf, Mf = np.zeros((ng, ng)), np.zeros((ng, ng))
    punti = []
    for e in range(ne):
        idx = np.arange(3 * e, 3 * e + 6)
        for g, wt in zip(gp, wg):
            z = (1 + g) / 2
            y, J = (e + z) * le, wt * le / 2
            H = np.array([1 - 3 * z**2 + 2 * z**3, le * (z - 2 * z**2 + z**3), 0, 3 * z**2 - 2 * z**3, le * (z**3 - z**2), 0])
            Hs = np.array([(-6 + 12 * z) / le**2, (-4 + 6 * z) / le, 0, (6 - 12 * z) / le**2, (-2 + 6 * z) / le, 0])
            A = np.array([0, 0, 1 - z, 0, 0, z])
            As = np.array([0, 0, -1 / le, 0, 0, 1 / le])
            c = corda(y)
            xa = (cg - asse) * c
            mm, Ie = m(y), Icg(y) + m(y) * xa**2
            Kf[np.ix_(idx, idx)] += J * (EI(y) * np.outer(Hs, Hs) + GJ(y) * np.outer(As, As))
            Mf[np.ix_(idx, idx)] += J * (mm * np.outer(H, H) + mm * xa * (np.outer(H, A) + np.outer(A, H)) + Ie * np.outer(A, A))
            punti.append((idx, H, A, J, c / 2))
    lib = np.arange(3, ng)
    lam, Phi = eigh(Kf[np.ix_(lib, lib)], Mf[np.ix_(lib, lib)], subset_by_index=[0, modi - 1])
    w0 = np.sqrt(np.maximum(lam, 0))
    a = 2 * asse - 1                                                  # posizione dell'asse elastico in semicorde dal centro
    # Integrali modali: le forze (h positivo in basso) per potenze della semicorda
    P = np.zeros((ng, modi))
    P[3:] = Phi
    I = {k: np.zeros((modi, modi)) for k in ("hh1", "hh2", "ha1", "ha2", "ha3", "ah2", "ah3", "aa2", "aa3", "aa4")}
    for idx, H, A, J, b in punti:
        h, al = H @ P[idx], A @ P[idx]
        for k in I:
            I[k] += J * b ** int(k[2]) * np.outer(h if k[0] == "h" else al, h if k[1] == "h" else al)
    pr = np.pi * rho
    Ma = pr * (I["hh2"] - a * I["ha3"] - a * I["ah3"] + (0.125 + a * a) * I["aa4"])
    b_rif = float(np.mean([q[4] for q in punti]))

    def matrici(V, C):
        q = rho * V * cla * C
        Ca = pr * V * I["ha2"] + q * (I["hh1"] + (0.5 - a) * I["ha2"]) + pr * V * (0.5 - a) * I["aa3"] - q * (a + 0.5) * (I["ah2"] + (0.5 - a) * I["aa3"])
        Ka = V * q * (I["ha1"] - (a + 0.5) * I["aa2"])
        return Ca, Ka

    # Divergenza: K + Ka(C = 1) singolare
    Ka1 = matrici(1.0, 1.0)[1]
    ev = np.linalg.eigvals(np.linalg.solve(np.diag(w0**2), -Ka1))
    ev = ev[(abs(ev.imag) < 1e-6 * abs(ev).max()) & (ev.real > 0)].real
    Vd = float(1 / np.sqrt(ev.max())) if len(ev) else np.inf

    Mt = np.eye(modi) + Ma
    Mi = np.linalg.inv(Mt)

    def poli(V, w):
        """Autovalori alla velocità V per ogni pulsazione di prova w: una riga per pulsazione, tutte in una volta."""
        Ca, Ka = matrici(V, _theodorsen(w * b_rif / V)[:, None, None])
        A = np.zeros((len(w), 2 * modi, 2 * modi), complex)
        A[:, :modi, modi:] = np.eye(modi)
        A[:, modi:, :modi] = -Mi @ (np.diag(w0**2) + Ka)
        A[:, modi:, modi:] = -Mi @ Ca
        return np.linalg.eigvals(A)

    nm = min(4, modi)
    w = np.sqrt(np.sort(np.linalg.eigvals(Mi @ np.diag(w0**2)).real))[:nm]
    VV = np.linspace(Vmax / 80, Vmax, 80)
    storia, Vf, wf = [], np.inf, None
    prec = np.full(nm, -1e-6)
    for iv, V in enumerate(VV):
        sm = np.zeros(nm)
        wj, vivi = np.maximum(w, 1e-3), np.arange(nm)                 # modi non ancora a convergenza
        for _ in range(12):
            z = poli(V, wj[vivi])
            scarto = np.where(z.imag > 1e-6, abs(z.imag - wj[vivi][:, None]), np.inf)
            k = scarto.argmin(1)
            n = np.arange(len(vivi))
            c = np.isfinite(scarto[n, k])                             # senza radici oscillanti il modo resta com'era
            sm[vivi[~c]] = 0
            vivi, q, d = vivi[c], z[n, k][c], scarto[n, k][c]
            w[vivi], sm[vivi] = q.imag, q.real
            aperti = d >= 1e-4 * wj[vivi]
            wj[vivi] = q.imag
            vivi = vivi[aperti]
            if not len(vivi):
                break
        storia.append((V, w.copy(), sm / np.maximum(w, 1e-6)))
        su = (sm > 0) & (prec <= 0)
        if su.any() and not np.isfinite(Vf):
            j = int(np.argmax(su * sm))
            V0 = VV[iv - 1] if iv else 0.0
            Vf = float(V0 + (V - V0) * (-prec[j]) / (sm[j] - prec[j]))
            wf = float(w[j])
        prec = sm
    return NS(Vd=Vd, Vf=Vf, wf=wf, freq=w0 / (2 * np.pi), storia=storia)


def analizza_struttura(r: Risultati) -> NS:
    """Analisi completa dell'ala; il risultato resta in `r`, perché la chiedono più schede."""
    if getattr(r, "struttura", None) is None:
        r.struttura = _analizza_struttura(r)
    return r.struttura


def _analizza_struttura(r):
    m, p, w = r.m, r.m.p, r.m.w
    s = _sezioni(r)
    q, T, M = carichi(r, s)
    lo = longherone(p, s, T, M)
    GJ, asse = rigidezza_torsionale(p, s, lo)
    EI = lo.E * lo.I
    fr = _freccia(s, M, EI)
    V = velocita_verifica(r)
    pd = 0.5 * m.rho * V * V
    dy = s.y[1] - s.y[0]
    cum = lambda g: np.concatenate([np.cumsum(((g[1:] + g[:-1]) / 2 * dy)[::-1])[::-1], [0]])
    # Torsione in affondata: solo il momento del profilo, alla velocità di verifica
    Mt = cum(pd * s.c**2 * s.cm)
    rot = np.degrees(np.concatenate([[0], np.cumsum(((Mt / GJ)[1:] + (Mt / GJ)[:-1]) / 2 * dy)]))
    f = lambda v: (lambda y: float(np.interp(y, s.y, v)))
    mu = p.densita_ala / 10 * s.c                                     # g/dm² -> kg/m² -> kg/m
    ae = aeroelastica(w.semi, f(EI), f(GJ), f(mu), f(mu * (0.25 * s.c) ** 2), f(s.c), asse, p.cg_sez / 100, m.rho, Vmax=max(4 * V, 80))
    bai = baionetta(p, s, T, M)
    Vlim = min(ae.Vd, ae.Vf) / 1.2
    av = []
    i = int(np.argmin(lo.margine[:-3]))
    if lo.margine[i] < 1:
        av.append(tr("Longherone insufficiente a {} mm dalla radice: regge {}% del carico richiesto.", format(1000 * s.y[i], ".0f"), format(lo.margine[i] * 100, ".0f")))
    if not lo.entra[lo.k].all():
        k = int(np.argmin(lo.entra[lo.k]))
        av.append(tr("Il longherone non entra nel profilo oltre {} mm dalla radice.", format(1000 * s.y[k], ".0f")))
    if bai.margine < 1:
        av.append(tr("Baionetta sottodimensionata: serve almeno {} mm.", format(bai.d_min, ".1f")).replace(".", ",", 1))
    if not bai.entra:
        av.append(tr("La baionetta non entra: al giunto l'altezza utile è {} mm.", format(bai.h, ".1f")).replace(".", ",", 1))
    if fr[-1] > 0.15 * w.semi:
        av.append(tr("Flessione a pieno carico {} mm all'estremità: ala molto flessibile.", format(1000 * fr[-1], ".0f")))
    if Vlim < V:
        av.append(tr("Aeroelasticità: velocità massima sicura {} m/s, sotto i {} m/s di verifica. Aumenta la rigidezza torsionale o avanza il baricentro delle sezioni.", format(Vlim, ".0f"), format(V, ".0f")))
    return NS(s=s, q=q, T=T, M=M, long=lo, freccia=fr, freccia1=fr / p.n_max, GJ=GJ, asse=asse, Mt=Mt, rotazione=rot, V=V, ae=ae, bai=bai, Vlim=Vlim, avvisi=av)


def dimensiona(r: Risultati) -> dict:
    """Misure minime (arrotondate per eccesso) di longherone e baionetta che rispettano il coefficiente di sicurezza."""
    p = r.m.p
    s = _sezioni(r)
    _, T, M = carichi(r, s)
    out = {}
    if p.long_tipo == "Tubo":
        E, sig, *_ = MATERIALI[p.long_mat]
        rap = min(p.tubo_di / p.tubo_d, 0.9)
        D = (32 * M[0] * p.sic_strutt / (np.pi * sig * 1e6 * (1 - rap**4))) ** (1 / 3) * 1000
        out["tubo_d"] = float(np.ceil(D * 2) / 2)
        out["tubo_di"] = float(np.floor(out["tubo_d"] * rap * 2) / 2)
    else:
        sp = longherone(p, s, T, M).sp_ric
        if not np.isfinite(sp[s.k]).all():
            raise ValueError(tr("Con questa larghezza le solette non bastano: allargale, scegli un materiale più resistente o un profilo più spesso."))
        # Rastremazione lineare che sta sopra lo spessore richiesto ovunque
        su = lambda v: float(np.ceil(max(v, 0.3) * 10 - 1e-9) / 10)
        x = s.y / s.y[-1]
        k = s.k
        best = None
        for e in np.arange(0.3, max(sp[0], 0.3) + 0.11, 0.1):
            a = su(np.max((sp[k] - e * x[k]) / (1 - x[k])))
            if best is None or a + e < best[0] - 1e-9:
                best = (a + e, a, float(round(e, 1)))
        q = p.copia()
        q.long_sp_r, q.long_sp_e = best[1], best[2]
        while longherone(q, s, T, M).margine[k].min() < 1 and q.long_sp_r < 20:
            q.long_sp_r = round(q.long_sp_r + 0.1, 1)
        out["long_sp_r"], out["long_sp_e"] = q.long_sp_r, q.long_sp_e
    d = baionetta(p, s, T, M).d_min
    out["bai_d"] = float(np.ceil(d * 2) / 2)
    return out

"""Ottimizzazione del profilo (forma libera, 17 parametri di Kulfan) e della pianta alare."""
from __future__ import annotations

from math import comb
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .disegno import ala_disegnata, bordi
from .pianta import aggiorna, espandi, geometria, TONDA
from .prestazioni import Risultati, analizza
from .profili import MODELLO, Profilo, asb


class Interrotto(Exception):
    pass


def _nessuno(*a):
    pass


# ------------------------------------------------------------------ profilo
def punti_da_analisi(r: Risultati, posizione=0.0):
    """Punti di lavoro (cl, Re, peso) di una stazione dell'ala nelle tre fasi di volo."""
    m = r.m
    k = int(np.argmin(abs(m.eta - posizione)))
    mot = m.p.motore
    out = []
    for nome, fase, V, peso in (("termica", "termica", max(r.V_min, 1.15 * r.Vs), 1.0), ("crociera", "crociera", r.V_eff, 1.0),
                                ("veloce", "veloce", (2.2 if mot else 1.8) * r.V_eff, 1.0)):
        f = r.fasi[fase]
        cl = float(np.interp(V, f.V, f.cl[k]))
        Re = float(np.interp(V, f.V, f.Re[k]))
        out.append(NS(nome=nome, V=V, cl=round(cl, 3), Re=round(Re, -3), peso=peso))
    return out


def _cst(x, n=8):
    N = n - 1
    B = np.stack([comb(N, i) * x**i * (1 - x) ** (N - i) for i in range(n)], 1)
    return np.sqrt(x)[:, None] * (1 - x)[:, None] * B


def _vincoli_forma(x0, te):
    """Vincoli lineari A x + b >= 0 sui 17 parametri di Kulfan perché il profilo resti normale.

    Dorso senza gobbe, naso tondo e senza incavi sotto, ventre con al più una leggera concavità dietro, un solo massimo di spessore
    vicino a quello di partenza. Dove il profilo di partenza ha già una concavità (autostabili, ventri incavati) resta ammessa quella.
    """
    x, h = np.concatenate([[0.015, 0.03, 0.05], np.linspace(0.08, 0.96, 23)]), 1e-3
    base = lambda v: np.hstack([_cst(v), (v * np.maximum(1 - v, 0) ** 8.5)[:, None]])
    d1 = (base(x + h) - base(x - h)) / (2 * h)
    d2 = (base(x + h) - 2 * base(x) + base(x - h)) / h**2
    sopra = lambda B: np.hstack([B[:, :8], 0 * B[:, :8], B[:, 8:]])
    sotto = lambda B: np.hstack([0 * B[:, :8], B[:, :8], B[:, 8:]])
    peso = np.minimum(x / 0.2, 1) ** 1.5                              # vicino al naso la curvatura cresce come x^-1,5
    vicino = lambda v: np.array([v[abs(x - a) <= 0.06].max() for a in x])   # la gobba può spostarsi di poco
    A, b = [], []
    # Dorso: curvatura mai verso l'alto
    D = sopra(d2) * peso[:, None]
    A.append(-D)
    b.append(np.maximum(vicino(D @ x0), 0))
    # Ventre: davanti convesso, dietro concavità piccola
    D = sotto(d2) * peso[:, None]
    A.append(D)
    b.append(np.maximum(vicino(-(D @ x0)), np.interp(x, [0.30, 0.45], [0.0, 0.35])))
    # Spessore: sale fino al massimo, poi cala fino al bordo d'uscita
    T = np.hstack([d1[:, :8], -d1[:, :8], np.zeros((len(x), 1))])
    fine = np.linspace(0.05, 0.95, 181)
    xm = float(np.clip(fine[np.argmax(_cst(fine) @ (x0[:8] - x0[8:16]) + te * fine)], 0.22, 0.42))
    pend = T @ x0 + te
    prima, dopo = x < xm - 0.07, x > xm + 0.07
    A += [T[prima], -T[dopo]]
    b += [te + np.maximum(-pend[prima], 0), -te + np.maximum(pend[dopo], 0)]
    # Raggio del naso: va con il quadrato del primo peso di ogni lato
    N = np.zeros((2, 17))
    N[0, 0], N[1, 8] = 1, -1
    v = N @ x0
    A.append(10 * N)
    b.append(-10 * np.minimum(v, np.maximum(0.75 * v, 0.09)))
    # Naso pieno anche sotto: nel primo 10% il ventre porta almeno la sua parte di spessore e nessun lato si svuota
    v = np.array([0.01, 0.025, 0.05, 0.08, 0.10])
    su, giu = sopra(base(v)), -sotto(base(v))
    scala = 10 / np.sqrt(v)[:, None]
    for lato, quota in ((su, 0.45), (giu, 0.30)):
        k = np.minimum(quota, (lato @ x0) / ((su + giu) @ x0))
        A.append(scala * (lato - k[:, None] * (su + giu)))
        b.append(np.zeros(len(v)))
        A.append(scala * lato)
        b.append(-0.78 * (scala * lato) @ x0)
    return np.vstack(A) / 10, np.concatenate(b) / 10


def _rete():
    """Rete di NeuralFoil valutata qui, per avere anche le derivate esatte: `nf` dà solo i valori, e stimarle per differenze costava una quarantina di valutazioni a passo.

    x (casi, 25) come in `nf.get_aero_from_kulfan_parameters`. Restituisce i valori (casi, 4) di confidenza, cl, cd e cm e una funzione che ne dà le derivate
    rispetto a x per gli elenchi `caso` e `uscita`. Un test confronta i valori con quelli della libreria.
    """
    from neuralfoil import main as N
    P, D = N._nn_parameters[MODELLO], N._scaled_input_distribution
    strati = sorted({int(k.split(".")[1]) for k in P})
    W, B = [P[f"net.{i}.weight"] for i in strati], [P[f"net.{i}.bias"] for i in strati]
    W[-1], B[-1] = W[-1][:4], B[-1][:4]                               # le altre uscite sono lo strato limite: qui non servono
    media, inv, n = np.ravel(D["mean_inputs_scaled"]), D["inv_cov_inputs_scaled"], D["N_inputs"]
    # Profilo e flusso capovolti: la libreria fa la media dei due per avere un risultato simmetrico
    vira, segno = np.arange(25), np.ones(25)
    vira[:8], vira[8:16], vira[23], vira[24] = np.arange(8, 16), np.arange(8), 24, 23
    segno[:17] = segno[18] = -1
    uscite = np.array([1.0, -1.0, 1.0, -1.0])

    def avanti(x):
        a, pend = x.T, []
        for w, b in zip(W[:-1], B[:-1]):
            z = w @ a + b[:, None]
            s = 1 / (1 + np.exp(-z))
            a = z * s
            pend.append(s * (1 + z * (1 - s)))
        y = (W[-1] @ a + B[-1][:, None]).T
        y[:, 0] -= ((x - media) @ inv * (x - media)).sum(1) / (2 * n)
        return y, pend

    def indietro(x, pend, caso, uscita):
        d = W[-1][uscita].T
        for w, q in zip(W[-2::-1], pend[::-1]):
            d = w.T @ (d * q[:, caso])
        d = d.T
        k = uscita == 0
        d[k] -= ((x[caso[k]] - media) @ (inv + inv.T)) / (2 * n)
        return d

    def valori(x):
        xf = x[:, vira] * segno
        (y, p), (yf, pf) = avanti(x), avanti(xf)
        m = (y + yf * uscite) / 2
        conf = N._sigmoid(m[:, 0])
        v = np.stack([conf, m[:, 1] / 2, np.exp((m[:, 2] - 2) * 2), m[:, 3] / 20], 1)
        scala = np.stack([conf * (1 - conf), np.full(len(x), 0.5), 2 * v[:, 2], np.full(len(x), 0.05)], 1)

        def derivate(caso, uscita):
            f = indietro(xf, pf, caso, uscita) * uscite[uscita][:, None]
            d = indietro(x, p, caso, uscita) + (f * segno)[:, vira]     # lo scambio è l'inverso di se stesso
            return d * scala[caso, uscita][:, None] / 2
        return v, derivate
    return valori


def ottimizza_profilo(base: Profilo, punti, ncrit=9.0, spessore_min=None, cm_min=None, clmax_min=None,
                      spessore_90=0.012, simmetrico=False, nome="ottimizzato", iterazioni=80, avanza=_nessuno, spessore_max=None):
    """Minimizza la somma pesata delle resistenze ai cl indicati.

    Vincoli: spessore massimo e al 90% della corda, momento, clmax al Re più basso,
    regolarità della superficie, forma normale (`_vincoli_forma`), confidenza di NeuralFoil >= 0.9.
    """
    n = len(punti)
    clt, Re, peso = (np.array([getattr(q, k) for q in punti], float) for k in ("cl", "Re", "peso"))
    peso = peso / peso.sum()
    k0 = base.kulfan
    te = max(float(k0["TE_thickness"]), 0.0015)
    spessore_min = base.spessore if spessore_min is None else spessore_min
    al = np.arange(-8, 14.01, 0.25)
    a0 = []
    for c, R in zip(clt, Re):
        p = base.polare(al, R, ncrit)
        i = int(np.argmax(p["cl"]))
        a0.append(np.interp(c, np.maximum.accumulate(p["cl"][:i + 1]) + 1e-9 * np.arange(i + 1), al[:i + 1]))
    x0 = np.concatenate([k0["upper_weights"], k0["lower_weights"], [k0["leading_edge_weight"]], np.array(a0) / 10])
    # Mappa lineare variabili libere -> 17 parametri + incidenze (nel caso simmetrico ventre = -dorso)
    if simmetrico:
        mezzo = (x0[:8] - x0[8:16]) / 2
        P = np.zeros((len(x0), 8 + n))
        P[:8, :8], P[8:16, :8], P[17:, 8:] = np.eye(8), -np.eye(8), np.eye(n)
        z0 = np.concatenate([mezzo, x0[17:]])
    else:
        P, z0 = np.eye(len(x0)), x0
    nv = len(z0)
    x0 = P @ z0
    xs = np.linspace(0.05, 0.95, 46)
    Cst, C90 = _cst(xs), _cst(np.array([0.9]))
    a_st = np.arange(6.0, 15.01, 1.0)                    # campo in cui si cerca il clmax
    R_st = Re.min()

    nn, q = _rete(), n + len(a_st)
    caso, uscita = np.concatenate([np.repeat(np.arange(n), 4), np.arange(n, q)]), np.concatenate([np.tile(np.arange(4), n), np.ones(len(a_st), int)])
    logRe = (np.log(np.concatenate([Re, np.full(len(a_st), R_st)])) - 12.5) / 3.5

    def rete(x, D=None):
        """cl, cd, cm, conf (m, n) e clmax (m) per le variabili x; D (m, variabili) sono piccoli spostamenti da x, valutati con le derivate esatte."""
        a = np.radians(np.concatenate([x[17:] * 10, a_st]))
        u = np.ones((q, 25))
        u[:, :17], u[:, 17] = x[:17], te * 50
        u[:, 18], u[:, 19], u[:, 20], u[:, 21], u[:, 22] = np.sin(2 * a), np.cos(a), np.sin(a) ** 2, logRe, (ncrit - 9) / 4.5
        v, derivate = nn(u)
        y = v[caso, uscita][None]
        if D is not None:
            d = derivate(caso, uscita)
            J = np.zeros((len(caso), len(x)))
            J[:, :17] = d[:, :17]
            b, k = a[caso], np.arange(4 * n)
            J[k, 17 + caso[k]] = ((d[:, 18] * 2 * np.cos(2 * b) - d[:, 19] * np.sin(b) + d[:, 20] * np.sin(2 * b)) * np.radians(10))[k]
            y = y + D @ J.T
        conf, cl, cd, cm = (y[:, i:4 * n:4] for i in range(4))
        s = y[:, 4 * n:]
        clmax = np.log(np.exp(40 * (s - s.max(1, keepdims=True))).sum(1)) / 40 + s.max(1)
        return cl, cd, cm, conf, clmax

    rug = lambda X: (np.diff(X[:, :8], 3, axis=1) ** 2).sum(1) + (np.diff(X[:, 8:16], 3, axis=1) ** 2).sum(1)
    _, cd0, _, conf0, clmax0 = rete(x0)
    base_cd = cd0[0]
    rug_max = 1.5 * rug(x0[None])[0] + 0.05
    conf_min = min(0.90, float(conf0.min()))

    def tutto(x, D):
        X = x + D
        cl, cd, cm, conf, clmax = rete(x, D)
        t = (X[:, :8] - X[:, 8:16])
        sp = t @ Cst.T + te * xs
        smax = np.log(np.exp(800 * (sp - sp.max(1, keepdims=True))).sum(1)) / 800 + sp.max(1) - 0.0023
        g = [100 * (smax - spessore_min) / 10, 100 * ((t @ C90.T)[:, 0] + 0.9 * te - spessore_90) / 10,
             (rug_max - rug(X)), *(conf - conf_min).T, *(np.diff(X[:, 17:][:, np.argsort(clt)], axis=1)).T, *(A_forma @ X[:, :17].T + b_forma[:, None])]
        if spessore_max is not None:
            g += [100 * (spessore_max - smax) / 10]
        if cm_min is not None:
            g += [10 * (cm.min(1) - cm_min)]
        if clmax_min is not None:
            g += [clmax - clmax_min]
        return (np.log(cd / base_cd) * peso).sum(1), np.stack(g, 1), (cl - clt) * 3

    A_forma, b_forma = _vincoli_forma(x0[:17], te)
    memo = {}

    def valuta(x):
        k = x.tobytes()
        if k not in memo:
            memo.clear()
            h = 1e-5
            f, g, e = tutto(P @ x, np.vstack([np.zeros(nv), h * np.eye(nv), -h * np.eye(nv)]) @ P.T)
            d = lambda v: (v[1:nv + 1] - v[nv + 1:]) / (2 * h)
            memo[k] = (f[0], g[0], e[0], d(f), d(g).T, d(e).T)
        return memo[k]

    passo = [0]

    def cb(x):
        passo[0] += 1
        avanza(min(passo[0] / iterazioni, 0.99), tr("Resistenza media {}%", format(100 * (np.exp(valuta(x)[0]) - 1), "+.1f")))

    nf_ = nv - n
    raggio = [0.25] * 8 if simmetrico else [0.25] * 16 + [0.4]
    limiti = [(v - d, v + d) for v, d in zip(z0[:nf_], raggio)] + [(-0.8, 1.3)] * n
    from scipy.optimize import minimize
    s = minimize(lambda x: valuta(x)[0], z0, jac=lambda x: valuta(x)[3], method="SLSQP", bounds=limiti, callback=cb,
                 constraints=[dict(type="ineq", fun=lambda x: valuta(x)[1], jac=lambda x: valuta(x)[4]),
                              dict(type="eq", fun=lambda x: valuta(x)[2], jac=lambda x: valuta(x)[5])],
                 options=dict(maxiter=iterazioni, ftol=1e-6))
    f, g, e, *_ = valuta(s.x)
    x = P @ s.x
    fattibile = g.min() > -2e-3 and abs(e).max() < 1e-2
    kf = asb.KulfanAirfoil(nome, upper_weights=x[:8], lower_weights=x[8:16], leading_edge_weight=x[16], TE_thickness=te)
    nuovo = Profilo(nome, kf.to_airfoil(n_coordinates_per_side=90).coordinates)
    ver = [cd_a_cl(nuovo, c, R, ncrit) for c, R in zip(clt, Re)]
    rif = [cd_a_cl(base, c, R, ncrit) for c, R in zip(clt, Re)]
    _, _, cm, conf, clmax = rete(x)
    return NS(profilo=nuovo, fattibile=fattibile, cd_prima=np.array(rif), cd_dopo=np.array(ver), punti=punti,
              clmax_prima=float(clmax0[0]), clmax_dopo=float(clmax[0]), cm=float(cm.min()), confidenza=float(conf.min()),
              iterazioni=passo[0], guadagno=float(1 - np.exp((np.log(np.array(ver) / rif) * peso).sum())))


def cd_a_cl(prof: Profilo, cl, Re, ncrit=9.0):
    al = np.arange(-8, 14.01, 0.25)
    p = prof.polare(al, Re, ncrit)
    i = int(np.argmax(p["cl"]))
    return float(np.interp(cl, np.maximum.accumulate(p["cl"][:i + 1]) + 1e-9 * np.arange(i + 1), p["cd"][:i + 1]))


# ------------------------------------------------------------------ ala
OBIETTIVI = {
    "Massima efficienza": tr("massimizza L/D"),
    "Minima caduta": tr("minimizza la velocità di discesa"),
    "Termica + trasferimento": tr("metà peso alla caduta minima, metà alla resistenza alla velocità indicata"),
    "Velocità": tr("minimizza la resistenza alla velocità indicata"),
}


def ottimizza_ala(p, obiettivo, V_rif=15.0, corda_min=80.0, Vs_max=None, svergolo=False, valutazioni=220, avanza=_nessuno,
                  rapporto_min=0.4, superficie_max=0.25, rapporto_max=1.0, alleggerisce=True):
    """Cambia le corde (e lo svergolamento) a parità di apertura. La coda si ridimensiona da sola.

    obiettivo: una voce di OBIETTIVI, oppure una funzione del risultato da rendere minima (vale circa 1 all'inizio).
    La massa segue la superficie con la densità superficiale dell'ala indicata nel progetto; con alleggerisce=False può solo crescere,
    così il guadagno non viene da un peso stimato.
    Nelle ali a curva cambiano la corda di radice e i due punti che danno la pienezza della curva.

    L'ala resta di forma normale: le corde calano dal centro alla punta e sempre più in fretta, la punta non è mai più larga del centro
    né più stretta di `rapporto_min` volte, la superficie cambia al massimo di `superficie_max` (frazione) e lo svergolamento cala verso
    la punta. Dove l'ala di partenza fa già diversamente, il difetto può restare ma non crescere.
    """
    r0 = analizza(p, veloce=True, n=12)
    S0, n = r0.m.w.S_ali, len(p.sezioni)
    c0 = np.array([s.corda for s in p.sezioni])
    curva, disegnata = p.pianta == "Curva", ala_disegnata(p)
    _pienezza = lambda u, x: 1 + 4 * (x[1] - 1) * u * (1 - u) + (x[2] - 1) * u
    Vs_max = r0.Vs * 1.02 if Vs_max is None else Vs_max

    def forma(q):
        """Stazioni (0-1), corde e bordi d'uscita su cui si giudica la forma: nelle ali a curva la punta estrema è solo un raccordo."""
        if curva:
            u = np.linspace(0, 0.95, 12)
            c, a = geometria(q, u * q.sezioni[-1].y)
            return u, c, a + c
        y, c, a = np.array([(s.y, s.corda, s.x_ba) for s in q.sezioni]).T
        return y / y[-1], c, a + c

    # La tuttala dritta ellittica resta tale: con la curva libera diventerebbe quasi rettangolare, e lo stallo in punta lo evita già una punta un po' più piena
    tonda = p.categoria == "Tuttala dritta" and curva and not disegnata and p.pianta_x[1] <= TONDA[0] and p.pianta_y[-2] <= TONDA[1]
    u0, corde0, uscita0 = forma(p)
    pend = lambda c: -np.diff(c) / np.diff(u0)                        # quanto cala la corda in ogni tratto
    cresce0, curva0 = np.maximum(np.diff(corde0), 0), np.minimum(np.diff(pend(corde0)), 0)
    dentro0 = np.minimum(np.diff(pend(uscita0)), 0)                  # bordo d'uscita che piega all'indentro
    rapporto = min(rapporto_min, corde0[-1] / corde0[0])
    largo = max(rapporto_max, corde0[-1] / corde0[0])
    sv0 = np.array([s.svergolo for s in p.sezioni])

    def vincoli(q, Vs):
        _, corde, uscita = forma(q)
        k = corde0[0]
        S = q.S_prova
        g = [(corde - corda_min) / k, (cresce0 - np.diff(corde)) / k, [(largo * corde[0] - corde[-1]) / k, corde[-1] / corde[0] - rapporto],
             (np.diff(pend(corde)) - curva0) / k + 0.03, (np.diff(pend(uscita)) - dentro0) / k + 0.05, [S / S0 - 1 + superficie_max, superficie_max + 1 - S / S0], [Vs_max / Vs - 1]]
        if svergolo:
            sv = np.array([s.svergolo for s in q.sezioni])
            salto = np.minimum(np.diff(sv0), -0.5 - 6 * np.diff([s.y for s in q.sezioni]) / q.sezioni[-1].y)   # niente scalini
            g += [(np.maximum(np.diff(sv0), 0) - np.diff(sv)) / 5, (np.diff(sv) - salto) / 5, [(sv[-1] - sv[0] - min(sv0[-1] - sv0[0], -4.0)) / 5]]
        return np.concatenate(g)

    def costruisci(x):
        q = p.copia()
        if curva:
            q.pianta_corda = max(p.pianta_corda * x[0], 20.0)
            if disegnata:                                            # la corda cambia a metà e in punta attorno al 25%
                for nodo in ("ba", "bu"):
                    for k, (u, v, *_) in enumerate(p.pianta_dis[nodo]):
                        a, c = bordi(p, u)
                        q.pianta_dis[nodo][k][1] = float(v + (0.25 - (nodo == "bu")) * c * (1 - _pienezza(u, x)))
            q.pianta_x[1] = float(np.clip(p.pianta_x[1] + 2 * (x[1] - 1), p.pianta_x[0] + 0.05, TONDA[0] if tonda else p.pianta_x[2]))
            q.pianta_y[-2] = float(np.clip(p.pianta_y[-2] + 2 * (x[2] - 1), p.pianta_y[-1], TONDA[1] if tonda else 1.0))
            aggiorna(q)
            q.x_ala += 0.25 * (p.pianta_corda - q.pianta_corda)
            if svergolo:
                for i, s in enumerate(q.sezioni[1:]):
                    s.svergolo += 10 * (x[3 + i] - 1)
            return _massa(q, espandi(q).sezioni)
        for i, s in enumerate(q.sezioni):
            nuova = max(c0[i] * x[i], 15.0)
            s.x_ba += 0.25 * (s.corda - nuova)           # linea del 25% invariata
            s.corda = nuova
            if svergolo and i:
                s.svergolo = p.sezioni[i].svergolo + 10 * (x[n + i - 1] - 1)
        d = q.sezioni[0].x_ba                            # la radice resta a x = 0
        for s in q.sezioni:
            s.x_ba -= d
        q.x_ala += d
        return _massa(q, q.sezioni)

    def _massa(q, sez):
        S = 2 * sum((b.y - a.y) * (a.corda + b.corda) / 2 for a, b in zip(sez, sez[1:])) / 1e6
        q.S_prova = S
        q.massa = max(p.massa + p.densita_ala * (S - S0 if alleggerisce else max(S - S0, 0)) * 100, 0.3 * p.massa)
        return q

    def D(r):
        i = r.inviluppo
        cd = np.interp(V_rif, i.V, np.where(np.isfinite(i.CD), i.CD, 1.0))
        return cd * 0.5 * r.m.rho * V_rif**2 * r.m.w.S

    D0 = D(r0)

    def costo(r):
        if callable(obiettivo):
            return obiettivo(r)
        if obiettivo == "Massima efficienza":
            return r0.LD_max / r.LD_max
        if obiettivo == "Minima caduta":
            return r.caduta_min / r0.caduta_min
        if obiettivo == "Velocità":
            return D(r) / D0
        return 0.5 * r.caduta_min / r0.caduta_min + 0.5 * D(r) / D0

    conta, memo, migliore = [0], {}, [None, np.inf]

    def valuta(x):
        k = x.tobytes()
        if k not in memo:
            q = costruisci(x)
            try:
                r = analizza(q, veloce=True, n=12)
                f, vs = costo(r), r.Vs
            except (ValueError, np.linalg.LinAlgError):
                f, vs = 5.0, 5 * Vs_max
            g = vincoli(q, vs)
            memo[k] = (f, g)
            conta[0] += 1
            if g.min() > -2e-3 and f < migliore[1]:
                migliore[:] = [x.copy(), f]
            avanza(min(conta[0] / valutazioni, 0.99),
                   tr("Obiettivo {}%", format(100 * (migliore[1] - 1), "+.1f")) if migliore[0] is not None else tr("Cerco una pianta ammissibile"))
        return memo[k]

    from scipy.optimize import minimize
    x0 = np.ones((3 if curva else n) + (n - 1 if svergolo else 0))
    for giro in (0.12, 0.04):
        x = migliore[0] if migliore[0] is not None else x0
        minimize(lambda x: 10 * valuta(x)[0], x, method="COBYLA", constraints=dict(type="ineq", fun=lambda x: valuta(x)[1]),
                 options=dict(rhobeg=giro, maxiter=valutazioni // 2, tol=1e-4))
    if migliore[0] is None:
        raise ValueError(tr("Nessuna pianta rispetta i vincoli: riduci la corda minima o il rapporto punta/centro, oppure aumenta la velocità di stallo o la variazione di superficie ammesse."))
    q = costruisci(migliore[0])
    for s in q.sezioni:
        s.corda, s.x_ba, s.svergolo = round(s.corda, 1), round(s.x_ba, 1), round(s.svergolo, 2)
    if not curva:                                                    # gli arrotondamenti non devono far crescere la corda
        for a, s, su in zip(q.sezioni, q.sezioni[1:], cresce0):
            s.corda = min(s.corda, a.corda) if su == 0 else s.corda
    if curva:
        q.pianta_corda = round(q.pianta_corda, 1)
        q.pianta_x, q.pianta_y = [round(v, 4) for v in q.pianta_x], [round(v, 4) for v in q.pianta_y]
        aggiorna(q)
    q.massa, q.x_ala = round(q.massa), round(q.x_ala, 1)
    return NS(progetto=q, prima=analizza(p), dopo=analizza(q), valutazioni=conta[0], D=(D0, D(analizza(q))), V_rif=V_rif)

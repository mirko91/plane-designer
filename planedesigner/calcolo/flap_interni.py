"""Flap interni dei modelli senza coda: quanto cabrano o picchiano secondo la lunghezza, e i settaggi di partenza per fasi di volo e butterfly.

Senza coda ogni flap sposta anche l'assetto. Su un'ala a freccia quello corto sta davanti al baricentro e la sua portanza in più cabra, quello lungo picchia: in mezzo c'è
una lunghezza neutra (Nickel e Wohlfahrt, «Schwanzlose Flugzeuge»). Su un'ala dritta il braccio manca e resta solo la curvatura, che picchia sempre.

Il momento si legge a portanza uguale: il pilota tiene il modello in volo, quindi con il flap giù l'incidenza cala. Le forze sono quelle a strisce di `volo.py`,
con la resa della parte mobile e le polari al Reynolds di ogni striscia.
"""
from __future__ import annotations

import copy
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .avanzamento import nessuno, tratto
from .prestazioni import G0, analizza, tratto_flap
from .volo import Aereo

NEUTRO = 0.001                                                    # |ΔCm| per 10° di flap sotto cui il flap si può dire neutro
SU_MAX = 25.0                                                     # elevoni in su [gradi], assetto compreso, oltre i quali un butterfly non si propone: resta poca corsa per comandare
FASI = {"termica": range(-2, 9), "crociera": range(-3, 5), "veloce": range(-5, 3)}


def prepara(r, fino=None, avanza=nessuno) -> Aereo:
    """Il modello con i flap interni accesi, lunghi fino a `fino` [% semiala], e gli elevoni subito dopo. Il progetto non si tocca."""
    p = r.p0
    if fino is None and tratto_flap(p):
        return Aereo(r, avanza)
    q = p.copia()
    q.flap_interni, q.flap_da = True, min(q.flap_da, 10.0)
    if fino is None:
        fino = q.alettone_da if q.alettone_da - q.flap_da >= 10 else round((q.flap_da + q.alettone_a) / 2)
    q.alettone_da = q.flap_a = float(fino)
    return Aereo(analizza(q, avanza=tratto(avanza, 0, 0.5)), tratto(avanza, 0.5, 1))


def copertura(a, da, fino) -> np.ndarray:
    """Quanta della parte mobile di ogni striscia d'ala sta tra due frazioni di semiala: la striscia coperta a metà la riduce già il reticolo (`quota`)."""
    e0, e1 = a._bordi()
    k = np.zeros(a.ns)
    k[a.m.s_ala] = np.clip(np.minimum(e1, fino) - np.maximum(e0, da), 0, None) / (e1 - e0)
    return np.where(a.quota > 0, k / np.maximum(a.quota, 1e-9), 0.0) * a.ala


def _stato(a, V, alfa, d, cd=0.0):
    W = V * np.array([np.cos(np.radians(alfa)), 0.0, np.sin(np.radians(alfa))])
    a.reset()
    st = a.passo(W, np.zeros(3), d, 400, cd_piu=cd)
    F, M, _ = a.forze(st)
    qS = 0.5 * a.rho * V * V * a.S
    x = np.radians(alfa)
    st.CL, st.CD, st.Cm = float(F @ [-np.sin(x), 0, np.cos(x)]) / qS, float(F @ W) / V / qS, float(M[1]) / (qS * a.c)
    return st


def _a_portanza(a, V, d, CL, alfa, cd=0.0):
    """(stato, incidenza) con la portanza voluta."""
    st = _stato(a, V, alfa, d, cd)
    for _ in range(12):
        if abs(st.CL - CL) < 1e-5:
            break
        # Una pendenza prudente: oltre lo stallo la vera cambia segno e farebbe scappare la ricerca
        alfa += float(np.clip((CL - st.CL) / 0.085, -3, 3))
        st = _stato(a, V, alfa, d, cd)
    return st, alfa


def curva(a, V, gradi=3.0, n=41) -> NS:
    """ΔCm a portanza uguale per 10° di flap dalla radice fino a ogni lunghezza (frazione di semiala), partendo dal volo equilibrato a V."""
    p = a.p
    da, fine = p.flap_da / 100, p.alettone_a / 100
    alfa, eq, _ = a.planata(V)
    base = a.deflessioni(equilibratore=np.radians(eq))
    s0, alfa = _a_portanza(a, V, base, a.massa * G0 / (0.5 * a.rho * V * V * a.S), alfa)
    x, dm, da_fermo = np.linspace(da, fine, n), np.zeros(n), np.zeros(n)
    for i, k in enumerate(x[1:], 1):
        d = base + copertura(a, da, k) * np.radians(gradi)
        dm[i] = (_a_portanza(a, V, d, s0.CL, alfa)[0].Cm - s0.Cm) * 10 / gradi
        da_fermo[i] = (_stato(a, V, alfa, d).Cm - s0.Cm) * 10 / gradi
    a.reset()
    return NS(V=V, Re=V * a.c / a.m.nu, x=x, dCm=dm, subito=da_fermo, neutra=_zero(x, dm))


def _zero(x, y):
    """La lunghezza a cui il flap passa da cabrante a picchiante; None se picchia, o cabra, sempre."""
    for i in range(len(x) - 1, 1, -1):
        if y[i] < 0 < y[i - 1]:
            return float(x[i - 1] + (x[i] - x[i - 1]) * y[i - 1] / (y[i - 1] - y[i]))
    return None


def verso(dCm):
    return "neutro" if abs(dCm) < NEUTRO else "cabra" if dCm > 0 else "picchia"


def _equilibra(a, V, d0, cd=None, alfa=4.0, eq=0.0, limite=35.0, CL=None):
    """(stato, incidenza, elevoni) in volo a velocità V con le parti mobili a d0 [rad] più gli elevoni che servono. None se non si trova equilibrio."""
    CL = CL or a.massa * G0 / (0.5 * a.rho * V * V * a.S)

    def f(e, alfa):
        d = d0 + a.k_eq * np.radians(e)
        return _a_portanza(a, V, d, CL, alfa, cd(d) if cd else 0.0)
    s0, alfa = f(eq, alfa)
    e0, k = eq, -0.006
    for _ in range(15):
        if abs(s0.Cm) < 2e-4:
            break
        e1 = float(np.clip(e0 - np.clip(s0.Cm / k, -8, 8), -limite, limite))
        if e1 == e0:
            break
        s1, alfa = f(e1, alfa)
        k1 = (s1.Cm - s0.Cm) / (e1 - e0)
        k = k1 if -0.05 < k1 < -0.001 else k
        e0, s0 = e1, s1
    a.reset()
    return (s0, alfa, e0) if abs(s0.Cm) < 1e-3 and abs(s0.CL - CL) < 0.01 * CL else None


def fasi(a) -> list:
    """Per ogni fase di volo il flap che costa meno resistenza, con gli elevoni che lo equilibrano. Il guadagno è sulla caduta rispetto al flap a zero."""
    r, out = a.r, []
    fl = copertura(a, *tratto_flap(a.p))
    for nome, V in (("termica", r.V_min), ("crociera", r.V_eff), ("veloce", 1.6 * r.V_eff)):
        prove, e = [], 0.0
        for g in FASI[nome]:
            q = _equilibra(a, V, fl * np.radians(g), eq=e)
            if q and np.sort(q[0].carico[a.ala])[-max(1, int(0.1 * a.ala.sum()))] < 0.97:
                e = q[2]
                prove.append((q[0].CD, g, q[2], q[1]))
        zero = next((q for q in prove if q[1] == 0), None)
        if not zero:
            continue
        # Sotto l'1% è dentro l'errore delle polari: si tiene il flap più piccolo che dà quasi tutto
        meglio = min(q[0] for q in prove)
        CD, g, eq, alfa = min((q for q in prove if q[0] <= meglio * 1.005), key=lambda q: abs(q[1]))
        if CD > 0.99 * zero[0]:
            CD, g, eq, alfa = zero
        out.append(NS(nome=nome, V=V, flap=float(g), elevoni=eq - zero[2], guadagno=1 - CD / zero[0], alfa=alfa, LD=a.massa * G0 / (0.5 * a.rho * V * V * a.S) / CD))
    return out


def butterfly(a, V=None, avanza=nessuno, crociera=None) -> NS:
    """Elevoni in su che equilibrano ogni angolo di flap in giù alla velocità d'avvicinamento, e quanto è delicata la regolazione.

    crociera: flap [gradi] della fase da cui si aprono i freni, None = quelli del progetto."""
    V = V or 1.3 * a.r.Vs
    fl = copertura(a, *tratto_flap(a.p))
    cd = lambda d: a.farfalla(d, 0.0, 0.0, 0.0)[1]
    n, righe, alfa, e = max(1, int(0.1 * a.ala.sum())), [], 4.0, 0.0
    CL = a.massa * G0 / (0.5 * a.rho * V * V * a.S)
    for g in range(0, 61, 5):
        avanza(g / 65, tr("Equilibro il butterfly"))
        q = _equilibra(a, V, fl * np.radians(g), cd, alfa, e, CL=CL)
        if q is None:
            break
        st, alfa, e = q
        righe.append(NS(flap=float(g), assoluto=e, CD=st.CD, planata=CL / st.CD, carico=float(np.sort(st.carico[a.ala])[-n]), alfa=alfa))
    base = float(a.planata(None, a.fasi()["crociera"] if crociera is None else crociera)[1])                                      # la radio somma la miscela all'assetto del volo normale, non a quello d'avvicinamento
    for q in righe:
        q.elevoni = q.assoluto - base
    # Si propone il più frenante che lascia corsa agli elevoni e ala non stallata
    buoni = [q for q in righe if q.flap >= 15 and abs(q.assoluto) <= SU_MAX and q.carico < 0.95]
    scelto = min(buoni, key=lambda q: q.planata) if buoni else None
    o = NS(V=V, righe=righe, scelto=scelto, base=base)
    if scelto:
        d = fl * np.radians(scelto.flap)
        f = lambda e, x: _stato(a, V, scelto.alfa + x, d + a.k_eq * np.radians(scelto.assoluto + e), cd(d + a.k_eq * np.radians(scelto.assoluto + e)))
        s0, s1, s2 = f(0, 0), f(-1, 0), f(0, 1)
        o.margine = -(s2.Cm - s0.Cm) / (s2.CL - s0.CL)                # stabilità con tutto fuori
        o.dCm = s1.Cm - s0.Cm                                         # un grado di elevoni in più verso l'alto
        # Di quanto cambia la velocità a cui il modello si assesta con mezzo grado d'errore: a V² CL costante
        dCL = 0.5 * (o.dCm / o.margine + (s1.CL - s0.CL)) if o.margine > 0.005 else np.nan
        o.dV = float(V * ((1 + dCL / CL) ** -0.5 - 1)) if np.isfinite(dCL) and dCL > -CL else np.nan
    a.reset()
    return o


def lunghezze(r, avanza=nessuno) -> list:
    """Lo stesso butterfly con flap di lunghezza diversa, da provare prima di decidere dove dividere la parte mobile."""
    p, out = r.p0, []
    da = min(p.flap_da, 10.0)
    prove = [k for k in range(15, 70, 10) if k - da >= 8 and p.alettone_a - k >= 20]
    for i, k in enumerate(prove):
        parte = tratto(avanza, i / len(prove), (i + 1) / len(prove))
        a = prepara(r, k, tratto(parte, 0, 0.7))
        out.append(NS(fino=k / 100, a=a, b=butterfly(a, None, tratto(parte, 0.7, 1))))
    return out


def consigliata(prove, curva):
    """La lunghezza da cui partire: tra quelle con un butterfly che frena quasi come il migliore, quella che sposta meno l'assetto. None se nessuna si equilibra."""
    buone = [q for q in prove if q.b.scelto]
    if not buone:
        return None
    meglio = min(q.b.scelto.planata for q in buone)
    return min((q for q in buone if q.b.scelto.planata <= 1.25 * meglio), key=lambda q: abs(np.interp(q.fino, curva.x, curva.dCm)))


def studia(r, avanza=nessuno) -> NS:
    """Tutto quello che mostra la scheda «Flap interni»."""
    prove, acceso = lunghezze(r, tratto(avanza, 0, 0.5)), tratto_flap(r.p0) is not None
    a = prepara(r, None, tratto(avanza, 0.5, 0.6))
    if not acceso and (q := consigliata(prove, curva(a, r.V_eff))):   # flap ancora da mettere: si studiano già della lunghezza giusta
        a = q.a
    curve = []
    for i, (nome, V) in enumerate((("lento", 1.2 * r.Vs), ("crociera", r.V_eff), ("veloce", 1.8 * r.V_eff))):
        avanza(0.6 + 0.05 * i, tr("Provo le lunghezze dei flap"))
        c = curva(a, V)
        c.nome = nome
        curve.append(c)
    avanza(0.75, tr("Cerco i flap delle fasi"))
    f = fasi(a)
    b = butterfly(a, None, tratto(avanza, 0.8, 1), next((q.flap for q in f if q.nome == "crociera"), None))
    z = [c.neutra for c in curve if c.neutra is not None]
    return NS(a=a, p=a.p, tratto=tratto_flap(a.p), acceso=acceso, curve=curve, fasi=f, butterfly=b, neutra=curve[1].neutra, banda=(min(z), max(z)) if z else None,
              cg=a.m.cg, prove=prove, consiglio=consigliata(prove, curve[1]))


def momento(s, fino, k=1):
    """ΔCm per 10° del flap lungo fino a `fino`, alla velocità della curva k."""
    c = s.curve[k]
    return float(np.interp(fino, c.x, c.dCm))


def sposta_cg(s, fino, k=1):
    """A quanti mm di baricentro in avanti (negativo) o indietro equivale il momento di 10° di flap lungo fino a `fino`."""
    c = s.curve[k]
    return 1000 * momento(s, fino, k) * s.a.c * 0.5 * s.a.rho * c.V**2 * s.a.S / (s.a.massa * G0)


def allunga(s, fino) -> dict:
    """Campi del progetto per flap lunghi fino a `fino` [frazione], con il butterfly calcolato per quella lunghezza."""
    q = min(s.prove, key=lambda q: abs(q.fino - fino))
    return dict(flap_interni=True, flap_da=q.a.p.flap_da, flap_a=q.a.p.flap_a, alettone_da=q.a.p.alettone_da, **_miscela(s, q.b.scelto))


def _miscela(s, q):
    return {"miscele": {**s.p.miscele, "farfalla": True, "farf_fl": q.flap, "farf_al": round(-q.elevoni, 1)}} if q and q.elevoni <= 0 else {}


def campi(s) -> dict:
    """I settaggi proposti come campi del progetto: li usano simulatore e scheda Radio."""
    g = {f"flap_{q.nome}": q.flap for q in s.fasi}
    return dict(g, **_miscela(s, s.butterfly.scelto), flap_interni=True, flap_da=s.p.flap_da, flap_a=s.p.flap_a, alettone_da=s.p.alettone_da)

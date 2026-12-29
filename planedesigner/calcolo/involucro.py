"""Diagramma di manovra: a ogni velocità quanto carico può arrivare e quanto ne regge l'ala.

Riguarda la sola ala (longherone, baionetta, divergenza e flutter): fusoliera e piani di coda non sono verificati.
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from .prestazioni import G0, Risultati
from .struttura import analizza_struttura


def involucro(r: Risultati, raffica=5.0) -> NS:
    """raffica: velocità verticale dell'aria [m/s]."""
    m, p, w = r.m, r.m.p, r.m.w
    a = analizza_struttura(r)
    q = min(float(a.long.margine[a.long.k].min()), a.bai.margine)
    regge = p.n_max * q                                              # carico ammesso, con il coefficiente di sicurezza
    # In volo rovescio il profilo porta meno: rapporto tra i limiti di portanza della sezione di radice
    mn, mx = m.profili[0].cl_limiti(np.array([r.Vs * w.c[0] / m.nu]), ncrit=p.ncrit)
    giu = float(abs(mn[0]) / mx[0])
    CLa = float(m.R.CL[1])
    carico = m.W / w.S
    mu = 2 * carico / (m.rho * w.cma * CLa * G0)
    K = 0.88 * mu / (5.3 + mu)                                        # attenuazione della raffica (Pratt)
    V_max = a.Vlim if np.isfinite(a.Vlim) else np.inf
    fine = 1.15 * max(a.V, min(V_max, 1.6 * a.V))
    V = np.linspace(0, fine, 240)
    n_su, n_giu = (V / r.Vs) ** 2, -giu * (V / r.Vs) ** 2
    dn = m.rho * V * CLa * raffica * K / (2 * carico)
    return NS(V=V, stallo=n_su, stallo_giu=n_giu, regge=regge, rottura=regge * p.sic_strutt, raffica_su=1 + dn, raffica_giu=1 - dn, giu=giu, V_max=V_max, V_verifica=a.V,
              V_manovra=float(r.Vs * np.sqrt(regge)), debole="baionetta" if a.bai.margine <= a.long.margine[a.long.k].min() else "longherone", a=a, per_ms=m.rho * CLa * K / (2 * carico))


def punto(r: Risultati, q: NS, V, raffica) -> NS:
    """Cosa succede alla velocità V tirando tutto l'elevatore, o prendendo la raffica."""
    tirata = (V / r.Vs) ** 2
    colpo = min(1 + q.per_ms * V * raffica, max(tirata, 1.0))         # oltre lo stallo la raffica non carica di più
    return NS(tirata=tirata, raffica=colpo, margine=q.regge / max(tirata, 1e-6), torsione=float(q.a.rotazione[-1]) * (V / q.V_verifica) ** 2,
              freccia=float(q.a.freccia1[-1]) * min(tirata, q.regge))

"""Regolazioni di partenza della radio, ricavate dalle forze del modello a strisce."""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .servi import PREDEFINITI
from .prestazioni import tratto_flap, tratto_alettoni, tratto_freni
from .stabilita import assetto
from .volo import Aereo

RAPPORTI = (1.0, 0.85, 0.75, 0.65, 0.55, 0.45, 0.35)              # corsa in giù / corsa in su degli alettoni


def _mm(corda, gradi):
    """Corsa misurata al bordo d'uscita [mm]."""
    return 2 * corda * np.sin(np.radians(abs(gradi)) / 2)


def _angolo_servo(p, nome, gradi):
    _, ls, lq, _ = p.servi_leve.get(nome, PREDEFINITI[nome])
    s = lq / ls * np.sin(np.radians(gradi))
    return float(np.degrees(np.arcsin(s))) if abs(s) < 1 else None


def differenziale(a: Aereo) -> NS:
    """Rollio stabile a destra in volo lento: imbardata rimasta e velocità di rollio per ogni rapporto tra le due corse."""
    p = a.p
    t = next((q for q in (assetto(a, k * a.r.Vs) for k in (1.25, 1.4, 1.7)) if q.ok), None)
    if t is None:
        alfa, eq = a.assetto_base()
        t = NS(V=a.Vrif, alfa=np.radians(alfa), eq=np.radians(eq))
    A = np.radians(p.alettone_gradi)
    W = t.V * np.array([np.cos(t.alfa), 0, np.sin(t.alfa)])
    qSb = 0.5 * a.rho * t.V**2 * a.S * a.b

    def momenti(rapporto, giro, dire=0.0):
        d = a.k_al * A
        d = np.where(d > 0, d * rapporto, d) + a.deflessioni(equilibratore=t.eq, direzionale=dire)
        a.reset()
        st = a.passo(W, np.array([-giro, 0, 0]), d, giri=300)
        M = a.forze(st, np.array([-giro, 0, 0]))[1]
        return -M[0] / qSb, -M[2] / qSb
    p1 = 0.05 * 2 * t.V / a.b
    out = []
    for k in RAPPORTI:
        (l0, n0), (l1, n1) = momenti(k, 0.0), momenti(k, p1)
        giro = l0 / (l0 - l1) * p1 if l0 > l1 else 0.0                # rollio a regime: momento nullo
        out.append((np.degrees(giro) * 0.75, n0 + (n1 - n0) * giro / p1))      # stessa efficacia degli alettoni del resto dell'app
    a.reset()
    rollio, imb = np.array(out).T
    d = np.radians(5.0)
    kd = (momenti(1.0, 0.0, d)[1] - momenti(1.0, 0.0, 0.0)[1]) / 5
    a.reset()
    if p.senza_coda or p.categoria == "Acrobatico":
        i = 0                                                         # gli elevoni farebbero anche picchiare; un acrobatico vola pure rovescio
    else:
        ok = np.where(imb >= 0)[0]
        i = int(ok[0]) if len(ok) else RAPPORTI.index(0.45)
        if RAPPORTI[i] < 0.45:
            i = RAPPORTI.index(0.45)
    # Direzionale che toglie l'imbardata contraria rimasta, a tutto alettone
    dire = float(np.clip(abs(imb[i] / kd), 0, np.degrees(a.corse()[2]))) if abs(kd) > 1e-9 and imb[i] < 0 else 0.0
    return NS(V=t.V, rapporti=np.array(RAPPORTI), rollio=rollio, imbardata=imb, i=i, rapporto=RAPPORTI[i], direzionale=dire)


def regolazioni(a: Aereo) -> NS:
    m, p, t = a.m, a.p, a.m.t
    ha_al = tratto_alettoni(p) is not None
    D = differenziale(a) if ha_al else None                           # senza alettoni non c'è niente da regolare
    A, E, R = np.degrees(a.corse())
    _, d = a.stallo_equilibratore()
    piena = float(min(1.5 * d + 1.5, E))
    c_al = 1000 * float(m.cerniere.corda_mobile(p.alettone_da / 100 * m.w.semi))
    righe = []

    def riga(nome, su, giu, corda, servo, nota="", cabra=False):
        righe.append(NS(nome=nome, su=su, giu=giu, mm_su=_mm(corda, su), mm_giu=_mm(corda, giu), servo=_angolo_servo(p, servo, max(su, giu)), nota=nota, cabra=cabra))
    if p.senza_coda:
        riga(tr("Elevoni, rollio"), A, A, c_al, "Elevone")
        riga(tr("Elevoni, beccheggio"), piena, piena, c_al, "Elevone", tr("somma al rollio"), True)
    else:
        if ha_al:
            riga(tr("Alettoni"), A, A * D.rapporto, c_al, "Alettone")
        v = t.tipo == "A V"
        q = t.pan_v if v else t.h
        corda = 1000 * q.cr * (1 if p.tutto_mobile and not v else p.eq_corda)
        riga(tr("Coda a V, beccheggio") if v else "Equilibratore", piena, piena, corda, "Pannello coda a V" if v else "Stabilizzatore mobile" if p.tutto_mobile else "Equilibratore", tr("somma alla direzione") if v else "", True)
    if t.tipo == "A V":
        riga(tr("Coda a V, direzione"), R, R, 1000 * t.pan_v.cr * p.eq_corda, "Pannello coda a V")
    elif not p.deriva_fissa:
        riga("Direzionale", R, R, 1000 * t.v.cr * p.dir_corda, "Direzionale")
    if tratto_freni(p):
        riga(tr("Aerofreni"), p.freni_gradi, 0.0, p.freni_corda, "Aerofreno", tr("solo in su"))
    fasi = []
    _, e0 = a.assetto_base(0.0)
    f = tratto_flap(p)
    c_fl = 1000 * float(m.cerniere.corda_mobile((f[0] if f else 0) * m.w.semi))
    for nome, g in a.fasi().items():
        _, e = a.assetto_base(g)
        fasi.append(NS(nome=nome, flap=g, mm=np.sign(g) * _mm(c_fl, g), eq=e - e0, V={"termica": a.r.V_min, "crociera": a.r.V_eff, "veloce": 1.6 * a.r.V_eff}[nome]))
    return NS(righe=righe, fasi=fasi, diff=D, corsa_piena=E, esponenziale=30 if p.sportivo else 25, cabra=1 if p.config == "Canard" else -1)

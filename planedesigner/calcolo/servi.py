"""Momento di cerniera delle superfici mobili e coppia richiesta ai servi.

Teoria dei profili sottili (Glauert) striscia per striscia, senza attriti né scie. Sulla parte mobile la teoria dà di
solito un carico più alto del reale, perché lo strato limite lo riduce: la stima è quindi prudente.
"""
from __future__ import annotations

import copy
from functools import lru_cache
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .prestazioni import Risultati, tratto_flap, tratto_freni

GCM = 10.19716        # 1 N·m = 10,197 kg·cm
_N = 4000
_TH = (np.arange(_N) + 0.5) * np.pi / _N
_X = (1 - np.cos(_TH)) / 2


def _momento(dcp, E):
    """Coefficiente Ch = M / (q cf²) da un salto di pressione; positivo se spinge la parte mobile verso l'alto."""
    xh = 1 - E
    k = _X > xh
    return float(np.sum(dcp[k] * (_X[k] - xh) * np.sin(_TH[k]) / 2) * np.pi / _N / E**2)


@lru_cache(256)
def derivate(E):
    """(dCh/dalfa, dCh/ddelta) per radiante; E = corda mobile / corda. delta positivo verso il basso."""
    base = (1 + np.cos(_TH)) / np.sin(_TH)
    thh = np.arccos(1 - 2 * (1 - E))
    serie = 0.5 * np.log(np.abs(np.sin((_TH + thh) / 2) / np.sin((_TH - thh) / 2)))
    dcp_d = 4 * ((np.pi - thh) / np.pi * base + 2 / np.pi * serie)
    return _momento(4 * base, E), _momento(dcp_d, E)


@lru_cache(1)
def _armoniche(n):
    k = np.arange(n)[:, None] * _TH
    return np.cos(k), np.sin(k)


def curvatura(prof, E, n=40):
    """(Ch, cl) della linea media ad alfa zero."""
    dz = np.gradient(prof.linea_media(_X), _X)
    cos, sen = _armoniche(n)
    A = 2 / _N * (cos @ dz)
    A0 = -A[0] / 2
    dcp = 4 * (A0 * (1 + np.cos(_TH)) / np.sin(_TH) + A[1:] @ sen[1:])
    return _momento(dcp, E), np.pi * (2 * A0 + A[1])


# corsa [gradi], leva servo [mm], squadretta [mm], numero di servi
PREDEFINITI = {"Alettone": [20, 10, 14, 1], "Flap": [60, 14, 12, 1], "Equilibratore": [20, 10, 14, 1],
               "Direzionale": [25, 10, 14, 1], "Pannello coda a V": [30, 11, 13, 1], "Elevone": [20, 10, 14, 1], "Stabilizzatore mobile": [8, 8, 25, 1], "Aerofreno": [80, 10, 10, 1]}



def smusso(p, nome, spessore=0.0, corda=0.0) -> float:
    """Inclinazione [gradi] del fronte di una parte mobile incernierata sul dorso: sotto resta lo spazio per scendere di tutta la corsa, più 4 gradi.

    Verso l'alto non serve: il ventre si apre. Con `spessore` alla cerniera e `corda` mobile [mm] lo smusso non supera metà della corda.
    """
    if nome in ("Alettone", "Elevone") and nome not in p.servi_leve:
        g = p.alettone_gradi
    else:
        g = p.servi_leve.get(nome, PREDEFINITI[nome])[0]
    if nome == "Alettone" and p.alettoni_flap:
        g += max(p.flap_termica, p.flap_crociera, p.flap_veloce, 0)  # nelle fasi di volo scende con i flap
    if nome == "Pannello coda a V":
        g *= 1.2                                                      # cabra e direzione insieme, come in volo.py
    g = min(g + 4, 70)
    return float(min(g, np.degrees(np.arctan(corda / 2 / spessore)))) if spessore > 0 and corda > 0 else float(g)


def parte_ala(p, a) -> str:
    """Nome della parte mobile dell'ala che comincia alla frazione `a` di semiala."""
    return "Flap" if abs(a - p.alettone_da / 100) > 1e-6 else "Elevone" if p.senza_coda else "Alettone"


def parte_coda(ruolo, tipo) -> str:
    return "Pannello coda a V" if tipo == "A V" else "Direzionale" if ruolo == "v" else "Equilibratore"


def velocita_verifica(r: Risultati):
    """Affondata: 3 volte la velocità di massima efficienza per gli alianti, 1,8 per gli altri; almeno 1,2 Vmax a motore."""
    if r.m.p.servi_v > 0:
        return r.m.p.servi_v
    e = r.extra
    v = 1.2 * e["Vmax"] if "Vmax" in e else 0.0
    return max(v, (1.8 if r.m.p.sportivo else 3.0) * r.V_eff)


def curve_servi(r: Risultati, n=14):
    """Coppia richiesta al variare della velocità: (velocità, {nome: valori}). Resta in `r`, come l'analisi strutturale."""
    if getattr(r, "curve_servi", None) is None:
        V = np.linspace(max(r.Vs, 1), 1.25 * velocita_verifica(r), n)
        q, curve = copy.copy(r), {}
        q.m, p = copy.copy(r.m), r.m.p.copia()                        # su una copia: `r` lo leggono anche altri thread
        q.m.p = p
        for v in V:
            p.servi_v = float(v)
            for s in calcola_servi(q):
                curve.setdefault(s.nome, []).append(s.richiesta)
        r.curve_servi = V, curve
    return r.curve_servi


def calcola_servi(r: Risultati) -> list:
    """Per ogni superficie: momento di cerniera, forza sull'astina e coppia per servo."""
    m, p, t = r.m, r.m.p, r.m.t
    s = m.R.strisce
    V = velocita_verifica(r)
    f = r.fasi["crociera"]
    Vatt = 1.5 * r.Vs
    corda, ds = s["corda"], s["ds"]
    destra = m.eta > 0
    e = abs(m.eta)

    def leve(nome):
        d = list(p.servi_leve.get(nome, PREDEFINITI[nome]))
        if nome in ("Alettone", "Elevone") and nome not in p.servi_leve:
            d[0] = p.alettone_gradi
        return d

    def carico(ids, E, delta, v, camb=None, dcl=0.0):
        """Momento massimo tra i due versi. camb: elenco (Ch0, cl0) per striscia."""
        q = 0.5 * m.rho * v * v
        cl = cl_a(v, ids) + dcl
        Ca, Cd = derivate(round(E, 4))
        ch0, cl0 = (np.zeros(len(ids)), np.zeros(len(ids))) if camb is None else camb
        a = (cl - cl0) / (2 * np.pi)
        A = q * mobile(ids, E) ** 2 * ds[ids]
        fisso, mob = np.sum(A * (ch0 + Ca * a)), np.sum(A) * Cd * np.sin(np.radians(delta))
        return max(abs(fisso + mob), abs(fisso - mob))

    def mobile(ids, E):
        """Corda della parte mobile di ogni striscia: sull'ala la cerniera è dritta e la percentuale cambia."""
        return ((1 - m.cern[ids - m.s_ala[0]]) if ids[0] in m.s_ala else E) * corda[ids]

    def cl_a(v, ids):
        """cl delle strisce in volo livellato; oltre la griglia di velocità vale l'ultimo punto."""
        if ids[0] in m.s_ala:
            return np.array([np.interp(v, f.V, f.cl[i]) for i in ids])
        return np.zeros(len(ids))                                    # coda: carico di equilibrio piccolo rispetto al comando

    out = []

    def aggiungi(nome, ids, E, v, camb=None, nota=""):
        corsa, ls, lq, ns = leve(nome)
        M = carico(np.asarray(ids), E, corsa, v, camb)
        # Rapporto di leva: forza = M / (squadretta cos d), coppia = forza * leva servo * cos(angolo servo)
        sen = lq / ls * np.sin(np.radians(corsa))
        ang = float(np.degrees(np.arcsin(sen))) if sen < 1 else None
        forza = M / (lq / 1000 * np.cos(np.radians(corsa)))
        # Il caso peggiore è a servo quasi centrato: rapporto pieno delle leve
        coppia = M * ls / lq
        out.append(NS(nome=nome, V=v, corsa=corsa, leva=ls, squadretta=lq, servi=int(ns), momento=M, forza=forza, angolo=ang,
                      coppia=coppia / ns * GCM, richiesta=coppia / ns * GCM * p.servi_sicurezza, nota=nota,
                      area=float(np.sum(mobile(np.asarray(ids), E) * ds[ids])), corda=float(np.mean(mobile(np.asarray(ids), E)))))

    E = p.flap_corda / 100
    sez = [curvatura(q, E) for q in m.profili]
    camb = lambda k: tuple(np.array([(1 - m.peso[i]) * sez[m.i_sez[i]][j] + m.peso[i] * sez[m.i_sez[i] + 1][j] for i in k]) for j in (0, 1))
    al = np.where(destra & m.in_alettone)[0]
    if len(al):
        aggiungi("Elevone" if p.senza_coda else "Alettone", m.s_ala[al], E, V, camb(al), tr("uno per semiala"))
    a, b = tratto_flap(p) or (0, 0)
    fl = np.where(destra & (e >= a) & (e < b))[0]
    if len(fl) and b - a > 0.10:
        aggiungi("Flap", m.s_ala[fl], E, Vatt, camb(fl), tr("uno per semiala, solo in atterraggio"))
    if (q := tratto_freni(p)):
        # Lama aperta contro il vento alla velocità di verifica: pressione su tutta la lama, cn 1,2, braccio a metà larghezza. Un servo muove tutte e due le lame
        _, ls, lq, ns = leve("Aerofreno")
        corsa, h = p.freni_gradi, p.freni_corda / 1000
        A = 2 * (q[1] - q[0]) * m.w.semi * h
        M = 0.5 * m.rho * V * V * 1.2 * A * h / 2
        sen = lq / ls * np.sin(np.radians(corsa))
        c = M * ls / lq / ns * GCM
        out.append(NS(nome="Aerofreno", V=V, corsa=corsa, leva=ls, squadretta=lq, servi=int(ns), momento=M, forza=M / (lq / 1000), angolo=float(np.degrees(np.arcsin(sen))) if sen < 1 else None,
                      coppia=c, richiesta=c * p.servi_sicurezza, nota=tr("tutte e due le lame"), area=A, corda=h))
    if t.tipo == "A V":
        ids = m.sup_coda[0]
        aggiungi("Pannello coda a V", ids[len(ids) // 2:], p.eq_corda, V, nota=tr("uno per pannello, cabra e direzione sommati"))
    else:
        if m.s_orizz is None:
            pass
        elif p.tutto_mobile:
            corsa, ls, lq, ns = leve("Stabilizzatore mobile")
            ids = m.s_orizz
            q = 0.5 * m.rho * V * V
            # perno teorico al 25%: si considera un errore di posizione del 5% della corda, portanza 2D fino a 0,8
            M = float(np.sum(q * corda[ids] ** 2 * ds[ids])) * 0.05 * min(2 * np.pi * np.radians(corsa), 0.8)
            sen = lq / ls * np.sin(np.radians(corsa))
            c = M * ls / lq / ns * GCM
            out.append(NS(nome="Stabilizzatore mobile", V=V, corsa=corsa, leva=ls, squadretta=lq, servi=int(ns), momento=M,
                          forza=M / (lq / 1000 * np.cos(np.radians(corsa))), angolo=float(np.degrees(np.arcsin(sen))) if sen < 1 else None,
                          coppia=c, richiesta=c * p.servi_sicurezza, nota=tr("perno entro il 5% dal 25% della corda"), area=t.h.S, corda=t.h.cma))
        else:
            aggiungi("Equilibratore", m.s_orizz, p.eq_corda, V)
        if not p.deriva_fissa:
            aggiungi("Direzionale", m.sup_coda[-1], p.dir_corda, V, nota=tr("uno per deriva") if t.n_derive == 2 else "")
    return out

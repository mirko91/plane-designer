"""Taratura: confronta le misure vere con le stime e propone le correzioni.

`Progetto.misure` = {"ala", "coda", "fus", "totale" [g], "cg" [mm dal bordo d'attacco], "stallo" [m/s], "punti": [[V m/s, caduta m/s, massa g]]}; 0 = non misurato.
"""
from __future__ import annotations

import csv
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .fusoliera import ci_sta
from .masse import bilancio
from .prestazioni import Risultati

EXTRA = (0.0, 60.0)                                               # limiti della resistenza extra [%]


def curva(r: Risultati, extra):
    """(V, caduta) dell'inviluppo dei flap con un'altra resistenza extra."""
    m, V = r.m, r.inviluppo.V
    CD = []
    for f in {id(f): f for f in r.fasi.values()}.values():
        base = f.CDala + f.CDcoda + f.CDfus
        CD.append(np.where(f.margine > 0, f.CDi + base * (1 + extra / 100), np.inf))
    cd = np.min(CD, 0)
    k = np.isfinite(cd)
    return V[k], (cd / r.inviluppo.CL * V)[k]


def prevista(r: Risultati, V, massa, extra):
    """Caduta calcolata alla velocità V con un'altra massa: a pari portanza velocità e caduta seguono la radice del peso."""
    k = np.sqrt(massa / r.m.p.massa)
    v, w = curva(r, extra)
    return k * np.interp(np.asarray(V) / k, v, w, left=np.nan, right=np.nan)


def tara(r: Risultati) -> NS:
    """Resistenza extra che avvicina di più la polare ai punti misurati."""
    p = r.m.p
    q = [x for x in p.misure.get("punti", []) if x[0] > 0 and x[1] > 0]
    out = NS(punti=q, extra=None, prima=None, dopo=None, usati=0, limite=False)
    if not q:
        return out
    V, w, M = np.array(q, float).T
    M = np.where(M > 0, M, p.massa)
    W = np.stack([[prevista(r, v, m, e) for v, m in zip(V, M)] for e in (0.0, 100.0)])
    ok = np.isfinite(W).all(0)
    out.usati = int(ok.sum())
    if not ok.any():
        return out
    a, b, y = W[0, ok], (W[1] - W[0])[ok] / 100, w[ok]                # la caduta cresce in proporzione alla resistenza extra
    e = float((b @ (y - a)) / (b @ b))
    out.extra, out.limite = float(np.clip(e, *EXTRA)), not EXTRA[0] <= e <= EXTRA[1]
    rms = lambda x: float(np.sqrt(np.mean((a + b * x - y) ** 2)))
    out.prima, out.dopo = rms(p.resistenza_extra), rms(out.extra)
    return out


def pesi(r: Risultati) -> NS:
    """Densità ricavate dai pesi veri e baricentro misurato contro quello delle masse inserite."""
    m, p, q = r.m, r.m.p, r.m.p.misure
    S = {"ala": m.w.S_ali * 100, "coda": sum(s.q.S for s in m.t.sup) * 100, "fus": m.S_bagn * 100}
    campo = {"ala": "densita_ala", "coda": "densita_coda", "fus": "densita_fus"}
    righe, cambi = [], {}
    for k, nome in (("ala", "Ala"), ("coda", tr("Piani di coda")), ("fus", tr("Fusoliera vuota"))):
        stima = getattr(p, campo[k]) * S[k]
        v = q.get(k, 0)
        righe.append((nome, stima, v))
        if v > 0:
            cambi[campo[k]] = round(float(v / S[k]), 2)
    b = bilancio(r)
    righe.append((tr("Totale in volo"), p.massa, q.get("totale", 0)))
    if q.get("totale", 0) > 0:
        cambi["massa"] = float(q["totale"])
    return NS(righe=righe, cambi=cambi, cg_masse=b.x - p.x_ala, cg=q.get("cg", 0), voluto=1000 * m.cg)


PRIMO_VOLO = 4.0                                                     # margine statico in più per il primo volo [% CMA]


def correzione(r: Risultati, cg=0.0, massa=0.0) -> NS:
    """Dove dovrebbe stare il baricentro e, se lo si è misurato, come portarcelo. Distanze in mm dal bordo d'attacco di radice.

    `cg` e `massa` misurati: 0 = quelli in `Progetto.misure`. Il limite indietro è il margine statico minimo a cui arriva l'ottimizzazione di quella categoria, comunque tre punti sotto quello scelto e non sotto il 4%."""
    from .missione import consueta, missioni
    p, m, w = r.m.p, r.m, r.m.w
    dove = lambda ms: 1000 * (w.xba + (m.hn - ms / 100) * w.cma)
    minimo = min(max(min(missioni(p)[consueta(p)].ms, 100 * m.ms - 3), 4.0), 100 * m.ms)
    out = NS(voluto=1000 * m.cg, neutro=dove(0), indietro=dove(minimo), avanti=dove(100 * m.ms + PRIMO_VOLO), minimo=minimo, margine=100 * m.ms, cg=cg or p.misure.get("cg", 0.0), massa=massa or p.misure.get("totale", 0.0) or p.massa,
             ms=None, piombo=0.0, x_piombo=None, in_muso=True, batteria=None, sposta=None, x_batteria=None, entra=False)
    if not out.cg:
        return out
    out.ms = (out.neutro - out.cg) / (10 * w.cma)
    d = out.cg - out.voluto                                           # positivo = pesante di coda
    out.in_muso = d > 0
    out.x_piombo = (p.zavorra_x if d > 0 else p.fus_lunghezza - 20) - p.x_ala
    leva = out.voluto - out.x_piombo
    out.piombo = out.massa * d / leva if d * leva > 0 else float("nan")
    bat = next((c for c in p.componenti if "batteria" in c[0].lower() and c[1] > 0), None)
    if bat:
        out.batteria, out.sposta = bat[0], -d * out.massa / bat[1]
        out.x_batteria = bat[2] + out.sposta
        out.entra = ci_sta(p, out.x_batteria, *bat[3:7])
    return out


def spiega(k: NS) -> str:
    """La correzione in parole, con <b> sui numeri che contano."""
    from .prestazioni import _it
    n = lambda v, c=0: _it(v, c)
    t = tr("Baricentro consigliato: <b>{} mm</b> dal bordo d'attacco alla radice (margine statico {}%). Per il primo volo {} mm, mai più indietro di {} mm. Punto "
           "neutro a {} mm.", n(k.voluto), n(k.margine, 1), n(k.avanti), n(k.indietro), n(k.neutro))
    if k.ms is None:
        return t
    d = k.cg - k.voluto
    stato = tr("instabile, così non va fatto volare") if k.ms <= 0 else tr("troppo indietro, poco stabile") if k.cg > k.indietro + 0.5 else tr("più avanti del necessario: stabile, ma frena e serve più velocità") if k.cg < k.avanti - 0.5 else tr("nel campo giusto")
    t += tr("<br>Il tuo è a <b>{} mm</b>, margine statico <b>{}%</b>: {}.", n(k.cg), n(k.ms, 1), stato)
    if abs(d) < 1:
        return t + tr(" Non serve correggere.")
    if k.piombo == k.piombo:
        t += tr("<br>Per portarlo a {} mm: <b>{} g di piombo</b> {}, a {} mm {} bordo d'attacco", n(k.voluto), n(k.piombo), tr('nel muso') if k.in_muso else tr('in coda'), n(abs(k.x_piombo)), tr('davanti al') if k.x_piombo < 0 else tr('dietro il'))
    if k.batteria:
        t += tr("{} sposta «{}» di <b>{} mm</b> {}", tr(', oppure') if k.piombo == k.piombo else tr("<br>Per portarlo a {} mm:", n(k.voluto)), tr(k.batteria), n(abs(k.sposta)), tr('in avanti') if k.sposta < 0 else tr('indietro')) + ("" if k.entra else tr(", dove però secondo il disegno non entra"))
    return t + "."


def leggi_volo(percorso, finestra=8.0) -> list:
    """Planate stabili in un file CSV con tempo, quota e velocità: [[V, caduta, 0]].

    Le colonne si riconoscono dal titolo (tempo/time, quota/alt/altitude, velocità/speed/airspeed). Un tratto vale se per `finestra`
    secondi la velocità cambia poco e il modello scende: per questo servono planate in aria calma, a motore spento.
    """
    testo = open(percorso, encoding="utf-8-sig", errors="replace").read()
    sep = max(";,\t", key=testo.partition("\n")[0].count)               # dai titoli: nei numeri la virgola può essere quella decimale
    righe = [x for x in csv.reader(testo.splitlines(), delimiter=sep) if x]
    num = lambda s: float(s.strip().replace(",", ".")) if sep != "," else float(s)
    titoli = [t.strip().lower() for t in righe[0]] if righe else []

    def colonna(*nomi):
        return next((i for n in nomi for i, t in enumerate(titoli) if n in t), None)
    it, iq, iv = colonna("tempo", "time", "sec"), colonna("quota", "alt", "height"), colonna("airspeed", "velocit", "speed", "asi", "ias")
    if None in (it, iq, iv):
        raise ValueError(tr("Nel file servono tre colonne con titolo: tempo [s], quota [m] e velocità [m/s o km/h]."))
    dati = []
    for x in righe[1:]:
        try:
            dati.append((num(x[it]), num(x[iq]), num(x[iv])))
        except (ValueError, IndexError):
            continue
    if len(dati) < 10:
        raise ValueError(tr("Il file non contiene abbastanza righe con numeri."))
    t, h, v = np.array(sorted(dati)).T
    if "km" in titoli[iv]:
        v = v / 3.6
    if "ms" in titoli[it].replace("m/s", "") or "milli" in titoli[it]:
        t = t / 1000
    out, x = [], t[0]
    while x + finestra <= t[-1]:
        k = (t >= x) & (t <= x + finestra)
        if k.sum() >= 5 and np.ptp(t[k]) > 0.7 * finestra and v[k].std() < 0.06 * v[k].mean():
            a, b = np.polyfit(t[k] - x, h[k], 1)
            dv = np.polyfit(t[k] - x, v[k], 1)[0]
            w = -(a + v[k].mean() * dv / 9.81)                        # tolta la quota scambiata con la velocità
            dritta = np.abs(h[k] - (a * (t[k] - x) + b)).max() < max(0.6, 0.25 * finestra * abs(a))
            if w > 0.05 and dritta:
                out.append([round(float(v[k].mean()), 2), round(float(w), 3), 0.0])
                x += finestra
                continue
        x += finestra / 4
    return out

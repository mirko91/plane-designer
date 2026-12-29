"""Bilancio delle masse: dove cade il baricentro reale e quanta zavorra serve."""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from .fusoliera import ci_sta


def componenti_tipici(p) -> list:
    """Punto di partenza: [nome, massa g, x mm, lunghezza, larghezza, altezza, z]. Da correggere con pesi reali."""
    L, xa = p.fus_lunghezza, p.x_ala
    if p.categoria == "Aliante da termica":
        return [["Batteria ricevente", 90, 85, 60, 20, 20, 0], ["Ricevente", 12, 165, 45, 24, 12, 0], ["Servi coda", 26, 235, 50, 24, 24, 0]]
    if p.categoria == "Aliante RES":
        return [["Batteria ricevente", 60, 112, 50, 18, 18, 0], ["Ricevente", 8, 215, 35, 20, 10, 0], ["Servi coda", 20, 160, 45, 22, 22, 0], ["Servo aerofreni", 9, 330, 24, 12, 20, 0]]
    if p.categoria == "Aliante veloce / pendio":
        return [["Batteria ricevente", 130, 155, 75, 24, 24, 0], ["Ricevente", 15, 225, 45, 25, 12, 0], ["Servi coda", 44, 285, 60, 26, 26, 0]]
    if p.categoria == "Motoaliante":
        return [["Motore", 110, 25, 40, 28, 28, 0], ["Elica e ogiva", 35, 2, 0, 0, 0, 0], ["Regolatore", 40, 90, 50, 26, 10, 0],
                ["Batteria motore", 180, 230, 75, 34, 26, 0], ["Ricevente", 12, 295, 40, 22, 12, 0], ["Servi coda", 26, 345, 45, 24, 24, 0]]
    if p.categoria == "Acrobatico":
        return [["Motore", 160, 25, 45, 42, 42, 0], ["Elica e ogiva", 45, -8, 0, 0, 0, 0], ["Regolatore", 60, 110, 60, 32, 14, -25],
                ["Batteria motore", 330, 375, 110, 43, 35, -20], ["Ricevente", 15, 190, 45, 25, 14, 0], ["Servi coda", 60, 480, 60, 30, 32, 0]]
    if p.categoria == "Warbird":
        return [["Motore", 230, 28, 48, 50, 50, 0], ["Elica e ogiva", 85, -15, 0, 0, 0, 0], ["Regolatore", 75, 105, 65, 34, 16, -30], ["Batteria motore", 440, 359, 135, 45, 40, -10],
                ["Ricevente", 15, 370, 45, 25, 14, 0], ["Servi coda", 50, 470, 55, 28, 30, 0], ["Carrello", 180, 285, 0, 0, 0, 0]]
    if p.categoria == "Jet EDF":
        return [["Ventola e motore", 178, 690, 65, 77, 77, 0], ["Regolatore", 75, 575, 70, 36, 18, -30], ["Batteria motore", 580, 420, 140, 45, 45, 0], ["Ricevente", 15, 215, 45, 25, 14, 0],
                ["Servi coda", 40, 880, 40, 26, 26, 16], ["Carrello", 150, 480, 0, 0, 0, 0]]
    if p.categoria == "Tuttala":
        return [["Batteria ricevente", 90, 72, 60, 30, 18, 0], ["Ricevente", 12, 135, 45, 24, 12, 0]]
    if p.categoria == "Tuttala dritta":                              # servi degli elevoni nell'ala, compresi nella sua densità
        return [["Batteria ricevente", 140, 97, 70, 25, 25, 0], ["Ricevente", 12, 157, 45, 24, 12, 0], ["Piombo", 117, 42, 41, 16, 16, 0]]
    if p.categoria == "Delta":
        return [["Motore", 90, 22, 35, 28, 28, 0], ["Elica e ogiva", 20, -5, 0, 0, 0, 0], ["Regolatore", 35, 80, 50, 26, 10, 0],
                ["Batteria motore", 190, 335, 100, 34, 26, 0], ["Ricevente", 12, 170, 45, 24, 12, 0]]
    if p.categoria == "Canard":
        return [["Motore", 110, 1045, 35, 30, 30, 5], ["Elica e ogiva", 30, 1090, 0, 0, 0, 0], ["Regolatore", 40, 940, 50, 28, 10, 0],
                ["Batteria motore", 210, 225, 100, 35, 28, 0], ["Ricevente", 12, 430, 45, 24, 12, 0], ["Servi canard", 26, 150, 40, 24, 24, 0]]
    return [["Motore", 110, 20, 40, 36, 36, 0], ["Elica e ogiva", 35, -5, 0, 0, 0, 0], ["Regolatore", 40, 90, 50, 28, 10, -10],
            ["Batteria motore", 210, 0.22 * L, 100, 35, 26, -10], ["Ricevente", 12, 150, 45, 24, 12, 0], ["Servi coda", 50, xa + 100, 50, 28, 30, 0]]


def tondo(nome):
    """I motori sono cilindrici: gli spigoli del loro ingombro non contano."""
    return nome.lower().startswith(("motore", "ventola"))


def _baricentro_ala(p):
    """x del baricentro dell'ala dal naso [mm]: massa proporzionale alla corda, alla quota di corda indicata."""
    y = np.linspace(0, p.sezioni[-1].y, 400)
    c = np.interp(y, [s.y for s in p.sezioni], [s.corda for s in p.sezioni])
    x = np.interp(y, [s.y for s in p.sezioni], [s.x_ba for s in p.sezioni])
    return p.x_ala + float(np.sum(c * (x + p.cg_sez / 100 * c)) / np.sum(c))


def bilancio(r) -> NS:
    """Struttura stimata dalle superfici + componenti, confronto con il baricentro voluto."""
    m, p, w, t = r.m, r.m.p, r.m.w, r.m.t
    voci = [NS(nome="Ala", massa=p.densita_ala * w.S_ali * 100, x=_baricentro_ala(p), stimata=True, ok=True)]
    for s in t.sup:
        voci.append(NS(nome=s.nome, massa=p.densita_coda * s.q.S * 100, x=1000 * (s.x_ca + 0.17 * s.q.cma), stimata=True, ok=True))
    voci.append(NS(nome="Fusoliera", massa=p.densita_fus * m.S_bagn * 100, x=1000 * m.x_guscio, stimata=True, ok=True))
    for nome, massa, x, L, la, al, z in p.componenti:
        voci.append(NS(nome=nome, massa=massa, x=x, stimata=False, ok=(L <= 0 or ci_sta(p, x, L, la, al, z, tondo(nome)))))
    M = sum(v.massa for v in voci)
    xc = sum(v.massa * v.x for v in voci) / M
    xt = p.x_ala + 1000 * m.cg
    zav, dove = 0.0, p.zavorra_x
    if abs(xc - xt) > 0.5:
        if xc < xt:                                           # muso pesante: la zavorra andrebbe in coda
            dove = p.fus_lunghezza - 20
        zav = M * (xc - xt) / (xt - dove) if (xc - xt) * (xt - dove) > 0 else float("nan")
    # Alternativa senza zavorra: spostare la batteria
    bat = next((c for c in p.componenti if "batteria" in c[0].lower()), None)
    xb = bat[2] + (xt - xc) * M / bat[1] if bat and bat[1] > 0 else None
    return NS(voci=voci, massa=M, x=xc, voluto=xt, zavorra=zav, x_zavorra=dove, batteria=bat[0] if bat else None, x_batteria=xb,
              batteria_ok=bool(bat) and ci_sta(p, xb, *bat[3:7]), totale=M + (zav if np.isfinite(zav) else 0))


def riscala(r, k):
    """Progetto con tutta la geometria moltiplicata per k. Componenti e pezzi comprati restano gli stessi; la massa segue le superfici.

    Longherone, spessori e motore non cambiano da soli: vanno dimensionati di nuovo."""
    from .fusoliera import cambia_lunghezza
    from .prestazioni import analizza
    p = r.p0.copia()
    for s in p.sezioni:
        s.y, s.corda, s.x_ba = s.y * k, s.corda * k, s.x_ba * k
    cambia_lunghezza(p, round(p.fus_lunghezza * k, 1))
    for c in p.componenti:
        c[6] = round(c[6] * k, 1)
    for campo in ("pianta_corda", "bordo_ala", "bordo_coda", "fus_larghezza", "fus_larg_ala", "fus_larg_deriva", "fus_altezza", "fus_trave", "z_ala", "bh", "crh", "cth", "bv", "crv", "ctv", "deriva_x", "cg", "carrello", "bai_l", "bai_y"):
        setattr(p, campo, round(getattr(p, campo) * k, 3))
    sfondo = lambda f: {**f, **{q: f[q] * k for q in ("x", "y", "k") if q in f}, **({"T": [[v * k for v in t] for t in f["T"]]} if "T" in f else {})}
    if p.pianta_dis.get("img"):
        p.pianta_dis = {**p.pianta_dis, "img": sfondo(p.pianta_dis["img"])}
    # Una misura fatta sul modello vecchio non vale per il nuovo
    p.misure = {}
    struttura = lambda q: sum(v.massa for v in bilancio(q).voci if v.stimata)
    p.massa = round(max(p.massa + struttura(analizza(p)) - struttura(r), 0.2 * p.massa), 0)
    return p

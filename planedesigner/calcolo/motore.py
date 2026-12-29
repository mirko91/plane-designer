"""Gruppo motore: motore elettrico, batteria ed elica (o ventola intubata) in equilibrio a ogni velocità.

Motore con tre costanti (Kv, resistenza, corrente a vuoto). Elica con coefficienti di spinta e di potenza tipici delle eliche da
modello in funzione del rapporto passo/diametro: una stima, da correggere con il wattmetro. SI, giri al secondo.
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .fusoliera import carrello
from .prestazioni import G0, Risultati

CELLA = 3.7                                                       # tensione sotto carico [V]
RISERVA = 0.80                                                    # quota di batteria che conviene usare
# statore, massa [g], Kv [giri/min/V], resistenza [mΩ], corrente a vuoto [A], corrente massima [A]: valori tipici della taglia, non di una marca
CATALOGO = [("2204 da 2300 Kv", 25, 2300, 90, 0.7, 14), ("2212 da 1000 Kv", 52, 1000, 90, 0.5, 16), ("2212 da 1400 Kv", 52, 1400, 60, 0.8, 20), ("2216 da 900 Kv", 70, 900, 65, 0.6, 24),
            ("2814 da 1000 Kv", 108, 1000, 34, 1.3, 38), ("2814 da 700 Kv", 108, 700, 60, 0.9, 30), ("2820 da 900 Kv", 140, 900, 24, 1.7, 48), ("3520 da 520 Kv", 220, 520, 28, 1.4, 52),
            ("3520 da 750 Kv", 220, 750, 16, 2.2, 65), ("4120 da 430 Kv", 290, 430, 25, 1.6, 65), ("4130 da 300 Kv", 405, 300, 27, 1.5, 70), ("5055 da 400 Kv", 460, 400, 14, 2.4, 95)]
# Ventole intubate: diametro [mm], celle, massa con motore [g], spinta [g] e corrente [A] a tutto gas da ferma, Kv. Da 70 a 90 mm e 120 mm: valori dichiarati dai
# venditori (FD Model, FMS, dicembre 2026), arrotondati per la 90 mm a 8 celle; 50 e 64 mm: valori tipici. I giri sono stimati: Kv per tensione, meno il 20% sotto carico
VENTOLE = [NS(nome=f"{d} mm, {s}S", d=d, celle=s, massa=m, spinta=t, corrente=i, kv=k, giri=float(round(0.8 * k * s * CELLA, -2))) for d, s, m, t, i, k in (
    (50, 4, 90, 900, 45, 4500), (64, 4, 130, 1300, 50, 3150), (70, 4, 178, 1810, 75, 3400), (70, 6, 178, 2240, 65, 2300), (80, 6, 380, 3450, 96, 2000), (90, 6, 435, 3620, 98, 1950),
    (90, 8, 560, 4500, 106, 1500), (120, 12, 858, 8600, 120, 640))]
# Resistenza del condotto a ventola ferma, riferita alla sua area. Con perdite K l'aria esce a V/√(1+K) e la spinta persa è 2 e (1 - e), con e = 1/√(1+K): tra 0,4 e 0,5 per ogni K tra 1,5 e 12
TRASCINA = 0.45
CAMPI = ("mot_kv", "mot_r", "mot_i0", "mot_imax", "mot_massa", "bat_celle", "bat_mah", "bat_r", "elica_d", "elica_passo")


def coefficienti(passo_diametro):
    """(ct0, cp0, J0): spinta e potenza da fermo e avanzamento a spinta nulla."""
    b = np.clip(passo_diametro, 0.35, 1.2)
    return 0.06 + 0.07 * b, 0.042 + 0.08 * (b - 0.5) + 0.12 * (b - 0.5) * (b - 0.7), 1.15 * b


def ventola_per(spinta, diametro=0.0) -> NS:
    """La ventola più leggera che dà almeno questa spinta [g]; se nessuna basta, la più forte. diametro: solo tra quelle di questa misura."""
    V = [v for v in VENTOLE if not diametro or v.d == diametro] or VENTOLE
    return min((v for v in V if v.spinta >= spinta), key=lambda v: (v.massa, -v.spinta), default=max(V, key=lambda v: v.spinta))


def campi_ventola(v) -> dict:
    return dict(ventola_d=float(v.d), ventola_a=float(v.corrente), spinta=float(v.spinta), elica_giri=v.giri, mot_kv=float(v.kv), mot_imax=float(round(1.15 * v.corrente)), mot_massa=float(v.massa), bat_celle=v.celle)


def spinta_ventola(T0, Ve, rho, A, k, V):
    """Spinta [N] con la ventola a k volte i giri pieni: portata per (getto - V). Il getto va con i giri. Spenta, il condotto frena."""
    # Finché il getto è più lento dell'aria la ventola frena: tutto da ferma, niente quando i due si pareggiano
    x = np.maximum(V, 0) / Ve
    return np.where(k >= x, T0 * k * (k - x), -TRASCINA * 0.5 * rho * A * np.asarray(V) ** 2 * (1 - k / np.maximum(x, 1e-6)))


def gruppo(p) -> NS:
    if p.ventola:                                                    # P: passo equivalente, quello che ai giri pieni dà la velocità del getto
        n0 = p.elica_giri / 60
        return NS(ventola=True, T0=p.spinta / 1000 * G0, I0=p.ventola_a, n0=n0, Ve=p.v_spinta, A=p.area_ventola, P=p.v_spinta / n0, D=p.ventola_d / 1000, imax=p.mot_imax, celle=p.bat_celle, mah=p.bat_mah)
    return NS(kv=p.mot_kv, r=p.mot_r / 1000, i0=p.mot_i0, imax=p.mot_imax, celle=p.bat_celle, mah=p.bat_mah, ri=p.bat_r / 1000, D=p.elica_d * 0.0254, P=p.elica_passo * 0.0254)


def lavoro(g: NS, V, gas=1.0, rho=1.225) -> NS:
    """Equilibrio tra coppia del motore e dell'elica. V e gas possono essere vettori."""
    V, gas = np.broadcast_arrays(np.asarray(V, float), np.asarray(gas, float))
    if getattr(g, "ventola", False):
        # Giri in proporzione al gas, coppia al quadrato, potenza al cubo. In un condotto la girante sente poco la velocità di volo
        T, I = spinta_ventola(g.T0, g.Ve, rho, g.A, gas, V), g.I0 * gas**2
        P = I * gas * g.celle * CELLA
        return NS(n=gas * g.n0, T=T, Q=P / np.maximum(2 * np.pi * gas * g.n0, 1e-6), I=I * gas, I_motore=I, P=P, resa=np.where(P > 0.1, T * V / np.maximum(P, 0.1), 0),
                  resa_motore=np.where(P > 0.1, 0.5 * g.T0 * g.Ve * gas**3 / np.maximum(P, 0.1), 0))
    ct0, cp0, J0 = coefficienti(g.P / g.D)
    U, Rt = gas * g.celle * CELLA, g.r + g.celle * g.ri
    kt = 60 / (2 * np.pi * g.kv)
    a, b = np.zeros(np.broadcast(U, g.kv).shape), U * g.kv / 60 * np.ones(np.broadcast(U, g.kv).shape)

    def stato(n):
        J = V / np.maximum(n * g.D, 1e-6)
        q = rho * n**2 * g.D**4
        T = q * ct0 * np.clip(1 - J / J0, -0.35, 1.1)
        Q = q * g.D * cp0 / (2 * np.pi) * np.clip(1.05 - 0.7 * J / J0, 0.05, 1.1)
        return T, Q, (U - 60 * n / g.kv) / Rt
    for _ in range(45):
        n = (a + b) / 2
        _, Q, I = stato(n)
        su = kt * (I - g.i0) > Q
        a, b = np.where(su, n, a), np.where(su, b, n)
    T, Q, I = stato(n)
    I = np.maximum(I, 0)
    # Con il regolatore a gas ridotto la batteria dà meno corrente del motore
    Ib = I * gas
    P = Ib * g.celle * CELLA
    return NS(n=n, T=T, Q=Q, I=Ib, I_motore=I, P=P, resa=np.where(P > 0.1, T * V / np.maximum(P, 0.1), 0), resa_motore=np.where(P > 0.1, 2 * np.pi * n * Q / np.maximum(P, 0.1), 0))


def analizza_motore(r: Risultati, g: NS) -> NS:
    m = r.m
    fermo = lavoro(g, 0.0, rho=m.rho)
    f = r.inviluppo
    k = np.isfinite(f.CD)
    V, D = f.V[k], f.CD[k] * 0.5 * m.rho * f.V[k] ** 2 * m.w.S
    x = np.linspace(0, max(1.05 * g.P * float(fermo.n), 1.1 * V[0]), 80)
    pieno, su = lavoro(g, x, rho=m.rho), lavoro(g, V, rho=m.rho)
    # Volo livellato: il gas che pareggia la resistenza
    a, b = np.full(len(V), 0.02), np.ones(len(V))
    for _ in range(24):
        c = (a + b) / 2
        meno = lavoro(g, V, c, m.rho).T < D
        a, b = np.where(meno, c, a), np.where(meno, b, c)
    ok = su.T >= D
    q = lavoro(g, V, b, m.rho)
    ore = np.where(ok, RISERVA * g.mah / 1000 / np.maximum(q.I, 1e-3), np.nan)
    sale = np.where(k[k], (su.T - D) * V / m.W, np.nan)
    i = int(np.argmax(sale))
    motore_s = RISERVA * g.mah / 1000 * 3600 / max(float(su.I[i]), 1e-3)
    out = NS(g=g, T0=float(fermo.T), I0=float(fermo.I), P0=float(fermo.P), giri=float(60 * fermo.n), x=x, T=pieno.T, I=pieno.I, V=V, D=D, gas=np.where(ok, b, np.nan), I_volo=np.where(ok, q.I, np.nan),
             minuti=60 * ore, km=ore * V * 3.6, sale=sale, sale_max=float(sale[i]), V_sale=float(V[i]), motore_s=motore_s, quota=float(max(sale[i], 0) * motore_s),
             Vmax=float(V[ok][-1]) if ok.any() else None, V_passo=g.P * float(fermo.n))
    out.avvisi, p_ventola = [], getattr(g, "ventola", False)
    if out.I0 > g.imax:
        out.avvisi.append(tr("Da fermo il motore assorbe {} A, oltre i {} A ammessi: ", format(out.I0, ".0f"), format(g.imax, ".0f")) + (tr("usa un regolatore e un motore più grandi.") if p_ventola else tr("riduci elica o celle.")))
    if out.I0 > 0.025 * g.mah * (1.2 if p_ventola else 1):
        out.avvisi.append(tr("La batteria lavora a {} C: serve una capacità maggiore", format(1000 * out.I0 / g.mah, ".0f")) + ("." if p_ventola else tr(" o una elica più piccola.")))
    if out.V_passo < 1.6 * r.Vs:
        out.avvisi.append(tr("Getto troppo lento: serve una ventola più piccola o con più spinta.") if p_ventola else tr("Elica con poco passo: appena il modello accelera la spinta sparisce."))
    if not ok.any():
        out.avvisi.append(tr("La spinta non basta per il volo livellato a nessuna velocità."))
    return out


def planata_spento(r: Risultati) -> NS:
    """Planata di un jet a ventola ferma: efficienza massima con la sua velocità, caduta minima. `aperto`: lo stesso con il carrello retrattile fuori."""
    m, f = r.m, r.inviluppo

    def con(cda):
        CD = f.CD + (TRASCINA * m.p.area_ventola + cda) / m.w.S
        k = np.isfinite(CD)
        i = int(np.argmax((f.CL / CD)[k]))
        return NS(LD=float((f.CL / CD)[k][i]), V=float(f.V[k][i]), caduta=float((CD / f.CL * f.V)[k].min()))
    out = con(0.0)
    out.aperto = con(carrello(m.p).cda) if m.p.con_ruote and m.p.carrello_tipo == "Retrattile" else None
    return out


def proponi(r: Risultati, spinta=None) -> dict:
    """La combinazione più leggera del catalogo che dà la spinta voluta [g] restando sotto l'85% della corrente massima."""
    p = r.m.p
    if p.ventola:
        v = ventola_per(0.95 * (spinta or p.spinta))
        ore = 0.45 * v.corrente * 5 / 60 / RISERVA                    # cinque minuti con il gas a circa tre quarti
        return dict(campi_ventola(v), bat_r=3.0, bat_mah=float(max(np.ceil(ore * 10) * 100, np.ceil(v.corrente / 28 * 10) * 100)))
    voluta = (spinta or p.spinta) / 1000 * G0
    V = max(r.V_eff * (1.5 if p.categoria == "Motoaliante" else 1.8), 2.2 * r.Vs)
    M = np.array([c[1:] for c in CATALOGO], float)
    i, celle, D, b = (q.ravel() for q in np.meshgrid(np.arange(len(M)), np.arange(2, 7), np.arange(5, 19), [0.5, 0.6, 0.7, 0.8], indexing="ij"))
    passo = np.round(D * b * 2) / 2
    massa, kv, res, i0, imax = M[i].T
    tetto = 0.24 * p.apertura / 25.4 if p.sportivo else 0.20 * p.apertura / 25.4 + 3      # elica in proporzione al modello
    g = NS(kv=kv, r=res / 1000, i0=i0, imax=imax, celle=celle, mah=0, ri=0.004, D=D * 0.0254, P=passo * 0.0254)
    q = lavoro(g, np.zeros(len(i)), rho=r.m.rho)
    voto = massa + 30 * celle + 1.2 * q.I + 250 * np.maximum(q.T / voluta - 1.05, 0) + 1e4 * np.maximum(1 - q.T / voluta, 0) + 1e4 * np.maximum(q.I_motore / (0.85 * imax) - 1, 0)
    voto += 1e3 * np.maximum(1 - g.P * q.n / V, 0) + 300 * np.maximum(D - tetto, 0)
    j = int(np.argmin(voto))
    minuti = 6.0 if p.sportivo else 4.0
    mah = float(max(np.ceil(0.55 * q.I[j] * minuti / 60 / RISERVA * 10) * 100, 500))
    mah = float(max(mah, np.ceil(q.I[j] / 25 * 10) * 100))            # non oltre 25 C
    return dict(mot_kv=float(kv[j]), mot_r=float(res[j]), mot_i0=float(i0[j]), mot_imax=float(imax[j]), mot_massa=float(massa[j]), bat_celle=int(celle[j]), bat_mah=mah, bat_r=4.0,
                elica_d=float(D[j]), elica_passo=float(passo[j]))

"""Stabilità dinamica: assetto, modi naturali e confronto con il simulatore."""
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo import simulatore as S
from planedesigner.calcolo import stabilita as T
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import CATEGORIE, esempio
from planedesigner.calcolo.volo import Aereo


@lru_cache(None)
def aereo(c):
    return Aereo(analizza(esempio(c)))


def prova(c, dms=0.0, **k):
    a = aereo(c)
    return T.analizza(a, max(a.r.V_eff, 1.3 * a.r.Vs), dx=-dms * a.m.w.cma, scansione=False, **k)


@pytest.mark.parametrize("c", CATEGORIE)
def test_modi_dei_modelli_di_partenza(c):
    q = prova(c)
    assert q.t.ok and len(q.modi) == 5
    m = {v.nome: v for v in q.modi}
    assert m["Corto periodo"].lam < 0 and m["Corto periodo"].w > 4 * m["Fugoide"].w
    assert m["Rollio olandese"].lam < 0 and m["Rollio"].lam < -3
    assert q.L.der.margine == pytest.approx(q.ms, abs=0.03)               # stesso margine statico del resto dell'app
    # In volo lento il diedro toglie stabilità direzionale (senza diedro i due valori coincidono): nel RES, che ne ha 11-12°, si vede di più
    assert q.L.der.Cnb == pytest.approx(q.a.m.Cn_beta, abs=0.032 if c == "Aliante RES" else 0.025)
    assert c != "Aliante RES" or q.L.der.Cnb > 0.02


def test_planata_come_le_prestazioni():
    a = aereo("Aliante da termica")
    t = T.assetto(a, a.r.V_eff)
    assert -1 / np.tan(t.gamma) == pytest.approx(a.r.LD_max, rel=0.05)


def test_periodo_della_fugoide():
    """Lanchester corretto per lo smorzamento in beccheggio: periodo più lungo di radice(margine di manovra / margine statico)."""
    q = prova("Aliante da termica")
    a, d = q.a, q.L.der
    manovra = d.margine - d.Cmq * a.rho * a.S * a.c / (4 * a.massa)
    m = next(v for v in q.modi if v.nome == "Fugoide")
    assert m.periodo == pytest.approx(np.sqrt(2) * np.pi * q.t.V / 9.81 * np.sqrt(manovra / d.margine), rel=0.1)


@pytest.mark.parametrize("c", ["Aliante da termica", "Tuttala", "Canard"])
def test_baricentro_dietro_il_punto_neutro_e_instabile(c):
    a = aereo(c)
    assert any(m.nome == "Divergenza" for m in prova(c, -a.m.ms - 0.05).modi)
    assert not any(m.nome == "Divergenza" for m in prova(c, 0.03).modi)
    assert np.array_equal(a.cg, Aereo(a.r).cg)                              # la prova non tocca il modello di partenza


def test_diedro_raddrizza_la_spirale():
    def lam(gradi):
        p = esempio("Aliante da termica")
        for s in p.sezioni:
            s.diedro += gradi
        a = Aereo(analizza(p))
        return next(m.lam for m in T.analizza(a, a.r.V_eff, scansione=False).modi if m.nome == "Spirale")
    assert lam(3) < lam(0) < lam(-3)


@pytest.mark.parametrize("c", ["Acrobatico", "Trainer / divertimento", "Delta", "Canard"])
def test_velocita_massima_come_le_prestazioni(c):
    """Il volo livellato si trova fin quasi alla velocità massima calcolata dall'app, e non oltre."""
    a = aereo(c)
    V = a.r.extra["Vmax"]
    assert T.assetto(a, 0.95 * V).ok
    assert "spinta" in T.assetto(a, 1.08 * V).nota


def test_spinta_insufficiente():
    a = aereo("Trainer / divertimento")
    t = T.assetto(a, 3 * a.r.Vs)
    assert not t.ok and "spinta" in t.nota


@pytest.mark.parametrize("c, quale, sec", [("Aliante da termica", "beccheggio", 12), ("Aliante da termica", "lato", 6), ("Tuttala", "beccheggio", 8), ("Tuttala", "lato", 5)])
def test_risposta_come_nel_simulatore(c, quale, sec):
    """Lo stesso piccolo disturbo, dagli autovalori e integrato nel tempo dal simulatore completo."""
    a = aereo(c)
    t = T.assetto(a, max(a.r.V_eff, 1.3 * a.r.Vs))
    k, th = np.radians(2.0), t.alfa + t.gamma
    v = S.Volo(a, S.Aria(turbolenza=0))
    v.pilotaggio = "Diretto"
    v.lancia()
    v.eq0 = np.degrees(t.eq)
    v.R = S._ruota(np.array([th, 0, 0])) @ np.array([[0, 1.0, 0], [-1.0, 0, 0], [0, 0, 1.0]])
    v.vel, v.pos[2], v.om = v.R @ T._velocita(t.V, t.alfa), 900.0, np.zeros(3)
    v.surf = np.array([0, t.eq, 0])
    v.coda_comandi.extend([v.surf.copy()] * S.RITARDO)
    a.reset()
    a.passo(-T._velocita(t.V, t.alfa), v.om, a.deflessioni(equilibratore=t.eq), giri=300)
    if quale == "beccheggio":
        v.R = v.R @ S._ruota(np.array([0, k, 0]))
    else:
        v.R = v.R @ S._ruota(np.array([-2 * k, 0, 0]))
        v.vel = v.R @ (T._velocita(t.V, t.alfa) + [0, t.V * k, 0])
    Y = []
    for _ in range(int(sec / S.DT)):
        v.passo()
        r, b, _ = v.assetto()
        W = v.st.V
        Y.append((b - th, np.arctan2(W[2], W[0]) - t.alfa) if quale == "beccheggio" else (r, np.arcsin(-W[1] / np.linalg.norm(W))))
    Y = np.degrees(np.array(Y).T) * np.radians(5) / k
    Z = np.array(T.risposta(T.linearizza(a, t), t, quale, (np.arange(Y.shape[1]) + 1) * S.DT))
    a.reset()
    assert np.sqrt(((Y - Z)[0] ** 2).mean()) < 0.22 * np.sqrt((Y[0] ** 2).mean())

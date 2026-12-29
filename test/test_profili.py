"""Libreria dei profili: famiglie calcolate, consigliati e ricerca."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo.consiglia import LIMITI, PROFILI, cerca_libreria, stima_misure
from planedesigner.calcolo.profili import GENERATI, Profilo, carica, naca5, nomi_libreria
from planedesigner.calcolo.progetto import CATEGORIE, esempio


@pytest.mark.parametrize("cifre", ["23012", "23018"])
def test_naca5_come_la_libreria(cifre):
    """La formula deve ridare i punti pubblicati (confronto prima della rotazione sulla corda)."""
    import aerosandbox as asb
    x = np.linspace(0.05, 0.95, 40)
    lati = []
    for c in (naca5(cifre), asb.Airfoil("naca" + cifre).coordinates):
        i = int(np.argmin(c[:, 0]))
        lati.append(np.concatenate([np.interp(x, c[:i + 1][::-1, 0], c[:i + 1][::-1, 1]), np.interp(x, c[i:, 0], c[i:, 1])]))
    assert np.abs(lati[0] - lati[1]).max() < 1.5e-3


def test_naca5_autostabile():
    cm = lambda n: float(carica(n).polare(np.array([2.0]), 5e5)["cm"][0])
    assert cm("naca23112") > cm("naca23012") and abs(cm("naca23112")) < 0.012
    assert naca5("63215") is None and naca5("64012") is None


def test_generati():
    assert set(GENERATI) <= set(nomi_libreria())
    for q in GENERATI:
        p = carica(q)
        assert p.spessore == pytest.approx(int(q[6:] if q.startswith("lastra") else q[-2:]) / 100, abs=2e-3), q
        assert p.polare(np.array([2.0]), 2e5)["confidenza"][0] > 0.7, q
    assert abs(carica("lastra5").curvatura) < 1e-6
    with pytest.raises(Exception):
        carica("nonesiste99")


@pytest.mark.parametrize("cat", CATEGORIE)
def test_consigliati_caricabili(cat):
    for a, (m, t, nota) in PROFILI[cat].items():
        assert nota and all(carica(q).spessore > 0.04 for q in (a, m, t))


@pytest.mark.parametrize("cat", ["Aliante da termica", "Tuttala", "Acrobatico"])
def test_ricerca_in_libreria(cat):
    b = esempio(cat).apertura
    c, m = stima_misure(cat, b)
    passi = []
    L = cerca_libreria(cat, c, b / c, m / (b * c / 1e4), avanza=lambda q, t: passi.append(q))
    nomi = [o.nome for o in L]
    assert set(PROFILI[cat]) <= set(nomi) and len(nomi) == len(set(nomi)) > len(PROFILI[cat])
    assert [o.voto for o in L] == sorted((o.voto for o in L), reverse=True) and passi == sorted(passi) and passi[-1] <= 1
    for o in L:
        if o.nome not in PROFILI[cat]:
            assert LIMITI[cat][0] <= o.sp <= LIMITI[cat][1]


def test_rete_con_derivate():
    """La rete valutata in `ottimizza` deve dare gli stessi numeri della libreria, e derivate uguali alle differenze finite."""
    from planedesigner.calcolo.ottimizza import _rete
    from planedesigner.calcolo.profili import MODELLO, carica, nf
    g, k = np.random.default_rng(1), carica("mh32").kulfan
    x = np.ones((20, 25))
    x[:, :8], x[:, 8:16] = k["upper_weights"] + g.normal(0, 0.03, (20, 8)), k["lower_weights"] + g.normal(0, 0.03, (20, 8))
    a, Re = g.uniform(-4, 14, 20), g.uniform(4e4, 6e5, 20)
    q = np.radians(a)
    x[:, 16], x[:, 17], x[:, 18], x[:, 19], x[:, 20], x[:, 21], x[:, 22] = 0.1, 0.1, np.sin(2 * q), np.cos(q), np.sin(q) ** 2, (np.log(Re) - 12.5) / 3.5, 0
    r = nf.get_aero_from_kulfan_parameters(dict(upper_weights=x[:, :8].T, lower_weights=x[:, 8:16].T, leading_edge_weight=x[:, 16], TE_thickness=x[:, 17] / 50),
                                           alpha=a, Re=Re, n_crit=9.0, model_size=MODELLO)
    f = _rete()
    v, d = f(x)
    assert np.allclose(v, np.stack([r[j] for j in ("analysis_confidence", "CL", "CD", "CM")], 1), rtol=1e-9)
    h = 1e-5 * np.eye(25)
    for u in range(4):
        F = np.stack([(f(x + e)[0][:, u] - f(x - e)[0][:, u]) / 2e-5 for e in h], 1)
        assert abs(d(np.arange(20), np.full(20, u)) - F).max() < 1e-3 * abs(F).max()

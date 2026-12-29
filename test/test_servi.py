"""Momenti di cerniera: casi limite analitici e confronto con le pressioni di NeuralFoil."""
import sys
from pathlib import Path

import neuralfoil as nf
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.profili import Profilo, carica
from planedesigner.calcolo.progetto import CATEGORIE, esempio
from planedesigner.calcolo.servi import calcola_servi, curvatura, derivate


def test_parte_mobile_intera():
    """Con cerniera al bordo d'attacco Ch = cl/4 = pi/2 per radiante, sia per alfa sia per delta."""
    a, d = derivate(0.99999)
    assert a == pytest.approx(np.pi / 2, rel=0.01) and d == pytest.approx(np.pi / 2, rel=0.01)


def ch_neuralfoil(prof, alfa, delta, E, Re=1e6):
    q = Profilo("f", prof.coordinate_flap(delta, 1 - E))
    r = nf.get_aero_from_kulfan_parameters(q.kulfan, alpha=alfa, Re=Re, model_size="xlarge")
    x = nf.bl_x_points
    cp = lambda s: np.array([1 - np.ravel(r[f"{s}_bl_ue/vinf_{i}"])[0] ** 2 for i in range(len(x))])
    dcp, xh = cp("lower") - cp("upper"), 1 - E
    g = np.linspace(xh, 1, 400)
    y = np.interp(g, np.append(x, 1), np.append(dcp, 0)) * (g - xh)
    return float(np.sum((y[1:] + y[:-1]) / 2 * np.diff(g))) / E**2


@pytest.mark.parametrize("E", [0.25, 0.4])
def test_confronto_neuralfoil(E):
    """La teoria deve stare dalla parte prudente, ma nello stesso ordine di grandezza."""
    p = carica("naca0008")
    v = (ch_neuralfoil(p, 0, 5, E) - ch_neuralfoil(p, 0, -5, E)) / 2
    rapporto = derivate(E)[1] * np.radians(5) / v
    print(E, rapporto)
    assert 0.95 < rapporto < 2


def test_curvatura_simmetrico():
    assert np.allclose(curvatura(carica("naca0010"), 0.3), 0, atol=1e-3)


@pytest.mark.parametrize("cat", CATEGORIE)
def test_scala_col_quadrato(cat):
    p = esempio(cat)
    p.servi_v = 15
    a = {s.nome: s for s in calcola_servi(analizza(p))}
    p.servi_v = 30
    b = {s.nome: s for s in calcola_servi(analizza(p))}
    for k in a:
        if k in ("Direzionale", "Equilibratore", "Pannello coda a V"):
            assert b[k].momento == pytest.approx(4 * a[k].momento, rel=1e-6)
        assert 0 < b[k].richiesta < 60

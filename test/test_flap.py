"""Lunghezza dei flap: geometria, calcolo, servi e progetti salvati prima."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo import esporta as X
from planedesigner.calcolo.consiglia import crea
from planedesigner.calcolo.prestazioni import analizza, tratto_flap
from planedesigner.calcolo.progetto import CATEGORIE, Progetto, esempio
from planedesigner.calcolo.servi import calcola_servi


def aliante(**k):
    p = esempio("Aliante da termica")
    for a, v in k.items():
        setattr(p, a, v)
    return p


@pytest.mark.parametrize("cat", CATEGORIE)
def test_di_partenza_non_si_toccano(cat):
    for p in (esempio(cat), crea(cat, 1500, 180, 1200, dimensiona_tutto=False)):
        if f := tratto_flap(p):
            assert f[0] * p.sezioni[-1].y > p.fus_larghezza / 2 and f[1] == p.alettone_da / 100


def test_progetto_salvato_prima():
    """Senza i campi nuovi i flap restano dalla mezzeria agli alettoni."""
    d = aliante(alettone_da=62.0).a_dict()
    del d["flap_da"], d["flap_a"]
    assert tratto_flap(Progetto.da_dict(d)) == (0, 0.62)


def test_disegno_e_pianta(tmp_path):
    r = analizza(aliante(flap_da=12.0, flap_a=40.0))
    q = next(q for q in X.maglie_modello(r) if q.nome == "ala destra")
    y = q.facce[q.mobile == "flap"][..., 1] / 1000
    assert y.min() == pytest.approx(0.12, abs=2e-3) and y.max() == pytest.approx(0.40, abs=2e-3)
    X.esporta_dxf_pianta(r, tmp_path / "p.dxf")
    assert (tmp_path / "p.dxf").read_text().count("POLYLINE\n8\nCERNIERE") == 4


def test_effetto_proporzionale():
    """Meno flap, meno portanza da flap; il confine dentro una striscia non fa salti."""
    dcl = []
    for a in (55.0, 54.0, 53.0, 30.0):
        r = analizza(aliante(flap_da=5.0, flap_a=a), nv=12)
        dcl.append(r.m._flap_unit[1])
    d = -np.diff(dcl)
    assert (d > 0).all() and d[0] == pytest.approx(d[1], rel=0.25) and d[2] > 10 * d[0]


def test_calcolo_senza_parti_mobili_ferme():
    """Flap dalla mezzeria e alettoni fino in punta: si muove tutta l'ala, come nel calcolo a tutta apertura."""
    m = analizza(aliante(flap_da=0.0, flap_a=55.0, alettone_a=100.0), nv=12).m
    assert m.parte_flap == pytest.approx(np.ones(len(m.parte_flap)))
    m = analizza(aliante(flap_da=5.0, flap_a=40.0), nv=12).m
    s = m.R.strisce["ds"][m.s_ala]
    assert (m.parte_flap * s).sum() / s.sum() == pytest.approx(0.35 + 0.43, abs=0.01)


def test_servi():
    flap = lambda r: next((s for s in calcola_servi(r) if s.nome == "Flap"), None)
    a, b = analizza(aliante(flap_da=5.0)), analizza(aliante(flap_da=5.0, flap_a=30.0))
    assert flap(b).area < 0.65 * flap(a).area and flap(b).momento < flap(a).momento
    assert flap(analizza(aliante(flap_da=55.0))) is None

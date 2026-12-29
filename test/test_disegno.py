"""Ala disegnata con linee e curve."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo import disegno as D
from planedesigner.calcolo.pianta import aggiorna, espandi, geometria, scrivi_pc2, leggi_pc2
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import Progetto, esempio


def test_linee_dritte_e_curve_nei_nodi():
    N = [[0, 0, "angolo", "linea"], [10, 5, "angolo", "curva"], [20, 6, "liscio", "curva"], [30, 0, "liscio", "linea"], [40, 0, "angolo", "linea"]]
    assert D.valuta(N, 5) == pytest.approx(2.5)
    assert D.valuta(N, 35) == pytest.approx(0, abs=1e-9)
    assert D.valuta(N, [0, 10, 20, 30, 40]) == pytest.approx([0, 5, 6, 0, 0], abs=1e-6)
    assert (np.diff(D.spezzata(N)[:, 0]) >= 0).all()


def test_naso_tondo():
    """Con l'estremità liscia il naso è verticale, con lo spigolo è a punta."""
    N = [[0, 0, "liscio", "curva"], [0.3, 0.5, "liscio", "curva"], [1, 0.1, "liscio", "curva"]]
    a, b = D.valuta(N, 0.003, (True, False)), D.valuta(N, 0.003, (False, False))
    assert a > 5 * b


@pytest.mark.parametrize("cat", ["Aliante da termica", "Aliante veloce / pendio", "Delta"])
def test_ala_disegnata_uguale_a_quella_di_partenza(cat):
    p = esempio(cat)
    r = analizza(p)
    q = p.copia()
    b2 = p.sezioni[-1].y
    N = D.disegna_da_sezioni(p)
    k = p.pianta_corda if p.pianta == "Curva" else p.sezioni[0].corda
    D.applica_ala(q, *[[[v[0] * b2, v[1] * k, v[2], v[3]] for v in N[c]] for c in ("ba", "bu")])
    aggiorna(q)
    s = analizza(q)
    assert s.m.w.S == pytest.approx(r.m.w.S, rel=0.01)
    assert s.m.w.b == pytest.approx(r.m.w.b, rel=1e-3)
    assert s.LD_max == pytest.approx(r.LD_max, rel=0.02)
    q2 = Progetto.da_dict(q.copia().a_dict())
    assert geometria(q2, [0, b2 / 2])[0] == pytest.approx(geometria(q, [0, b2 / 2])[0])


def test_spigoli_restano_sezioni_e_punta_mai_nulla(tmp_path):
    p = esempio("Aliante da termica")
    ba = [[0, 0, "angolo", "linea"], [430, 10, "angolo", "curva"], [1100, 120, "liscio", "curva"]]
    bu = [[0, 230, "angolo", "linea"], [430, 230, "angolo", "curva"], [1100, 120, "liscio", "curva"]]
    D.applica_ala(p, ba, bu)
    aggiorna(p)
    assert p.apertura == pytest.approx(2200)
    assert not p.verifica()
    e = espandi(p)
    assert min(abs(s.y - 430) for s in e.sezioni) < 0.1
    assert min(s.corda for s in e.sezioni) >= 0.05 * 230 - 1e-6
    r = analizza(p)
    assert 10 < r.LD_max < 40
    scrivi_pc2(tmp_path / "a.pc2", p)
    q, _ = leggi_pc2(tmp_path / "a.pc2", p)
    assert not D.ala_disegnata(q)
    S = lambda v: sum((b.y - a.y) * (a.corda + b.corda) / 2 for a, b in zip(v, v[1:]))
    assert S(q.sezioni) == pytest.approx(S(e.sezioni), rel=0.02)


def test_ottimizza_ala_disegnata():
    from planedesigner.calcolo.ottimizza import ottimizza_ala
    p = esempio("Aliante da termica")
    N, b2, k = D.disegna_da_sezioni(p), p.sezioni[-1].y, p.sezioni[0].corda
    D.applica_ala(p, *[[[v[0] * b2, v[1] * k, v[2], v[3]] for v in N[c]] for c in ("ba", "bu")])
    aggiorna(p)
    o = ottimizza_ala(p, "Massima efficienza", valutazioni=24)
    assert D.ala_disegnata(o.progetto)
    assert o.dopo.LD_max >= o.prima.LD_max * 0.999

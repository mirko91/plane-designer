"""Struttura e aeroelasticità contro soluzioni note."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo.esporta import geometria_longherone, gioco_baionetta
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import CATEGORIE, esempio
from planedesigner.calcolo.struttura import _freccia, _sezioni, aeroelastica, analizza_struttura, carichi, dimensiona, longherone
from types import SimpleNamespace as NS


def goland(**k):
    c = lambda v: (lambda y: v)
    d = dict(L=6.096, EI=c(9.77e6), GJ=c(0.987e6), m=c(35.71), Icg=c(8.64 - 35.71 * (0.1 * 1.8288) ** 2), corda=c(1.8288), asse=0.33, cg=0.43, rho=1.225)
    d.update(k)
    return aeroelastica(Vmax=300, **d)


def test_ala_di_goland():
    """Riferimento classico: flutter a circa 137 m/s e 70 rad/s, divergenza a circa 253 m/s."""
    a = goland()
    assert a.Vf == pytest.approx(137, rel=0.03)
    assert a.wf == pytest.approx(70.5, rel=0.04)
    assert a.Vd == pytest.approx(253, rel=0.02)


def test_baricentro_avanzato_allontana_il_flutter():
    assert goland(cg=0.34).Vf > 1.3 * goland().Vf


def test_frequenze_trave():
    a = goland(asse=0.4, cg=0.4)
    f1 = 1.8751**2 / (2 * np.pi) * np.sqrt(9.77e6 / (35.71 * 6.096**4))
    assert a.freq[0] == pytest.approx(f1, rel=0.01)


def test_freccia_mensola():
    y = np.linspace(0, 1, 201)
    f = _freccia(NS(y=y), 10 * (1 - y), np.full(201, 50.0))              # forza 10 N in punta: P L³ / 3 E I
    assert f[-1] == pytest.approx(10 / 150, rel=1e-3)


@pytest.mark.parametrize("cat", CATEGORIE)
def test_equilibrio_e_dimensionamento(cat):
    p = esempio(cat)
    r = analizza(p)
    s = _sezioni(r)
    q, T, M = carichi(r, s)
    ala = 0.7 * min(p.densita_ala * r.m.w.S * 100, 0.8 * p.massa) / 1000 * 9.80665
    assert T[0] == pytest.approx(p.n_max * (r.m.W - ala) / 2, rel=1e-3)    # taglio alla radice = metà del carico non portato dall'ala
    for k, v in dimensiona(r).items():
        setattr(r.m.p, k, v)
    st = analizza_struttura(r)
    print(cat, st.long.margine[st.long.k].min(), st.bai.margine, st.freccia[-1], st.ae.Vd, st.ae.Vf, st.V)
    assert st.long.margine[st.long.k].min() >= 0.999 and st.bai.margine >= 0.999


def test_ingombro_della_baionetta():
    """L'anteprima dice se la baionetta entra tra le solette o nel tubo, e il tubo si ferma dove il profilo è troppo sottile."""
    r = analizza(esempio("Aliante da termica"))
    p = r.m.p
    p.bai_y, p.bai_l, p.bai_d = 0.0, 1.0, 8.0
    G = geometria_longherone(r)
    alla_radice = (G.su[0] - G.giu[0]) / 2 - p.long_sp_r - 4
    assert gioco_baionetta(r, G) == pytest.approx(alla_radice, abs=0.05)
    p.bai_l = 120.0
    G = geometria_longherone(r)
    assert G.bai[0][1] == 0 and G.bai[1][1] == 120 and gioco_baionetta(r, G) < alla_radice
    p.bai_d = 16.0
    assert gioco_baionetta(r, G) < 0
    p.long_tipo, p.tubo_d, p.tubo_di, p.bai_d = "Tubo", 10.0, 8.0, 7.0
    G = geometria_longherone(r)
    assert gioco_baionetta(r, G) == pytest.approx(0.5)
    fine = G.tubi[-1][2][1]
    assert fine < G.y[-1] and np.interp(fine, G.y, G.su - G.giu) >= 10

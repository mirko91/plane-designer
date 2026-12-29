"""Verifiche contro soluzioni note. Esegui con: python -m pytest test"""
import sys
from collections import Counter
from pathlib import Path

import aerosandbox as asb
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo import coda as K
from planedesigner.calcolo import esporta as X
from planedesigner.calcolo.ottimizza import ottimizza_profilo, punti_da_analisi
from planedesigner.calcolo.prestazioni import Modello, analizza, geometria_ala
from planedesigner.calcolo.profili import carica, leggi_dat, scrivi_dat
from planedesigner.calcolo.progetto import CATEGORIE, Progetto, Sezione, esempio
from planedesigner.calcolo.vlm import Reticolo


def test_esempio_747_del_pdf():
    """Dia 13-14: Vht = 0.7387, (hn - hnw) = 0.3085, punto neutro a 35.18 m dal naso."""
    ala, coda = K.Trapezio(2 * 31.71, 14.36, 0.253 * 14.36), K.Trapezio(2 * 11.14, 9.623, 0.262 * 9.623)
    assert ala.S == pytest.approx(570.5, rel=1e-3) and ala.cma == pytest.approx(10.06, rel=1e-3)
    V = coda.S / ala.S * 31.33 / ala.cma
    assert V == pytest.approx(0.7387, rel=2e-3)
    a = lambda AR: 2 * np.pi / (1 + 2 / AR)                         # pendenza semplificata usata nell'esempio
    d = K.punto_neutro(V, coda.S / ala.S, a(ala.AR), a(coda.AR), ala.AR, eta_t=1.0) - 0.25
    assert d == pytest.approx(0.3085, abs=5e-4)
    assert 29.56 + ala.cma * (0.25 + d) == pytest.approx(35.18, abs=0.02)


def test_dimensionamento_inverso():
    Sh, Sv = K.aree(0.5, 0.02, 0.4, 0.2, 2.0, 0.8)
    assert 0.8 * Sh / (0.2 * 0.4) == pytest.approx(0.5) and 0.8 * Sv / (2 * 0.4) == pytest.approx(0.02)
    S, d = K.coda_a_v(0.05, 0.05)
    assert d == pytest.approx(45) and S * np.cos(np.pi / 4) ** 2 == pytest.approx(0.05)


def test_ala_ellittica():
    AR = 10
    b = AR * np.pi / 4
    y = np.sin(np.linspace(-np.pi / 2, np.pi / 2, 81)) * b / 2
    c = np.sqrt(np.clip(1 - (2 * y / b) ** 2, 4e-4, 1))
    R = Reticolo()
    R.aggiungi(-c / 4, y, 0 * y, c, lambda *a: 0.0, 3)
    S = float(np.sum((c[1:] + c[:-1]) / 2 * np.diff(y)))
    R.risolvi(S, 1, b, 0)
    assert R.CL[1] ** 2 / (np.pi * b * b / S * R.Dq[1, 1]) == pytest.approx(1, abs=0.02)


def test_confronto_con_aerosandbox():
    """Ala + stabilizzatore (senza fusoliera) contro il VLM di AeroSandbox: pendenza e punto neutro."""
    p = esempio()
    p.coda_tipo = "A T"                                            # coda fuori dalla scia, confronto pulito
    m = Modello(p, n=20)
    w, t = m.w, m.t
    A = asb.Airfoil("naca0008")
    ali = asb.Wing(symmetric=True, xsecs=[asb.WingXSec([p.x_ala / 1000 + x, y, p.z_ala / 1000 + z], c, 0, A) for x, y, z, c in zip(w.x, w.y, w.z, w.c)])
    piano = asb.Wing(symmetric=True, xsecs=[asb.WingXSec([t.x_ca - c / 4, y, t.v.b], c, 0, A) for y, c in ((0, t.h.cr), (t.h.b / 2, t.h.ct))])
    aereo = asb.Airplane(wings=[ali, piano], s_ref=w.S, c_ref=w.cma, b_ref=w.b, xyz_ref=[p.x_ala / 1000 + w.xca, 0, 0])
    r = [asb.VortexLatticeMethod(aereo, asb.OperatingPoint(velocity=10, alpha=a), spanwise_resolution=12, chordwise_resolution=5).run() for a in (-1, 1)]
    cla = (r[1]["CL"] - r[0]["CL"]) / np.radians(2)
    cma = (r[1]["Cm"] - r[0]["Cm"]) / np.radians(2)
    assert m.R.CL[1] == pytest.approx(cla, rel=0.02)
    assert 0.25 - m.R.Cm[1] / m.R.CL[1] == pytest.approx(0.25 - cma / cla, abs=0.03)


@pytest.mark.parametrize("cat", ["Tuttala", "Canard"])
def test_punto_neutro_senza_coda_e_canard(cat):
    """Ala a freccia da sola e ala + canard contro il VLM di AeroSandbox (derive e fusoliera escluse)."""
    p = esempio(cat)
    m = Modello(p, n=20)
    w, t = m.w, m.t
    A = asb.Airfoil("naca0008")
    sup = [asb.Wing(symmetric=True, xsecs=[asb.WingXSec([p.x_ala / 1000 + x, y, p.z_ala / 1000 + z], c, 0, A) for x, y, z, c in zip(w.x, w.y, w.z, w.c)])]
    if t.h:
        f = t.sup[0]
        sup.append(asb.Wing(symmetric=True, xsecs=[asb.WingXSec([t.x_ca - c / 4, y, f.z], c, 0, A) for y, c in ((0, t.h.cr), (t.h.b / 2, t.h.ct))]))
    aereo = asb.Airplane(wings=sup, s_ref=w.S, c_ref=w.cma, b_ref=w.b, xyz_ref=[p.x_ala / 1000 + w.xca, 0, 0])
    r = [asb.VortexLatticeMethod(aereo, asb.OperatingPoint(velocity=10, alpha=a), spanwise_resolution=14, chordwise_resolution=5).run() for a in (-1, 1)]
    hn = 0.25 - (r[1]["Cm"] - r[0]["Cm"]) / (r[1]["CL"] - r[0]["CL"])
    assert 0.25 - m.R.Cm[1] / m.R.CL[1] == pytest.approx(hn, abs=0.03)


@pytest.mark.parametrize("cat", CATEGORIE)
def test_equilibrio(cat):
    r = analizza(esempio(cat))
    f = r.fasi["crociera"]
    assert np.allclose(f.CD * f.V * 0 + f.CL * 0.5 * r.m.rho * f.V**2 * r.m.w.S, r.m.W)
    peso = (r.m.R.strisce["corda"] * r.m.R.strisce["ds"])[r.m.s_ala]
    assert 5 < r.LD_max < 40 and r.Vs <= r.V_min <= r.V_eff and peso.sum() == pytest.approx(r.m.w.S, rel=0.03)


def test_flap_positivo_alza_portanza():
    a = carica("mh32")
    al = np.arange(-4, 14, 0.5)
    b, f = a.polare(al, 2e5), a.polare(al, 2e5, flap=5)
    assert f["cl"].max() > b["cl"].max() + 0.05 and f["cm"][8] < b["cm"][8]


def test_profilo_ottimizzato_rispetta_i_vincoli():
    r = analizza(esempio())
    base = r.m.profili[0]
    o = ottimizza_profilo(base, punti_da_analisi(r), cm_min=-0.07)
    assert o.fattibile and o.guadagno > 0 and o.cm >= -0.0705 and o.profilo.spessore >= base.spessore - 5e-4
    s = ottimizza_profilo(carica("naca0012"), punti_da_analisi(analizza(esempio("Acrobatico"))), simmetrico=True)
    assert abs(s.profilo.curvatura) < 2e-4 and s.guadagno >= -1e-3


@pytest.mark.parametrize("nome,cat", [("ag37", "Aliante da termica"), ("clarky", "Trainer / divertimento"), ("mh30", "Aliante veloce / pendio")])
def test_profilo_ottimizzato_di_forma_normale(nome, cat):
    """In punta il cl è basso e senza vincoli uscivano dorsi ondulati e nasi appuntiti."""
    base, x = carica(nome), np.linspace(0.02, 0.96, 95)
    o = ottimizza_profilo(base, punti_da_analisi(analizza(esempio(cat)), 0.95))
    C = o.profilo.coordinate
    m = C[:, 0].argmin()
    su, giu = np.interp(x, C[:m + 1][::-1, 0], C[:m + 1][::-1, 1]), np.interp(x, C[m:, 0], C[m:, 1])
    assert o.fattibile and o.guadagno > 0
    assert (np.diff(su, 2) / 1e-4).max() < 0.1                        # nessuna gobba sul dorso
    sp = su - giu
    k = sp.argmax()
    assert (np.diff(sp[:k + 1]) > -2e-5).all() and (np.diff(sp[k:]) < 2e-5).all() and 0.2 < x[k] < 0.45
    assert -giu[3] > 0.22 * sp[3]                                     # naso pieno anche sotto


def test_file(tmp_path):
    p = esempio("Aliante veloce / pendio")
    p.salva(tmp_path / "a.json")
    assert Progetto.apri(tmp_path / "a.json") == p
    c = carica("mh32")
    scrivi_dat(tmp_path / "m.dat", "MH 32", c.coordinate)
    n, q = leggi_dat(tmp_path / "m.dat")
    assert n == "MH 32" and np.allclose(q, c.coordinate, atol=1e-5)
    r = analizza(p)
    X.esporta_dxf_centine(r, tmp_path / "c.dxf")
    X.esporta_dxf_pianta(r, tmp_path / "p.dxf")
    X.esporta_csv(r, tmp_path / "p.csv")


@pytest.mark.parametrize("cat", CATEGORIE)
def test_stl_chiusi(cat):
    for nome, an in X.anelli_modello(analizza(esempio(cat))).items():
        e = Counter()
        for t in X.solido(an).round(5):
            for i in range(3):
                e[(tuple(t[i]), tuple(t[(i + 1) % 3]))] += 1
        assert all(e[(b, a)] == n for (a, b), n in list(e.items())), nome


def test_dati_sbagliati():
    p = esempio()
    p.sezioni[2].y = 100
    with pytest.raises(ValueError):
        analizza(p)

"""Bordo d'uscita di spessore costante in mm lungo l'apertura, per ala e piani di coda."""
import numpy as np
import pytest

from planedesigner.calcolo import esporta as X
from planedesigner.calcolo.foamcut import progetto_foamcut
from planedesigner.calcolo.pianta import aggiorna
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.profili import Profilo, bordo_relativo, carica, con_bordo
from planedesigner.calcolo.progetto import CATEGORIE, Progetto, esempio
from planedesigner.calcolo.serie import ottimizza_profili


def con(cat="Aliante da termica", ala=1.0, coda=0.7, **k):
    p = esempio(cat)
    p.bordo_ala, p.bordo_coda = ala, coda
    for a, v in k.items():
        setattr(p, a, v)
    return p


def spessori(an):
    A = np.array(an)
    return np.linalg.norm(A[:, 0] - A[:, -1], axis=1)


@pytest.mark.parametrize("cat", CATEGORIE)
def test_costante_lungo_l_apertura(cat):
    r = analizza(con(cat))
    parti = X.anelli_modello(r)
    for nome, an in parti.items():
        T = 1.0 if nome.startswith("ala") else 0.7
        c = np.array([np.ptp(a[:, 0]) for a in np.array(an)])
        prof = r.m.profili[0] if nome.startswith("ala") else r.m.coda_base
        larghe = c > 1.3 * T / prof.spessore                           # nelle punte tonde la corda può essere di pochi mm
        assert larghe.sum() >= 2
        obliquo = 1 / np.cos(np.radians(r.m.p.sezioni[0].diedro)) if nome.startswith("ala") else 1.0     # la radice è tagliata in verticale: con molto diedro si vede
        s = spessori(an)[larghe]
        assert s[1:-1] == pytest.approx(T, abs=2e-3) and T - 2e-3 < min(s[0], s[-1]) and max(s[0], s[-1]) < T * obliquo + 2e-3, nome
        assert spessori(an).max() < T * obliquo + 2e-3


def test_pianta_a_curva_con_profili_diversi():
    p = con("Aliante veloce / pendio", pianta="Curva", pianta_h="Ellittica", pianta_v="Ellittica")
    p.sezioni[-1].profilo = "ag35"
    aggiorna(p)
    r = analizza(p)
    s = X.stazioni(r, 36)[0]
    larghe = np.array([q.corda for q in s]) > 20
    assert spessori(X.anelli_modello(r)["ala destra"])[larghe] == pytest.approx(1.0, abs=2e-3)


def test_zero_lascia_tutto_com_e():
    p = esempio()
    q = carica(p.sezioni[0].profilo)
    assert p.bordo_ala == p.bordo_coda == 0 and con_bordo(q, 0.0, 200) is q
    d = p.a_dict()
    d.pop("bordo_ala"), d.pop("bordo_coda")                             # progetto salvato con una versione precedente
    assert Progetto.da_dict(d).bordo_ala == 0
    assert Progetto.da_dict(con().a_dict()).bordo_coda == 0.7


@pytest.mark.parametrize("nome", ["ag35", "mh32", "naca0008", "naca2415"])
def test_contorno(nome):
    """Davanti il profilo non cambia, la linea media resta e non nascono punti più sottili del bordo."""
    a = carica(nome)
    for te in (0.002, 0.01, 0.03):
        b = con_bordo(a, te, 1.0)
        c = b.coordinate
        assert c[0, 1] - c[-1, 1] == pytest.approx(te, abs=1e-9)
        davanti = c[:, 0] < 0.1
        assert abs(c - a.coordinate)[davanti].max() < 0.025 * te + 1e-4
        x = np.linspace(0.05, 0.99, 60)
        assert b.linea_media(x) == pytest.approx(a.linea_media(x))
        i = int(c[:, 0].argmin())
        t = np.interp(x, c[:i + 1][::-1, 0], c[:i + 1][::-1, 1]) - np.interp(x, c[i:, 0], c[i:, 1])
        assert t.min() > 0.75 * min(te, 0.01)


@pytest.mark.parametrize("te", [0.0035, 0.0075, 0.014])
def test_polari_interpolate(te):
    """Resistenza e portanza massima interpolate tra due spessori valgono come quelle calcolate sul contorno esatto."""
    q = con_bordo(carica("mh32"), te, 1.0)
    esatto = Profilo("x", q.coordinate)
    cl, Re = np.array([0.0, 0.2, 0.5, 0.8]), np.array([3e5, 3e5, 1.5e5, 1e5])
    assert q.cd_da_cl(cl, Re) == pytest.approx(esatto.cd_da_cl(cl, Re), rel=0.02)
    assert q.cl_limiti(Re)[1] == pytest.approx(esatto.cl_limiti(Re)[1], abs=0.02)


def test_il_calcolo_ne_tiene_conto():
    V = 20.0
    D = lambda p: (lambda r: float(np.interp(V, r.inviluppo.V, r.inviluppo.CD)))(analizza(p))
    ala = [D(con(ala=t, coda=0)) for t in (0.3, 1.0, 2.0, 3.0)]
    assert np.all(np.diff(ala) > 0)
    assert D(con(ala=0, coda=2.0)) > D(con(ala=0, coda=0.3))
    assert any("Bordo d'uscita dell'ala" in a for a in analizza(con(ala=4.0)).avvisi)
    assert not any("Bordo d'uscita" in a for a in analizza(con(ala=0.5, coda=0.5)).avvisi)


def test_dove_la_corda_e_minuscola_non_supera_il_profilo():
    q = carica("naca0008")
    assert bordo_relativo(q, 1.0, 5.0) == pytest.approx(0.9 * q.spessore)
    assert bordo_relativo(q, 1.0, 100.0) == pytest.approx(0.01)


def test_foamcut():
    p = con(rivestimento=0.0)
    p.sezioni[-1].profilo = "mh32"                                      # profili diversi: si interpola in mm
    r = analizza(p)
    s, prof, _ = X.stazioni(r, 80)
    P, c = X.centina(s, prof, 0.6 * s[-1].y)
    assert P[0, 1] - P[-1, 1] == pytest.approx(1.0, abs=1e-3)
    for ala, T in zip(progetto_foamcut(r)["wings"], (1.0, 0.7, 0.7)):
        for q in (ala["root"], *ala["segments"]):
            pts = q["profile"]["pts"]
            assert (pts[0][1] - pts[-1][1]) * q["chord"] == pytest.approx(T, abs=2e-3)


def test_step_bordo_costante():
    """Il CAD riceve lo spessore scelto anche se è più sottile del minimo della finestra di esportazione."""
    pytest.importorskip("OCP")
    from OCP.Bnd import Bnd_Box
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from planedesigner.calcolo.step import LATI, parti
    p = con(ala=0.3, coda=0.8)
    for s in p.sezioni:
        s.diedro = s.svergolo = 0.0
    r = analizza(p)
    forma = {n: s for n, s, _ in parti(r, lati=LATI[1])}["ala destra"]
    for f in (0.1, 0.5, 0.9):
        y = f * p.sezioni[-1].y
        x = p.x_ala + float(np.interp(y, [s.y for s in p.sezioni], [s.x_ba + s.corda for s in p.sezioni]))
        fetta = BRepAlgoAPI_Common(forma, BRepPrimAPI_MakeBox(gp_Pnt(x - 0.05, y, -200), gp_Pnt(x + 5, y + 0.1, 200)).Shape()).Shape()
        b = Bnd_Box()
        BRepBndLib.AddOptimal_s(fetta, b, False, False)
        assert b.CornerMax().Z() - b.CornerMin().Z() == pytest.approx(0.3, abs=0.03)


def test_ottimizzatore_rispetta_il_bordo():
    p = con(ala=1.0)
    o = ottimizza_profili(p)
    assert o.dopo.LD_max > o.prima.LD_max - 0.05
    assert spessori(X.anelli_modello(o.dopo)["ala destra"]) == pytest.approx(1.0, abs=2e-3)


def test_campi_nel_pannello():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from planedesigner.interfaccia.moduli import Pannello
    w, p = Pannello(), esempio()
    w.mostra(p)
    assert w.campi["bordo_ala"].text() == "come il profilo"
    w.campi["bordo_ala"].setValue(0.8)
    w.campi["bordo_coda"].setValue(0.6)
    assert (p.bordo_ala, p.bordo_coda) == (0.8, 0.6) and w.campi["bordo_ala"].text() == "0,80 mm"
    assert app is not None

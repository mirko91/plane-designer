"""Flap interni dei modelli senza coda: verso del momento, confronto con AeroSandbox e butterfly provato in volo."""
import functools

import numpy as np
import pytest

from planedesigner.calcolo import flap_interni as F
from planedesigner.calcolo.esporta import maglie_modello
from planedesigner.calcolo.prestazioni import analizza, tratti_mobili, tratto_flap
from planedesigner.calcolo.progetto import Progetto, esempio
from planedesigner.calcolo.simulatore import DT, Aria, Volo
from planedesigner.calcolo.volo import Aereo


@functools.lru_cache(None)
def studio(c):
    r = analizza(esempio(c))
    return r, F.studia(r)


def test_spenti_non_cambia_niente():
    p = esempio("Tuttala")
    assert not p.flap_interni and tratto_flap(p) is None and len(tratti_mobili(p)) == 1
    d = p.a_dict()
    d.pop("flap_interni")
    assert not Progetto.da_dict(d).flap_interni
    a = Aereo(analizza(p))
    assert a.fasi() == {"crociera": 0.0} and np.array_equal(a.deflessioni(flap=0.2), a.deflessioni())


def test_freccia_ha_una_lunghezza_neutra_la_dritta_no():
    _, s = studio("Tuttala")
    assert 0.27 < s.neutra < 0.38
    assert F.momento(s, 0.18) > 0 > F.momento(s, 0.6)
    _, d = studio("Tuttala dritta")
    assert d.neutra is None and all(c.dCm[1:].max() < 0 for c in d.curve)


@pytest.mark.parametrize("c, tolleranza", [("Tuttala", 0.003), ("Tuttala dritta", 0.003)])
def test_momento_come_aerosandbox(c, tolleranza):
    """Senza attrito e senza fusoliera il ΔCm a portanza uguale di 10° di flap è quello di un altro reticolo."""
    import aerosandbox as asb
    r, _ = studio(c)
    a = F.prepara(r)
    a.T_resa, a.m.cm_fus, a.m.vol_fus, p = np.ones_like(a.T_resa), 0.0, 0, a.p
    y, C, X, T = np.array([(q.y, q.corda, q.x_ba, q.svergolo) for q in p.sezioni], float).T
    L, da, prof = y[-1], p.flap_da / 100, asb.Airfoil("naca0010")

    def altro(k, g, alfa):
        q = sorted({0, da * L, k * L, L, *y, *np.linspace(0, L, 9)})
        w = asb.Wing(symmetric=True, xsecs=[asb.WingXSec(
            xyz_le=[np.interp(v, y, X) / 1000, v / 1000, 0], chord=np.interp(v, y, C) / 1000, twist=np.interp(v, y, T), airfoil=prof,
            control_surfaces=[asb.ControlSurface(name="f", symmetric=True, deflection=g if da * L - 1e-6 <= v < k * L - 1e-6 else 0, hinge_point=float(np.mean(a.m.cern)))]) for v in q])
        aereo = asb.Airplane(wings=[w], xyz_ref=[a.cg[0] - p.x_ala / 1000, 0, 0], s_ref=a.S, c_ref=a.c, b_ref=a.b)
        o = asb.VortexLatticeMethod(aereo, asb.OperatingPoint(velocity=10, alpha=alfa), spanwise_resolution=3, chordwise_resolution=6).run()
        return float(o["CL"]), float(o["Cm"])

    def nostro(k, g, alfa):
        st = F._stato(a, 10, alfa, F.copertura(a, da, k) * np.radians(g))
        return st.CL, st.Cm
    for k in (0.2, 0.4):
        dm = []
        for f in (altro, nostro):
            (l0, m0), (l1, m1), (l2, m2) = f(k, 0, 2), f(k, 0, 4), f(k, 3, 2)
            dm.append((m2 - m0 - (m1 - m0) / (l1 - l0) * (l2 - l0)) * 10 / 3)
        assert dm[1] == pytest.approx(dm[0], abs=tolleranza)


def test_flap_corti_per_la_tuttala_dritta():
    """Dietro al baricentro senza braccio: con flap lunghi gli elevoni non bastano, con flap corti sì."""
    _, s = studio("Tuttala dritta")
    assert s.consiglio.fino <= 0.35 and s.butterfly.scelto.elevoni < -5
    assert next(q for q in s.prove if q.fino == 0.55).b.scelto is None


def _vola(a, su, secondi=22):
    v = Volo(a, Aria(turbolenza=0))
    v.pilotaggio = "Diretto"
    v.miscele = {**v.miscele, "farf_al": su}
    v.lancia()
    v.pos[2] = 200
    V = []
    for i in range(int(secondi / DT)):
        v.comandi["freni"] = 1.0 if i * DT > 3 else 0.0
        v.passo(DT)
        if i * DT > secondi - 7:
            V.append((np.linalg.norm(v.vel), v.vel[2]))
    V, w = np.mean(V, 0)
    assert v.con_farfalla
    return V, -V / w


@pytest.mark.parametrize("c", ["Tuttala", "Tuttala dritta"])
def test_butterfly_proposto_in_volo(c):
    """Con i settaggi proposti il modello scende alla velocità e con la planata calcolate; mezzo grado di elevoni si sente."""
    r, s = studio(c)
    p = r.p0.copia()
    for k, v in F.campi(s).items():
        setattr(p, k, v)
    a, o = Aereo(analizza(p)), s.butterfly
    su = p.miscele["farf_al"]
    V, planata = _vola(a, su)
    assert V == pytest.approx(o.V, rel=0.05) and planata == pytest.approx(o.scelto.planata, rel=0.15)
    assert -1.0 < _vola(a, su + 0.5)[0] - V < -0.1


def test_elevoni_e_flap_hanno_il_loro_nome():
    p = esempio("Tuttala")
    p.flap_interni = True
    r = analizza(p)
    assert {"flap", "elevoni"} <= {str(k) for m in maglie_modello(r) for k in np.unique(m.mobile)}

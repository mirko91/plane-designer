"""Semiali e coda distanziate dalla larghezza della fusoliera, e avanzamento dei calcoli lunghi."""
import numpy as np
import pytest

from planedesigner.calcolo import esporta as X
from planedesigner.calcolo import step, struttura
from planedesigner.calcolo.galleria import scansione
from planedesigner.calcolo.ottimizza import Interrotto
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import esempio
from planedesigner.calcolo.superfici import gusci
from planedesigner.calcolo.volo import Aereo

MODELLI = ("Aliante veloce / pendio", "Trainer / divertimento", "Tuttala")


def _con(cat, ala=0.0, coda=0.0, **k):
    p = esempio(cat)
    p.fus_larg_ala, p.fus_larg_deriva = ala, coda
    for a, v in k.items():
        setattr(p, a, v)
    return analizza(p)


@pytest.mark.parametrize("cat", MODELLI)
def test_semiali_spostate_uguali(cat):
    """Ogni semiala resta identica e si sposta di metà larghezza."""
    r0, r = _con(cat), _con(cat, 50)
    A0, A = X.anelli_modello(r0), X.anelli_modello(r)
    for lato, sg in (("ala destra", 1), ("ala sinistra", -1)):
        assert np.allclose(np.array(A[lato]) - np.array(A0[lato]), [0, sg * 25, 0], atol=1e-9)
    assert r.m.w.b == pytest.approx(r0.m.w.b + 0.05)
    assert r.m.w.S == pytest.approx(r0.m.w.S + 0.05 * r0.m.w.c[0]) and r.m.w.S_ali == pytest.approx(r0.m.w.S)


@pytest.mark.parametrize("tipo, attesa", [("A V", 10), ("Convenzionale", 10), ("A T", 0)])
def test_coda_distanziata(tipo, attesa):
    P = X.posti_modello(_con("Aliante veloce / pendio", 0, 20, coda_tipo=tipo))
    nome = "coda a v" if tipo == "A V" else "stabilizzatore"
    for lato, sg in (("destro", 1), ("sinistro", -1)):
        assert sg * P[f"{nome} {lato}"][0].y == pytest.approx(attesa, abs=0.5)


@pytest.mark.parametrize("cat", MODELLI)
def test_calcolo_continuo(cat):
    """Il punto neutro e l'efficienza cambiano poco a poco, senza salti da una larghezza all'altra."""
    R = [_con(cat, d) for d in (20, 30, 40, 50, 60)]
    assert np.abs(np.diff([r.m.hn for r in R])).max() < 0.01
    assert np.abs(np.diff([r.LD_max for r in R])).max() < 0.25


def test_flap_fuori_dalla_fusoliera():
    m = _con("Aliante veloce / pendio", 60, flap_da=0.0).m
    k = np.argmin(np.where(m.eta > 0, m.eta, 9))
    y0, y1 = m.bordi[0][k], m.bordi[1][k]
    assert y0 < 0 < y1 and m.parte_flap[k] == pytest.approx(y1 / (y1 - y0)) and m.fuori[k] == pytest.approx(y1 / (y1 - y0))


def test_step_distanziato():
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    r = _con("Aliante veloce / pendio", 50)
    assert not next(g for g in gusci(r) if g.ala).unibile
    lati = {}
    for nome, s, _ in step.parti(r, coda=False, struttura=True):
        b = Bnd_Box()
        BRepBndLib.AddOptimal_s(s, b, False, False)
        lati[nome] = b.CornerMin().Y(), b.CornerMax().Y()
    assert lati["ala destra"][0] == pytest.approx(25, abs=0.01) and lati["ala sinistra"][1] == pytest.approx(-25, abs=0.01)
    assert lati["soletta superiore destro"][0] == pytest.approx(25, abs=0.01)
    assert abs(lati["baionetta destra"][0]) < 1 and lati["baionetta destra"][1] == pytest.approx(25 + r.m.p.bai_l, abs=1)


def test_struttura_della_semiala():
    """Le sezioni della struttura restano quelle della semiala: cambia di poco solo il carico."""
    a, b = (struttura.analizza_struttura(_con("Trainer / divertimento", d)) for d in (0, 50))
    assert b.long.margine[0] == pytest.approx(a.long.margine[0], rel=0.05)


# ------------------------------------------------------------ avanzamento
def _segue(f):
    passi = []
    f(lambda q, t="": passi.append((q, t)))
    q = np.array([v for v, _ in passi])
    assert len(q) > 3 and q.min() >= 0 and q.max() <= 1 and (np.diff(q) >= -1e-9).all() and all(t for _, t in passi)
    return q


def test_avanzamento_dei_calcoli(tmp_path):
    r = analizza(esempio("Trainer / divertimento"))
    _segue(lambda av: analizza(esempio("Aliante veloce / pendio"), avanza=av))
    _segue(lambda av: Aereo(r, av))
    _segue(lambda av: scansione(Aereo(r), avanza=av))
    for mobili in step.MOBILI:
        assert _segue(lambda av: step.esporta_step(r, tmp_path / "a.step", avanza=av, mobili=mobili, fusoliera=True, struttura=True)).max() > 0.9


def test_step_interrotto_non_scrive(tmp_path):
    def av(q, t=""):
        if q > 0.9:
            raise Interrotto()
    with pytest.raises(Interrotto):
        step.esporta_step(analizza(esempio("Trainer / divertimento")), tmp_path / "a.step", avanza=av)
    assert not (tmp_path / "a.step").exists()

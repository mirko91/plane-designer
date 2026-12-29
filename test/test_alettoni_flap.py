"""Scelta se nelle fasi di volo gli alettoni si muovono con i flap o se si muovono solo i flap."""
import numpy as np
import pytest

from planedesigner.calcolo import simulatore as S
from planedesigner.calcolo.consiglia import crea
from planedesigner.calcolo.prestazioni import analizza, tratti_fasi, tratto_alettoni, tratto_flap
from planedesigner.calcolo.progetto import Progetto, esempio
from planedesigner.calcolo.servi import smusso
from planedesigner.calcolo.stabilita import assetto
from planedesigner.calcolo.volo import Aereo


def _p(c, insieme, **k):
    p = esempio(c)
    p.alettoni_flap = insieme
    p.__dict__.update(k)
    return p


def _mossi(a, d):
    """(angolo dei flap, angolo degli alettoni) della semiala destra [gradi]."""
    ids = a.m.s_ala[a.m.eta > 0]
    return tuple(np.degrees(d[a.strisce_di(ids, n)]) for n in ("flap", "alettoni"))


@pytest.mark.parametrize("c", ["Aliante da termica", "Warbird"])
def test_solo_i_flap(c):
    p, q = _p(c, True), _p(c, False)
    assert tratti_fasi(p) == [tratto_flap(p), tratto_alettoni(p)] and tratti_fasi(q) == [tratto_flap(q)]
    a, b = Aereo(analizza(p)), Aereo(analizza(q))
    g = p.flap_termica
    for x, atteso in ((a, g), (b, 0.0)):
        fl, al = _mossi(x, x.deflessioni(flap=np.radians(g)))
        assert np.allclose(fl, g) and np.allclose(al, atteso)
        fl, al = _mossi(x, x.deflessioni(snap=np.radians(4.0)))       # anche lo snap flap segue la scelta
        assert np.allclose(fl, 4) and np.allclose(al, 4 if x is a else 0)
    d = np.radians(10)                                                # il rollio resta quello
    assert np.allclose(a.deflessioni(alettoni=d), b.deflessioni(alettoni=d))
    # Meno ala che si abbassa: stalla un po' prima; senza flap (crociera a 0 gradi) non cambia niente
    assert b.r.Vs > a.r.Vs and np.allclose(a.r.fasi["crociera"].CD, b.r.fasi["crociera"].CD)
    assert smusso(p, "Alettone") == pytest.approx(smusso(q, "Alettone") + g)


def test_calcolo_e_volo_concordano():
    """La portanza in più dei soli flap è la stessa nel reticolo delle prestazioni e nelle forze del simulatore."""
    q = _p("Aliante da termica", False)
    a = Aereo(analizza(q))
    f = a.r.fasi["termica"]
    V = 1.6 * a.r.Vs
    t = assetto(a, V, q.flap_termica)
    assert t.ok and np.degrees(t.alfa) == pytest.approx(np.interp(V, f.V, f.alfa), abs=0.6)


def test_senza_flap_e_senza_alettoni_che_seguono():
    """Alettoni su tutta l'ala e nessun flap: se non fanno da flap le fasi restano ma sono uguali."""
    q = _p("Acrobatico", False, flap_termica=4.0)
    q.flap_a = q.flap_da
    r = analizza(q)
    a = Aereo(r)
    assert tratti_fasi(q) == [] and set(a.fasi().values()) == {0.0} and r.fasi["termica"].flap == 0
    p = q.copia()
    p.alettoni_flap = True
    assert Aereo(analizza(p)).fasi()["termica"] == 4.0


def test_simulatore():
    a = Aereo(analizza(_p("Motoaliante", False)))
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    v.pilotaggio = "Diretto"
    v.imposta_fase("termica")
    v.lancia()
    v.pos[2] = 200
    while v.t < 3:
        v.passo()
    fl, al = _mossi(a, v._mobili()[2])
    assert not v.esito and np.allclose(fl, a.p.flap_termica, atol=0.2) and abs(al).max() < 1.5


def test_salvataggio_e_creazione():
    d = _p("Warbird", False).a_dict()
    assert Progetto.da_dict(d).alettoni_flap is False
    del d["alettoni_flap"]
    assert Progetto.da_dict(d).alettoni_flap is True                  # i progetti di prima restano com'erano
    assert crea("Jet EDF", 1000, 180, 1800, alettoni_flap=False).alettoni_flap is False and crea("Jet EDF", 1000, 180, 1800).alettoni_flap is True


def test_pannello_e_guida():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from planedesigner.interfaccia.guida import Guida
    from planedesigner.interfaccia.moduli import Pannello
    m = Pannello()
    m.mostra(_p("Warbird", False))
    assert not m.al_fl.isChecked() and not m.al_fl.isHidden()
    m.al_fl.setChecked(True)
    assert m.p.alettoni_flap is True
    m.mostra(esempio("Tuttala"))
    assert m.al_fl.isHidden()
    from planedesigner.calcolo.progetto import PROPOSTI
    g = Guida()
    for c, si in (("Warbird", True), ("Acrobatico", False), ("Tuttala", False), ("Aliante RES", False)):
        g.cat.setCurrentRow(PROPOSTI.index(c))
        app.processEvents()
        g._visibili()
        assert g.fl.isHidden() != si, c


def test_scelte_della_guida_arrivano_al_modello(monkeypatch):
    """Il modello si crea da un'altra pagina: le scelte di «Misure» valgono anche se lì non si vedono (la ventola andava persa)."""
    from types import SimpleNamespace as NS
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from planedesigner.calcolo.progetto import PROPOSTI
    from planedesigner.interfaccia import guida
    dati = {}
    monkeypatch.setattr(guida, "crea", lambda *a, **k: dati.update(k))
    g = guida.Guida()
    g.show()
    for c, atteso in (("Jet EDF", (False, True)), ("Acrobatico", (None, False))):
        g.cat.setCurrentRow(PROPOSTI.index(c))
        g._vai(1)
        app.processEvents()
        g._visibili()
        g.fl.setCurrentIndex(1)
        g.ven.setCurrentIndex(2)
        g.lista, g.scelto = [NS(nome="naca2412", medio="naca2412", punta="naca2412")], 0
        g._vai(3)
        g._crea()(None, {})
        assert (dati["alettoni_flap"], dati["ventola"] > 0) == atteso, c
    g.close()

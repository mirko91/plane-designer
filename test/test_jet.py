"""Jet con ventola intubata: spinta e getto, scelta della ventola, creazione guidata, volo, disegno e schede."""
import functools

import numpy as np
import pytest

from planedesigner.calcolo import motore as MO
from planedesigner.calcolo import simulatore as S
from planedesigner.calcolo.consiglia import TIRO, crea, stima_misure
from planedesigner.calcolo.esporta import maglia_jet
from planedesigner.calcolo.fusoliera import prese
from planedesigner.calcolo.masse import bilancio
from planedesigner.calcolo.prestazioni import G0, analizza
from planedesigner.calcolo.progetto import Progetto, esempio
from planedesigner.calcolo.volo import Aereo

NOME = "Jet EDF"


@functools.lru_cache(None)
def aereo():
    return Aereo(analizza(esempio(NOME)))


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_getto_dalla_quantita_di_moto():
    """Da ferma la spinta è portata per velocità del getto; in volo cala in linea retta fino a zero a quella velocità."""
    p = esempio(NOME)
    T0 = p.spinta / 1000 * G0
    assert 1.225 * p.area_ventola * p.v_spinta**2 == pytest.approx(T0) and 60 < p.v_spinta < 100
    assert 1e6 * p.area_ventola == pytest.approx(2874, rel=0.03)      # area dichiarata per una ventola da 70 mm
    q = MO.lavoro(MO.gruppo(p), np.array([0, 0.5, 1.0]) * p.v_spinta)
    assert q.T == pytest.approx([T0, T0 / 2, 0], abs=1e-6 * T0) and np.all(q.resa_motore < 0.8)


@pytest.mark.parametrize("gas,V", [(1.0, 0.0), (1.0, 30.0), (0.5, 20.0)])
def test_stessa_spinta_in_volo_e_nel_calcolo(gas, V):
    a, e = aereo(), S.propulsore(aereo())
    assert isinstance(e, S.Ventola)
    for _ in range(1500):
        F, _, soffio = e.passo(a, gas, np.array([V, 0, 0]), np.zeros(3), S.DT)
    assert -F[0] == pytest.approx(a.spinta(V, gas), rel=1e-3) and soffio is None


def test_la_ventola_sale_e_frena():
    a, e = aereo(), S.propulsore(aereo())
    e.passo(a, 1.0, np.array([10.0, 0, 0]), np.zeros(3), 0.02)
    assert 0 < e.giri < 0.15 * e.n0
    for _ in range(3000):
        F = e.passo(a, 0.0, np.array([30.0, 0, 0]), np.zeros(3), S.DT)[0]
    assert 0 < F[0] < 1.0                                             # spenta, il condotto frena un poco


@pytest.mark.parametrize("b", (700, 1000, 1300))
def test_guidato_sceglie_la_ventola(b):
    p = crea(NOME, b, *stima_misure(NOME, b), dimensiona_tutto=False)
    r = analizza(p)
    assert p.spinta >= TIRO * p.massa and p.ventola_d in {v.d for v in MO.VENTOLE}
    assert not r.avvisi and all(v.ok for v in bilancio(r).voci) and r.extra["Vmax"] < p.v_spinta
    assert next(c[1] for c in p.componenti if c[0].startswith("Ventola")) == p.mot_massa


def test_ventola_scelta_a_mano_e_troppo_grande():
    p = crea(NOME, 1100, *stima_misure(NOME, 1100), dimensiona_tutto=False, ventola=90)
    assert p.ventola_d == 90 and p.fus_larghezza > 1.3 * 90
    p.fus_larghezza = 80
    assert any("Ventola da 90 mm" in a for a in analizza(p).avvisi)


def test_categoria_avanti_e_indietro():
    p = esempio("Acrobatico")
    p.applica_categoria(NOME)
    assert p.ventola
    p.ventola_d = 90
    p.applica_categoria(NOME)
    assert p.ventola_d == 90                                          # la ventola scelta non si perde
    p.applica_categoria("Acrobatico")
    assert not p.ventola and p.v_spinta == pytest.approx(p.elica_passo * 0.0254 * p.elica_giri / 60)
    assert not Progetto.da_dict({k: v for k, v in p.a_dict().items() if not k.startswith("ventola")}).ventola      # progetti vecchi


@functools.lru_cache(None)
def ottimo():
    esito = {}
    p = crea(NOME, 1000, *stima_misure(NOME, 1000), profilo=("naca2412",) * 3, missione="Jet sportivo", mobili=True, dimensiona_tutto=False, esito=esito)
    return p, esito


def test_ottimizzazione_completa():
    p, esito = ottimo()
    o, r = esito["ottimo"], analizza(p)
    assert o.costo < 0.995 and all(esito["mobili"].basta.values()) and not r.avvisi and bilancio(r).zavorra < 0.03 * p.massa
    assert 0 < p.flap_termica <= 16


def _volo(p, partenza="In volo", V=None):
    a = Aereo(analizza(p))
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    v.pilotaggio, v.partenza = "Diretto", partenza
    v.lancia()
    if V:
        v.pos[2] = 400
        v.vel, v.derivate = v.vel * V / np.linalg.norm(v.vel), None
    return v


def test_decollo():
    """Carrello triciclo, flap di volo lento, tutto gas: stacca in meno di 80 m e sale."""
    v = _volo(ottimo()[0], "Da terra")
    assert v.ruote and v.punti[2, 0] < 0 < v.punti[0, 0]
    v.imposta_fase("termica")
    dove = None
    while v.t < 7 and not v.esito:
        veloce = np.linalg.norm(v.vel) > 1.15 * v.aereo.r.Vs
        v.comandi.update(gas=1.0, beccheggio=0.35 if veloce and v.pos[2] < 4 else 0.0)
        v.passo()
        if dove is None and v.volato and not v.a_terra:
            dove = float(np.hypot(v.pos[0] - 12, v.pos[1] - 6))
    assert not v.esito and dove < 80 and v.pos[2] > 15


def test_richiamata_da_fondo_corsa():
    """Con le corse normali, tirando di colpo a due volte lo stallo, non deve partire un tonneau di scatto violento."""
    p = ottimo()[0]
    v = _volo(p, V=2.2 * analizza(p).Vs)
    v.comandi["gas"], giro = 0.6, 0.0
    while v.t < 4:
        v.comandi["beccheggio"] = 1.0 if v.t > 0.3 else 0.0
        v.passo()
        giro = max(giro, abs(float(np.degrees(v.om[0]))))
    assert not v.esito and giro < 330


def test_prese_e_ugello():
    p = esempio(NOME)
    assert maglia_jet(esempio("Acrobatico")) is None
    M, q = maglia_jet(p), prese(p)
    F = np.concatenate([M.pelle, M.buio])
    assert np.isfinite(F).all() and np.allclose(sorted(F[..., 1].ravel()), sorted(-F[..., 1].ravel()), atol=1e-6)
    assert 1000 * (q.x + q.L) < p.x_ala                               # la carenatura finisce prima dell'ala
    assert 0.05 * p.fus_lunghezza < p.x_ala - 1000 * q.x < 0.1 * p.fus_lunghezza    # e la bocca sta subito davanti
    # Le due bocche insieme hanno circa il 90% dell'area della ventola
    B = M.buio[M.lato_buio[:, 1] != 0]
    A = 0.5 * np.linalg.norm(np.cross(B[:, 2] - B[:, 0], B[:, 3] - B[:, 1]), axis=1).sum()
    assert A / 1e6 == pytest.approx(0.9 * p.area_ventola, rel=0.15)


def test_disegno_e_suono(app):
    from planedesigner.interfaccia.scenario import vernicia
    from planedesigner.interfaccia.suono import HZ, Sintesi
    from planedesigner.interfaccia.vista3d import maglia
    r = aereo().r
    M = maglia(r)
    assert M.motore is None and M.bocche.stop == len(M.facce) == len(M.tipo) == len(M.lato)
    vernicia(M, r.m.p)
    assert (M.fuori[M.bocche] == 1).all()
    s = Sintesi()
    s.regola(30.0, 0.95 * r.m.p.elica_giri / 60, r.m.p.elica_giri / 60, ventola=True)
    x = np.concatenate([s.blocco() for _ in range(HZ // 1024)])
    assert np.isfinite(x).all() and 0.01 < np.sqrt((x[len(x) // 2:] ** 2).mean()) < 0.4


def test_scheda_motore(app):
    from planedesigner.interfaccia.motore import Motore
    w, visti = Motore(), []
    w.cambiato.connect(visti.append)
    w.mostra(aereo().r)
    assert not w.campi["ventola_d"].isHidden() and w.campi["elica_d"].isHidden() and w.taglia.currentText() == "70 mm, 6S"
    w._catalogo(1)
    assert visti[-1]["ventola_d"] == MO.VENTOLE[0].d
    w.mostra(analizza(esempio("Acrobatico")))
    assert w.campi["ventola_d"].isHidden() and not w.campi["elica_d"].isHidden()


def test_guida(app):
    from PySide6.QtCore import Qt
    from planedesigner.interfaccia.guida import Guida
    g = Guida()
    for i in range(g.cat.count()):
        g.cat.setCurrentRow(i)
        assert g.ven.isHidden() == (g.cat.item(i).data(Qt.UserRole) != NOME)
    g.cat.setCurrentRow(next(i for i in range(g.cat.count()) if g.cat.item(i).data(Qt.UserRole) == NOME))
    assert g.mis.currentText() == "Jet sportivo"


def test_carrello_retrattile():
    """Fisso frena sempre, retrattile solo da aperto; chiuso non tocca terra e a terra non si chiude."""
    from planedesigner.calcolo.fusoliera import carrello
    p = esempio("Jet EDF")
    resa = {}
    for tipo in ("Fisso", "Retrattile", "Assente"):
        p.carrello_tipo = tipo
        resa[tipo] = analizza(p).LD_max
    assert resa["Retrattile"] == resa["Assente"] > 1.15 * resa["Fisso"]
    p.carrello_tipo = "Retrattile"
    v = S.Volo(Aereo(analizza(p)), S.Aria(turbolenza=0))
    assert v.estraibile and v.carrello == "su" and v.estratto == 0
    q = 0.5 * v.aereo.rho * float(np.linalg.norm(v.vel)) ** 2

    def frenata(quanto):
        v.lancia()
        v.estratto, v.giu, v.derivate = quanto, quanto > 0, None
        prima, t = v.vel.copy(), v.t
        v.passo()
        return float((prima - v.vel) @ prima / np.linalg.norm(prima)) * v.massa / (v.t - t)
    assert frenata(1.0) - frenata(0.0) == pytest.approx(q * carrello(p).cda, rel=0.2)
    v.lancia()
    v.carrello = "giù"
    while v.t < 1.0:
        v.passo()
    assert 0.3 < v.estratto < 0.8
    v.partenza = "Da terra"
    v.lancia()
    v.passo()
    assert v.a_terra and v.estratto == 1
    v.carrello = "su"
    assert v.carrello == "giù"


def test_planata_a_ventola_ferma():
    from planedesigner.calcolo.motore import planata_spento
    r = analizza(esempio("Jet EDF"))
    q = planata_spento(r)
    assert 6 < q.LD < 9.5 and q.LD < r.LD_max and q.aperto is None
    e = S.propulsore(Aereo(r))
    A, V = r.m.p.area_ventola, 20.0
    from planedesigner.calcolo.motore import TRASCINA, spinta_ventola
    ferma, piano = (float(spinta_ventola(20.0, 70.0, 1.2, A, k, V)) for k in (0.0, 0.15))
    assert ferma == pytest.approx(-TRASCINA * 0.6 * A * V * V) and ferma < piano < 0 and e.c_e


@pytest.mark.parametrize("categoria", ["Jet EDF", "Acrobatico"])
def test_la_vite_a_tutto_motore_finisce(categoria):
    """A comandi al centro il modello esce da una vite piatta: i momenti della fusoliera non devono tenerla viva."""
    a = Aereo(analizza(esempio(categoria)))
    v = S.Volo(a, S.Aria(turbolenza=0))
    v.pilotaggio, v.lineare = "Diretto", True
    v.lancia()
    v.pos[2] = 400
    v.vel, v.om, v.derivate = np.array([0, 0, -9.0]), np.array([1.3, 0.0, 7.0]), None
    v.comandi["gas"] = 1.0
    while v.t < 7 and not v.esito:
        v.passo()
    assert not v.esito and abs(v.om[2]) < 1.5 and abs(np.degrees(np.arctan2(v.st.V[2], v.st.V[0]))) < 15


def test_fusoliera_di_traverso():
    """Di piatto il momento instabile della fusoliera sparisce, e chi imbarda viene frenato da tutta l'aria che lo investe."""
    a = Aereo(analizza(esempio("Jet EDF")))
    fermo = lambda V, om: a.forze(a.passo(V, om, a.deflessioni(), 100), om)[1][2]
    om = np.array([0, 0, 5.0])
    assert abs(fermo(np.array([0.01, 0, 10.0]), 0 * om)) < 0.02
    assert fermo(np.array([0.01, 0, 10.0]), om) < 0

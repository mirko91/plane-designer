"""Modelli sportivi a motore: trim di crociera, richiamate senza tonneau di scatto, timone, categoria Warbird."""
import functools

import numpy as np
import pytest

from planedesigner.calcolo import crociera as C
from planedesigner.calcolo import simulatore as S
from planedesigner.calcolo.consiglia import crea, stima_misure
from planedesigner.calcolo.masse import bilancio
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import FORME_VECCHIE, Progetto, esempio
from planedesigner.calcolo.volo import Aereo

A_MOTORE = ["Acrobatico", "Warbird", "Jet EDF", "Trainer / divertimento"]


@functools.lru_cache(None)
def aereo(c):
    return Aereo(analizza(esempio(c)))


def volo(c, gas=None):
    a = aereo(c)
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    v.pilotaggio, v.lineare = "Diretto", True
    v.comandi["gas"] = v._crociera(v.comandi["flap"]).gas if gas is None else gas
    v.lancia()
    v.pos[2] = 200
    return v


def vola(v, T, **comandi):
    """Scarti massimi: rotazioni di rollio e beccheggio [gradi/s], incidenza e derapata [gradi]."""
    v.comandi.update(comandi)
    fine, m = v.t + T, np.zeros(4)
    while v.t < fine and not v.esito:
        v.passo()
        s = v.strumenti()
        m = np.maximum(m, np.abs([np.degrees(v.om[0]), np.degrees(v.om[1]), s["alfa"], s["beta"]]))
    return m


@pytest.mark.parametrize("c", A_MOTORE)
def test_dritto_e_livellato_a_mani_ferme(c):
    """Regolati in planata, dando gas cabravano da soli; adesso alla velocità di crociera non serve toccare niente."""
    v = volo(c)
    V = np.linalg.norm(v.vel)
    assert V > 1.3 * aereo(c).r.Vs and v._crociera(v.comandi["flap"]).errore < 1e-3
    vola(v, 10)
    assert abs(v.pos[2] - 200) < 10 and abs(np.degrees(v.assetto()[0])) < 10 and np.linalg.norm(v.vel) == pytest.approx(V, rel=0.08)


@pytest.mark.parametrize("c", ["Acrobatico", "Warbird", "Jet EDF"])
def test_richiamata_in_velocita_con_le_corse_normali(c):
    """Stick tutto indietro a tutto gas: looping stretto, non un tonneau di scatto. Il jet arrivava a 500 gradi al secondo di rollio."""
    v = volo(c, 1.0)
    v.vel = v.vel * 1.5
    v.derivate = None
    p, q, alfa, _ = vola(v, 1.5, beccheggio=1.0)
    assert p < 120 and q > 80 and alfa < v.alfa_st + 4


@pytest.mark.parametrize("c", ["Warbird", "Jet EDF"])
def test_un_colpo_di_timone_non_mette_di_traverso(c):
    p, _, alfa, beta = vola(volo(c), 1.0, imbardata=1.0)
    assert 8 < beta < 32 and p < 300 and alfa < 12


def test_gli_alianti_restano_regolati_in_planata():
    v = S.Volo(aereo("Aliante veloce / pendio"), S.Aria("Pianura", 0, 0))
    assert not v.in_crociera and v.velocita_volo() == v.aereo.Vrif and v.al0 == v.di0 == 0


def test_fasi_e_massa():
    a = aereo("Jet EDF")
    assert C.velocita(a, "termica") < C.velocita(a) <= C.velocita(a, "veloce")
    from planedesigner.calcolo.stabilita import con_massa
    assert C.velocita(con_massa(a, 1.2 * a.massa)) >= C.velocita(a)


def test_inerzia_dell_elica():
    """Una 12 x 8 in plastica pesa circa 35-45 g: come giroscopio vale 1-3 kg cm², non cinque."""
    e = S.Elica(aereo("Acrobatico"))
    assert 1.0e-4 < e.I < 3.0e-4


def test_warbird_di_partenza():
    r = aereo("Warbird").r
    b = bilancio(r)
    assert not r.avvisi and abs(b.massa - r.p0.massa) < 25 and b.zavorra < 15 and r.p0.sportivo and r.p0.carrello_tipo == "Retrattile"
    assert FORME_VECCHIE["Caccia tipo P-51D"] == FORME_VECCHIE["Warbird WWII stellare"] == "Warbird"
    assert Progetto.da_dict(r.p0.a_dict()).fus_forma == "Warbird"


@pytest.mark.parametrize("b", [1100, 1800])
def test_warbird_creato(b):
    corda, massa = stima_misure("Warbird", b)
    p = crea("Warbird", b, corda, massa, missione="Volo da caccia", mobili=True)
    a = Aereo(analizza(p))
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    v.pilotaggio, v.lineare, v.corse = "Diretto", True, S.CORSE[-1]
    v.comandi["gas"] = v._crociera(v.comandi["flap"]).gas
    v.lancia()
    v.pos[2] = 200
    assert vola(v, 1.5, beccheggio=1.0)[0] < 200


def test_warbird_decolla():
    v = S.Volo(aereo("Warbird"), S.Aria("Pianura", 0, 0))
    v.pilotaggio, v.lineare, v.partenza = "Diretto", True, "Da terra"
    v.lancia()
    while v.t < 7 and not v.esito:
        rol, bec, prua = v.assetto()
        forte = np.linalg.norm(v.vel) > 1.25 * v.aereo.r.Vs
        v.comandi.update(gas=min(v.t / 2, 1.0), imbardata=float(np.clip(-2 * prua + 0.3 * v.om[2], -1, 1)), rollio=float(np.clip(-1.5 * rol + 0.15 * v.om[0], -1, 1)),
                         beccheggio=0.5 if forte and v.pos[2] < 3 else float(np.clip(1.5 * (0.2 - bec) - 0.2 * v.om[1], -0.5, 0.5)) if v.volato else 0.0)
        v.passo()
    assert not v.esito and v.pos[2] > 8

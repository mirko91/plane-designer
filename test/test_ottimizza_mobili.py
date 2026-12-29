"""Ottimizzazione delle parti mobili: ogni tipo di modello, vincoli di costruzione e prova in volo."""
import functools

import numpy as np
import pytest

from planedesigner.calcolo import ottimizza_mobili as O
from planedesigner.calcolo.missione import _nuovi_avvisi
from planedesigner.calcolo.prestazioni import tratto_alettoni, tratto_freni
from planedesigner.calcolo.progetto import CATEGORIE, esempio
from planedesigner.calcolo.simulatore import CORSE, DT, Aria, Volo
from planedesigner.calcolo.volo import Aereo


@functools.lru_cache(None)
def fatto(c):
    return O.ottimizza_mobili(esempio(c))


@pytest.mark.parametrize("c", list(CATEGORIE))
def test_ogni_tipo_di_modello(c):
    """I comandi bastano, i servi lavorano meno e non nascono problemi nuovi; il progetto dato resta com'era."""
    o = fatto(c)
    p, q = o.prima.p0, o.progetto
    assert p.a_dict() == esempio(c).a_dict() and all(o.basta.values())
    assert not _nuovi_avvisi(o.dopo, o.prima) and not o.tocca and not o.scartati and o.costo < 1.003
    prima, dopo = ({s.nome: s.richiesta for s in x} for x in o.servi)
    assert np.mean([dopo[k] / prima[k] for k in dopo if k in prima]) < 0.95
    assert all(s.angolo is not None and s.angolo < 55 for s in o.servi[1])
    if tratto_alettoni(p):
        assert o.rollio[1] >= 0.95 * o.voluto and q.alettone_gradi <= O.requisiti(p)["corsa"]
        assert q.servi_leve["Elevone" if p.senza_coda else "Alettone"][0] == q.alettone_gradi
        assert q.alettone_da < q.alettone_a and (q.flap_a <= q.alettone_da)
    if not p.senza_coda:
        assert o.cabra <= np.degrees(o.aereo.corse()[1]) + 0.5
    assert set(O.cambiati(o)) <= {"flap_corda", "flap_termica", "flap_veloce", "flap_a", "alettone_da", "alettone_gradi", "eq_corda", "dir_corda", "servi_leve", "freni_da", "freni_a"}


def test_piu_rollio_piu_alettoni():
    o = fatto("Trainer / divertimento")
    piu = O.ottimizza_mobili(esempio("Trainer / divertimento"), 1.4 * o.voluto)
    assert piu.rollio[1] > 1.25 * o.rollio[1]
    troppo = O.ottimizza_mobili(esempio("Trainer / divertimento"), 900)
    assert not troppo.basta["rollio"] and troppo.progetto.alettone_gradi == O.TIPICI["corsa"]


def test_aerofreni_senza_attraversare_il_diedro():
    o = fatto("Aliante RES")
    a, b = tratto_freni(o.progetto)
    assert O.pieghe(o.progetto) and not O._attraversa(o.progetto, 100 * a, 100 * b)
    assert o.freni.dopo[0] <= O.PLANATA_FRENI


def _tira(a, k):
    """Tutto cabrato in «Diretto» con la corsa intera, a k volte lo stallo: (rollio massimo [gradi/s], carico massimo dell'ala)."""
    v = Volo(a, Aria(turbolenza=0))
    v.pilotaggio, v.corse, v.lineare = "Diretto", CORSE[-1], True
    v.lancia()
    v.pos[2] = 300
    v.vel, v.derivate = v.vel * k * a.r.Vs / np.linalg.norm(v.vel), None
    giro, carico = 0.0, 0.0
    for i in range(int(2.2 / DT)):
        v.comandi["beccheggio"] = 1.0 if i * DT > 0.2 else 0.0
        v.passo(DT)
        giro, carico = max(giro, abs(np.degrees(v.om[0]))), max(carico, float(np.sort(v.st.carico[a.ala])[-3]))
    return giro, carico


@pytest.mark.parametrize("c", ["Aliante veloce / pendio", "Aliante da termica"])
def test_a_fondo_corsa_niente_vite(c):
    """Con le corse di partenza una richiamata veloce finisce in vite; con quelle proposte no, e da lento il modello stalla ancora."""
    o = fatto(c)
    assert _tira(Aereo(o.prima), 3.0)[0] > 100 and _tira(o.aereo, 3.0)[0] < 40
    assert _tira(o.aereo, 1.4)[1] > 1


def test_creazione_guidata():
    from planedesigner.calcolo.consiglia import crea, stima_misure
    esito = {}
    dati = dict(profilo=("mh32",) * 3, dimensiona_tutto=False)
    p = crea("Motoaliante", 2300, *stima_misure("Motoaliante", 2300), mobili=True, esito=esito, avanza=lambda *_: None, **dati)
    assert esito["mobili"].progetto is p and p.servi_leve
    assert not crea("Motoaliante", 2300, *stima_misure("Motoaliante", 2300), **dati).servi_leve

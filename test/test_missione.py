"""Aliante ottimizzato tutto insieme per una missione."""
import numpy as np
import pytest

from planedesigner.calcolo.consiglia import crea, stima_misure
from planedesigner.calcolo.missione import CONSUETE, MINIMO, MISSIONI, MISSIONI_SPORT, _comportamento, criterio, missioni, ottimizza_missione, resistenza, rollio, salita
from planedesigner.calcolo.prestazioni import analizza, radice_coda
from planedesigner.calcolo.progetto import Progetto, esempio
from planedesigner.calcolo.serie import riserva_punta

CASI = [("Aliante veloce / pendio", 2900, "rg15"), ("Aliante da termica", 2500, "ag35"), ("Motoaliante", 2100, "sd7037")]


@pytest.mark.parametrize("cat,apertura,profilo", CASI)
def test_aliante_ottimizzato(cat, apertura, profilo):
    p = crea(cat, apertura, *stima_misure(cat, apertura), profilo=(profilo,) * 3, dimensiona_tutto=False)
    prima = p.a_dict()
    o = ottimizza_missione(p, CONSUETE[cat], valutazioni=80)
    q, a, d = o.progetto, o.prima, o.dopo
    assert p.a_dict() == prima, "il progetto di partenza non si tocca"
    assert o.costo < 0.985 and criterio(CONSUETE[cat], a)(d) == pytest.approx(o.costo, abs=2e-3)
    # Le scelte dell'utente restano, la forma è normale, nessun limite di volo peggiora
    assert (q.apertura, q.densita_ala, q.sezioni[0].profilo) == (p.apertura, p.densita_ala, profilo) and q.massa >= p.massa
    assert abs(d.m.w.S / a.m.w.S - 1) < 0.16
    assert all(x.corda >= y.corda for x, y in zip(q.sezioni, q.sezioni[1:]))
    assert d.Vs <= 1.03 * a.Vs and riserva_punta(d) > 0.02
    assert q.ms >= MISSIONI[CONSUETE[cat]].ms and q.vht >= 0.8 * p.vht - 1e-6
    c, c0 = _comportamento(d), _comportamento(a)
    assert c.corto > 0.35 and c.coda < 0.8 and c.cn >= min(0.024, 0.95 * c0.cn)
    fine = lambda x: x.fus_lunghezza - sum(radice_coda(x))
    assert fine(q) == pytest.approx(fine(p), abs=3), "la fusoliera segue la coda"
    assert analizza(Progetto.da_dict(q.copia().a_dict())).LD_max == pytest.approx(d.LD_max)


def test_resistenza_in_virata():
    r = analizza(esempio("Aliante veloce / pendio"))
    V = 2 * r.V_eff
    assert resistenza(r, V, 6) > 1.5 * resistenza(r, V)
    assert criterio("Termica", r)(r) == pytest.approx(1)
    assert all(np.isclose(sum(m.pesi.values()), 1) for m in {**MISSIONI, **MISSIONI_SPORT}.values())


def test_creazione_per_missione():
    cat, esito = "Aliante veloce / pendio", {}
    p = crea(cat, 2900, *stima_misure(cat, 2900), profilo=("mh32",) * 3, missione="F3F e pendio veloce", esito=esito)
    assert esito["ottimo"].costo < 1 and p.sezioni[-1].profilo.startswith("mh32-re") and p.long_sp_r > 0
    with pytest.raises(ValueError):
        ottimizza_missione(esempio("Acrobatico"), "Termica")


ALTRI = [("Tuttala", 1600, "Tuttofare"), ("Tuttala", 2600, "Termica"), ("Delta", 900, "Veloce"), ("Acrobatico", 1300, "Acrobazia"), ("Acrobatico", 1300, "Veloce"),
         ("Trainer / divertimento", 1400, "Volo tranquillo"), ("Canard", 1300, "Volo tranquillo"), ("Canard", 1300, "Acrobazia"),
         ("Jet EDF", 1000, "Jet sportivo"), ("Jet EDF", 1300, "Veloce")]


@pytest.mark.parametrize("cat,apertura,missione", ALTRI)
def test_altri_modelli(cat, apertura, missione):
    p = crea(cat, apertura, *stima_misure(cat, apertura), dimensiona_tutto=False)
    prima = p.a_dict()
    o = ottimizza_missione(p, missione, valutazioni=80)
    q, a, d = o.progetto, o.prima, o.dopo
    assert p.a_dict() == prima
    assert o.costo <= 1.0005 and q.apertura == p.apertura and q.massa >= p.massa
    # Forma normale, stallo, comandi e stabilità non peggiorano oltre i limiti
    assert all(x.corda >= y.corda for x, y in zip(q.sezioni, q.sezioni[1:])) and abs(d.m.w.S / a.m.w.S - 1) < 0.16
    assert d.Vs <= 1.032 * a.Vs + 0.01 and rollio(d) >= 0.92 * rollio(a)
    assert riserva_punta(d) >= min(missioni(p)[missione].riserva, riserva_punta(a) - 0.005) - 0.005
    c, c0 = _comportamento(d), _comportamento(a)
    assert c.cn >= min(0.024, 0.97 * c0.cn) and c.corto >= min(0.30, 0.97 * c0.corto) and c.olandese >= min(0.095, 0.97 * c0.olandese)
    assert c.prima >= min(0.055, 0.97 * c0.prima), "il canard deve stallare per primo"
    assert len(d.avvisi) <= len(a.avvisi)
    if missione == "Volo tranquillo":
        assert q.sezioni[-1].svergolo <= p.sezioni[-1].svergolo
    if o.costo > MINIMO:
        assert [vars(s) for s in q.sezioni] == [vars(s) for s in p.sezioni]
    if cat == "Acrobatico" and missione == "Acrobazia":
        assert all(s.svergolo == 0 for s in q.sezioni) and q.vht == p.vht


def test_grandezze_a_motore():
    r = analizza(esempio("Acrobatico"))
    assert salita(r) == pytest.approx(r.extra["salita"], rel=1e-6)
    assert rollio(r) * r.extra["V_rollio"] == pytest.approx(r.extra["rollio"], rel=1e-6)
    assert all(CONSUETE[c] in missioni(esempio(c)) for c in CONSUETE)
    k = criterio("Acrobazia", analizza(esempio("Canard")))
    assert k.Vt >= 1.15 * 2 * analizza(esempio("Canard")).Vs - 1e-6, "in virata non si confrontano modelli già stallati"

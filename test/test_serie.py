"""Profili adattati lungo l'apertura: Reynolds e stallo d'estremità."""
import numpy as np
import pytest

from planedesigner.calcolo.consiglia import crea, stima_misure
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.profili import carica
from planedesigner.calcolo.progetto import Progetto, esempio
from planedesigner.calcolo.serie import SVERGOLO_MAX, adatta, adatta_profili, gruppi_profili, ottimizza_profili, riserva_punta

F3F = "Aliante veloce / pendio"


def f3f(profilo, apertura=2900, **k):
    return crea(F3F, apertura, *stima_misure(F3F, apertura), profilo=(profilo,) * 3, dimensiona_tutto=False, **k)


@pytest.mark.parametrize("profilo,apertura", [("rg15", 2900), ("mh32", 2900), ("mh32", 2100)])
def test_punta_con_riserva_e_meno_resistenza(profilo, apertura):
    p = f3f(profilo, apertura)
    o = adatta_profili(p)
    q, a, d = o.progetto, o.prima, o.dopo
    assert riserva_punta(a) < 0.01 and riserva_punta(d) > 0.04
    assert 0 <= o.svergolo <= SVERGOLO_MAX
    assert d.Vs < 1.02 * a.Vs and d.LD_max > a.LD_max
    V = 2.2 * a.V_eff
    cd = lambda r: np.interp(V, r.inviluppo.V, r.inviluppo.CD)
    assert cd(d) < cd(a)
    # Radice e pianta restano, i Reynolds calano verso la punta, lo spessore non supera quello di radice
    assert q.sezioni[0].profilo == profilo and q.apertura == p.apertura
    assert d.m.w.S == pytest.approx(a.m.w.S, rel=0.003)
    Re = [r.punti[1].Re for r in o.righe]
    assert Re == sorted(Re, reverse=True) and len({r.nome for r in o.righe}) == len(o.righe)
    sp = [carica(s.profilo, q.profili_personali).spessore for s in q.sezioni]
    assert max(sp[1:]) < sp[0] + 1e-4 and min(sp) > 0.78 * sp[0]
    assert [s.profilo for s in p.sezioni] == [profilo] * len(p.sezioni), "il progetto di partenza non si tocca"


def test_si_salva_e_si_ripete():
    q = adatta_profili(f3f("rg15")).progetto
    r = Progetto.da_dict(q.copia().a_dict())
    assert analizza(r).Vs == pytest.approx(analizza(q).Vs)
    due = adatta_profili(q).progetto                                 # i profili della serie precedente non si accumulano
    usati = {s.profilo for s in due.sezioni} - {"rg15"}
    assert set(due.profili_personali) == usati and len(due.sezioni) == len(q.sezioni)
    assert not any(s.profilo.count("-re") > 1 for s in due.sezioni)


def test_solo_alianti_con_coda():
    assert adatta(esempio(F3F)) and adatta(esempio("Aliante da termica")) and adatta(esempio("Motoaliante"))
    for c in ("Tuttala", "Delta", "Canard", "Acrobatico", "Trainer / divertimento"):
        assert not adatta(esempio(c))
    with pytest.raises(ValueError):
        adatta_profili(esempio("Tuttala"))


def test_creazione_guidata_con_serie():
    assert riserva_punta(analizza(f3f("rg15", serie=True, pianta="Sovraellittica F3B / F3F"))) > 0.04
    c = "Tuttala"
    assert not crea(c, 1600, *stima_misure(c, 1600), serie=True, dimensiona_tutto=False).profili_personali


def _diversi(cat, nomi):
    p = esempio(cat)
    for s, q in zip(p.sezioni, nomi):
        s.profilo = q
    return p


@pytest.mark.parametrize("cat,nomi", [("Aliante da termica", ("ag35", "ag35", "ag36", "ag37")), ("Aliante veloce / pendio", ("mh32", "mh32", "mh30")), ("Tuttala", ("mh60", "mh61")),
                                      ("Acrobatico", ("naca0014", "naca0013")), ("Canard", ("sd7037", "sd7032"))])
def test_tutti_i_profili_insieme(cat, nomi):
    p = _diversi(cat, nomi)
    passi = []
    o = ottimizza_profili(p, avanza=lambda f, t: passi.append(f))
    q, a, d = o.progetto, o.prima, o.dopo
    assert [s.profilo for s in p.sezioni] == list(nomi), "il progetto di partenza non si tocca"
    assert passi == sorted(passi) and passi[-1] <= 1
    # Stesse sezioni, stesso raggruppamento: ogni profilo diventa uno solo, tutti con meno resistenza
    assert list(gruppi_profili(q).values()) == list(gruppi_profili(p).values())
    assert [(s.y, s.corda, s.svergolo) for s in q.sezioni] == [(s.y, s.corda, s.svergolo) for s in p.sezioni]
    assert all(r.risultato and r.risultato.guadagno > 0 for r in o.righe)
    assert d.LD_max > a.LD_max and d.Vs < 1.02 * a.Vs and riserva_punta(d) > riserva_punta(a) - 0.02 and not o.avvisi
    for r in o.righe:
        x, y = carica(r.nome), carica(r.nuovo, q.profili_personali)
        assert 0.99 * x.spessore < y.spessore < 1.06 * x.spessore
        assert abs(x.curvatura) > 1e-3 or abs(y.curvatura) < 2e-4      # un simmetrico resta simmetrico
    assert analizza(Progetto.da_dict(q.a_dict())).LD_max == pytest.approx(d.LD_max)


def test_tutti_i_profili_pesi_e_nomi():
    p = _diversi("Tuttala", ("mh60", "mh61"))
    q = ottimizza_profili(p, dict(termica=0, crociera=1, veloce=0))
    assert all([x.nome for x in r.punti] == ["crociera"] for r in q.righe)
    due = ottimizza_profili(q.progetto)                              # ripetendo i nomi non si sovrappongono
    assert all(r.risultato is None or r.nuovo.endswith("-o2") for r in due.righe)
    with pytest.raises(ValueError):
        ottimizza_profili(p, dict(termica=0, crociera=0, veloce=0))

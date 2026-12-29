"""Cerniere di flap, alettoni ed elevoni: sempre dritte in pianta, in calcolo, disegno, STEP ed esportazioni."""
import numpy as np
import pytest

from planedesigner.calcolo.foamcut import progetto_foamcut
from planedesigner.calcolo.esporta import maglie_modello
from planedesigner.calcolo.mobili import parti_mobili
from planedesigner.calcolo.prestazioni import Cerniere, analizza, tratti_mobili
from planedesigner.calcolo.progetto import CATEGORIE, Sezione, esempio


def _retta(x, y):
    return float(abs(y - np.polyval(np.polyfit(x, y, 1), x)).max())


@pytest.fixture(scope="module", params=list(CATEGORIE))
def r(request):
    return analizza(esempio(request.param))


def test_dritte_in_pianta(r):
    C, w, p = r.m.cerniere, r.m.w, r.m.p
    E = p.flap_corda / 100
    for a, b in tratti_mobili(p):
        y = np.linspace(a, b, 60) * w.semi
        assert _retta(y, C.x(y)) < 1e-9
        prof = 1 - C.frazione(y)
        assert np.allclose(np.interp(y, w.y, w.x + w.c) - C.x(y), C.corda_mobile(y))      # il limite di `frazione` non interviene
        assert prof.min() > 0.65 * E and prof.max() < 1.65 * E
    ala = [m for m in parti_mobili(r) if m.q.ruolo == "ala"]
    for m in ala:                                                     # le stesse usate dallo STEP
        s = np.linspace(m.a, m.b, 30)
        assert _retta(s, [m.q.cerniera(v)[0] for v in s]) < 0.05


def test_dritte_nel_disegno(r):
    """I vertici sul taglio della cerniera stanno su una retta, per ogni parte mobile."""
    for M in maglie_modello(r):
        if M.nome != "ala destra":
            continue
        for com in {c for c in M.mobile if c}:
            k = M.mobile == com
            P = np.concatenate([M.facce[k & M.tagli[:, 1]][:, 1:3].reshape(-1, 3), M.facce[k & M.tagli[:, 3]][:, [0, 3]].reshape(-1, 3)])
            y, x = P[:, 1], P[:, 0]
            fuori = y > max(0.7 * r.m.p.fus_larghezza, 44)              # vicino alla fusoliera i vertici si spostano sulla sua pelle
            assert fuori.sum() > 20 and _retta(y[fuori], x[fuori]) < 0.6


def test_pianta_trapezia_non_cambia():
    """Con un trapezio solo la percentuale costante è già una retta: resta quella chiesta."""
    r = analizza(esempio("Tuttala"))
    assert np.allclose(r.m.cern, 1 - r.m.p.flap_corda / 100) and len(r.m.passi_cern) == 1


def test_ala_a_piu_trapezi():
    """Un alettone che attraversa due pannelli con freccia diversa resta un pezzo solo e dritto; flap e alettone si toccano."""
    p = esempio("Aliante da termica")
    b2 = p.sezioni[-1].y
    p.sezioni = [Sezione(0, 240, 0, 2, 0, "ag35"), Sezione(0.7 * b2, 200, 15, 4, 0, "ag35"), Sezione(b2, 110, 80, 0, 0, "ag35")]
    p.flap_a = p.alettone_da = 50
    r = analizza(p)
    C, semi = r.m.cerniere, r.m.w.semi
    y = np.linspace(0.5, p.alettone_a / 100, 50) * semi
    assert _retta(y, C.x(y)) < 1e-9 and np.ptp(C.frazione(y)) > 0.01
    assert C.x(0.5 * semi - 1e-7) == pytest.approx(C.x(0.5 * semi + 1e-7), abs=1e-6)


def test_accendere_i_flap_non_sposta_gli_alettoni():
    p = esempio("Aliante da termica")
    y = [s.y for s in p.sezioni], [s.corda for s in p.sezioni], [s.x_ba for s in p.sezioni]
    a = Cerniere(p, *y).X
    p.flap_termica = p.flap_crociera = p.flap_veloce = 0
    assert np.allclose(a, Cerniere(p, *y).X)


def test_foamcut():
    from planedesigner.calcolo.consiglia import crea, stima_misure
    r = analizza(crea("Tuttala dritta", 1500, *stima_misure("Tuttala dritta", 1500), pianta="Ellittica", dimensiona_tutto=False))
    q = progetto_foamcut(r)["wings"][0]["segments"]
    x = np.cumsum([g["sweep"] for g in q]) + np.array([(1 - g["hingePctTip"] / 100) * g["chord"] for g in q])
    y = np.cumsum([g["span"] for g in q])
    k = (y > r.m.p.alettone_da / 100 * y[-1]) & (y < r.m.p.alettone_a / 100 * y[-1])
    assert _retta(y[k], x[k]) < 0.1 and all(a["hingePctTip"] == b["hingePct"] for a, b in zip(q, q[1:]))


@pytest.mark.parametrize("cat, pianta, campi", [
    ("Tuttala dritta", "Ellittica", dict(flap_interni=True, flap_da=8, flap_a=25)),
    ("Tuttala dritta", "Ellittica", dict(flap_interni=True, flap_da=0, flap_a=45, alettone_da=45)),
    ("Tuttala dritta", "Ellittica", dict(alettone_a=100)),
    ("Tuttala dritta", "Rettangolare con punta tonda", dict(alettone_a=100)),
    ("Aliante da termica", "Sezioni", {}),
    ("Aliante da termica", "Sezioni", dict(flap_a=40)),
])
def test_una_retta_sola(cat, pianta, campi):
    """Flap e alettoni stanno sulla stessa retta, senza gomito dove si toccano e senza pieghe fino alla punta tonda, anche nel disegno."""
    from planedesigner.calcolo.consiglia import crea, stima_misure
    p = crea(cat, 1500, *stima_misure(cat, 1500), pianta=pianta, dimensiona_tutto=False)
    for k, v in campi.items():
        setattr(p, k, v)
    r = analizza(p)
    C, w = r.m.cerniere, r.m.w
    y = np.concatenate([np.linspace(a, b, 200) for a, b in tratti_mobili(r.m.p)]) * w.semi
    x = np.interp(y, C.y, C.ba) + C.frazione(y) * np.interp(y, C.y, C.c)
    assert _retta(y, x) < 2e-4 and (1 - C.frazione(y)).min() > 0.04
    M = next(M for M in maglie_modello(r) if M.nome == "ala destra")
    k = M.mobile != ""
    P = np.concatenate([M.facce[k & M.tagli[:, 1]][:, 1:3].reshape(-1, 3), M.facce[k & M.tagli[:, 3]][:, [0, 3]].reshape(-1, 3)])
    P = P[P[:, 1] > 1.1 * max(r.m.p.fus_larghezza, 40)]
    assert _retta(P[:, 1], P[:, 0]) < 0.8


def test_gomito_forte_una_retta_per_parte():
    """Se il bordo d'uscita gira troppo una retta sola uscirebbe dall'ala: flap e alettone hanno ognuno la sua, e si toccano."""
    p = esempio("Aliante da termica")
    b2 = p.sezioni[-1].y
    p.sezioni = [Sezione(0, 420, 0, 2, 0, "ag35"), Sezione(0.5 * b2, 160, 0, 4, 0, "ag35"), Sezione(b2, 120, 200, 0, 0, "ag35")]
    p.flap_a = p.alettone_da = 50
    r = analizza(p)
    C, semi = r.m.cerniere, r.m.w.semi
    assert len(C.nodi) == 3
    for a, b in tratti_mobili(r.m.p):
        y = np.linspace(a, b, 50) * semi
        assert _retta(y, C.x(y)) < 1e-9 and 0.05 < (1 - C.frazione(y)).min() and (1 - C.frazione(y)).max() < 0.55

"""Bilancio delle masse e forma della fusoliera."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo.fusoliera import FORME, area, ci_sta, perimetro, sezione
from planedesigner.calcolo.masse import bilancio
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import CATEGORIE, esempio


@pytest.mark.parametrize("cat", CATEGORIE)
def test_la_zavorra_riporta_il_baricentro(cat):
    b = bilancio(analizza(esempio(cat)))
    if b.zavorra:
        assert (b.massa * b.x + b.zavorra * b.x_zavorra) / b.totale == pytest.approx(b.voluto, abs=0.01)
    assert all(v.ok for v in b.voci), "i componenti tipici devono entrare"
    p = esempio(cat)
    assert b.totale == pytest.approx(p.massa, rel=0.10), "il modello di partenza deve essere coerente"


def test_batteria_spostata_bilancia():
    p = esempio("Acrobatico")
    b = bilancio(analizza(p))
    next(c for c in p.componenti if c[0] == b.batteria)[2] = b.x_batteria
    assert bilancio(analizza(p)).zavorra < 0.5


def test_sezioni():
    assert area(1.0, 2.0, 2) == pytest.approx(2 * np.pi) and perimetro(1, 1, 2)[0] == pytest.approx(2 * np.pi, rel=1e-3)
    assert area(1, 1, 60) == pytest.approx(4, rel=0.01)
    for f in FORME:
        p = esempio()
        p.fus_forma = f
        a, b, _, _ = sezione(p, np.linspace(0, 1, 200))
        assert a.max() == pytest.approx(p.fus_larghezza / 2000, rel=0.01) and (a >= 0).all() and (b >= 0).all()


def test_ingombro():
    p = esempio()
    assert ci_sta(p, 300, 40, 20, 20, 0) and not ci_sta(p, 300, 40, 60, 20, 0) and not ci_sta(p, 5, 40, 10, 10, 0)


@pytest.mark.parametrize("cat,forma", [("Aliante veloce / pendio", "F3F"), ("Acrobatico", "Acrobatica")])
def test_i_componenti_entrano_nelle_nuove_forme(cat, forma):
    p = esempio(cat)
    p.fus_forma = forma
    assert all(v.ok for v in bilancio(analizza(p)).voci)
    a, b, z, _ = sezione(p, np.linspace(0, 1, 200))
    if cat == "Acrobatico":                                           # in coda stretta ma alta, capottina sopra l'asse
        assert b[-1] > 1.5 * a[-1] and (z + b).max() > -(z - b).min()


@pytest.mark.parametrize("cat", CATEGORIE)
def test_fusoliera_segue_la_coda(cat):
    """Cambiando la freccia la coda si sposta: la fusoliera finisce sempre nello stesso punto dei piani di coda."""
    from planedesigner.calcolo.prestazioni import appoggio_coda, geometria_ala, geometria_coda, segui_coda
    from planedesigner.calcolo.pianta import aggiorna, espandi
    ex = esempio(cat)
    p = ex.copia()

    def freccia(d):
        if p.pianta == "Curva":
            p.pianta_freccia += d / 20
            aggiorna(p)
        else:
            for s in p.sezioni:
                s.x_ba += d * s.y / p.sezioni[-1].y
    freccia(120)
    tip = cat == "Tuttala"                                            # derive alle estremità: la fusoliera non c'entra
    assert segui_coda(p, ex) == (not tip)
    if tip:
        assert p.fus_lunghezza == ex.fus_lunghezza
        return
    t = lambda q: geometria_coda(q, geometria_ala(espandi(q)))
    assert p.fus_lunghezza > ex.fus_lunghezza + 20
    assert appoggio_coda(p) == pytest.approx(appoggio_coda(ex), abs=2e-3)
    assert t(p).l == pytest.approx(t(ex).l) and t(p).l_v == pytest.approx(t(ex).l_v) and t(p).Sv == pytest.approx(t(ex).Sv, rel=1e-3)
    q = p.copia()                                                     # tornando indietro si ritrova il modello di prima
    freccia(-120)
    assert segui_coda(p, q)
    assert p.fus_lunghezza == pytest.approx(ex.fus_lunghezza, abs=0.2) and p.braccio == pytest.approx(ex.braccio, abs=2e-4)
    assert [c[2] for c in p.componenti] == pytest.approx([c[2] for c in ex.componenti], abs=0.3)


def test_fusoliera_cambiata_a_mano_non_si_tocca():
    from planedesigner.calcolo.prestazioni import segui_coda
    ex = esempio("Aliante da termica")
    p = ex.copia()
    p.fus_lunghezza += 100
    assert not segui_coda(p, ex) and p.fus_lunghezza == ex.fus_lunghezza + 100

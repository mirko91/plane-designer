"""Lunghezza consigliata della fusoliera."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo.consiglia import crea, stima_misure
from planedesigner.calcolo.esporta import maglia_elica
from planedesigner.calcolo.fusoliera import cambia_lunghezza, consigliata, larghezza, larghezza_a, lunghezza_consigliata, posto_ala, posto_deriva, sezione
from planedesigner.calcolo.masse import bilancio, riscala
from planedesigner.calcolo.prestazioni import analizza, appoggio_deriva, deriva_nell_elica, monta_deriva
from planedesigner.calcolo.progetto import CATEGORIE, esempio


# Apertura e lunghezza dichiarate da produttori e negozi (dicembre 2026)
@pytest.mark.parametrize("cat,b,L", [
    ("Motoaliante", 2000, 1137),                 # E-flite Radian
    ("Aliante veloce / pendio", 2968, 1467),     # RCRCM E-Link F3B/F3F
    ("Aliante veloce / pendio", 2900, 1580),     # RCRCM 300 F3B/F3F
    ("Motoaliante", 3800, 1690),                 # Doroshenko Edge F5J
    ("Motoaliante", 3975, 1934),                 # AeroVolo Volo F5J
    ("Motoaliante", 4000, 1700),                 # Art Hobby Scalar F5J
    ("Trainer / divertimento", 1499, 1080),      # E-flite Apprentice STS
    ("Jet EDF", 900, 995),                       # FMS Futura 64
    ("Jet EDF", 1100, 1312),                     # XFly Sirius 80
    ("Jet EDF", 1290, 1360),                     # FMS Avanti 90
])
def test_modelli_in_commercio(cat, b, L):
    lo, _, hi = lunghezza_consigliata(cat, b)
    assert lo <= L <= hi


@pytest.mark.parametrize("cat", CATEGORIE)
def test_esempi_nell_intervallo(cat):
    p = esempio(cat)
    lo, tipica, hi = consigliata(p)
    assert lo <= p.fus_lunghezza <= hi and lo < tipica < hi


def test_segue_apertura_e_configurazione():
    L = [lunghezza_consigliata("Aliante da termica", b)[1] for b in (1500, 2000, 3000, 4000)]
    assert L == sorted(L) and L[-1] < 2 * L[1]
    p = esempio()
    p.config = "Senza coda"
    assert consigliata(p) == lunghezza_consigliata("Tuttala con deriva centrale", p.apertura)
    p.deriva_tipo = "Alle estremità"
    assert consigliata(p) == lunghezza_consigliata("Tuttala", p.apertura)
    assert lunghezza_consigliata("Delta", 600, 600)[1] == 720


@pytest.mark.parametrize("cat", CATEGORIE)
@pytest.mark.parametrize("k", (0.8, 1.3))
def test_cambio_di_lunghezza(cat, k):
    p = esempio(cat)
    q = p.copia()
    cambia_lunghezza(q, round(k * p.fus_lunghezza))
    assert q.fus_lunghezza == round(k * p.fus_lunghezza) and q.x_ala == pytest.approx(k * p.x_ala, abs=1)
    for a, b in zip(p.componenti, q.componenti):
        assert a[3:] == b[3:]
        if a[3] > 0:
            assert b[2] - b[3] / 2 >= 0 and b[2] + b[3] / 2 <= q.fus_lunghezza
    cambia_lunghezza(q, p.fus_lunghezza)
    assert all(a[2] == pytest.approx(b[2], abs=0.3) for a, b in zip(p.componenti, q.componenti))


@pytest.mark.parametrize("cat", CATEGORIE)
@pytest.mark.parametrize("k", (0.75, 1.0, 1.6))
def test_modello_guidato(cat, k):
    b = round(esempio(cat).apertura * k)
    p = crea(cat, b, *stima_misure(cat, b), dimensiona_tutto=False)
    r = analizza(p)
    assert abs(p.fus_lunghezza - consigliata(p)[1]) <= 10
    assert not [a for a in r.avvisi if "fusoliera" in a or "davanti al naso" in a]
    assert crea(cat, b, *stima_misure(cat, b), dimensiona_tutto=False, lunghezza=777).fus_lunghezza == 777
    assert bilancio(r).massa > 0


@pytest.mark.parametrize("b,L", [(2550, 1351), (2490, 1300), (2880, 1470), (2950, 1450), (2900, 1490), (2000, 1200)])
def test_alianti_f3f_rcrcm(b, L):
    """Jarvis, Tomcat Evo, Strega, Predator III, Tornado, Typhoon: misure dichiarate da RCRCM (dicembre 2026)."""
    lo, _, hi = lunghezza_consigliata("Aliante veloce / pendio", b)
    assert lo <= L <= hi


def test_tuttala_con_deriva_centrale():
    p = esempio("Tuttala")
    prima = p.copia()
    monta_deriva(p, "Centrale")
    r = analizza(p)
    assert len(r.m.t.sup) == 1 and r.m.t.sup[0].y == 0 and appoggio_deriva(p, r.m.t) == pytest.approx(1, abs=0.01)
    assert r.m.t.vvt == pytest.approx(p.vvt) and not any("eriva" in a for a in r.avvisi)
    assert p.x_ala == prima.x_ala and p.componenti == prima.componenti
    lo, _, hi = consigliata(p)
    assert lo <= p.fus_lunghezza <= hi
    b = bilancio(r)
    assert all(v.ok for v in b.voci) and b.zavorra < 0.08 * p.massa
    monta_deriva(p, "Alle estremità")
    assert len(analizza(p).m.t.sup) == 2 and p.fus_lunghezza == pytest.approx(prima.fus_lunghezza, abs=10) and p.fus_forma == prima.fus_forma


def test_avviso_se_la_deriva_non_appoggia():
    p = esempio("Tuttala")
    p.deriva_tipo = "Centrale"
    assert any("Deriva centrale" in a for a in analizza(p).avvisi)


@pytest.mark.parametrize("b", (1200, 1600, 2400))
def test_guidato_tuttala_centrale(b):
    p = crea("Tuttala", b, *stima_misure("Tuttala", b), deriva="Centrale")
    r = analizza(p)
    assert p.deriva_tipo == "Centrale" and appoggio_deriva(p, r.m.t) > 0.9 and all(v.ok for v in bilancio(r).voci)


@pytest.mark.parametrize("cat", CATEGORIE)
def test_ogiva_ed_elica(cat):
    """Solo con il motore; l'ogiva comincia dove finisce la fusoliera, davanti o dietro secondo la configurazione."""
    p = esempio(cat)
    q = maglia_elica(p)
    if not p.motore or p.ventola:
        assert q is None
        return
    x = q.ogiva[..., 0]
    if p.config == "Canard":
        assert x.min() == pytest.approx(p.fus_lunghezza) and x.max() > p.fus_lunghezza
    else:
        assert x.max() == pytest.approx(0, abs=1e-6) and x.min() < 0
    raggio = ((q.pale[..., 1]) ** 2 + (q.pale[..., 2] - 1000 * q.elica.z) ** 2) ** 0.5
    assert 2 * raggio.max() == pytest.approx(1000 * q.elica.D, rel=0.02)


def test_ogiva_copre_il_muso_a_punta():
    p = esempio("Aliante da termica")
    p.motore = True
    assert maglia_elica(p).ogiva[..., 0].min() < 0


def test_canard_deriva_fuori_dall_elica():
    p = esempio("Canard")
    r = analizza(p)
    assert deriva_nell_elica(p) == 0 and not any("elica la tocca" in a for a in r.avvisi)
    p.fus_lunghezza -= 60
    assert any("elica la tocca" in a for a in analizza(p).avvisi)


@pytest.mark.parametrize("b,pianta_v", [(900, "Trapezia"), (1300, "Ellittica"), (2000, "Trapezia")])
def test_guidato_canard_elica_libera(b, pianta_v):
    p = crea("Canard", b, *stima_misure("Canard", b), pianta_v=pianta_v)
    assert deriva_nell_elica(p) == 0 and all(v.ok for v in bilancio(analizza(p)).voci)


def test_pchip_uguale_a_scipy():
    """La curva scritta in casa evita di caricare scipy.interpolate all'avvio, ma deve dare gli stessi valori."""
    import numpy as np
    from scipy.interpolate import PchipInterpolator
    from planedesigner.calcolo.fusoliera import Pchip
    caso = np.random.default_rng(0)
    for _ in range(300):
        n = caso.integers(2, 14)
        x, y = np.sort(caso.random(n)) + 0.01 * np.arange(n), np.round(caso.normal(size=(n, 4)), 1)      # con tratti piatti
        t = np.concatenate([x, caso.uniform(x[0], x[-1], 50)])
        assert np.allclose(Pchip(x, y)(t), PchipInterpolator(x, y)(t), atol=1e-12)


@pytest.mark.parametrize("cat", CATEGORIE)
@pytest.mark.parametrize("ka,kd", ((1.4, 1.0), (0.6, 1.5), (1.3, 0.7)))
def test_larghezza_all_ala_e_alla_deriva(cat, ka, kd):
    """Le due larghezze chieste si ritrovano esatte, il muso resta com'è e non nascono pance; altezze e quote non cambiano."""
    p = esempio(cat)
    a, d = posto_ala(p), posto_deriva(p)
    q = p.copia()
    q.fus_larg_ala = round(ka * larghezza_a(p, a), 1)
    if d is not None:
        q.fus_larg_deriva = round(kd * larghezza_a(p, d), 1)
        assert larghezza_a(q, posto_deriva(q)) == pytest.approx(q.fus_larg_deriva, abs=0.01)      # le semiali distanziate spostano di poco la coda
    assert larghezza_a(q, a) == pytest.approx(q.fus_larg_ala, abs=0.01)
    t = np.linspace(0, 1, 300)
    A, B = sezione(p, t), sezione(q, t)
    for i in (1, 2, 3):
        assert np.array_equal(A[i], B[i])
    assert A[0][0] == pytest.approx(B[0][0])
    assert larghezza(q) <= max(p.fus_larghezza, q.fus_larg_ala, q.fus_larg_deriva) * 1.001
    assert (analizza(q).m.S_bagn > analizza(p).m.S_bagn) == (ka > 1)   # più larga = più superficie bagnata


def test_larghezze_automatiche_e_salvate():
    p = esempio()
    assert larghezza(p) == p.fus_larghezza
    p.fus_larg_ala, p.fus_larg_deriva = 60.0, 25.0
    q = p.copia()
    assert (q.fus_larg_ala, q.fus_larg_deriva) == (60.0, 25.0)
    q = riscala(analizza(p), 1.5)
    assert (q.fus_larg_ala, q.fus_larg_deriva) == (90.0, 37.5)


def test_aliante_in_scala():
    """Con le proporzioni dell'ASW 28 la fusoliera segue i contorni letti sul suo tre viste (frazioni della lunghezza)."""
    from planedesigner.calcolo.fusoliera import misure_in_scala, sagome
    p = esempio("Aliante da termica")
    assert misure_in_scala(p) == {}
    p.fus_forma = "Aliante in scala"
    for a, v in misure_in_scala(p).items():
        setattr(p, a, v)
    #    posizione, larghezza, altezza
    vero = [(0.052, .0512, .0622), (0.100, .0751, .0937), (0.149, .0918, .1127), (0.222, .1005, .1229), (0.464, .0505, .0558), (0.561, .0383, .0391), (0.707, .0285, .0281), (0.829, .0231, .0228)]
    t = [q[0] for q in vero]
    a, su, giu = sagome(p, t)
    L = p.fus_lunghezza / 1000
    assert 2 * a / L == pytest.approx([q[1] for q in vero], abs=0.0015) and (su - giu) / L == pytest.approx([q[2] for q in vero], abs=0.0015)
    r = analizza(p)
    assert r.LD_max > 5 and all(v.ok for v in bilancio(r).voci)

"""Ponte verso AI Foam Cut: la geometria scritta deve ricomporre quella del progetto."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo.foamcut import esporta_foamcut, progetto_foamcut, tagli
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import CATEGORIE, Progetto, esempio


@pytest.mark.parametrize("cat", CATEGORIE)
def test_geometria_ricomposta(cat, tmp_path):
    p = esempio(cat)
    r = analizza(p)
    esporta_foamcut(r, tmp_path / "a.json")
    d = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))
    s, sez = d["wings"][0]["segments"], p.sezioni
    y = np.cumsum([q["span"] for q in s])
    ys = np.array([q.y for q in sez])
    assert y[-1] == pytest.approx(ys[-1], abs=0.05)
    if p.pianta != "Curva":                                            # tratti già dritti: restano quelli del progetto
        assert np.allclose(y, ys[1:], atol=0.01)
        assert np.allclose(np.cumsum([q["sweep"] for q in s]), [q.x_ba for q in sez[1:]], atol=0.01)
    assert np.allclose(np.cumsum([q["dih"] for q in s]), np.interp(y, 1000 * r.m.w.y, 1000 * r.m.w.z), atol=0.05)
    assert [q["washout"] for q in s] == pytest.approx(list(np.interp(y, ys, [q.svergolo for q in sez]) - sez[0].svergolo), abs=2e-3)
    assert len(d["wings"]) == len(d["cfg"]["flz"]["parts"]) == 1 + len(r.m.t.sup)
    for ala in d["wings"]:
        for c in (ala["root"], *ala["segments"]):
            assert c["profile"]["pts"][0] == pytest.approx(c["profile"]["pts"][-1], abs=1e-5)


@pytest.fixture(scope="module")
def ellittica():
    return analizza(esempio("Aliante veloce / pendio"))


@pytest.mark.parametrize("scarto", [0.2, 0.5, 1.0])
def test_tratti_entro_lo_scarto(ellittica, scarto):
    """Misurato da capo sui bordi veri: prima, con 14 sezioni tutte sulla curva, il filo tagliava fino a 3,8 mm dentro."""
    p = ellittica.p0
    for t in tagli(ellittica, scarto, 10.0):
        Y, c, x = t.vera
        assert t.scarto <= scarto * 1.01
        assert np.diff(t.y).min() >= 10.0 - 1e-6
        for vero, nodi, fuori in ((x, t.ba, -1), (x + c, t.ba + t.corda, 1)):
            d = (np.interp(Y, t.y, nodi) - vero) / np.sqrt(1 + np.gradient(vero, Y) ** 2)
            assert abs(d[Y <= (t.y_punta or Y[-1])]).max() <= scarto * 1.01
            if t.y_punta:                                             # la punta tonda resta abbondante: si toglie, non si aggiunge
                assert (fuori * d[Y >= t.y[-2]]).min() > -0.01
        assert t.y_punta is None or Y[-1] - t.y_punta < 0.08 * Y[-1] + 25
    assert p.pianta == "Curva"


def test_pochi_tratti_e_lunghi_dove_e_dritta(ellittica):
    fini, grossi = tagli(ellittica, 0.3)[0], tagli(ellittica, 1.0)[0]
    assert len(grossi.y) < len(fini.y) <= 17
    d = np.diff(fini.y)
    assert d[:3].min() > 4 * d[-3:].min()


def test_giunti_ai_cambi_di_diedro():
    p = esempio("Aliante veloce / pendio")
    p.sezioni[0].diedro, p.sezioni[1].diedro = 1.0, 6.0
    t = tagli(analizza(p))[0]
    assert abs(t.y - p.sezioni[1].y).min() < 1e-6


def test_pannelli_piatti():
    p = esempio()
    s = progetto_foamcut(analizza(p), piatta=True)["wings"][0]["segments"]
    assert all(q["dih"] == 0 for q in s)
    assert s[2]["span"] == pytest.approx(150 / np.cos(np.radians(8)), abs=0.01)


def test_progetti_salvati_prima_si_aprono():
    d = esempio().a_dict()
    for k in ("costruzione", "rivestimento", "passo_centine"):
        d.pop(k)
    assert Progetto.da_dict(d).passo_centine == 60

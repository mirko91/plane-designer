"""Il pilota disegnato accanto alla pista."""
import os
import sys
from pathlib import Path

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.interfaccia import pilota as L


def test_viste_dell_archivio():
    """L'archivio corrisponde al corpo scritto nel codice: una vista rifatta è uguale a quella salvata."""
    V = L.viste()
    assert V.shape == (len(L.SGUARDI), L.LATI, round(L.ALTO / L.PASSO), round(2 * L.MEZZO / L.PASSO), 4)
    pieno = V[..., 3] > 0
    alto = L.ALTO - pieno.any((0, 1, 3)).argmax() * L.PASSO
    assert 1.70 < alto < 1.82 and pieno.any(3)[:, :, -2].all()        # statura, e piedi a terra da ogni lato
    assert (L._vista(6, L.SGUARDI[0]) == V[0, 6]).mean() > 0.999


def test_si_vede_dal_lato_giusto():
    faccia = lambda s, k: int((L.viste()[s, k][:60, :, 3] == L.OCCHIALI).sum())
    davanti, dietro = L.scegli((0.0, 0.1), 0.0), L.scegli((0.0, 0.1), np.pi)
    assert davanti == (0, 0) and dietro == (0, L.LATI // 2) and L.scegli((1.0, 0.8), 1.0 + np.pi / 2) == (2, L.LATI // 4)
    assert faccia(*davanti) > 50 and faccia(*dietro) < 10


def test_luce():
    """Il lato verso il sole è più chiaro."""
    I = L.colora(0, 0, np.array([0.8, 0.5, 0.33]), *np.ones((3, 3)))
    m = I[..., 3] > 0
    X = np.nonzero(m)[1]
    c = I[m][:, :3].mean(1)
    assert c[X > 100].mean() > 1.15 * c[X < 100].mean()


def test_segue_il_modello():
    from types import SimpleNamespace as NS
    from planedesigner.calcolo.simulatore import Aria
    from planedesigner.interfaccia.simulatore import GIRO, _Scena
    s = NS(volo=NS(aria=Aria("Pianura", 0, 0), t=0.0), pos=np.array([20.0, 0, 21.6]), guarda=(0.0, 0.4), t_sguardo=-10.0)
    _Scena._sguardo(s)
    assert np.allclose(s.guarda, (0, np.pi / 4))
    s.pos, s.volo.t = np.array([-20.0, 1.0, 21.6]), 0.1               # passa sopra la testa: ci si gira in un attimo, non in un istante
    _Scena._sguardo(s)
    assert np.isclose(s.guarda[0], GIRO * 0.1)

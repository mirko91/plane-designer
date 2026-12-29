"""Parti mobili nel disegno 3D: ogni faccia segue la sua superficie, senza strappi."""
import numpy as np
import pytest

from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import CATEGORIE, esempio
from planedesigner.calcolo.volo import Aereo


@pytest.mark.parametrize("categoria", list(CATEGORIE))
def test_le_parti_mobili_seguono_la_loro_superficie(categoria):
    from planedesigner.interfaccia.vista3d import maglia, muovi, strisce
    r = analizza(esempio(categoria))
    a = Aereo(r)
    M = maglia(r)
    for q in M.parti:                                                 # ogni striscia sta nella metà giusta della superficie giusta
        y = a.pos[strisce(a, q.nome), 1]
        lato = M.facce[q.dove][..., 1].mean()
        assert len(y) and (q.nome.split()[-1][:4] not in ("dest", "sini") or np.all(y * lato > 0)), q.nome
    for comando in range(3):
        d = np.zeros(4)
        d[comando] = np.radians(20)
        F = muovi(M, a, a.deflessioni(*d))
        for q, (k, _, _, _) in zip([q for q in M.parti if (q.mobile != "").any()], M.giro):
            if comando == 0 and len(set(q.mobile) - {""}) > 1:
                continue                                              # tra flap e alettone il taglio si apre davvero
            _, g = np.unique(np.rint(M.facce[k].reshape(-1, 3) * 100).astype(int), axis=0, return_inverse=True)
            g, G = g.ravel(), F[k].reshape(-1, 3)
            media = np.stack([np.bincount(g, x) for x in G.T], 1) / np.bincount(g)[:, None]
            assert abs(G - media[g]).max() < 0.05, (q.nome, comando)  # i vertici in comune restano insieme
            corda = np.ptp(M.facce[q.dove][..., 0])
            assert np.sqrt(((F[k] - M.facce[k]) ** 2).sum(-1)).max() < 0.4 * corda


@pytest.mark.parametrize("categoria", ["Aliante veloce / pendio", "Acrobatico", "Tuttala", "Canard"])
def test_l_equilibrio_da_un_assetto_vicino_e_lo_stesso(categoria):
    """Partire da un angolo noto è più veloce ma deve dare il risultato della ricerca su tutta la corsa."""
    a = Aereo(analizza(esempio(categoria)))
    W = a.massa * 9.80665
    for V in (a.Vrif, 1.5 * a.Vrif):
        alfa, e, st = a.planata(V)
        assert abs(st.L / W - 1) < 1e-3 and abs(st.Cm) < 1e-3
        _, pieno = a.equilibrio(V, alfa)
        for vicino in (e, e + 4, e - 4):
            assert abs(a.equilibrio(V, alfa, vicino=vicino)[1] - pieno) < 0.15


def test_flap_e_alettoni_non_si_incrociano():
    """Ogni parte gira tutta dello stesso angolo, anche accanto al confine, dove la striscia di calcolo è a metà tra le due."""
    from planedesigner.calcolo.prestazioni import analizza
    from planedesigner.calcolo.progetto import esempio
    from planedesigner.calcolo.volo import Aereo
    from planedesigner.interfaccia.vista3d import maglia, muovi
    a = Aereo(analizza(esempio("Aliante veloce / pendio")))
    M = maglia(a.r)
    d = a.deflessioni(*np.radians([12, 0, 0, 25]))
    muovi(M, a, d)
    parti = [q for q in M.parti if q.nome]
    for q, (k, i, *_) in zip([q for q in parti if (q.mobile != "").any()], M.giro):
        if q.nome.startswith("ala "):
            for nome in ("flap", "alettoni"):
                assert np.ptp(d[i][q.mobile[k - q.dove.start] == nome]) < 1e-9


def test_punta_della_curva_senza_segmenti():
    """Disegni e STL seguono la curva anche in punta: con sezioni a passo uguale lo scarto era di quasi 5 mm."""
    from planedesigner.calcolo.esporta import stazioni
    from planedesigner.calcolo.pianta import geometria
    from planedesigner.calcolo.prestazioni import analizza
    from planedesigner.calcolo.progetto import esempio
    p = esempio("Aliante veloce / pendio")
    s = stazioni(analizza(p), 36)[0]
    y = p.sezioni[-1].y * (1 - (1 - np.linspace(0, 1, 4000)) ** 4)
    c, a = geometria(p, y)
    Y = [q.y for q in s]
    for vero, v in ((a, [q.x_ba for q in s]), (a + c, [q.x_ba + q.corda for q in s])):
        assert abs(np.interp(y, Y, v) - vero).max() < 0.8

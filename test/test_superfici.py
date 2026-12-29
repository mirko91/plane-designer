"""Superfici lisce dello STEP: seguono il profilo, non ondeggiano, hanno la curvatura continua sul naso."""
import numpy as np
import pytest
from scipy.interpolate import BSpline

from planedesigner.calcolo import superfici as Q
from planedesigner.calcolo.pianta import CURVE, aggiorna, geometria, posizioni_lisce
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.profili import carica, con_bordo
from planedesigner.calcolo.progetto import CATEGORIE, esempio

PROFILI = ["ag35", "mh32", "sd7037", "clarky", "naca0014", "mh60", "s7055", "e387", "rg15", "naca0008"]


def _curva(nome, bordo=0.0):
    q = con_bordo(carica(nome), bordo, 200.0) if bordo else carica(nome)
    K, C, e = Q.adatta([q])
    return q, BSpline(Q._nodi_pieni(K), C[0], Q.GRADO), e, K


@pytest.mark.parametrize("nome", PROFILI)
def test_segue_il_profilo(nome):
    q, s, e, K = _curva(nome, 0.5)
    assert e < 2e-4 and len(K) < 70
    t, z = Q._dati(q)
    assert (s(-1), s(1)) == pytest.approx((z[0], z[-1]), abs=1e-12)     # il bordo d'uscita è quello chiesto
    # Non ondeggia: la curva non cambia concavità più volte del profilo ricalcato
    x = np.linspace(0.25, 0.97, 300)
    for lato in (1, -1):
        d = s(lato * x)
        corda_ = np.diff(d, 2)
        segni = np.sign(corda_[abs(corda_) > 2e-8])
        assert (np.diff(segni) != 0).sum() <= 12


def test_naso_a_curvatura_continua():
    """Tangente e curvatura uguali arrivando al bordo d'attacco da sopra e da sotto."""
    for nome in PROFILI:
        _, s, _, _ = _curva(nome)
        h = 1e-7
        f = lambda t: (2 * t * s(t, 2) - 2 * s(t, 1)) / (4 * t * t + s(t, 1) ** 2) ** 1.5
        assert f(h) == pytest.approx(f(-h), rel=1e-3) and s(0, 1) > 0
        assert 0.001 < s(0, 1) ** 2 / 2 < 0.05                        # raggio del naso in corde


@pytest.mark.parametrize("cat", CATEGORIE)
def test_scarto_dal_progetto(cat):
    """Misurato su sezioni diverse da quelle usate per costruire la superficie."""
    r = analizza(esempio(cat))
    d = Q.controlla(r, Q.gusci(r))
    assert d and max(d.values()) < 0.05, d


@pytest.mark.parametrize("nome", CURVE)
def test_piante_a_curva(nome):
    p = esempio("Aliante veloce / pendio")
    p.pianta_x, p.pianta_y = (list(map(float, v)) for v in CURVE[nome])
    aggiorna(p)
    y = posizioni_lisce(p, 34)
    assert (np.diff(y) > 0).all() and y[0] == 0 and y[-1] == p.sezioni[-1].y
    assert all(abs(y - s.y).min() < 1e-9 for s in p.sezioni)
    r = analizza(p)
    G = [g for g in Q.gusci(r) if g.ala]
    assert len(G[0].pezzi) == 1 and Q.controlla(r, G)["ala destra"] < 0.08
    # I bordi della superficie stanno sulla pianta anche tra una sezione e l'altra
    X = Q.punti(G[0], 3, 300)[0][0]
    c, ba = geometria(p, np.clip(X[:, 1, 1], 0, p.sezioni[-1].y))
    dentro = X[:, 1, 1] < 0.97 * p.sezioni[-1].y
    assert X[dentro, 1, 0] - p.x_ala == pytest.approx(ba[dentro], abs=0.1)


def test_diedro_resta_una_piega():
    """Dove il diedro cambia la superficie si interrompe; dove è costante resta una sola."""
    p = esempio("Aliante veloce / pendio")
    assert len(next(g for g in Q.gusci(analizza(p)) if g.ala).pezzi) == 1
    p.sezioni[1].diedro += 5
    g = next(g for g in Q.gusci(analizza(p)) if g.ala)
    assert len(g.pezzi) == 2
    assert g.pezzi[0][0][-1] == pytest.approx(g.pezzi[1][0][0], abs=1e-9)

"""Prove di volo automatiche: devono concordare con il calcolo lineare e con le prestazioni."""
import copy
from functools import lru_cache

import numpy as np
import pytest

from planedesigner.calcolo import prove as P
from planedesigner.calcolo import stabilita as sb
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import esempio
from planedesigner.calcolo.volo import Aereo


@lru_cache(None)
def _base(c):
    return Aereo(analizza(esempio(c)))


def aereo(c):
    return copy.copy(_base(c))


def test_onda_ritrova_periodo_e_smorzamento():
    t = np.arange(0, 20, 0.01)
    for z in (0.05, 0.2, -0.03):
        w = 2 * np.pi / 5
        q = P.onda(t, np.exp(-z * w * t) * np.sin(w * (1 - z * z) ** 0.5 * t))
        assert q.esito == ("torna" if z > 0 else "cresce")
        assert q.periodo == pytest.approx(5 / (1 - z * z) ** 0.5, rel=0.02)
        assert q.zeta == pytest.approx(z, abs=0.01)
    assert P.onda(t, np.exp(0.3 * t)).esito == "diverge"
    q = P.onda(t, np.exp(-0.5 * t))
    assert q.esito == "torna" and q.meta == pytest.approx(np.log(2) / 0.5, abs=0.05)


@pytest.mark.parametrize("c", ["Aliante RES", "Aliante veloce / pendio"])
def test_colpi_come_il_calcolo_lineare(c):
    """A ogni baricentro periodo e smorzamento dei colpi sono quelli degli autovalori, trovati per altra via."""
    a = aereo(c)
    passo = 50 * a.r.m.w.cma
    ge = P._colpo_giusto(a)
    for v in P.versioni(a, "cg", passo)[:2]:
        modi = {m.nome: m for m in sb.analizza(v.a, v.a.Vrif, scansione=False).modi}
        q, d = P.equilibratore(v.a, ge), P.direzionale(v.a, 0.3 * np.degrees(a.corse()[2]))
        assert q.periodo == pytest.approx(modi["Fugoide"].periodo, rel=0.05)
        assert q.zeta == pytest.approx(modi["Fugoide"].zeta, abs=0.03)
        assert d.periodo == pytest.approx(modi["Rollio olandese"].periodo, rel=0.05)
        assert d.zeta == pytest.approx(modi["Rollio olandese"].zeta, abs=0.03)


def test_effetti_del_carico_alare():
    a = aereo("Aliante da termica")
    v = P.versioni(a, "massa", 6.0)
    assert [round(x.carico - v[1].carico, 6) for x in v] == [-6, 0, 6]
    p = [P.planata(x.a) for x in v]
    assert p[0].caduta_min < p[1].caduta_min < p[2].caduta_min
    assert p[0].V_eff < p[1].V_eff < p[2].V_eff
    s = [P.stallo(x.a) for x in v]
    for x, q in zip(v, s):
        assert q.stalla and q.ripreso
        assert q.V == pytest.approx(a.r.Vs * (x.massa / a.massa) ** 0.5, rel=0.08)
    with pytest.raises(ValueError):
        P.versioni(a, "massa", 25.0)


def test_baricentro_oltre_il_punto_neutro_non_torna():
    a = aereo("Tuttala dritta")
    v = P.versioni(a, "cg", 1000 * (a.r.m.ms + 0.02) * a.r.m.w.cma)[2]
    assert v.ms < 0
    assert P.equilibratore(v.a, 0.9).esito == "diverge"


def test_il_risultato_non_dipende_dal_passo(monkeypatch):
    a = aereo("Aliante RES")
    f = lambda: (P.direzionale(a, 8.0), P.rollio(a), P.virata(a))
    x = f()
    monkeypatch.setattr(P, "DT", 1 / 200)
    y = f()
    assert x[0].periodo == pytest.approx(y[0].periodo, rel=0.02)
    assert x[1].media == pytest.approx(y[1].media, rel=0.03)
    assert x[2].tempo == pytest.approx(y[2].tempo, rel=0.05)


@pytest.mark.parametrize("c", ["Aliante RES", "Canard", "Tuttala", "Delta"])
def test_scheda_con_ogni_configurazione(c):
    """Tutte le prove finiscono, e tabella, frasi e grafici si riempiono anche dove manca un comando o lo stallo."""
    from PySide6.QtWidgets import QApplication

    from planedesigner.interfaccia.prove import Prove
    app = QApplication.instance() or QApplication([])
    a, quote = aereo(c), []
    vv = P.esegui(a, "cg", max(round(30 * a.r.m.w.cma), 1), lambda q, t: quote.append(q))
    assert quote == sorted(quote) and quote[-1] <= 1
    w = Prove()
    w.mostra(a.r)
    w._pronto(((a.r, *w._scelta()), vv))
    assert w.t.columnCount() == 4 and w.t.rowCount() == 18
    assert all(w.t.item(i, j).text() for i in range(18) for j in range(4))
    assert w.esito.text() and len(w.g_e.curve) == 3
    app.processEvents()


def _ala(rastremazione, svergolo):
    p = esempio("Trainer / divertimento")
    fine, c0 = p.sezioni[-1].y, p.sezioni[0].corda
    for q in p.sezioni:
        q.corda, q.svergolo = c0 * (1 + (rastremazione - 1) * q.y / fine), svergolo * q.y / fine
    return Aereo(analizza(p))


def test_stallo_in_punta_anche_in_volo():
    """L'ala stalla in volo dove dice il calcolo, e se stalla in fuori cade d'ala molto di più."""
    radice, punta = (P.stallo(_ala(*q)) for q in ((1.0, -4.0), (0.4, 3.0)))
    for q in (radice, punta):
        assert q.stalla and q.dove == pytest.approx(q.calcolo.dove, abs=0.12)
        (yv, cv), (yc, cc) = q.lungo, q.calcolo.lungo
        assert np.allclose(yv, yc) and abs(cv - cc).max() < 0.12             # i due carichi lungo l'ala si sovrappongono
    assert radice.dove < 0.3 and punta.dove > 0.55
    assert punta.ala > 3 * radice.ala and punta.ala > 15

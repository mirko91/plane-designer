"""Longherone sempre dritto in pianta; disegno dell'ala a finestra intera."""
import copy
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo.asse import Asse
from planedesigner.calcolo.esporta import geometria_longherone
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import CATEGORIE, esempio

FRECCIA = ("Tuttala", "Delta", "Canard")


def _a_tre():
    """Ala trapezia dritta con una sezione in mezzo."""
    p = esempio("Trainer / divertimento")
    a, b = copy.copy(p.sezioni[0]), copy.copy(p.sezioni[-1])
    a.corda, a.x_ba, b.y, b.corda, b.diedro, b.svergolo = 300.0, 0.0, 700.0, 150.0, 0.0, 0.0
    p.long_pos = 30.0
    b.x_ba = 0.30 * (300 - 150)
    m = copy.copy(a)
    m.y, m.corda, m.x_ba = 350.0, 225.0, 22.5
    p.sezioni = [a, m, b]
    return p


# ------------------------------------------------------------------ longherone
@pytest.mark.parametrize("chi", CATEGORIE)
def test_longherone_dritto(chi):
    """Solette e anima seguono la stessa retta; senza freccia è una sola da un'estremità all'altra."""
    p = esempio(chi)
    r = analizza(p)
    G = geometria_longherone(r)
    q = G.linea
    x0 = r.m.p.x_ala
    k = G.y <= G.fine + 1e-6
    assert G.x[k] - x0 == pytest.approx(q.x(G.y[k]), abs=1e-6)
    s = r.m.p.sezioni
    ys = [v.y for v in s]
    fr = (q.x(G.y[k]) - np.interp(G.y[k], ys, [v.x_ba for v in s])) / np.interp(G.y[k], ys, [v.corda for v in s])
    assert fr[0] == pytest.approx(q.pos) and q.spostato == (abs(q.pos - p.long_pos / 100) > 1e-6) and fr.min() > 0.14 and fr.max() < 0.56
    assert q.dritto == (q.pendenza == 0) == (chi not in FRECCIA)
    assert q.fine >= 0.85 * ys[-1] and G.y[-1] == ys[-1]
    if q.dritto:                                                      # baionetta e longherone sulla stessa linea perpendicolare
        assert [v[0] for v in G.bai] == pytest.approx([x0 + q.x0] * 2, abs=1e-6)


def test_longherone_dritto_nello_step():
    from planedesigner.calcolo import step
    p = _a_tre()
    r = analizza(p)
    x = r.m.p.x_ala + p.long_pos / 100 * p.sezioni[0].corda
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    solette = [s for n, s in step._struttura(r) if n.startswith("soletta")]
    assert len(solette) == 4
    for s in solette:                                                 # in x occupa solo la sua larghezza
        b = Bnd_Box()
        BRepBndLib.AddOptimal_s(s, b)
        a, c = b.CornerMin().X(), b.CornerMax().X()
        assert c - a == pytest.approx(p.long_larg, abs=0.05) and (a + c) / 2 == pytest.approx(x, abs=0.03)


def test_spezzata_e_consiglio():
    """Bordo d'attacco spezzato: la retta resta una. Se la posizione scelta non lo permette si usa la più vicina che lo permette."""
    p = _a_tre()
    s = p.sezioni
    s[1].y, s[1].x_ba, s[1].corda, s[2].x_ba, s[2].corda = 110.0, 30.0, 290.0, 63.0, 147.0
    a = Asse(analizza(p))
    assert a.dritto and a.freccia == 0 and not a.spostato and a.intero
    p.long_pos = 60.0
    a = Asse(analizza(p))
    assert a.dritto and a.freccia == 0 and a.spostato and a.pos < 0.56
    p.long_pos = 100 * a.pos
    b = Asse(analizza(p))
    assert b.dritto and not b.spostato and b.x0 == pytest.approx(a.x0)


@pytest.mark.parametrize("tipo", ("Tubo", "Solette + anima"))
@pytest.mark.parametrize("cat, larga", (("Aliante veloce / pendio", 0.0), ("Aliante veloce / pendio", 50.0), ("Aliante da termica", 0.0)))
def test_baionetta_e_longherone_in_asse(cat, larga, tipo):
    """Dall'alto tutto sta su una linea sola da una semiala all'altra, anche con le semiali distanziate."""
    from planedesigner.calcolo import step
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    p = esempio(cat)
    p.fus_larg_ala, p.long_tipo, p.tubo_d, p.tubo_di = larga, tipo, 6.0, 4.0
    x = set()
    for nome, s in step._struttura(analizza(p)):
        b = Bnd_Box()
        BRepBndLib.AddOptimal_s(s, b, False, False)
        x.add(round((b.CornerMin().X() + b.CornerMax().X()) / 2, 1))
    assert max(x) - min(x) < 0.15


def test_tubo_finisce_tra_due_sezioni():
    p = _a_tre()
    p.long_tipo, p.tubo_d, p.tubo_di = "Tubo", 8.0, 6.0
    p.sezioni[-1].x_ba = 142.0
    r = analizza(p)
    G = geometria_longherone(r)
    assert G.linea.dritto and not G.linea.intero and 0.85 * 700 <= G.fine < 700
    assert G.tubi[-1][2][1] == pytest.approx(G.fine) and len(G.y) == 3


def test_tubo_in_un_pezzo():
    """Con il diedro costante il tubo non si spezza a ogni sezione, ma solo se resta dentro il profilo."""
    p = _a_tre()
    p.long_tipo, p.tubo_d, p.tubo_di = "Tubo", 8.0, 6.0
    G = geometria_longherone(analizza(p))
    assert len(G.tubi) == 1 and G.tubi[0][2][1] == pytest.approx(p.sezioni[-1].y)
    p.sezioni[1].diedro += 4
    assert len(geometria_longherone(analizza(p)).tubi) == 2


def test_finestra_intera_ala():
    """Nell'ala resta solo ciò che si trascina, per ogni tipo di pianta, anche mentre arrivano risultati nuovi."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from planedesigner.interfaccia.finestra import Finestra
    app = QApplication.instance() or QApplication([])
    f = Finestra()
    f.resize(1300, 850)
    f.show()
    f.lavoro.wait()
    f.vai(f.dis)
    d = f.dis
    visti = lambda: [q.isVisible() for q in (d.lav, d.barra, d.g0, d.g1, d.g2)]
    for tipo, attesi in ((0, [False, False, True, False]), (1, [False, False, True, True]), (2, [True, True, False, False])):
        d.mostra(analizza(f.p))
        d._tipo(tipo)
        f.lavoro.wait()
        d.mostra(analizza(f.p))
        assert visti() == [*attesi, True] and d.sinistra.isVisible()
        d.b_intera.click()
        app.processEvents()
        d.mostra(analizza(f.p))
        assert visti() == [*attesi, False] and not d.sinistra.isVisible() and not f.barra.isVisible()
        QTest.keyClick(d.lav if tipo == 2 else d.b_intera, Qt.Key_Escape)
        assert visti() == [*attesi, True] and d.sinistra.isVisible() and f.barra.isVisible()
    f.modificato = False
    if f.lavoro:
        f.lavoro.wait()
    f.close()

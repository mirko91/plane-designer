"""Tuttala senza freccia, a pianta trapezia o ellittica, con fusoliera e deriva fissa nelle proporzioni del Foffo: nessun direzionale in calcolo, disegno, STEP, servi e radio."""
import numpy as np
import pytest

from planedesigner.calcolo import esporta, mobili, servi, stabilita
from planedesigner.calcolo import simulatore as S
from planedesigner.calcolo.consiglia import crea, stima_misure
from planedesigner.calcolo.masse import bilancio
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import Progetto, esempio
from planedesigner.calcolo.volo import Aereo

NOME = "Tuttala dritta"


@pytest.fixture(scope="module")
def r():
    return analizza(esempio(NOME))


def test_proporzioni(r):
    """Ala trapezia con l'allungamento del Foffo (760 mm, 7,52 dm²) e la deriva alla stessa distanza: il suo 25% CMA è 171 mm dietro quello dell'ala.

    La deriva è una volta e mezza quella originale (0,353 dm², alta 61,5 mm): con la sua il modello scodinzolava."""
    w, t, k = r.m.w, r.m.t, r.p0.apertura / 760
    assert w.b**2 / w.S == pytest.approx(7.68, rel=0.02) and r.p0.pianta == "Sezioni" and len(r.p0.sezioni) == 2
    assert 100 * t.v.S / k**2 == pytest.approx(1.5 * 0.353, rel=0.03) and 1000 * t.v.b / k == pytest.approx(1.5**0.5 * 61.5, rel=0.03)
    assert 1000 * t.l_v / k == pytest.approx(171.4, rel=0.01)
    assert abs(w.x[0] + w.c[0] / 4 - w.xca) < 0.005 * w.cma           # il 25% della corda resta dritto: nessuna freccia


def test_equilibrio_e_modi(r):
    """Senza freccia equilibra il profilo: elevoni poco deflessi, oscillazioni che si smorzano, baricentro giusto senza zavorra."""
    f = r.fasi["crociera"]
    assert all(-5 < float(np.interp(k * r.V_eff, f.V, f.eq)) < 0 for k in (1, 2))
    assert abs(bilancio(r).zavorra) < 10 and all(v.ok for v in bilancio(r).voci)
    q = {m.nome: m for m in stabilita.analizza(Aereo(r), 1.5 * r.V_eff, scansione=False).modi}
    assert q["Corto periodo"].zeta > 0.3 and q["Rollio olandese"].zeta > 0.1


def test_non_pendola(r):
    """Alla velocità di volo il beccheggio lento si smorza da solo e la deriva supera la soglia dell'avviso."""
    a = Aereo(r)
    L = stabilita.linearizza(a, stabilita.assetto(a, a.Vrif))
    assert np.linalg.eigvals(L.lon).real.max() < 0 and r.m.Cn_beta > 0.02


@pytest.mark.parametrize("cat", [NOME, "Tuttala", "Trainer / divertimento"])
def test_deriva_fissa(cat):
    pytest.importorskip("OCP")
    from planedesigner.calcolo import radio, step
    p = esempio(cat)
    out = {}
    for fissa in (False, True):
        p.deriva_fissa = fissa
        r = analizza(p)
        a = Aereo(r)
        out[fissa] = (any(np.any(np.asarray(q.mobile) == "direzionale") for q in esporta.maglie_modello(r)), any(s.nome == "Direzionale" for s in servi.calcola_servi(r)), any(m.nome == "Direzionale" for m in mobili.parti_mobili(r)),
                      any(q.nome == "Direzionale" for q in radio.regolazioni(a).righe), bool(np.any(a.deflessioni(direzionale=0.3))),
                      any("direzionale" in n.lower() for n, *_ in step.parti(r, mobili=step.MOBILI[1])))
        out[fissa, "cnb"] = r.m.Cn_beta
    assert all(out[False]) and not any(out[True])
    assert out[True, "cnb"] == pytest.approx(out[False, "cnb"])       # la deriva stabilizza allo stesso modo
    assert Progetto.da_dict(p.a_dict()).deriva_fissa


@pytest.mark.parametrize("b", (760, 1500, 2400))
def test_creazione(b):
    p = crea(NOME, b, *stima_misure(NOME, b))
    r = analizza(p)
    assert p.deriva_fissa and p.pianta == "Sezioni" and p.fus_lunghezza / b == pytest.approx(0.447, rel=0.03) and p.apertura == pytest.approx(b, abs=1) and r.LD_max > 8
    assert not [a for a in r.avvisi if "cade" in a or "Deriva centrale" in a]


@pytest.mark.parametrize("pianta, deriva", [("Sezioni", "Trapezia"), ("Ellittica", "Ellittica")])
def test_pianta_scelta(pianta, deriva):
    """L'ottimizzazione non cambia il tipo di pianta: l'ellittica non diventa rettangolare, il 25% della corda resta dritto e il modello sta in equilibrio."""
    p = crea(NOME, 1500, *stima_misure(NOME, 1500), pianta=pianta, missione="Tuttofare", dimensiona_tutto=False)
    r = analizza(p)
    w = r.m.w
    assert p.pianta == ("Curva" if pianta == "Ellittica" else "Sezioni") and p.pianta_v == deriva
    assert abs(w.x[0] + w.c[0] / 4 - w.xca) < 0.005 * w.cma and abs(bilancio(r).zavorra) < 0.062 * p.massa
    c = np.interp(np.array([0.5, 0.9]) * w.semi, w.y, w.c) / w.c[0]
    if pianta == "Ellittica":                                         # un'ellisse vera ha 0,87 e 0,44
        assert 0.85 < c[0] < 0.97 and 0.42 < c[1] < 0.62
    else:
        assert c[0] - c[1] == pytest.approx(0.8 * (1 - c[0]), abs=0.02)      # cala in linea retta
    assert not [a for a in r.avvisi if "stallo parte" in a]
    a = Aereo(r)
    L = stabilita.linearizza(a, stabilita.assetto(a, a.Vrif))
    assert np.linalg.eigvals(L.lon).real.max() < 0.03                  # se il beccheggio lento cresce, raddoppia in più di 20 s


def test_guida_offre_le_due_piante():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from planedesigner.interfaccia.guida import Guida
    app = QApplication.instance() or QApplication([])
    g = Guida()
    voci = lambda: [g.pia.itemText(i) for i in range(g.pia.count())]
    riga = {g.cat.item(i).data(Qt.UserRole): i for i in range(g.cat.count())}
    assert len(voci()) > 2
    g.cat.setCurrentRow(riga[NOME])
    assert voci() == ["Trapezia", "Ellittica"] and g.pia.currentText() == "Trapezia" and not g.pia.isHidden() and g.pia_v.currentText() == "Trapezia"
    g.pia.setCurrentText("Ellittica")
    assert g.pia_v.currentText() == "Ellittica"
    g.cat.setCurrentRow(riga["Tuttala"])
    assert g.pia.isHidden()
    g.cat.setCurrentRow(riga["Aliante veloce / pendio"])
    assert len(voci()) > 2 and g.pia.currentText() == "Sovraellittica F3B / F3F"
    g.close()
    del app


@pytest.mark.parametrize("cat, pianta", [(NOME, "Sezioni"), (NOME, "Ellittica"), ("Tuttala", None)])
def test_non_cabra_da_sola(cat, pianta):
    """Modello ottimizzato a stick fermo dopo un colpo a cabrare: l'onda non cresce e non arriva allo stallo."""
    from planedesigner.calcolo import simulatore as S
    from planedesigner.calcolo.missione import onda
    r = analizza(crea(cat, 1500, *stima_misure(cat, 1500), pianta=pianta, missione="Tuttofare", mobili=True, dimensiona_tutto=False))
    assert onda(r) < -0.005 and abs(bilancio(r).zavorra) < 0.062 * r.m.p.massa and not r.avvisi
    v = S.Volo(Aereo(r), S.Aria("Pianura", 0, 0))
    v.pilotaggio = "Diretto"
    v.lancia()
    v.pos[2], V = 400.0, []
    while v.t < 40:
        v.comandi["beccheggio"] = 0.5 if 2 < v.t < 2.5 else 0.0
        v.passo()
        V.append(np.linalg.norm(v.vel) / r.Vs)
    n = len(V) // 4
    assert np.ptp(V[-n:]) < 1.02 * np.ptp(V[n:2 * n]) and min(V) > 1.05


def test_non_fa_il_delfino():
    """Quella della creazione guidata: un colpo di velocità si spegne in volo a comandi fermi, senza riempire il muso di piombo."""
    p = crea(NOME, 1500, *stima_misure(NOME, 1500))
    q = analizza(p)
    assert bilancio(q).zavorra <= 0.062 * p.massa
    v = S.Volo(Aereo(q), S.Aria("Pianura", 0, 0))
    v.pilotaggio, v.lineare = "Diretto", True
    v.lancia()
    v.pos[2], v.vel, v.derivate = 300, 1.15 * v.vel, None
    muso = []
    while v.t < 26 and not v.esito:
        v.passo()
        muso.append((v.t, np.degrees(v.assetto()[1])))
    t, m = np.array(muso).T
    assert not v.esito and np.ptp(m[t > 20]) < 0.8 * np.ptp(m[t < 6])


@pytest.mark.parametrize("cat", [NOME, "Tuttala"])
def test_dalla_tuttala_a_un_modello_con_la_coda(cat):
    from planedesigner.calcolo.prestazioni import cambia_config
    p = esempio(cat)
    p.config = "Classica"
    with pytest.raises(ValueError, match="Vht"):
        analizza(p)
    for config in ("Classica", "Canard"):
        p = esempio(cat)
        cambia_config(p, config)
        assert analizza(p).LD_max > 10 and p.vht > 0
        cambia_config(p, "Senza coda")
        assert analizza(p).LD_max > 10

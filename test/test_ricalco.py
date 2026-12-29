"""Ricalco di foto e disegni: prospettiva, scala, contorni che tornano, freccia dei piani di coda, baricentro misurato, finestra guidata."""
import copy
import functools

import numpy as np
import pytest

from planedesigner.calcolo import ricalco as RC
from planedesigner.calcolo.disegno import ANGOLO, CURVA, LINEA, LISCIO
from planedesigner.calcolo.fusoliera import RICALCATA, sagome
from planedesigner.calcolo.masse import bilancio, riscala
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import PROPOSTI, Progetto, esempio
from planedesigner.calcolo.taratura import correzione, spiega


@functools.lru_cache(None)
def _stato(c):
    S = RC.nuovo(c)
    RC.prepara(S)
    return S


def stato(c, **v):
    if "coda" in v or "deriva" in v:
        S = {**RC.nuovo(c), **v}
        RC.prepara(S)
        return S
    return {**copy.deepcopy(_stato(c)), **v}


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


# ---------------------------------------------------------------- immagini
def test_prospettiva():
    """Una griglia vista di sbieco torna a passo costante."""
    quad, lati = [(120, 60), (420, 90), (480, 330), (40, 300)], (400, 300)
    H = RC.omografia(quad, lati)
    for q, v in zip(quad, ((0, 0), (400, 0), (400, 300), (0, 300))):
        z = H @ [*q, 1]
        assert z[:2] / z[2] == pytest.approx(v, abs=1e-6)
    K = np.linalg.inv(H)
    y, x = np.mgrid[0:400, 0:540]
    Z = np.einsum("ij,jkl->ikl", H, np.stack([x, y, np.ones_like(x)]).astype(float))
    u, v = Z[0] / Z[2], Z[1] / Z[2]
    I = np.zeros((400, 540, 4), np.uint8)
    I[..., 3] = 255
    I[(u > 100) & (u < 200) & (v > 100) & (v < 250), 0] = 255        # un rettangolo di 100 x 150 mm
    J, s = RC.raddrizza(I, quad, lati)
    r = J[..., 0] > 128
    assert r.any(1).sum() / s == pytest.approx(150, abs=3) and r.any(0).sum() / s == pytest.approx(100, abs=3)
    assert r.sum() / s**2 == pytest.approx(15000, rel=0.03) and K.shape == (3, 3)


def test_prospettiva_impossibile():
    I = np.zeros((50, 50, 4), np.uint8)
    for quad in ([(0, 0), (10, 10), (20, 20), (30, 30)], [(0, 0), (40, 40), (40, 0), (0, 40)]):
        with pytest.raises(ValueError):
            RC.raddrizza(I, quad, (10, 10))


@pytest.mark.parametrize("gradi", (0, 25, 90, 200))
def test_pianta_girata(gradi):
    """Naso, coda e punte finiscono al loro posto comunque sia girata l'immagine, senza che si specchi."""
    t = np.radians(gradi)
    px = lambda x, y: [500 + 0.5 * (x * np.cos(t) - y * np.sin(t)), 500 + 0.5 * (x * np.sin(t) + y * np.cos(t))]
    S = RC.nuovo()
    S["viste"]["pianta"] = dict(naso=px(0, 0), coda=px(1000, 0), a=px(300, 700), b=px(300, -700), mm=1400)
    assert RC.lunghezza(S) == pytest.approx(1000)
    for quadro, atteso in (("ala", (700, 300)), ("fus", (300, 700))):
        T = np.array(RC.matrice(S, "pianta", quadro))
        q = T @ [*px(300, 700), 1]
        assert np.abs(q) == pytest.approx(atteso, abs=1e-6)
        assert np.linalg.det(T[:, :2]) * (1 if quadro == "ala" else -1) > 0      # v dell'ala va in giù, quella della fusoliera in su


@pytest.mark.parametrize("naso,coda", (((100, 200), (900, 200)), ((900, 200), (100, 200))))
def test_fianco_dorso_in_alto(naso, coda):
    S = RC.nuovo()
    S["viste"] = dict(pianta=dict(naso=[0, 0], coda=[0, 500], a=[0, 0], b=[0, 500], mm=1200), fianco=dict(naso=list(naso), coda=list(coda)))
    x, z = np.array(RC.matrice(S, "fianco", "fianco")) @ [(naso[0] + coda[0]) / 2, 150, 1]
    assert (x, z) == pytest.approx((600, 75))


def test_la_scala_porta_con_se_i_contorni():
    S = stato("Trainer / divertimento")
    L, b = S["tracce"]["su"][-1][0], S["tracce"]["ala"]["ba"][-1][0]
    S["viste"]["pianta"] = dict(naso=[0, 0], coda=[0, 100], a=[0, 0], b=[0, 100], mm=2 * L)
    RC.prepara(S)
    assert S["tracce"]["ala"]["ba"][-1][0] == pytest.approx(2 * b) and S["tracce"]["su"][-1][0] == pytest.approx(2 * L)


# ---------------------------------------------------------------- contorni -> progetto
@pytest.mark.parametrize("c", PROPOSTI)
def test_andata_e_ritorno(c):
    """Ricalcando il modello tipico si riottiene lo stesso modello: superfici, punto neutro, fusoliera."""
    S = stato(c)
    a, b = analizza(RC._tipico(S)), analizza(RC.progetto(S))
    p = b.p0
    assert b.m.w.S == pytest.approx(a.m.w.S, rel=0.005) and b.m.hn == pytest.approx(a.m.hn, abs=0.004) and b.m.cg == pytest.approx(a.m.cg, abs=0.0015)
    assert b.m.t.Sh == pytest.approx(a.m.t.Sh, rel=0.01) and p.fus_forma == RICALCATA
    t = np.linspace(0, 1, 60)
    for x, y in zip(sagome(a.m.p, t), sagome(b.m.p, t)):
        assert np.abs(x - y).max() < 0.05 * p.fus_altezza / 1000
    assert bilancio(b).massa == pytest.approx(p.massa, rel=0.01) and not p.verifica()
    q = Progetto.da_dict(p.a_dict())
    assert analizza(q).m.cg == pytest.approx(b.m.cg) and q.ricalco["tracce"]


@pytest.mark.parametrize("c", ("Trainer / divertimento", "Aliante veloce / pendio", "Tuttala dritta"))
def test_coda_automatica_uguale(c):
    """Per ottimizzare, le misure della coda diventano volumi: superfici e stabilità non cambiano."""
    p = RC.progetto(stato(c))
    q = RC.automatica(p)
    a, b = analizza(p), analizza(q)
    assert q.coda_auto and b.m.hn == pytest.approx(a.m.hn, abs=0.003) and b.m.Cn_beta == pytest.approx(a.m.Cn_beta, rel=0.02)


def _curvo(b, cr, x0, ct=0.3):
    y = np.array([0, 0.35, 0.7, 0.9, 1.0])
    c = cr * np.sqrt(1 - (1 - ct**2) * y**2)
    f = lambda k: [[float(u * b), float(x0 + 0.3 * (cr - v) + k * v), LISCIO, CURVA] for u, v in zip(y, c)]
    return dict(ba=f(0), bu=f(1))


def test_forme_curve():
    """Ala e piano orizzontale ellittici: restano curvi, con la superficie ricalcata."""
    S = stato("Aliante da termica")
    x = S["tracce"]["ala"]["ba"][0][1]
    S["tracce"]["ala"], S["tracce"]["h"] = _curvo(1000, 210, x), _curvo(220, 110, S["tracce"]["h"]["ba"][0][1])
    p = RC.progetto(S)
    r = analizza(p)
    assert p.pianta == "Curva" and p.pianta_h == "Spline" and p.x_ala == pytest.approx(x, abs=0.1)
    assert 100 * r.m.w.S == pytest.approx(RC.superficie(S["tracce"]["ala"])[0], rel=0.01)
    assert 100 * r.m.t.h.S == pytest.approx(RC.superficie(S["tracce"]["h"])[0], rel=0.01)


def test_deriva_in_freccia_e_avanzata():
    """La deriva ricalcata tiene freccia e posizione sue: il contorno disegnato passa per i nodi."""
    S = stato("Trainer / divertimento")
    N = S["tracce"]["v"]
    for k in ("ba", "bu"):
        N[k] = [[0.0, N[k][0][1] - 20, ANGOLO, LINEA], [220.0, N[k][1][1] + 90, ANGOLO, LINEA]]
    p = RC.progetto(S)
    r = analizza(p)
    f = next(f for f in r.m.t.sup if f.ruolo == "v")
    ba = 1000 * (f.x_ca + f.q.ba(np.array([0.0, 1.0])))
    z = 1000 * (f.z + f.q.b * np.array([0.0, 1.0]))
    assert p.freccia_v > 20 and ba == pytest.approx(np.interp(z, [q[0] for q in N["ba"]], [q[1] for q in N["ba"]]), abs=2.0) and z[1] == pytest.approx(220, abs=0.5)
    assert abs(p.deriva_x) > 5


def test_coda_a_v_e_winglet():
    S = stato("Aliante veloce / pendio", angolo_v=35.0)
    r = analizza(RC.progetto(S))
    assert "v" not in RC.servono(S) and r.m.t.diedro_v == 35 and r.m.t.pan_v.b * np.cos(np.radians(35)) * 500 == pytest.approx(S["tracce"]["h"]["ba"][-1][0], rel=0.01)
    S = stato("Tuttala", deriva="Alle estremità")
    r = analizza(RC.progetto(S))
    assert RC.servono(S) == ["ala", "fus", "v"] and r.m.t.n_derive == 2 and 100 * r.m.t.Sv == pytest.approx(RC.superficie({k: [[q[0] - v[0][0], *q[1:]] for q in v] for k, v in S["tracce"]["v"].items()})[0], rel=0.02)


def test_la_radice_si_mette_dove_si_vede():
    """Radice al fianco della fusoliera o in mezzeria: lo stesso modello, anche con i bordi inclinati e i due nodi a distanze diverse."""
    S = stato("Trainer / divertimento")
    x = S["tracce"]["ala_z"][0][0]
    S["tracce"]["ala"] = dict(ba=[[0, x, ANGOLO, LINEA], [700, x + 70, ANGOLO, LINEA]], bu=[[0, x + 260, ANGOLO, LINEA], [700, x + 190, ANGOLO, LINEA]])
    a = RC.progetto(S)
    S["tracce"]["ala"]["ba"][0][:2], S["tracce"]["ala"]["bu"][0][:2] = [60, x + 6], [45, x + 255.5]
    b = RC.progetto(S)
    assert a.x_ala == b.x_ala and [q.corda for q in a.sezioni] == [q.corda for q in b.sezioni]
    assert b.ricalco["tracce"]["ala"]["ba"][0][0] == 60


def test_tutti_i_nodi_si_muovono(app):
    """Ala e coda: ogni nodo in tutte e due le direzioni, anche alla radice (segnalato dall'utente)."""
    from planedesigner.interfaccia import ricalco as W
    d = W.Ricalco()
    RC.prepara(d.S)
    for pagina, k in ((W.ALA, "ala"), (W.ORIZZ, "h"), (W.DERIVA, "v")):
        d._vai(pagina)
        lav = d.lav[k]
        for nome in ("ba", "bu"):
            for i in range(len(lav.curve[nome])):
                u, v = lav.curve[nome][i][:2]
                lav.scelto = nome, i
                lav._sposta(np.array([u + 12, v - 7 if nome == "ba" else v + 7]))
                assert lav.curve[nome][i][:2] == pytest.approx([u + 12, v - 7 if nome == "ba" else v + 7])
        lav.scelto = "bu", len(lav.curve["bu"]) - 1                    # la punta non arriva alla radice, nemmeno trascinandola oltre
        lav._sposta(np.array([-300.0, lav.curve["bu"][-1][1]]))
        assert lav.curve["bu"][-1][0] == lav.curve["ba"][-1][0] >= lav.curve["ba"][0][0] + 20
        lav.scelto = "ba", 0
        lav._sposta(np.array([-50.0, lav.curve["ba"][0][1]]))
        assert lav.curve["ba"][0][0] == 0


def test_inverti(app, tmp_path):
    """Naso a destra nell'immagine: il contorno la segue senza specchiarla. Invertendo cambia il disegno, non le misure."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QImage
    from planedesigner.interfaccia import ricalco as W
    f = str(tmp_path / "a.png")
    i = QImage(1000, 1000, QImage.Format_RGB32)
    i.fill(0xffffffff)
    i.save(f)
    d = W.Ricalco()
    d.S["viste"] = dict(pianta=dict(file=f, naso=[900, 500], coda=[100, 500], a=[500, 100], b=[500, 900], mm=1400), fianco=dict(file=f, naso=[900, 300], coda=[100, 300]))
    RC.prepara(d.S)
    prima = copy.deepcopy(d.S["tracce"])

    def schermo(lav, *px):                                            # dove finisce un punto dell'immagine
        return np.array(lav._S(*(np.array(lav.fondo["T"]) @ [*px, 1])))
    for pagina, chiavi in ((W.FUS, ("lato", "fianco")), (W.DERIVA, ("v",)), (W.ALA, ("ala",)), (W.ORIZZ, ("h",))):
        d._vai(pagina)
        for k in chiavi:
            lav = d.lav[k]
            lav.resize(700, 400)
            if k not in ("ala", "h"):
                assert lav.senso == -1
                o, x, y = (schermo(lav, *q) for q in ((500, 300), (600, 300), (500, 400)))
                assert x[0] > o[0] and y[1] > o[1] and abs(x[1] - o[1]) < 1e-6     # l'immagine è dritta come nel file
            nodi = [lav._S(*q[:2]) for v in lav.curve.values() for q in v]
            assert lav._M(QPointF(*nodi[0])) == pytest.approx(next(iter(lav.curve.values()))[0][:2])
            s = lav.senso
            d._inverti(k)
            assert lav.senso == -s
            if k in ("lato", "ala", "h"):                             # in pianta si passa all'altra metà, senza specchiare
                T = np.array(lav.fondo["T"])[:, :2]
                dopo = [schermo(lav, *q) for q in ((500, 300), (600, 300), (500, 400))]
                assert np.linalg.det(np.array([dopo[1] - dopo[0], dopo[2] - dopo[0]])) > 0 and abs(np.linalg.det(T)) > 0
            d._inverti(k)
    assert d.S["tracce"] == prima
    v = d.viste["fianco"]
    v._scambia()
    assert v.v["naso"] == [100, 300] and not d._inverso("fianco")


def test_contorni_sbagliati():
    S = stato("Trainer / divertimento")
    S["tracce"]["su"], S["tracce"]["giu"] = S["tracce"]["giu"], S["tracce"]["su"]
    with pytest.raises(ValueError, match="dorso"):
        RC.progetto(S)
    S = stato("Jet EDF")
    for v in S["tracce"]["ala"].values():
        v[0][0], v[-1][0] = 0, 0.5
    with pytest.raises(ValueError, match="corto"):
        RC.progetto(S)
    S = stato("Trainer / divertimento")
    S["tracce"]["h"] = {k: [[q[0], q[1] - 650, *q[2:]] for q in v] for k, v in S["tracce"]["h"].items()}
    with pytest.raises(ValueError, match="vicino"):
        RC.progetto(S)


@pytest.mark.parametrize("c", ("Trainer / divertimento", "Aliante da termica"))
def test_ricalca_e_ottimizza(c):
    S = stato(c, cg=90.0)
    o = RC.modello(S, "Volo tranquillo" if c.startswith("Trainer") else "Termica")
    a, b = analizza(o.ricalcato), analizza(o.progetto)
    assert o.progetto.apertura == pytest.approx(a.p0.apertura, rel=1e-3) and o.progetto.coda_auto and not o.progetto.misure
    assert o.ottimo.costo <= 1 and b.Vs <= 1.04 * a.Vs


def test_freccia_dei_piani_di_coda():
    """Freccia e posizione della deriva non spostano il 25% CMA, e passano in riscala e STEP."""
    p = esempio("Trainer / divertimento")
    a = analizza(p)
    p.freccia_h, p.freccia_v, p.deriva_x = 15.0, 35.0, 30.0
    r = analizza(p)
    assert r.m.t.x_ca == pytest.approx(a.m.t.x_ca) and r.m.t.x_cv == pytest.approx(a.m.t.x_ca + 0.03)
    for q in (r.m.t.h, r.m.t.v):
        u = np.linspace(0, 1, 4001)
        c = q.corda(u)
        assert np.trapezoid(c * (q.ba(u) + c / 4), u) / np.trapezoid(c, u) == pytest.approx(0, abs=1e-6)
    assert riscala(r, 2.0).deriva_x == 60


# ---------------------------------------------------------------- baricentro
def test_correzione_torna():
    """Aggiungendo il piombo proposto, o spostando la batteria, il baricentro arriva davvero dove deve."""
    p = RC.progetto(stato("Trainer / divertimento", cg=125.0, massa=1500.0, batteria=200.0))
    r = analizza(p)
    k = correzione(r)
    assert k.in_muso and k.ms < k.margine and k.cg == 125 and bilancio(r).massa == pytest.approx(1500, abs=2)
    assert (1500 * 125 + k.piombo * k.x_piombo) / (1500 + k.piombo) == pytest.approx(k.voluto)
    assert 125 + 200 * k.sposta / 1500 == pytest.approx(k.voluto)
    assert "piombo" in spiega(k) and "Batteria" in spiega(k)
    assert k.avanti < k.voluto < k.indietro < k.neutro
    dietro = correzione(r, cg=k.neutro + 5)
    assert dietro.ms < 0 and "instabile" in spiega(dietro)
    assert not correzione(r, cg=k.avanti - 10).in_muso


def test_le_masse_seguono_il_baricentro_misurato():
    b = bilancio(analizza(RC.progetto(stato("Trainer / divertimento", cg=115.0, massa=1500.0))))
    assert b.x - analizza(RC.progetto(stato("Trainer / divertimento"))).m.p.x_ala == pytest.approx(115, abs=2)


# ---------------------------------------------------------------- finestra
def _aspetta(app, d, i):
    import time
    t = time.time()
    while (d.pagine.currentIndex() != i or d.lavoro.isRunning()) and time.time() - t < 60:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def test_finestra(app, tmp_path):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtTest import QTest
    from planedesigner.interfaccia import ricalco as W
    i = QImage(600, 800, QImage.Format_RGB32)
    i.fill(QColor("white"))
    i.save(str(tmp_path / "a.png"))
    d = W.Ricalco()
    d.resize(1100, 760)
    d.show()
    d._avanti()
    d.viste["pianta"].carica(str(tmp_path / "a.png"))
    d.viste["pianta"].mm.setValue(1400)
    f = d.viste["pianta"].foto
    a = f._S(f.punti["naso"]).toPoint()
    prima = f.punti["naso"][1]
    QTest.mousePress(f, Qt.LeftButton, Qt.NoModifier, a)
    QTest.mouseMove(f, a - QPoint(0, 20))
    QTest.mouseRelease(f, Qt.LeftButton, Qt.NoModifier, a - QPoint(0, 20))
    assert d.S["viste"]["pianta"]["naso"][1] < prima - 5
    d._avanti()
    d.viste["fianco"].b_stessa.click()
    assert d.S["viste"]["fianco"]["file"] == str(tmp_path / "a.png")
    d._avanti()
    lav = d.lav["ala"]
    app.processEvents()
    assert d.pagine.currentIndex() == W.ALA and lav.img is not None and d.S["tracce"]["su"][-1][0] == pytest.approx(RC.lunghezza(d.S))
    q = QPoint(*(int(v) for v in lav._S(*lav.curve["bu"][-1][:2])))
    ex = d.S["tracce"]["ala"]["bu"][-1][1]
    QTest.mousePress(lav, Qt.LeftButton, Qt.NoModifier, q)
    QTest.mouseMove(lav, q - QPoint(0, 30))
    QTest.mouseRelease(lav, Qt.LeftButton, Qt.NoModifier, q - QPoint(0, 30))
    assert d.S["tracce"]["ala"]["bu"][-1][1] < ex - 5
    for atteso in (W.FUS, W.ORIZZ, W.DERIVA, W.DATI):
        d._avanti()
        d.grab()
        assert d.pagine.currentIndex() == atteso
    d.cg.setValue(100)
    d._avanti()
    _aspetta(app, d, W.FINE)
    assert d.progetto.ricalco["cg"] == 100 and d.progetto.misure["cg"] == 100 and "100 mm" in d.t_cg.text()
    assert d.progetto.pianta_dis["img"]["T"]
    e = W.Ricalco(aperto=d.progetto)
    assert not e.b_riprendi.isHidden()
    e._riprendi()
    assert e.S["tracce"] == d.progetto.ricalco["tracce"] and e.cg.value() == 100
    e.cat.setCurrentText("Tuttala dritta")                            # senza coda la pagina del piano orizzontale non serve
    assert not e._attivo(W.ORIZZ) and e.S["viste"]


def test_ottimizzando_si_vede_anche_il_baricentro_misurato(app):
    from planedesigner.interfaccia import ricalco as W
    d = W.Ricalco()
    d.S.update(stato("Trainer / divertimento", cg=130.0))
    d._scrivi()
    d.fare.setCurrentIndex(1)
    d._vai(W.DATI)
    d._avanti()
    _aspetta(app, d, W.FINE)
    assert "130 mm" in d.t_cg.text() and "ottimizzato" in d.t_cg.text() and d.progetto.versioni[0]["nome"] == "Ricalcato"


def test_step_con_la_coda_in_freccia(tmp_path):
    pytest.importorskip("OCP")
    from planedesigner.calcolo import step
    p = esempio("Trainer / divertimento")
    p.freccia_h, p.freccia_v = 15.0, 35.0
    a, r = step.parti(analizza(esempio("Trainer / divertimento"))), step.parti(analizza(p))
    assert len(r) == 3                                                # la freccia fa scorrere le sezioni: il volume resta uguale
    assert [step.volume(q[1]) for q in r] == pytest.approx([step.volume(q[1]) for q in a], rel=2e-3)
    assert step.esporta_step(analizza(p), tmp_path / "x.step") == 3


def test_deriva_sulla_lavagna_alzata(app):
    """Con u verso l'alto andata e ritorno tra schermo e misure coincidono."""
    from PySide6.QtCore import QPointF
    from planedesigner.interfaccia.lavagna import Lavagna
    lav = Lavagna("", alzata=True)
    lav.resize(600, 500)
    lav.metti(dict(ba=[[0, 100, ANGOLO, LINEA], [200, 150, ANGOLO, LINEA]], bu=[[0, 300, ANGOLO, LINEA], [200, 260, ANGOLO, LINEA]]), {})
    a, b = lav._S(200, 150), lav._S(0, 300)
    assert a[1] < b[1] and a[0] < b[0] and lav._M(QPointF(*a)) == pytest.approx([200, 150])

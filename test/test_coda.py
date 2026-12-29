"""Coda ellittica: geometria, cerniera dritta, calcolo ed esportazioni."""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo import coda as K
from planedesigner.calcolo import esporta as X
from planedesigner.calcolo.foamcut import progetto_foamcut
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import CATEGORIE, Progetto, esempio


def ellittica(cat="Aliante da termica", **k):
    p = esempio(cat)
    p.pianta_h = p.pianta_v = "Ellittica"
    for a, v in k.items():
        setattr(p, a, v)
    return p


def test_formule_ellisse():
    """Superficie, CMA e posizione del 25% CMA contro l'integrazione numerica."""
    q = K.Ellisse.da_area(0.05, 5.0, 0.57)
    u = np.linspace(0, 1, 200001)
    m = lambda f: float(((f[1:] + f[:-1]) / 2 * np.diff(u)).sum())
    c = q.corda(u)
    assert q.S == pytest.approx(0.05) and q.AR == pytest.approx(5)
    assert q.b * m(c) == pytest.approx(q.S, rel=1e-6) and m(c * c) / m(c) == pytest.approx(q.cma, rel=1e-6)
    assert m(c * (q.ba(u) + c / 4)) == pytest.approx(0, abs=1e-9)            # il 25% CMA è l'origine
    assert np.ptp(q.ba(u) + 0.57 * c) < 1e-12                               # cerniera dritta
    assert c[-1] == pytest.approx(0.1 * c[0]) and q.ct == pytest.approx(c[-1])
    s = q.stazioni(20)
    assert s[0] == 0 and s[-1] == 1 and (np.diff(s) > 0).all()


@pytest.mark.parametrize("cat", CATEGORIE)
def test_stessi_volumi_della_trapezia(cat):
    a, b = analizza(esempio(cat)), analizza(ellittica(cat))
    assert (b.m.t.vht, b.m.t.vvt) == pytest.approx((a.m.t.vht, a.m.t.vvt))
    # Il canard porta sempre: le punte strette, a Re bassissimi, pesano di più e con 7 strisce la differenza è sovrastimata
    canard = cat == "Canard"
    assert b.m.hn == pytest.approx(a.m.hn, abs=0.02) and b.LD_max == pytest.approx(a.LD_max, rel=0.08 if canard else 0.03)
    assert b.Vs == pytest.approx(a.Vs, rel=0.10 if canard else 0.02)
    s = b.m.R.strisce
    if b.m.t.tipo not in ("A V", "Senza coda"):                              # le strisce coprono la superficie vera
        i = b.m.s_orizz
        assert float(np.sum(s["corda"][i] * s["ds"][i])) == pytest.approx(b.m.t.h.S, rel=0.015)


@pytest.mark.parametrize("cat", CATEGORIE)
def test_stl_chiusi_e_volume(cat):
    r = analizza(ellittica(cat))
    for nome, an in X.anelli_modello(r).items():
        e = Counter()
        for t in X.solido(an).round(5):
            for i in range(3):
                e[(tuple(t[i]), tuple(t[(i + 1) % 3]))] += 1
        assert all(e[(b, a)] == n for (a, b), n in list(e.items())), nome


def test_piano_calettato_resta_piano():
    """Con il calettamento le corde di tutte le sezioni stanno nello stesso piano."""
    r = analizza(ellittica())
    an = np.array(X.anelli_modello(r)["stabilizzatore destro"])
    naso, coda = an[:, (an.shape[1] - 1) // 2], (an[:, 0] + an[:, -1]) / 2
    P = np.concatenate([naso, coda])
    k = np.polyfit(P[:, 0], P[:, 2], 1)
    assert abs(r.calett) > 0.3 and np.ptp(P[:, 2] - np.polyval(k, P[:, 0])) < 0.02


def test_misure_manuali_e_tutto_mobile():
    p = ellittica(coda_auto=False, bh=500, crh=120, bv=200, crv=150)
    t = analizza(p).m.t
    assert (t.h.b, t.h.cr, t.v.b, t.v.cr) == pytest.approx((0.5, 0.12, 0.2, 0.15))
    assert analizza(ellittica(tutto_mobile=True)).m.t.h.rif == 0.25
    assert analizza(ellittica(coda_tipo="A V", tutto_mobile=True)).m.t.pan_v.rif == pytest.approx(0.57)


def test_foamcut_e_pianta(tmp_path):
    r = analizza(ellittica())
    h = r.m.t.h
    ala = next(w for w in progetto_foamcut(r)["wings"] if w["name"] == "Stabilizzatore")
    assert sum(s["span"] for s in ala["segments"]) == pytest.approx(500 * h.b, abs=0.1)
    c, x = np.array([ala["root"]["chord"]] + [s["chord"] for s in ala["segments"]]), np.cumsum([0] + [s["sweep"] for s in ala["segments"]])
    h = np.array([ala["segments"][0]["hingePct"]] + [s["hingePctTip"] for s in ala["segments"]])
    assert np.ptp(x + (1 - h / 100) * c) < 0.05                       # cerniera dritta anche se i giunti stanno poco fuori dalla curva
    X.esporta_dxf_pianta(r, tmp_path / "p.dxf")


def test_modello_guidato():
    from planedesigner.calcolo.consiglia import crea, stima_misure
    for cat in CATEGORIE:
        b = esempio(cat).apertura
        p = crea(cat, b, *stima_misure(cat, b), dimensiona_tutto=False, pianta_h="Ellittica", pianta_v="Ellittica")
        assert all(isinstance(s.q, K.Ellisse) for s in analizza(p).m.t.sup), cat
        assert crea(cat, b, *stima_misure(cat, b), dimensiona_tutto=False).pianta_v == esempio(cat).pianta_v


def test_progetti_salvati_prima_restano_trapezi():
    d = json.loads(json.dumps(esempio().a_dict()))
    d.pop("pianta_h"), d.pop("pianta_v")
    assert Progetto.da_dict(d).pianta_h == "Trapezia"


@pytest.mark.parametrize("cat,tipo", [("Aliante da termica", "Convenzionale"), ("Aliante veloce / pendio", "A V"), ("Tuttala", None)])
def test_step(cat, tipo):
    pytest.importorskip("OCP")
    from OCP.BRepCheck import BRepCheck_Analyzer
    from planedesigner.calcolo.step import LATI, parti, volume
    p = ellittica(cat)
    p.coda_tipo = tipo or p.coda_tipo
    r = analizza(p)
    stl = {k: X.solido(a) for k, a in X.anelli_modello(r).items() if not k.startswith("ala")}
    viste = 0
    for nome, s, _ in parti(r, bordo=0.1, lati=LATI[1]):
        if nome in stl:
            T = stl[nome]
            viste += 1
            assert BRepCheck_Analyzer(s).IsValid(), nome
            assert volume(s) == pytest.approx(np.einsum("ij,ij->i", T[:, 0], np.cross(T[:, 1], T[:, 2])).sum() / 6, rel=0.04), nome
    assert viste == len(stl) >= 2


@pytest.mark.parametrize("cat", CATEGORIE)
def test_parti_mobili_nel_disegno(cat):
    """Le facce mobili stanno dietro la cerniera, nel tratto giusto, e hanno la superficie prevista."""
    r = analizza(esempio(cat))
    p, w = r.m.p, r.m.w
    maglie = {q.nome: q for q in X.maglie_modello(r)}
    assert set(maglie) == set(X.anelli_modello(r))
    pianta = lambda F: abs(np.cross(F[:, 2] - F[:, 0], F[:, 3] - F[:, 1])[:, 2]).sum() / 4e6       # dorso più ventre
    q = maglie["ala destra"]
    if p.senza_alettoni:
        assert not (q.mobile != "").any()
        return
    e = np.linspace(p.alettone_da, p.alettone_a, 2001) / 100
    c = r.m.cerniere.corda_mobile(e * w.b / 2)                        # la cerniera è dritta: la percentuale di corda cambia lungo l'ala
    atteso = ((c[1:] + c[:-1]) / 2).sum() * (e[1] - e[0]) * w.b / 2
    al = q.mobile == ("elevoni" if p.senza_coda else "alettoni")
    assert pianta(q.facce[al]) == pytest.approx(atteso, rel=0.02)
    y = q.facce[al][..., 1] / q.facce[..., 1].max()
    assert y.min() == pytest.approx(p.alettone_da / 100, abs=2e-3) and y.max() == pytest.approx(p.alettone_a / 100, abs=2e-3)
    assert ("flap" in q.mobile) == (not p.senza_coda and any((p.flap_termica, p.flap_crociera, p.flap_veloce)))
    for nome, q in maglie.items():
        if nome == "deriva" and p.deriva_fissa:
            assert not q.tagli.any() and not (q.mobile != "").any()
            continue
        assert q.tagli.any() and (q.mobile != "").any() and (q.mobile == "").any(), nome


def test_stabilizzatore_tutto_mobile_nel_disegno():
    p = esempio("Aliante da termica")
    p.coda, p.tutto_mobile = "Convenzionale", True
    q = next(q for q in X.maglie_modello(analizza(p)) if q.nome == "stabilizzatore destro")
    assert set(q.mobile) == {"stabilizzatore mobile"} and not q.tagli.any()


def test_coda_come_ala():
    """L'ala che diventa ellittica porta con sé la coda; se l'ala non cambia tipo resta la scelta dell'utente."""
    from planedesigner.calcolo.pianta import CURVE, coda_come_ala
    def cambia(p, curva):
        q = p.copia()
        q.pianta = "Curva" if curva else "Sezioni"
        if curva:
            q.pianta_x, q.pianta_y = (list(v) for v in CURVE[curva])
        coda_come_ala(q, p)
        return q
    a = esempio()
    b = cambia(a, "Ellittica")
    assert (b.pianta_h, b.pianta_v) == ("Ellittica", "Ellittica")
    b.pianta_v = "Trapezia"
    assert cambia(b, "Sovraellittica F3B / F3F").pianta_v == "Trapezia"
    assert cambia(b, None).pianta_h == cambia(b, "Rastremata tonda").pianta_h == "Trapezia"
    a.coda_tipo = "A T"
    b = cambia(a, "Ellittica")
    assert (b.pianta_h, b.pianta_v) == ("Ellittica", "Trapezia")          # la deriva regge lo stabilizzatore in punta
    assert cambia(esempio("Tuttala"), "Ellittica").pianta_v == "Trapezia"


def test_coda_come_ala_misure_a_mano():
    from planedesigner.calcolo.pianta import coda_come_ala
    a = esempio()
    a.coda_auto = False
    b = a.copia()
    b.pianta = "Curva"
    coda_come_ala(b, a)
    ta, tb = analizza(a).m.t, analizza(b).m.t
    assert tb.h.S == pytest.approx(ta.h.S, rel=0.002) and tb.v.S == pytest.approx(ta.v.S, rel=0.002) and tb.h.b == ta.h.b


@pytest.mark.parametrize("cat", ["Aliante da termica", "Motoaliante"])
def test_coda_a_v_stabile_come_la_convenzionale(cat):
    m = []
    for tipo in ("Convenzionale", "A V"):
        p = esempio(cat)
        p.coda_tipo = tipo
        m.append(analizza(p).m)
    assert m[1].hn == pytest.approx(m[0].hn, abs=0.025)
    assert m[1].Cn_beta == pytest.approx(m[0].Cn_beta, rel=0.08)


def test_coda_a_v_progetti_salvati_prima():
    d = esempio("Aliante veloce / pendio").a_dict()
    assert "v_efficacia" not in d
    assert Progetto.da_dict({**d, "v_efficacia": False}).coda_tipo == "A V"


def test_spline():
    """Curva di Bézier dell'ellisse: stesse grandezze della coda ellittica a meno dell'1%, cerniera dritta e formule uguali all'integrale."""
    e, q = K.Ellisse.da_area(0.05, 5.0, 0.57), K.Spline.da_curva(0.5, 0.57, ([0, 0.5523, 1, 1], [1, 1, 0.5523, 0.10]), S=0.05)
    assert q.S == pytest.approx(0.05) and q.AR == pytest.approx(5) and (q.cr, q.cma) == pytest.approx((e.cr, e.cma), rel=0.03)
    u = np.linspace(0, 1, 200001)
    c = q.corda(u)
    assert np.trapezoid(c * (q.ba(u) + c / 4), u) == pytest.approx(0, abs=1e-6) and np.ptp(q.ba(u) + 0.57 * c) < 1e-12
    s = q.stazioni(20)
    assert s[0] == 0 and s[-1] == 1 and (np.diff(s) > 0).all() and q.ct == pytest.approx(0.1 * q.cr)


@pytest.mark.parametrize("coda", ("Convenzionale", "A V", "A T"))
def test_spline_nel_progetto(coda, tmp_path):
    """Una curva qualunque arriva a calcolo, STEP e taglio a filo; i volumi di coda restano quelli scelti e il file la conserva."""
    from planedesigner.calcolo import superfici as Q
    p = esempio()
    p.coda_tipo, p.pianta_h, p.pianta_v = coda, "Spline", "Spline"
    p.curva_h, p.curva_v = [[0, 0.5, 1, 1], [1, 1.1, 0.8, 0.2]], [[0, 0.3, 0.8, 1, 1], [1, 0.9, 0.9, 0.7, 0.4]]
    p.salva(tmp_path / "p.json")
    p = Progetto.apri(tmp_path / "p.json")
    r, t = analizza(p), analizza(esempio()).m.t
    h = r.m.t.pan_v or r.m.t.h
    assert isinstance(h, K.Spline) and h.ct / h.cr == pytest.approx(0.2) and h.corda(0.15) > h.corda(0)
    if coda == "Convenzionale":
        assert (r.m.t.vht, r.m.t.vvt) == pytest.approx((t.vht, t.vvt))
    G = Q.gusci(r)
    assert max(v for k, v in Q.controlla(r, G).items() if not k.startswith("ala")) < 0.15
    assert progetto_foamcut(r)["wings"]


def test_la_spline_non_segue_l_ala():
    """L'ha disegnata l'utente: cambiando la pianta dell'ala resta com'è."""
    from planedesigner.calcolo.pianta import coda_come_ala
    a = esempio()
    a.pianta_h = "Spline"
    b = a.copia()
    b.pianta = "Curva"
    coda_come_ala(b, a)
    assert (b.pianta_h, b.pianta_v) == ("Spline", "Ellittica")

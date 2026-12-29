"""Pianta a curva, scambio con PlanformCreator2 e coda a V."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo import esporta as X
from planedesigner.calcolo import disegno as D
from planedesigner.calcolo.ottimizza import ottimizza_ala
from planedesigner.calcolo.pianta import aggiorna, bezier, da_sezioni, efficienza_pianta, espandi, geometria, leggi_pc2, scrivi_pc2
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.profili import carica
from planedesigner.calcolo.progetto import Progetto, esempio


def curva(**k):
    p = esempio("Aliante veloce / pendio")
    for a, v in k.items():
        setattr(p, a, v)
    aggiorna(p)
    return p


def test_ellisse():
    """Il punto 0,5523 approssima il quarto di ellisse entro lo 0,03%."""
    x = np.linspace(0, 0.98, 50)
    assert np.allclose(bezier([0, 0.5523, 1, 1], [1, 1, 0.5523, 0], x), np.sqrt(1 - x * x), atol=2e-3)
    c = np.cos(np.linspace(0.01, np.pi - 0.01, 300))
    assert efficienza_pianta(c, np.sqrt(1 - c * c)) == pytest.approx(1, abs=1e-3)


def test_cerniera_dritta():
    p = curva(pianta_freccia=0.0)
    y = np.linspace(0, p.sezioni[-1].y, 40)
    c, x = geometria(p, y)
    assert np.ptp(x + 0.75 * c) < 1e-6 and x[0] == pytest.approx(0)


def test_indipendenza_dal_numero_di_sezioni():
    E = []
    for n in (10, 14, 40):
        r = analizza(curva(pianta_n=n))
        E.append((r.LD_max, r.Vs, r.m.cg))
    assert np.allclose(E[0], E[2], rtol=0.02) and np.allclose(E[1], E[2], rtol=0.01)


def test_superficie_conservata():
    p = esempio()
    S = analizza(p).m.w.S
    p.pianta = "Curva"
    da_sezioni(p)
    aggiorna(p)
    p.pianta_n = 40
    assert analizza(p).m.w.S == pytest.approx(S, rel=0.005)


def test_profilo_misto():
    a, b = carica("mh32"), carica("mh30")
    m = carica("mh32|mh30|0.5000")
    assert min(a.spessore, b.spessore) <= m.spessore <= max(a.spessore, b.spessore)
    k = dict(ncrit=9)
    cd = [float(np.ravel(q.cd_da_cl(np.array([0.4]), np.array([2e5]), **k))[0]) for q in (a, b, m)]
    assert cd[2] == pytest.approx((cd[0] + cd[1]) / 2)
    vero = float(np.ravel(m.vero.cd_da_cl(np.array([0.4]), np.array([2e5]), **k))[0])
    assert cd[2] == pytest.approx(vero, rel=0.05)


def test_pc2_andata_e_ritorno(tmp_path):
    p = curva(pianta_freccia=2.0)
    p.sezioni[2].svergolo = -1.0
    scrivi_pc2(tmp_path / "a.pc2", p)
    q, note = leggi_pc2(tmp_path / "a.pc2", esempio())
    assert not note
    assert np.allclose([(s.y, s.corda, s.x_ba, s.diedro, s.svergolo) for s in q.sezioni], [(s.y, s.corda, s.x_ba, s.diedro, s.svergolo) for s in p.sezioni], atol=0.05)
    t = esempio()                                                      # anche le ali a trapezi con bordo d'attacco spezzato
    scrivi_pc2(tmp_path / "b.pc2", t)
    q, _ = leggi_pc2(tmp_path / "b.pc2", esempio("Trainer / divertimento"))
    assert np.allclose([(s.y, s.corda, s.x_ba, s.diedro) for s in q.sezioni], [(s.y, s.corda, s.x_ba, s.diedro) for s in t.sezioni], atol=0.05)


def test_pc2_modello_f3b(tmp_path):
    """Valori di riferimento letti dal vero PlanformCreator2 5.1 sul suo modello F3B."""
    d = dict(pc2_version=2, wing_name="F3B", halfspan=1470, chord_root=230, sweep_angle=0, chord_distribution=dict(chord_style="Bezier", px=[0, .55, 1, 1], py=[1, 1, .584092, .021395]),
             chord_reference=dict(p0y=.75, p1y=.75), reference_line=dict(px=[0, 1], py=[0, 0]), wingSections=[dict(xn=0), dict(xn=.068027), dict(xn=.408163), dict(cn=.55), dict(cn=.33), dict(xn=1)])
    (tmp_path / "f.pc2").write_text(json.dumps(d))
    q, note = leggi_pc2(tmp_path / "f.pc2", esempio())
    assert np.allclose([s.corda for s in q.sezioni[:3]], [230, 229.51, 211.15], atol=0.3)
    assert np.allclose([s.x_ba for s in q.sezioni[:3]], [0, 0.37, 14.14], atol=0.3)
    assert any("punta" in n for n in note)


def test_esportazioni(tmp_path):
    r = analizza(curva())
    n = X.esporta_dxf_centine(r, tmp_path / "c.dxf")
    assert 15 < n < 30
    X.esporta_dxf_pianta(r, tmp_path / "p.dxf")
    V = lambda k: np.einsum("ij,ij->i", (T := X.solido(X.anelli_modello(r, k)["ala destra"]))[:, 0], np.cross(T[:, 1], T[:, 2])).sum() / 6
    assert V(36) == pytest.approx(V(80), rel=0.01)


def test_ottimizza_curva():
    o = ottimizza_ala(curva(), "Massima efficienza", corda_min=70, valutazioni=40)
    assert o.progetto.pianta == "Curva" and o.dopo.LD_max >= o.prima.LD_max


@pytest.mark.parametrize("tipo", ["sezioni", "curva", "disegnata"])
@pytest.mark.parametrize("obiettivo", ["Minima caduta", "Velocità"])
def test_ottimizza_tiene_una_forma_normale(tipo, obiettivo):
    """Corde e svergolamento calano verso la punta, anche partendo da un'ala disegnata con la punta più larga del centro."""
    p = curva() if tipo == "curva" else esempio("Aliante da termica")
    if tipo == "disegnata":
        N, b2, k = D.disegna_da_sezioni(p), p.sezioni[-1].y, p.sezioni[0].corda
        N["bu"][-1][1] += 0.6
        D.applica_ala(p, *[[[v[0] * b2, v[1] * k, v[2], v[3]] for v in N[c]] for c in ("ba", "bu")])
        aggiorna(p)
        assert p.sezioni[-1].corda > p.sezioni[0].corda
    prima = [(s.y, s.corda) for s in p.sezioni]
    S = lambda s: sum((b[0] - a[0]) * (a[1] + b[1]) for a, b in zip(s, s[1:]))
    q = ottimizza_ala(p, obiettivo, V_rif=15, corda_min=60, svergolo=True, valutazioni=60).progetto
    c = [s.corda for s in espandi(q).sezioni if s.y < 0.95 * q.sezioni[-1].y]
    assert c[-1] < c[0] and (tipo == "disegnata" or np.diff(c).max() < 0.5)
    assert np.diff([s.svergolo for s in q.sezioni]).max() < 0.03
    assert tipo == "disegnata" or abs(S([(s.y, s.corda) for s in q.sezioni]) / S(prima) - 1) < 0.28


@pytest.mark.parametrize("gradi", [30.0, 42.0])
def test_angolo_coda_a_v(gradi):
    p = esempio()
    p.coda_tipo, p.diedro_vcoda = "A V", gradi
    t = analizza(p).m.t
    assert t.diedro_v == pytest.approx(gradi)
    a = np.radians(gradi)
    S = t.pan_v.S
    q = Progetto.da_dict(esempio().a_dict())
    c = analizza(q).m.t
    # L'angolo imposto dà l'effetto che manca di più; l'altra resta in eccesso
    assert min(S * np.cos(a) ** 2 / c.h.S, S * np.sin(a) ** 2 / c.v.S) == pytest.approx(1, abs=0.02)
    p.diedro_vcoda = 10
    assert p.verifica()

"""STEP: solidi validi con poche facce, volumi giusti, lati speculari, nomi conservati alla rilettura."""
import numpy as np
import pytest

pytest.importorskip("OCP")
from OCP.BRepCheck import BRepCheck_Analyzer

from planedesigner.calcolo import esporta as X
from planedesigner.calcolo.prestazioni import analizza, tratti_mobili
from planedesigner.calcolo.progetto import CATEGORIE, esempio
from planedesigner.calcolo.step import LATI, MOBILI, ErroreStep, esporta_step, facce, parti, volume


def _vol(T):
    return np.einsum("ij,ij->i", T[:, 0], np.cross(T[:, 1], T[:, 2])).sum() / 6


def _solidi(r, **k):
    P = {n: s for n, s, _ in parti(r, **k)}
    assert all(BRepCheck_Analyzer(s).IsValid() for s in P.values())
    return P


@pytest.mark.parametrize("cat", CATEGORIE)
def test_solidi(cat, tmp_path):
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    r = analizza(esempio(cat))
    k = dict(lati=LATI[1], bordo=0.1, fusoliera=True, struttura=True, riferimenti=True)
    P = _solidi(r, **k)
    stl = {n: X.solido(a) for n, a in X.anelli_modello(r, 60).items()}
    for nome, T in stl.items():
        assert volume(P[nome]) == pytest.approx(_vol(T), rel=0.01), nome
        assert facce(P[nome]) <= 2 + 3 * max(1, len(r.p0.sezioni) - 1), nome
    assert volume(P["fusoliera"]) == pytest.approx(_vol(X.solido_fusoliera(r.m.p)), rel=0.03)
    f = tmp_path / "m.step"
    assert esporta_step(r, f, **k) == len(P)
    testo = f.read_text(errors="replace")
    assert "fusoliera" in testo and "ala destra" in testo and "SI_UNIT(.MILLI.,.METRE.)" in testo
    rd = STEPControl_Reader()
    rd.ReadFile(str(f))
    rd.TransferRoots()
    ex, n = TopExp_Explorer(rd.OneShape(), TopAbs_SOLID), 0
    while ex.More():
        n += 1
        ex.Next()
    assert n == sum(1 for q in P if not q.startswith("cerniera"))


@pytest.mark.parametrize("cat", ["Aliante da termica", "Aliante veloce / pendio", "Acrobatico", "Tuttala"])
def test_un_solo_solido(cat):
    """Da punta a punta: stesso volume delle due metà, senza facce in mezzeria, specchio esatto."""
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    r = analizza(esempio(cat))
    A, B, D = (_solidi(r, coda=False, lati=v) for v in LATI)
    assert list(A) == ["ala"] and list(B) == ["ala destra", "ala sinistra"] and list(D) == ["ala destra"]
    assert volume(A["ala"]) == pytest.approx(2 * volume(D["ala destra"]), rel=3e-5)      # volumi calcolati per integrazione
    assert volume(B["ala destra"]) == pytest.approx(volume(B["ala sinistra"]), rel=1e-9)
    assert facce(A["ala"]) == 2 * facce(D["ala destra"]) - 2
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(A["ala"], g, 1e-6)
    assert g.CentreOfMass().Y() == pytest.approx(0, abs=1e-3)


@pytest.mark.parametrize("cat", ["Aliante da termica", "Aliante veloce / pendio", "Tuttala", "Trainer / divertimento"])
def test_superfici_mobili(cat):
    """Ala tagliata più parti mobili = ala intera; senza superfici mobili resta solo la parte fissa."""
    r = analizza(esempio(cat))
    f = lambda **k: _solidi(r, lati=LATI[1], **k)
    intera, sep, senza = f(), f(mobili=MOBILI[1], gioco=0, smussi=False), f(mobili=MOBILI[2])
    extra = set(sep) - set(senza)
    coda = {n for n in extra if n.split()[0] in ("equilibratore", "direzionale", "timone")}
    assert len(extra - coda) == 2 * len(tratti_mobili(r.m.p)) and all(n.split()[0] in ("flap", "alettone", "elevone") for n in extra - coda)
    piani = [n for n in intera if n.split()[0] != "ala"]
    assert len(coda) == len(piani) and set(senza) == set(intera)
    assert sum(volume(senza[n]) for n in piani) + sum(volume(sep[n]) for n in coda) == pytest.approx(sum(volume(intera[n]) for n in piani), rel=2e-3)
    for lato, fine in (("destra", "destro"), ("sinistra", "sinistro")):
        V = volume(intera[f"ala {lato}"])
        mob = sum(volume(sep[n]) for n in extra if n.endswith(fine) and n not in coda)
        assert volume(senza[f"ala {lato}"]) + mob == pytest.approx(V, rel=2e-3)
        assert 0.015 * V < mob < 0.3 * V
    con = f(mobili=MOBILI[1], gioco=1, smussi=False)
    smussati = f(mobili=MOBILI[1], gioco=0)
    for n in extra:                                                   # lo smusso toglie materiale, ma non mezza parte mobile
        assert 0.6 * volume(sep[n]) < volume(smussati[n]) < 0.99 * volume(sep[n])
    assert sum(map(volume, con.values())) < sum(map(volume, sep.values()))


def test_ala_unita_con_parti_mobili():
    r = analizza(esempio("Acrobatico"))
    A, B = (_solidi(r, mobili=MOBILI[1], lati=v) for v in LATI[:2])
    assert {"ala", "alettone destro", "alettone sinistro", "stabilizzatore", "deriva"} <= set(A)
    assert volume(A["ala"]) == pytest.approx(volume(B["ala destra"]) + volume(B["ala sinistra"]), rel=1e-5)


def test_niente_da_esportare():
    with pytest.raises(ErroreStep):
        parti(analizza(esempio()), ala=False, coda=False)


def test_ala_disegnata_con_spigoli():
    """Pianta con spigoli ed estremità tagliata: il solido esiste, ha il volume giusto e si divide in parti mobili."""
    from planedesigner.calcolo.disegno import applica_ala
    from planedesigner.calcolo.pianta import aggiorna
    p = esempio("Aliante da termica")
    ba = [[0, 0, "angolo", "linea"], [550, 4, "liscio", "linea"], [850.3, -23, "angolo", "linea"], [856.5, 42, "angolo", "linea"]]
    bu = [[0, 210, "angolo", "linea"], [550, 204, "angolo", "linea"], [850, 183, "angolo", "linea"], [856.5, 151.6, "angolo", "linea"]]
    applica_ala(p, ba, bu)
    aggiorna(p)
    r = analizza(p)
    V = [{n: volume(s) for n, s in _solidi(r, coda=False, mobili=m, smussi=False, lati=LATI[1]).items()} for m in MOBILI]
    assert V[0]["ala destra"] == pytest.approx(_vol(X.solido(X.anelli_modello(r, 90)["ala destra"])), rel=0.01)
    assert {"flap destro", "alettone destro", "flap sinistro", "alettone sinistro"} <= set(V[1])
    assert V[2]["ala destra"] < V[0]["ala destra"]
    dx = sum(v for n, v in V[1].items() if "destr" in n)
    assert 0.98 * V[0]["ala destra"] < dx < V[0]["ala destra"]

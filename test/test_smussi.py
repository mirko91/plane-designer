"""Parti mobili: scendono di tutta la corsa senza toccare la parte fissa, nella scheda e nello STEP."""
import numpy as np
import pytest

from planedesigner.calcolo.mobili import FERMO, controllo, effetto, gira, libera, parti_mobili, sezione, striscia_di, tocca
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import CATEGORIE, esempio
from planedesigner.calcolo.servi import smusso
from planedesigner.calcolo.volo import Aereo


def test_angoli():
    p = esempio("Aliante da termica")
    assert smusso(p, "Flap") == pytest.approx(64)                     # 60 di corsa in atterraggio
    assert smusso(p, "Alettone") == pytest.approx(p.alettone_gradi + max(p.flap_termica, 0) + 4)
    p.servi_leve = {"Flap": [30, 10, 12, 1]}
    assert smusso(p, "Flap") == 34
    assert np.tan(np.radians(smusso(p, "Flap", 20, 20))) == pytest.approx(0.5)      # corda corta: al massimo metà


@pytest.mark.parametrize("cat", CATEGORIE)
def test_spazio(cat):
    r = analizza(esempio(cat))
    C = controllo(r)
    assert C
    for c in C:
        assert c.libera >= c.serve, c.parte.nome
    senza = controllo(r, smussi=False)
    assert all(a.libera < 15 and a.libera < c.serve for a, c in zip(senza, C))      # senza smusso si blocca subito
    largo = controllo(r, gioco=2.0, smussi=False)
    assert all(b.libera > a.libera for a, b in zip(senza, largo))


def test_sezione_e_contatto():
    r = analizza(esempio("Acrobatico"))
    m = parti_mobili(r)[0]
    z = sezione(m, (m.a + m.b) / 2)
    assert tocca(z, 0) == 0 and tocca(z, -m.corsa) == 0               # verso l'alto il ventre si apre
    k = libera(z)
    assert k < FERMO and tocca(z, k + 3) > 0
    P = gira(z.mobile, z.perno, 20)
    assert P[:, 1].min() < z.mobile[:, 1].min() - 5                   # positivo = giù
    assert np.linalg.norm(P - z.perno, axis=1) == pytest.approx(np.linalg.norm(z.mobile - z.perno, axis=1))


def test_cerniera_dritta():
    """Il diedro che cambia a metà dell'alettone piega la cerniera; con l'alettone che finisce lì torna dritta."""
    p = esempio("Aliante da termica")
    p.sezioni[2].diedro = 12.0                                        # da 6 a 12 gradi: in pianta la cerniera è dritta, si piega solo in altezza
    al = lambda q: next(c for c in controllo(analizza(q)) if c.parte.nome == "Alettone")
    c = al(p)
    assert not c.dritta and 800 < c.parte.piega <= 1000
    p.alettone_a = 85.0
    assert al(p).dritta


@pytest.mark.parametrize("cat", CATEGORIE)
def test_effetto(cat):
    r = analizza(esempio(cat))
    a = Aereo(r)
    L = np.degrees(a.corse())
    e = effetto(a, a.Vrif, alettoni=L[0])
    if cat == "Aliante RES":                                          # niente alettoni: comanda il direzionale
        assert abs(e.rollio) < 1e-6 and effetto(a, a.Vrif, direzionale=L[2]).imbarda * effetto(a, a.Vrif, direzionale=-L[2]).imbarda < 0
        return
    assert e.rollio > 20 and effetto(a, a.Vrif, alettoni=-L[0]).rollio == pytest.approx(-e.rollio, rel=0.05)
    su = effetto(a, a.Vrif, equilibratore=-L[1] / 2).becca
    assert su < 0 if cat == "Canard" else su > 0
    fermo = effetto(a, a.Vrif)
    assert fermo.rollio == 0 and abs(fermo.becca) < 30 and fermo.n == pytest.approx(1, abs=0.05)
    d = a.deflessioni(alettoni=0.1)
    m = next(m for m in parti_mobili(r) if m.nome in ("Alettone", "Elevone"))
    assert d[striscia_di(a, m)] < 0                                   # rollio a destra: l'alettone destro sale


def test_alettoni_non_seguono_i_flap_in_atterraggio():
    a = Aereo(analizza(esempio("Aliante da termica")))
    al, fl = a.k_al != 0, a.ala & (a.k_al == 0)
    d = np.degrees(a.deflessioni(flap=np.radians(60)))
    assert d[al].max() == pytest.approx(max(a.fasi().values())) and d[fl].max() == pytest.approx(60)
    piccolo = max(a.fasi().values())
    assert np.degrees(a.deflessioni(flap=np.radians(piccolo)))[a.ala] == pytest.approx(piccolo)


@pytest.mark.parametrize("chi,tipo,forma", [("Aliante da termica", "Convenzionale", "Trapezia"), ("Aliante da termica", "A T", "Ellittica"), ("Aliante veloce / pendio", "A V", "Ellittica"),
                                            ("Acrobatico", None, None), ("Trainer / divertimento", None, None), ("Tuttala", None, None), ("Canard", None, None)])
def test_parti_dello_step(chi, tipo, forma):
    """Ogni parte mobile dello STEP, girata davvero della sua corsa, non entra in quella fissa."""
    pytest.importorskip("OCP")
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf
    from planedesigner.calcolo.step import LATI, MOBILI, parti, volume
    p = esempio(chi)
    if tipo:
        p.coda_tipo, p.pianta_h, p.pianta_v = tipo, forma, forma
    r = analizza(p)
    P = [(n, s) for n, s, _ in parti(r, mobili=MOBILI[1], lati=LATI[2], gioco=0.5)]
    mosse = [(n, s) for n, s in P if not n.split()[0] in ("ala", "stabilizzatore", "deriva", "coda", "canard")]
    M = parti_mobili(r)
    assert len(mosse) == len(M)
    for m in M:
        nome = {"Pannello coda a V": "timone"}.get(m.nome, m.nome.lower())
        s = next(s for n, s in mosse if n.startswith(nome))
        A, B = (m.q.cerniera(m.a + f * (m.b - m.a)) for f in (0.05, 0.6))
        d = (B - A) / np.linalg.norm(B - A)
        _, e1, e2 = m.q.piano(m.a + 1)
        verso = 1 if np.cross(d, e1) @ e2 < 0 else -1
        T = gp_Trsf()
        T.SetRotation(gp_Ax1(gp_Pnt(*map(float, A)), gp_Dir(*map(float, d))), float(verso * np.radians(m.smusso - 4)))
        girata = BRepBuilderAPI_Transform(s, T, True).Shape()
        # Dove la cerniera non è una retta la parte si inceppa comunque: lo dice la scheda, qui si tollera
        tolto = 0.002 if m.scarto < 0.3 else 0.02
        fisse = [s for n, s in P if n.startswith(m.q.nome)]           # la sua parte fissa: equilibratore e deriva si incrociano comunque
        assert fisse and sum(volume(BRepAlgoAPI_Common(girata, f).Shape()) for f in fisse) < tolto * volume(s), m.nome

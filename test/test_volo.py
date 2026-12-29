"""Modello a strisce, analisi dello stallo, galleria del vento e simulatore."""
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo import galleria as G
from planedesigner.calcolo import simulatore as S
from planedesigner.calcolo.prestazioni import G0, analizza
from planedesigner.calcolo.progetto import CATEGORIE, esempio
from planedesigner.calcolo.volo import Aereo

TUTTI = list(CATEGORIE)


@lru_cache(None)
def aereo(c):
    return Aereo(analizza(esempio(c)))


def vola(c, t, comandi=None, pilotaggio="Diretto", aria=None, partenza="In volo"):
    v = S.Volo(aereo(c), aria or S.Aria(turbolenza=0))
    v.pilotaggio, v.partenza = pilotaggio, partenza
    v.lancia()
    if partenza == "In volo":
        v.pos[2] = 400
    for _ in range(int(t / S.DT)):
        v.comandi.update(comandi(v) if callable(comandi) else comandi or {})
        v.passo()
    return v


# ---------------------------------------------------------------- equilibrio
@pytest.mark.parametrize("c", TUTTI)
def test_equilibrio_come_le_prestazioni(c):
    a = aereo(c)
    alfa, eq = a.assetto_base()
    st = a.statico(a.Vrif, alfa, equilibratore=eq)
    assert st.L == pytest.approx(a.massa * G0, rel=0.02)
    assert abs(st.M[1]) < 0.02 * a.massa * G0 * a.m.w.cma


def test_stallo_riduce_la_portanza():
    a = aereo("Aliante da termica")
    CL = [a.statico(8, x).CL for x in (0, 4, 8, 12, 16, 20)]
    assert CL[0] < CL[1] < CL[2]
    assert max(CL[-2:]) < max(CL)
    assert max(CL) == pytest.approx(a.r.CLmax, rel=0.12)


# ---------------------------------------------------------------- stallo e galleria
@pytest.mark.parametrize("coda", ["Convenzionale", "A V", "Canard", "Tuttala"])
def test_sezioni_di_ala_e_coda(coda):
    """Ala e coda separate, ognuna dal centro alla punta destra e senza derive."""
    p = esempio(next(c for c in TUTTI if c.startswith(coda)) if coda in ("Canard", "Tuttala") else "Aliante da termica")
    if coda in ("Convenzionale", "A V"):
        p.coda_tipo = coda
    a = Aereo(analizza(p))
    s = G.sezioni_destre(a)
    assert len(s) == (1 if coda == "Tuttala" else 2)
    for k, ids in enumerate(s):
        y = a.pos[ids, 1]
        assert y[0] > 0 and (np.diff(y) > 0).all() and a.ala[ids].all() == (k == 0)
        assert len({G.nome_parte(a, i)[0] for i in ids}) == 1


def test_scansione_trova_lo_stallo():
    s = G.scansione(aereo("Aliante da termica"))
    assert 6 < s.alfa_max < 16
    assert G.giudizio(s, aereo("Aliante da termica"))


def test_filetti_seguono_il_vento_e_deviano_in_basso():
    a = aereo("Trainer / divertimento")
    st = a.statico(a.Vrif, 6)
    X, v, _ = G.filetti(a, st, n=10, passi=40)
    assert np.isfinite(X).all()
    assert (np.asarray(v) > 0).all()


# ---------------------------------------------------------------- volo libero
@pytest.mark.parametrize("c", ["Aliante da termica", "Aliante veloce / pendio", "Tuttala"])
def test_planata_con_l_efficienza_calcolata(c):
    v = vola(c, 14)
    s = v.strumenti()
    assert s["LD"] == pytest.approx(aereo(c).r.LD_max, rel=0.06)
    assert abs(np.degrees(v.assetto()[0])) < 2


def test_energia_non_cresce_senza_motore():
    """In aria calma l'energia può solo calare, anche manovrando."""
    v = S.Volo(aereo("Acrobatico"), S.Aria(turbolenza=0))
    v.pilotaggio = "Diretto"
    v.pos[2] = 300
    E = []
    for k in range(900):
        v.comandi.update(rollio=0.6 * np.sin(k / 60), beccheggio=0.4 * np.sin(k / 90))
        v.passo()
        E.append(0.5 * v.vel @ v.massa @ v.vel if np.ndim(v.massa) == 2 else 0.5 * float((v.massa * (v.R.T @ v.vel) ** 2).sum()) + 0.5 * v.om @ v.I @ v.om + v.aereo.massa * G0 * v.pos[2])
    E = np.array(E)
    assert E[-1] < E[0]
    assert (np.diff(E[::40]) < 0.02 * abs(E[0] - E[-1]) + 1e-3).all()


@pytest.mark.parametrize("c", ["Trainer / divertimento", "Tuttala", "Canard"])
def test_comandi_nel_verso_giusto(c):
    assert vola(c, 0.5, dict(rollio=0.6)).assetto()[0] > np.radians(5)
    fermo = vola(c, 0.5).assetto()[1]
    assert vola(c, 0.5, dict(beccheggio=0.5)).assetto()[1] > fermo + np.radians(2)


@pytest.mark.parametrize("c", ["Aliante da termica", "Trainer / divertimento", "Acrobatico"])
def test_cabrata_graduale(c):
    """Con le corse normali mezzo stick non fa stallare di colpo, nemmeno in Assistito."""
    def massimi(pilotaggio, stick, corse=S.CORSE[0]):
        v = S.Volo(aereo(c), S.Aria("Pianura", 0, 0))
        v.pilotaggio, v.corse = pilotaggio, corse
        q = alfa = 0.0
        for k in range(200):
            v.comandi["beccheggio"] = min(stick, 1.6 * k * S.DT)
            v.passo()
            q, alfa = max(q, abs(v.om[1])), max(alfa, v.strumenti()["alfa"])
        return np.degrees(q), alfa, v.alfa_st
    q, alfa, limite = massimi("Diretto", 0.5)
    assert q < 50 and alfa < limite
    assert massimi("Assistito", 0.5)[1] < limite + 1
    assert massimi("Diretto", 1.0, S.CORSE[-1])[0] > 1.1 * massimi("Diretto", 1.0)[0]


def test_assistito_torna_livellato():
    v = vola("Trainer / divertimento", 6, lambda v: dict(rollio=0.8 if v.t < 1.5 else 0.0), "Assistito")
    assert abs(np.degrees(v.assetto()[0])) < 4


# ---------------------------------------------------------------- effetti aggiunti
def test_elica_spinta_statica_e_calo_con_la_velocita():
    a = aereo("Trainer / divertimento")
    e = S.Elica(a)
    e.giri = e.n0
    F = lambda v: -e.passo(a, 1.0, np.array([v, 0, 0]), np.zeros(3), 1e-6)[0][0]
    assert F(0) == pytest.approx(a.p.spinta / 1000 * G0, rel=0.12)
    assert F(0) > F(10) > F(20)


def test_motore_prende_giri_gradualmente():
    a = aereo("Acrobatico")
    e = S.Elica(a)
    e.passo(a, 1.0, np.array([10.0, 0, 0]), np.zeros(3), 0.02)
    assert 0 < e.giri < 0.3 * e.n0


def test_effetto_suolo_aumenta_l_efficienza():
    a = aereo("Aliante da termica")
    alfa, eq = a.assetto_base()
    st = a.statico(a.Vrif, alfa, equilibratore=eq)
    D = [a.forze(st, indotta=k)[0][0] for k in (1.0, 0.3)]
    assert D[1] < D[0]


def test_portanza_in_ritardo_sull_incidenza():
    """Un gradino d'incidenza non dà subito tutta la portanza (Wagner)."""
    a = aereo("Aliante da termica")
    d = a.deflessioni(0, 0, 0, 0)
    W = lambda x: 9 * np.array([np.cos(np.radians(x)), 0, np.sin(np.radians(x))])
    CL = lambda st: float((st.cl * a.area)[a.ala].sum() / a.S)
    a.reset()
    for _ in range(300):
        prima = CL(a.passo(W(1), np.zeros(3), d, dt=S.DT))
    subito = CL(a.passo(W(5), np.zeros(3), d, dt=S.DT))
    for _ in range(300):
        dopo = CL(a.passo(W(5), np.zeros(3), d, dt=S.DT))
    a.reset()
    assert 0.35 < (subito - prima) / (dopo - prima) < 0.8


def test_servi_hanno_ritardo_e_velocita_finita():
    v = vola("Acrobatico", 0.02, dict(rollio=1.0))
    assert abs(v.surf[0] - np.radians(v.al0)) < 1e-6
    for _ in range(100):
        v.comandi["rollio"] = 1.0
        v.passo()
    assert abs(v.surf[0]) == pytest.approx(v.aereo.corse()[0], rel=0.02)


# ---------------------------------------------------------------- aria e terreno
def test_vento_frenato_dal_suolo_e_portanza_di_pendio():
    aria = S.Aria("Pianura", 8, 0)
    basso, alto = aria.media([[0, 0, 0.5], [0, 0, 10]])[:, 0]
    assert basso < 0.7 * alto and alto == pytest.approx(8, rel=0.01)
    assert S.Aria("Pendio", 8, 0).media([[-50, 0, 5]])[0, 2] > 0.5


def test_aria_del_pendio():
    """Vento letto sul ciglio, salita massima davanti e più debole in quota, aria che scorre sul terreno senza crearsi dal nulla."""
    a = S.Aria("Pendio", 8, 0)
    punto = lambda x, h: a.media([[x, 0, float(a.quota(x, 0)) + h]])[0]
    assert np.linalg.norm(punto(0.0, 2.5)) == pytest.approx(8, rel=0.03)
    w = {x: punto(x, 20.0)[2] for x in (-110, -45, 0, 60)}
    assert w[-45] > 2 and w[-45] > w[-110] and w[-45] > w[0] > w[60]
    assert punto(-30.0, 100)[2] < 0.6 * punto(-30.0, 10)[2]
    for x in (-80.0, -50.0, -20.0):
        u, _, z = punto(x, 0.5)
        assert z / u == pytest.approx(float(a.pendenza(x)), rel=0.08)
    X, H = (q.ravel() for q in np.meshgrid(np.linspace(-90, 0, 25), np.linspace(5, 60, 20)))
    Z, d = a.quota(X, 0) + H, 0.5
    f = lambda x, z: a.media(np.stack([x, 0 * x, z], 1))
    div = (f(X + d, Z) - f(X - d, Z))[:, 0] + (f(X, Z + d) - f(X, Z - d))[:, 2]
    assert np.sqrt((div**2).mean()) < 0.02


@pytest.mark.parametrize("c", ["Aliante da termica", "Aliante veloce / pendio", "Tuttala"])
def test_partenza_al_pendio(c):
    """In volo si parte lungo il ciglio, senza derapata e senza farsi portare indietro; a mani ferme si sale."""
    v = vola(c, 0.0, pilotaggio="Assistito", aria=S.Aria("Pendio", 7, 0))
    v.lancia()
    s, x, h = v.strumenti(), v.pos[0], v.pos[2]
    assert abs(s["beta"]) < 2 and s["V"] == pytest.approx(v.velocita_volo(), rel=0.03)
    for _ in range(1600):
        v.passo()
    assert abs(v.pos[0] - x) < 6 and v.pos[1] > -20 and v.pos[2] > h + 4
    v.partenza = "Lancio a mano"
    v.lancia()
    n = []
    for _ in range(1200):
        v.passo()
        n.append(v.acc[2] / G0)
    assert not v.esito and v.pos[2] > 5 and max(n[20:]) < 1.4


def test_col_vento_conta_la_velocita_all_aria():
    """Con più vento al pendio si vola più veloci nell'aria."""
    v = vola("Aliante veloce / pendio", 0.0, aria=S.Aria("Pendio", 12, 0))
    assert v.velocita_volo() > 1.3 * v.aereo.Vrif
    assert S.Volo(aereo("Aliante veloce / pendio"), S.Aria("Pianura", 12, 0)).velocita_volo() == v.aereo.Vrif


def test_turbolenza_ripetibile():
    def una():
        a = S.Aria("Pianura", 5, 0.5, seme=9)
        for _ in range(200):
            a.avanza(np.array([0, 0, 30.0]), 10, S.DT)
        return a.raffica
    assert una() == pytest.approx(una())
    assert np.linalg.norm(una()) > 0


def test_atterraggio_e_impatto():
    v = vola("Aliante da termica", 14, pilotaggio="Assistito", partenza="Lancio a mano")
    assert v.esito.startswith("Atterrato")
    v = vola("Aliante da termica", 0.1, pilotaggio="Diretto")
    v.pos[2], v.vel[2] = 3, -9
    for _ in range(300):
        v.passo()
    assert v.esito.startswith("Impatto")


def test_decollo_da_terra():
    v = vola("Trainer / divertimento", 7, lambda v: dict(gas=min(1, v.t / 2), beccheggio=0.35 if v.t > 2.5 else 0), "Assistito", partenza="Da terra")
    assert not v.esito and v.strumenti()["quota"] > 2
    assert "Da terra" not in S.Volo(aereo("Aliante da termica")).partenze()


def test_fermo_sulle_ruote():
    v = vola("Acrobatico", 2, dict(gas=0.0), partenza="Da terra")
    assert not v.esito
    assert np.linalg.norm(v.vel) < 0.15 and v.a_terra


def test_cambio_modello_in_volo():
    v = vola("Aliante da termica", 1)
    p, w = v.pos.copy(), v.vel.copy()
    v.monta(aereo("Motoaliante"))
    assert v.pos == pytest.approx(p) and v.vel == pytest.approx(w)
    v.passo()
    assert not v.esito


# ---------------------------------------------------------------- rotazione, aria trascinata, ala flessibile, motore, vento
def test_smorzamento_in_beccheggio_come_il_reticolo():
    """Un modello che ruota sente l'aria al 75% della corda: su un tuttala è metà dello smorzamento."""
    from scipy.linalg import lu_solve
    a = aereo("Tuttala")
    P, V, h, x0 = a.m.R._P, a.Vrif, 0.05, a.cg[0]
    al, eq = a.assetto_base()
    M = []
    for q in (0.0, h):
        a.reset()
        st = a.passo(V * np.array([np.cos(np.radians(al)), 0, np.sin(np.radians(al))]), np.array([0, q, 0]), a.deflessioni(equilibratore=np.radians(eq)), giri=400)
        M.append(a.forze(st, np.array([0, q, 0]))[1][1])
    strisce = (M[1] - M[0]) / h
    G = lu_solve(a.m.R._lu, -P["n"][:, 2] * (P["C"][:, 0] - x0) / V)       # reticolo con la velocità di rotazione in ogni punto di controllo
    d, m = P["B"] - P["A"], (P["A"] + P["B"])[:, 0] / 2 - x0
    reticolo = -float((m * a.rho * V * V * d[:, 1] * G).sum())
    assert strisce == pytest.approx(reticolo, rel=0.15) and strisce < 0


def test_l_aria_trascinata_non_frena_la_traiettoria():
    """In una virata o richiamata a regime la forza sul modello è massa vera per accelerazione, senza la massa d'aria."""
    v = S.Volo(aereo("Aliante da termica"), S.Aria(turbolenza=0))
    v.pilotaggio, v.elastica = "Diretto", False
    v.monta(v.aereo)
    v.lancia()
    v.pos[2] = 300
    for _ in range(3):
        v.passo()
    v.om, v.derivate = np.array([0, 1.0, 0]), None
    W, prima = v.R.T @ v.vel, v.vel.copy()
    v.passo()
    F = v.aereo.forze(v.st, v.om, 0.0, 1.0)[0]
    n, _ = v.aereo.trascinata()
    g, c = np.array([0, 0, -G0]) @ v.R, np.cross(v.om, W)
    attesa = (F + v.aereo.massa * (g - c)) / (v.aereo.massa + n) + c
    assert v.R.T @ (v.vel - prima) / S.DT == pytest.approx(attesa, abs=0.6)
    assert abs(c[2]) > 5


def test_ala_flessibile():
    """In planata la freccia è quella della trave sotto il carico; in richiamata cresce, e la planata resta quella calcolata."""
    a = aereo("Aliante veloce / pendio")
    v = vola("Aliante veloce / pendio", 8)
    f = v.fless
    assert f.freq == pytest.approx(a.r.struttura.ae.freq[0], rel=0.03)
    assert f.x[0] == pytest.approx(f.x[1], rel=0.02) and 0.3 < f.x[0] / a.r.struttura.freccia1[-1] < 1.1
    assert f.v == pytest.approx([0, 0], abs=1e-3)
    ferma = f.x[0]
    v.vel *= 1.8
    piu = 0.0
    for _ in range(200):
        v.comandi["beccheggio"] = 0.6
        v.passo()
        piu = max(piu, v.fless.x.max())
    assert piu > 2.5 * ferma


def test_la_torsione_toglie_effetto_agli_alettoni():
    def rollio(elastica):
        v = S.Volo(aereo("Aliante da termica"), S.Aria(turbolenza=0))
        v.elastica, v.pilotaggio = elastica, "Diretto"
        v.monta(v.aereo)
        v.lancia()
        v.pos[2], v.vel = 300, 2.4 * v.vel
        for _ in range(100):
            v.comandi["rollio"] = 1.0
            v.passo()
        return -v.om[0]
    rigida, vera = rollio(False), rollio(True)
    assert 0.5 * rigida < vera < 0.95 * rigida


@pytest.mark.parametrize("c", TUTTI)
def test_ala_flessibile_regge_ogni_modello(c):
    """Turbolenza forte e comandi pieni a velocità doppia: la flessione resta piccola e il calcolo non diverge."""
    v = S.Volo(aereo(c), S.Aria("Pianura", 6, 1.5))
    v.pilotaggio, v.corse = "Diretto", S.CORSE[-1]
    v.lancia()
    v.pos[2], v.vel = 400, 2 * v.vel
    for k in range(600):
        v.comandi.update(rollio=np.sign(np.sin(k / 25)), beccheggio=0.5 * np.sin(k / 40), gas=1.0)
        v.passo()
        assert abs(v.fless.x).max() < 0.2 * v.aereo.b / 2
    assert "limiti" not in v.esito


def test_motore_sale_di_giri_in_volo_e_fa_da_mulinello():
    a = aereo("Acrobatico")
    def regime(V, gas, giri=None):
        e = S.Elica(a)
        e.giri = e.n0 if giri is None else giri
        for _ in range(1000):
            F = e.passo(a, gas, np.array([V, 0, 0]), np.zeros(3), S.DT)[0]
        return e.giri / e.n0, -F[0]
    fermo, volo, chiuso = regime(0.0, 1.0), regime(18.0, 1.0), regime(18.0, 0.0)
    assert fermo[0] == pytest.approx(1, abs=0.03) and 1.02 < volo[0] < 1.25
    assert 0.2 < chiuso[0] < 0.9 and chiuso[1] < 0                     # gira spinta dall'aria e frena
    assert regime(0.0, 0.5)[1] < 0.6 * fermo[1]


def test_vento_a_ondate():
    a = S.Aria("Pendio", 8, 1.0)
    P, forza, lato = np.array([-10.0, 0, 5.0]), [], []
    for _ in range(12000):
        a.avanza(P, 12, 0.02)
        forza.append(a.forza)
        lato.append(a.lato)
    assert np.mean(forza) == pytest.approx(1, abs=0.12) and 0.08 < np.std(forza) < 0.3 and 0.05 < np.std(lato) < 0.3
    b = S.Aria("Pendio", 8, 0.0)
    b.avanza(P, 12, 0.02)
    assert b.forza == 1 and b.media(P)[0, 1] == 0


def _dopo(a, passo, comandi, secondi=3.0):
    """Posizione e assetto dopo una manovra, con un passo di calcolo a scelta."""
    k = round(1 / 200 / passo)
    prima, S.RITARDO = S.RITARDO, 4 * k + 1
    try:
        v = S.Volo(a, S.Aria(turbolenza=0))
    finally:
        S.RITARDO = prima
    v.pilotaggio, v.pos[2] = "Diretto", 200.0
    for i in range(int(secondi * 200 * k)):
        v.comandi.update(comandi((i + 0.5) * passo))
        v.passo(passo)
    return v.pos


@pytest.mark.parametrize("c", ["Aliante veloce / pendio", "Acrobatico"])
def test_la_manovra_non_dipende_dal_passo(c):
    """Un tonneau cabrato, con strisce che stallano: il passo del simulatore e uno quattro volte più fitto danno la stessa traiettoria."""
    f = lambda t: dict(rollio=1.0 * (0.5 < t < 2), beccheggio=0.4 * (1 < t < 3))
    assert np.linalg.norm(_dopo(aereo(c), 1 / 200, f) - _dopo(aereo(c), 1 / 800, f)) < 0.5


@pytest.mark.parametrize("k", [0.6, 1.0, 2.0])
def test_massa_in_volo(k):
    """A trim uguale la velocità va con la radice della massa e l'efficienza è quella che il calcolo dà a quella massa; l'ala resta composta."""
    from planedesigner.calcolo.stabilita import con_massa
    p = esempio("Aliante veloce / pendio")
    a = aereo("Aliante veloce / pendio")
    v = S.Volo(a, S.Aria(turbolenza=0))
    v.pos[2] = 200
    v.sposta_cg(con_massa(a, a.massa * k))
    v.compensa(v.prepara(con_massa(a, a.massa * k)))
    for _ in range(200 * 14):
        v.passo()
    p.massa *= k
    r, s = analizza(p), v.strumenti()
    assert s["V"] == pytest.approx(a.Vrif * k**0.5, rel=0.05) and s["LD"] == pytest.approx(r.LD_max, rel=0.05)
    assert s["salita"] == pytest.approx(s["vario"], abs=0.1) and abs(v.fless.x).max() < 0.05


def test_la_fusoliera_frena_l_imbardata():
    """Un modello che gira in aria ferma sente la fusoliera di traverso: il momento si oppone alla rotazione."""
    a = aereo("Aliante veloce / pendio")
    r, lato = a.tronchi
    for segno in (1, -1):
        om = np.array([0, 0, 4.0 * segno])
        w = -np.cross(om, r)
        assert np.cross(r, abs(w) * w * lato).sum(0)[2] * segno < 0
    assert lato[:, 1].sum() == pytest.approx(0.7 * a.p.fus_lunghezza * a.p.fus_altezza / 1e6, rel=0.35)


def test_vicino_a_terra_il_muso_scende():
    a = aereo("Aliante da termica")
    al, eq = a.assetto_base()
    W, d = a.Vrif * np.array([np.cos(np.radians(al)), 0, np.sin(np.radians(al))]), a.deflessioni(equilibratore=np.radians(eq))
    M = []
    for scia in (0.0, 0.05):
        a.reset()
        M.append(a.forze(a.passo(W, np.zeros(3), d, giri=400, scia=scia))[1][1])
    assert M[1] < M[0]


def test_la_termica_richiama_aria_dai_lati():
    """In basso l'aria va verso la termica, in alto se ne allontana, e nel complesso non nasce né sparisce."""
    A = S.Aria("Termiche", 0, 0)
    g, h = np.random.default_rng(0), np.linspace(10, 400, 200)
    x, t = A.centri(h)[0][np.arange(200), np.arange(200) % 9], A.termiche[np.arange(200) % 9]
    P = np.stack([x + g.uniform(-0.6, 0.6, 200) * t[:, 2], t[:, 1] + g.uniform(-0.6, 0.6, 200) * t[:, 2], h], 1)
    d = [(A.media(P + 0.5 * e) - A.media(P - 0.5 * e)) @ e for e in np.eye(3)]
    assert abs(sum(d)).mean() < 0.25 * abs(d[2]).mean()
    c, y, R = A.centri(np.array([5.0]))[0][0, 0], *A.termiche[0, 1:3]
    assert A.media([[c + R, y, 5.0]])[0, 0] < 0 < A.media([[c + R, y, 600.0]])[0, 0]


def test_di_piatto_frena_come_un_ala_finita_e_abbassa_il_muso():
    """A 90 gradi la portanza è zero ma l'aria spinge a metà corda: resistenza da ala finita (non da lastra infinita) e momento a picchiare."""
    a = aereo("Aliante RES")
    s = a.statico(a.Vrif, 90.0, equilibratore=a.assetto_base(0.0)[1])
    q = 0.5 * a.rho * a.Vrif**2
    ala = float(s.det.D[a.ala].sum()) / (q * a.area[a.ala].sum())
    assert 1.2 < ala < 1.45
    media = lambda k: float(np.average(k[a.ala], weights=a.area[a.ala]))   # le strisce con diedro non sono proprio di piatto
    assert abs(media(s.cl)) < 0.05                                   # resta lo svergolo
    assert media(s.cm) == pytest.approx(-0.25 * media(s.cd), rel=0.1)
    gira = lambda om: a.forze(st := a.passo(np.array([0, 0, 4.0]), np.array([0, om, 0]), s.defl, 400), np.array([0, om, 0]))[1][1]
    a.reset()
    piu = gira(1.0)
    a.reset()
    assert piu < gira(-1.0)                                         # la rotazione viene frenata


@pytest.mark.parametrize("muso", [0, 60])
@pytest.mark.parametrize("c", ["Aliante RES", "Aliante veloce / pendio"])
def test_senza_velocita_il_muso_cade_e_riprende(c, muso):
    """Fermo in cielo, livellato o con il muso in su: cade di muso e torna a volare. Prima, a 60 gradi, il RES scendeva di piatto per sei secondi e 23 metri."""
    a = aereo(c)
    v = S.Volo(a, S.Aria("Pianura", 0.0, 0.0))
    v.pilotaggio = "Diretto"
    v.lancia()
    v.pos[2] += 100
    v.R, z = S._ruota(v.R[:, 1] * np.radians(muso)) @ v.R, v.pos[2]
    assert np.degrees(v.assetto()[1]) > muso - 10                    # il verso è quello giusto
    v.vel, v.derivate, t = np.array([0.0, 0.5, 0.0]), None, 0.0
    while t < 5 and not (v.st.V[0] > a.r.Vs and v.st.distacco[a.ala].max() < 0.1 and t > 0.2):
        v.passo()
        t += S.DT
    assert t < 1.6 and z - v.pos[2] < 8
    assert v.assetto()[1] < 0


def test_separato_la_forza_e_perpendicolare_alla_corda():
    """Oltre lo stallo non c'è più risucchio al bordo d'attacco: lungo la corda resta solo l'attrito. Prima a 45° c'era una spinta in avanti."""
    a = Aereo(analizza(esempio()))
    for g in (45, 60, 80, 120, 135):
        a.reset()
        st = a.passo(10 * np.array([np.cos(np.radians(g)), 0, np.sin(np.radians(g))]), np.zeros(3), np.zeros(a.ns), giri=300)
        assert st.distacco[a.ala].min() > 0.95
        assert np.all(abs(st.cl * np.sin(st.alfa) - st.cd * np.cos(st.alfa))[a.ala] < 0.06)


def test_aria_da_dietro():
    """Da dietro il profilo porta ancora per una decina di gradi, dai due lati allo stesso modo, e passando da +180° a -180° non c'è un colpo."""
    a = Aereo(analizza(esempio()))
    i = np.radians(180 - 8)
    n = a._separata(np.full(a.ns, i))
    assert np.allclose(a._separata(np.full(a.ns, -i)), -n) and n[a.ala].min() > 0.45
    vento = lambda g: 8 * np.array([np.cos(np.radians(g)), 0, np.sin(np.radians(g))])
    a.reset()
    a.passo(vento(179), np.zeros(3), np.zeros(a.ns), giri=300)
    forza = [a.forze(a.passo(vento(g), np.zeros(3), np.zeros(a.ns), dt=0.005))[0][2] for g in [179] * 200 + [181] * 200]
    assert max(map(abs, forza[199:])) < 1.6 * max(abs(forza[199]), abs(forza[-1]))


@pytest.mark.parametrize("c", ["Aliante da termica", "Aliante RES", "Trainer / divertimento", "Tuttala"])
def test_assistito_a_fondo_corsa(c):
    """Dopo una picchiata, tirando a fondo l'aiuto lascia cabrare ripido; lasciando lo stick il modello si rimette da solo."""
    def prova(stick):
        a = aereo(c)
        v = S.Volo(a, S.Aria("Pianura", 0, 0))
        v.pilotaggio = "Assistito"
        v.lancia()
        v.pos[2] = 400
        v.R = S._ruota(v.R[:, 1] * (np.radians(-45) - v.assetto()[1])) @ v.R
        v.vel, v.derivate, v.st = -1.8 * a.Vrif * v.R[:, 0], None, None
        a.reset()
        muso = 0.0
        for i in range(int(12 / S.DT)):                               # la tuttala a freccia stalla, esce e risale: a 9 s non è ancora livellata
            v.comandi["beccheggio"] = min(stick, 4 * i * S.DT) if i * S.DT < 1.5 else 0.0
            v.passo()
            muso = max(muso, np.degrees(v.assetto()[1]))
        return muso, np.degrees(v.assetto())
    aiutato, _ = prova(0.5)
    libero, fine = prova(1.0)
    assert aiutato < 35 and libero > aiutato + 20
    assert abs(fine[0]) < 10 and abs(fine[1]) < 15


# ---------------------------------------------------------------- stallo deciso e tuttala dritta
@pytest.fixture(scope="module")
def dritta():
    return Aereo(analizza(esempio("Tuttala dritta")))


@pytest.fixture(scope="module")
def dritta_ellittica():
    from planedesigner.calcolo.consiglia import crea, stima_misure
    return Aereo(analizza(crea("Tuttala dritta", 1500, *stima_misure("Tuttala dritta", 1500), pianta="Ellittica", missione="Tuttofare", mobili=True, dimensiona_tutto=False)))


def _tira(a, pilota, secondi, rampa=0.3, storto=None, corse=S.CORSE[0]):
    """Stick tutto indietro e tenuto lì: (incidenza, velocità di beccheggio, inclinazione) in gradi."""
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    v.pilotaggio, v.pos[2], v.corse = pilota, 300.0, corse
    if storto is not None:
        v.storto = storto
    X = []
    while v.t < secondi:
        v.comandi["beccheggio"] = float(np.clip((v.t - 1) / rampa, 0, 1))
        v.passo()
        W = v.st.V
        X.append((np.degrees(np.arctan2(W[2], W[0])), np.degrees(v.om[1]), np.degrees(v.assetto()[0])))
    return np.array(X).T


@pytest.mark.parametrize("pianta", ["dritta", "dritta_ellittica"])
@pytest.mark.parametrize("pilota, corse", [("Diretto", S.CORSE[0]), ("Diretto", S.CORSE[-1]), ("Assistito", S.CORSE[0])])
def test_tuttala_dritta_tutta_cabrata(request, pianta, pilota, corse):
    """Stalla e cade d'ala, senza rovesciarsi né ruotare su se stessa: anche con tutta la corsa meccanica."""
    al, q, rol = _tira(request.getfixturevalue(pianta), pilota, 12, corse=corse)
    assert al.max() > 14 and abs(al).max() < 45 and abs(q).max() < 180 and 15 < abs(rol).max() < 110


def test_ala_perfetta_resta_livellata(dritta):
    """La caduta d'ala viene dalla differenza tra le semiali, e il lato cambia a ogni lancio."""
    assert abs(_tira(dritta, "Diretto", 3.5, storto=0.0)[2]).max() < 1
    a, b = (_tira(dritta, "Diretto", 3.5, storto=x)[2] for x in (0.06, -0.06))
    assert a[-1] > 3 and b[-1] < -3
    v = S.Volo(dritta, S.Aria("Pianura", 0, 0))
    prima = v.storto
    v.lancia()
    assert v.storto == -prima


def test_portanza_cala_di_colpo():
    """Tre gradi oltre il massimo l'ala sottile perde almeno un settimo della portanza; un profilo spesso cala più piano."""
    a = Aereo(analizza(esempio("Aliante da termica")))
    CL = np.array([a.statico(a.Vrif, x).CL for x in range(8, 20)])
    k = int(CL.argmax())
    assert CL[k + 3] < 0.86 * CL[k]
    from planedesigner.calcolo.volo import CADUTA
    x, g = CADUTA
    assert np.interp(0.09, x, g) < 0.7 * np.interp(0.16, x, g) and np.allclose(a.caduta[a.ala], a.caduta[a.ala][0], rtol=0.2)


def test_smorza_chi_cambia_incidenza(dritta):
    """L'aria trascinata si oppone a metà corda: -π/8 c dα/dt / V sul momento, uguale in volo e nella linearizzazione."""
    a, V0 = dritta, dritta.Vrif
    W = V0 * np.array([np.cos(0.07), 0, np.sin(0.07)])
    a.reset()
    fermo = a.passo(W, np.zeros(3), a.deflessioni(), 300).cm
    a.reset()
    sale = a.passo(W, np.zeros(3), a.deflessioni(), 300, d_alfa=1.0).cm
    a.reset()
    i = a.ala
    assert np.allclose((sale - fermo)[i], -np.pi / 8 * a.corda[i] / V0, rtol=0.05)


def test_elevone_agisce_anche_in_stallo(dritta):
    su, giu = (dritta.statico(dritta.Vrif, 35, equilibratore=e).Cm for e in (-10, 10))
    assert su > giu + 0.02


# ---------------------------------------------------------------- energia: picchiata e risalita
@pytest.mark.parametrize("c", ["Tuttala dritta", "Aliante veloce / pendio", "Aliante RES", "Trainer / divertimento"])
def test_picchiata_in_assistito(c):
    """Stick tutto avanti: picchia davvero. Lasciato lo stick la velocità torna quota, senza scivolare di coda e tornando alla velocità di volo."""
    a = aereo(c)
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    v.pilotaggio, v.pos[2], X = "Assistito", 400.0, []
    while v.t < 14:
        v.comandi["beccheggio"] = -1.0 if 1 < v.t < 3.5 else 0.0
        v.passo()
        X.append((v.t, np.linalg.norm(v.st.V), v.pos[2], np.degrees(v.assetto()[1])))
    t, V, z, bec = np.array(X).T
    dopo = t > 3.5
    assert -60 < bec.min() < -30 and V.max() > 1.55 * a.Vrif and bec.max() < 40
    k = int(z[dopo].argmin())
    su, vale = z[dopo][k:].max() - z[dopo][k], (V[dopo][k] ** 2 - a.Vrif**2) / (2 * G0)
    assert 0.35 * vale < su < vale + 1                                  # il resto se lo mangia la resistenza
    assert abs(V[-1] / a.Vrif - 1) < 0.15


def test_energia_persa_e_resistenza():
    """In picchiata e richiamata l'energia che manca è il lavoro della resistenza: il calcolo del moto non ne crea e non ne perde."""
    a = aereo("Aliante veloce / pendio")
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    v.pilotaggio, v.elastica, v.pos[2] = "Diretto", False, 400.0
    v.monta(a)
    v.derivate, lavoro = None, 0.0
    E = lambda: 0.5 * a.massa * v.vel @ v.vel + a.massa * G0 * v.pos[2] + 0.5 * v.om @ a.I @ v.om
    E0 = E()
    while v.t < 6:
        v.comandi["beccheggio"] = -0.5 if 1 < v.t < 3.5 else 0.3 if 3.5 <= v.t < 4.5 else 0.0
        v.passo()
        F, M, _ = a.forze(v.st, v.om)
        lavoro -= float(F @ (v.R.T @ v.vel) + M @ v.om) * S.DT
    assert E0 - E() == pytest.approx(lavoro, rel=0.05)


# ---------------------------------------------------------------- comandi: rollio, beccheggio, ruotino
def _in_volo(c, V, pilota, gas=0.6):
    a = aereo(c)
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    v.pilotaggio, v.lineare, v.storto, v.pos[2] = pilota, True, 0.0, 400.0
    v.comandi["gas"] = gas
    v.vel, v.derivate = v.vel * V / np.linalg.norm(v.vel), None
    return v


@pytest.mark.parametrize("pilota", S.PILOTAGGI)
def test_il_rollio_cresce_con_la_velocita(pilota):
    """A stick pieno la velocità di rollio è proporzionale all'aria, in ogni modalità: pb/2V resta quello di un acrobatico vero, 0,2-0,35."""
    giri = []
    for V in (14.0, 28.0):
        v = _in_volo("Acrobatico", V, pilota)
        v.comandi["rollio"] = 1.0
        while v.t < 0.4:
            v.passo()
        giri.append(-v.om[0] * v.aereo.b / 2 / np.linalg.norm(v.st.V))
    assert all(0.2 < g < 0.35 for g in giri) and giri[1] == pytest.approx(giri[0], rel=0.2)


def test_rollio_come_nelle_prestazioni():
    a = aereo("Acrobatico")
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    e = a.r.extra
    assert np.degrees(v.p_pieno * e["V_rollio"]) == pytest.approx(e["rollio"], rel=0.2)


def test_parte_mobile_rende_meno():
    """L'efficacia cala con la deflessione e cresce col Reynolds; la punta senza alettone non prende il clmax del flap."""
    a = aereo("Aliante veloce / pendio")
    i = np.where(a.ala & (a.quota > 0.99))[0]
    r = lambda g, Re: float((a.efficace(np.full(a.ns, np.radians(g)), np.full(a.ns, Re)) / np.radians(g))[i].mean())
    assert 0.5 <= r(25, 1e5) < r(5, 5e5) <= 1 and r(20, 3e5) < r(5, 3e5) and r(60, 3e5) < 0.6
    assert a.incidenza_stallo(15.0) < a.incidenza_stallo(0.0) - 0.5


@pytest.mark.parametrize("pilota", ["Diretto", "Assistito"])
def test_looping_dell_acrobatico(pilota):
    """Stick tutto indietro a gas pieno: looping stretto e completo, senza stallare."""
    v = _in_volo("Acrobatico", 22.0, pilota, 1.0)
    giro, z, stacc = 0.0, [], []
    while giro < 360 and v.t < 6:
        v.comandi["beccheggio"] = min(v.t / 0.25, 1.0)
        v.passo()
        giro += np.degrees(v.om[1]) * S.DT
        z.append(v.pos[2])
        stacc.append(v.st.distacco[v.aereo.ala].mean())
    assert giro >= 360 and v.t < 3.8 and 8 < max(z) - z[0] < 22 and np.mean(stacc) < 0.1


@pytest.mark.parametrize("c", ["Acrobatico", "Trainer / divertimento", "Delta"])
def test_sterzo_a_terra(c):
    """Direzionale a destra: a terra il modello va a destra come in volo, con il ruotino in coda e con quello davanti."""
    svolta = []
    for d in (1.0, -1.0):
        v = S.Volo(aereo(c), S.Aria("Pianura", 0, 0))
        v.pilotaggio, v.partenza = "Diretto", "Da terra"
        v.lancia()
        destra = v.R[:, 1].copy()
        v.comandi.update(gas=0.35, imbardata=d)
        while v.t < 1.5:
            v.passo()
        svolta.append(float(-v.R[:, 0] @ destra))
    assert svolta[0] > 0.03 and svolta[1] < -0.03


# ---------------------------------------------------------------- stallo: isteresi e niente modello appeso
def test_isteresi_dello_stallo():
    """Chi si è staccato resta staccato alla stessa incidenza a cui, salendo, volava ancora: si riattacca solo alcuni gradi più in basso."""
    a = aereo("Aliante da termica")
    d = a.deflessioni()
    def distacco(gradi, **k):
        x = np.radians(gradi)
        return a.passo(9.0 * np.array([np.cos(x), 0, np.sin(x)]), np.zeros(3), d, 400).distacco[a.ala].mean()
    soglia = a.stallo_equilibratore()[0] + 1.5
    a.reset()
    salendo = distacco(soglia)
    distacco(20.0)
    scendendo, attaccato = distacco(soglia), distacco(3.0)
    a.reset()
    assert salendo < 0.05 and scendendo > salendo + 0.15 and attaccato < 0.02


@pytest.mark.parametrize("c", ["Aliante da termica", "Aliante RES", "Acrobatico", "Tuttala"])
def test_in_assistito_non_resta_appeso(c):
    """Tirando all'80% il modello arriva allo stallo subito e abbassa il muso; prima l'aiuto lo teneva lento a muso alto per secondi."""
    v = S.Volo(aereo(c), S.Aria("Pianura", 0, 0))
    v.pilotaggio = "Assistito"
    v.lancia()
    v.pos[2] = 400
    t0 = muso0 = None
    while v.t < 5 and (t0 is None or v.t < t0 + 1.2):
        v.comandi["beccheggio"] = float(np.clip((v.t - 0.5) / 0.6, 0, 0.8))
        v.passo()
        if t0 is None and v.st.distacco[v.aereo.ala].mean() > 0.2:
            t0, muso0 = v.t, np.degrees(v.assetto()[1])
    assert t0 is not None and t0 < 3.0
    assert np.degrees(v.assetto()[1]) < muso0 - 30


@pytest.mark.parametrize("pilota, minimo, corse", [("Diretto", 0.72, "Normali"), ("Diretto", 0.70, "Ampie"), ("Assistito", 0.68, "Normali")])
def test_risalita_in_verticale(pilota, minimo, corse):
    """F3F a 30 m/s in picchiata, richiamata a stick pieno e stick al centro in verticale: tre quarti dell'energia tornano quota.

    In Assistito l'aiuto spingeva giù il muso a 26 m/s per tornare alla sua salita massima."""
    a = aereo("Aliante veloce / pendio")
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    v.pilotaggio, v.lineare, v.corse = pilota, True, corse
    v.lancia()
    v.pos[2] = 400
    v.R = S._ruota(v.R[:, 1] * (np.radians(-45) - v.assetto()[1])) @ v.R
    v.vel, v.derivate, v.st = -30.0 * v.R[:, 0], None, None
    a.reset()
    z0, alto, su = v.pos[2], v.pos[2], False
    while v.t < 6:
        su = su or np.degrees(v.assetto()[1]) > 78
        v.comandi["beccheggio"] = 0.0 if su else min(v.t / 0.25, 1.0)
        v.passo()
        alto = max(alto, v.pos[2])
    assert su and minimo < (alto - z0) / (30.0**2 / 2 / 9.81) < 0.9


def _rollio_allo_stallo(svergolo):
    """Inclinazione [gradi] un secondo dopo l'inizio dello stallo, tirando piano, con la punta svergolata di tanto."""
    p = esempio("Trainer / divertimento")
    for s in p.sezioni:
        s.svergolo += svergolo * s.y / p.sezioni[-1].y
    a = Aereo(analizza(p))
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    v.crociera, v.pilotaggio, v.lineare = False, "Diretto", True         # in planata: il trim contro la coppia dell'elica farebbe cadere sempre dalla stessa parte
    v.monta(a)
    v.lancia()
    v.pos[2], inizio = 400, None
    while v.t < 8 and (inizio is None or v.t < inizio + 1):
        v.comandi["beccheggio"] = float(np.clip((v.t - 0.5) / 3, 0, 1))
        v.passo()
        if inizio is None and v.st.distacco[a.ala].mean() > 0.1:
            inizio = v.t
    assert inizio is not None
    return abs(np.degrees(v.assetto()[0]))


def test_stallo_di_punta_si_vede():
    """Chi stalla in punta cade d'ala molto più di chi stalla alla radice."""
    punta, radice = _rollio_allo_stallo(3.0), _rollio_allo_stallo(-3.0)
    assert punta > 50 and punta > 1.7 * radice


@pytest.mark.parametrize("quota, V, limite", [(0.4, 30, 30), (0.4, 22, 60)])
def test_richiamata_stretta_senza_rollii(quota, V, limite):
    """Con le corse piene e lo stick sotto lo stallo l'F3F fa il looping e non parte in rollio [gradi/s]."""
    a = Aereo(analizza(esempio("Aliante veloce / pendio")))
    v = S.Volo(a, S.Aria("Pianura", 0, 0))
    v.pilotaggio, v.lineare, v.corse = "Diretto", True, S.CORSE[-1]
    v.lancia()
    v.pos[2] = 400
    v.R = S._ruota(v.R[:, 1] * (np.radians(-45) - v.assetto()[1])) @ v.R
    v.vel, v.derivate, v.st = -V * v.R[:, 0], None, None
    a.reset()
    p = 0
    while v.t < 6:
        v.comandi["beccheggio"] = quota * min(v.t / 0.2, 1)
        v.passo()
        p = max(p, abs(np.degrees(v.om[0])))
    assert p < limite


def test_le_termiche_vanno_con_l_aria():
    """Chi si lascia portare dal vento resta nella termica, che non salta e non finisce lontano dal campo."""
    A = S.Aria("Termiche", 5.0, 0)
    P = np.array([[*(c.ravel()[1] for c in A.centri(40.0)), 40.0]])
    forte = A.media(P)[0, 2]
    for _ in range(600):
        P += A.media(P) * 0.05                                        # l'aria della termica, che sale
        A.avanza(P[0], 10.0, 0.05)
    assert P[0, 0] > 150 and A.media(P)[0, 2] > 0.6 * forte
    x = np.stack([np.linspace(-900, 900, 3601), np.full(3601, 40.0), np.full(3601, 80.0)], 1)
    w = A.media(x)[:, 2]
    assert abs(np.diff(w)).max() < 0.1 and np.allclose(w[:1200], w[1200:2400], atol=1e-6)

"""Aliante RES: niente alettoni, direzionale, equilibratore e aerofreni. E la sovrapposizione prima / dopo nelle ottimizzazioni."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from planedesigner.calcolo import simulatore as S
from planedesigner.calcolo.mobili import effetto, parti_mobili
from planedesigner.calcolo.prestazioni import analizza, tratti_mobili, tratto_alettoni, tratto_flap
from planedesigner.calcolo.progetto import Progetto, Sezione, esempio
from planedesigner.calcolo.radio import regolazioni
from planedesigner.calcolo.servi import calcola_servi
from planedesigner.calcolo.volo import Aereo

NOME = "Aliante RES"
app = QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def r():
    return analizza(esempio(NOME))


@pytest.fixture(scope="module")
def a(r):
    return Aereo(r)


def vola(a, secondi, comandi, pilotaggio="Assistito"):
    v = S.Volo(a, S.Aria(turbolenza=0))
    v.pilotaggio = pilotaggio
    v.lancia()
    rollio, quota = [], []
    for i in range(int(secondi / S.DT)):
        v.comandi.update(comandi(i * S.DT))
        v.passo()
        assert not v.esito
        rollio.append(np.degrees(v.assetto()[0]))
        quota.append(v.pos[2])
    return np.array(rollio), np.array(quota)


def test_modello_di_partenza(r):
    """Dentro le regole (2 m) e vicino ai modelli in commercio: 34-36,7 dm², 370-440 g, 112-130 cm, diedro equivalente 11-12°."""
    p = r.m.p
    assert p.apertura == 2000 and 34 <= 100 * r.m.w.S <= 36.7 and 370 <= p.massa <= 470 and 1120 <= p.fus_lunghezza <= 1300 and 11 <= r.m.w.diedro_eq <= 12
    assert 75 <= 1000 * r.m.cg <= 90
    assert not any("diedro" in q.lower() or "erofreni" in q or "Apertura" in q for q in r.avvisi)


def test_nessuna_parte_mobile_sull_ala(r):
    p = r.m.p
    assert tratto_alettoni(p) is None and tratto_flap(p) is None and tratti_mobili(p) == [] and r.extra["rollio"] == 0
    assert {m.nome for m in parti_mobili(r)} == {"Equilibratore", "Direzionale"}
    assert {s.nome for s in calcola_servi(r)} == {"Equilibratore", "Direzionale", "Aerofreno"}


def test_senza_coda_gli_elevoni_restano():
    p = esempio("Tuttala")
    p.senza_alettoni = True
    assert tratto_alettoni(p) == (p.alettone_da / 100, p.alettone_a / 100)


@pytest.mark.parametrize("pilotaggio, stick", [("Assistito", 1.0), ("Diretto", 0.4)])
def test_vira_con_il_direzionale(a, pilotaggio, stick):
    rol, _ = vola(a, 10, lambda t: dict(rollio=stick if t < 3 else 0.0), pilotaggio)
    k = int(3 / S.DT)
    assert rol[:k].max() > 12 and abs(rol).max() < 50 and rol[-1] < 0.75 * rol.max()      # lasciato lo stick il diedro lo raddrizza


def test_aerofreni(a):
    e = effetto(a, 6.5, freni=80)
    assert e.dCD > 0.05 and e.n < 0.8
    _, chiusi = vola(a, 9, lambda t: {})
    _, aperti = vola(a, 9, lambda t: dict(freni=1.0))
    assert chiusi[0] - aperti[-1] > 2 * (chiusi[0] - chiusi[-1])
    assert Aereo(analizza(esempio())).freni(1.0)[1].max() == 0


def test_avvisi_delle_regole():
    p = esempio(NOME)
    p.scala_apertura(2200)
    p.freni_pos = 70
    t = " ".join(analizza(p).avvisi)
    assert "il massimo è 2000" in t and "almeno 50" in t
    p = esempio(NOME)
    for s in p.sezioni:
        s.diedro = 2
    assert "senza alettoni è poco" in " ".join(analizza(p).avvisi)


def test_radio_e_file(a, tmp_path):
    q = regolazioni(a)
    assert q.diff is None and {x.nome for x in q.righe} == {"Equilibratore", "Direzionale", "Aerofreni"} and len(q.fasi) == 1
    p = esempio(NOME)
    p.salva(tmp_path / "x.json")
    assert Progetto.apri(tmp_path / "x.json").senza_alettoni
    d = esempio().a_dict()
    for k in ("senza_alettoni", "freni_da", "freni_a", "freni_pos", "freni_corda", "freni_gradi"):
        del d[k]
    assert tratto_alettoni(Progetto.da_dict(d))                       # i progetti già salvati hanno ancora gli alettoni


def test_schede_senza_alettoni(r, a):
    from planedesigner.interfaccia.mobili import Mobili
    from planedesigner.interfaccia.moduli import Pannello
    from planedesigner.interfaccia.radio import Radio
    m = Mobili()
    r.aereo = a
    m.mostra(r)
    assert not m.c["alettoni"].isEnabled() and m.c["freni"].isEnabled() and m.c["freni"].minimum() == 0
    w = Radio()
    w.r = r
    w._pronto((r, regolazioni(a)))
    assert "direzionale" in w.testo.text() and w.g.isHidden()
    p = Pannello()
    p.mostra(r.p0)
    assert p.senza_al.isChecked() and p.campi["alettone_da"].isHidden() and not p.campi["freni_corda"].isHidden()


def test_sovrapposizione_dopo_l_ottimizzazione():
    """Pianta e profilo ottimizzati si vedono sopra quelli di partenza, sia ottimizzando l'ala sia tutto il modello."""
    from types import SimpleNamespace as NS
    from planedesigner.interfaccia.pagine import OttimizzaAla
    p = esempio()
    q = p.copia()
    q.sezioni[2].corda, q.sezioni[2].profilo = 140.0, "ag37"
    prima, dopo = analizza(p), analizza(q)
    w = OttimizzaAla()
    w.mostra(prima)
    assert len(w.g0.curve) == len(w.gp.curve) == 1
    w.sez.setCurrentIndex(2)
    w.o_mis = NS(progetto=q, prima=prima, dopo=dopo)
    w._disegna()
    assert [c[0] for c in w.g0.curve] == ["attuale", "ottimizzata"] and w.sez.currentIndex() == 2
    (_, x0, _), (nome, x1, _) = w.gp.curve
    assert [t for t, *_ in w.gp.curve][0].startswith("attuale: ag36") and "ag37" in nome and np.ptp(x0) == pytest.approx(165, abs=0.5) and np.ptp(x1) == pytest.approx(140, abs=0.5)
    q.sezioni.insert(1, Sezione(300, 204, 2, 2, 0, "ag35"))            # con una sezione in più il confronto resta alla stessa distanza
    w.o_mis = NS(progetto=q, prima=prima, dopo=analizza(q))
    w._disegna()
    assert np.ptp(w.gp.curve[1][1]) == pytest.approx(140, abs=0.5)
    w.mostra(dopo)                                                    # adottato: resta un solo contorno
    assert len(w.g0.curve) == 1


def test_lame_disegnate(r, a):
    """La lama chiusa sta sul dorso, aperta si alza attorno alla cerniera senza deformarsi; la maglia e la scheda grafica ricevono lo stesso angolo."""
    from planedesigner.calcolo.mobili import aerofreno, gira, sezione_freno, tocca
    from planedesigner.interfaccia.gpu import vertici
    from planedesigner.interfaccia.scenario import vernicia
    from planedesigner.interfaccia.vista3d import con_freni, maglia, muovi
    for modo in ({}, dict(rada=True), dict(media=True)):
        M = maglia(r, **modo)
        q, fermo = M.lame, np.zeros(a.ns)
        F0, F1 = muovi(M, a, fermo), muovi(M, a, fermo, np.radians(80))
        assert np.allclose(F0, M.facce)
        diverse = np.flatnonzero(abs(F1 - F0).max((1, 2)) > 1e-6)
        assert set(diverse) <= set(q.mosse) and len(diverse)
        assert (F1[q.mosse][..., 2] >= F0[q.mosse][..., 2] - 1e-6).all()
        assert (F1 - F0)[q.mosse][..., 2].max() == pytest.approx(r.m.p.freni_corda * np.sin(np.radians(80)), rel=0.03)
        x = F0[q.mosse]
        y = abs(x[..., 1]) / (500 * r.m.w.b)
        assert y.min() == pytest.approx(r.m.p.freni_da / 100, abs=0.02) and y.max() == pytest.approx(r.m.p.freni_a / 100, abs=0.02)
        # Normali: sopra verso l'alto, sotto verso il basso, a destra e a sinistra
        n = np.cross(F0[:, 2] - F0[:, 0], F0[:, 3] - F0[:, 1])[q.dove]
        assert (np.sign(n[:, 2]) == np.where(q.sotto, -1, 1)).all()
    V = vertici(vernicia(M, r.m.p), a)
    assert V[:, 14].max() == a.ns and con_freni(fermo, 1.2)[a.ns] == -1.2
    m = aerofreno(r)
    z = sezione_freno(m, (m.a + m.b) / 2)
    assert tocca(z, 0) < 1 and tocca(z, -m.corsa) < 3 and gira(z.mobile, z.perno, -m.corsa)[:, 1].max() > z.perno[1] + 0.9 * m.larga
    assert maglia(analizza(esempio())).lame is None and aerofreno(analizza(esempio())) is None


def test_aerofreno_in_parti_mobili(r, a):
    from planedesigner.interfaccia.mobili import Mobili
    r.aereo = a
    m = Mobili()
    m.mostra(r)
    assert m.val["freni"].text() == "chiusi"
    m.quale.setCurrentText("Aerofreno")
    chiuso = m.m.maglia.facce
    m.c["freni"].setValue(800)
    assert m.taglio.titolo == "Aerofreno: 80° su" and abs(m.m.maglia.facce - chiuso).max() > 20
    m.mostra(analizza(esempio()))
    assert m.quale.findText("Aerofreno") < 0


def _colpo(a, modo, comando="rollio", quanto=1.0, durata=0.8, T=9.0):
    """Inclinazione [gradi] e derapata ogni decimo di secondo dopo un colpo di stick, ad aria ferma."""
    from planedesigner.calcolo.simulatore import DT, Aria, Volo
    v = Volo(a, Aria("Pianura", 0.0, 0.0))
    v.pilotaggio = modo
    v.lancia()
    X = []
    for i in range(int(T / DT)):
        v.comandi[comando] = quanto if i * DT < durata else 0.0
        v.passo()
        assert not v.esito, v.esito
        if i % 20 == 0:
            X.append((np.degrees(v.assetto()[0]), v.strumenti()["beta"]))
    return np.array(X).T


@pytest.fixture(scope="module")
def aereo_res():
    return Aereo(analizza(esempio("Aliante RES")))


@pytest.mark.parametrize("dx, massa", [(0.0, 1.0), (0.006, 1.0), (-0.01, 1.4)])
def test_assistito_non_dondola(aereo_res, dx, massa):
    """Dopo un colpo di stick il modello torna livellato senza passare dall'altra parte: prima dondolava da 17 a -5 gradi e di nuovo a 5."""
    from planedesigner.calcolo.stabilita import con_baricentro, con_massa
    a = con_massa(con_baricentro(aereo_res, dx), aereo_res.massa * massa)
    rollio, _ = _colpo(a, "Assistito")
    assert rollio.max() > 10
    assert rollio.min() > -1.5
    assert abs(rollio[50:]).max() < 2


def test_stabilizzato_smorza_piu_del_diretto(aereo_res):
    dopo = [np.ptp(_colpo(aereo_res, m)[1][25:]) for m in ("Stabilizzato", "Diretto")]
    assert dopo[0] < 0.75 * dopo[1]


def test_smorzamento_in_volo_come_nella_stabilita(aereo_res):
    """Il ritardo della portanza non deve togliere smorzamento alla deriva: in volo il rollio olandese si spegne come dicono i modi naturali."""
    from scipy.optimize import curve_fit

    from planedesigner.calcolo import stabilita
    t = stabilita.assetto(aereo_res, aereo_res.Vrif)
    modo = next(m for m in stabilita.modi_lato(stabilita.linearizza(aereo_res, t).lat) if m.nome == "Rollio olandese")
    beta = _colpo(aereo_res, "Diretto", "imbardata", 0.3, 0.4, 8.0)[1][9:]
    x = np.arange(len(beta)) * 0.1
    f = lambda x, a, b, c, d, s, w: c + d * x + np.exp(-s * x) * (a * np.cos(w * x) + b * np.sin(w * x))
    q = curve_fit(f, x, beta, p0=(2, 2, 0, 0, 0.7, modo.w), maxfev=9000)[0]
    assert q[4] / np.hypot(q[4], q[5]) == pytest.approx(modo.zeta, rel=0.12)

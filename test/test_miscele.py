"""Miscele della radio, traino col cavo, voli registrati e percorso F3F del simulatore."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.calcolo import registro
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import Progetto, esempio
from planedesigner.calcolo.simulatore import DT, MISCELE, Aria, Volo
from planedesigner.calcolo.volo import Aereo


@pytest.fixture(scope="module")
def f3f():
    return Aereo(analizza(esempio("Aliante veloce / pendio")))


def volo(a, pilota="Diretto", luogo="Pianura", vento=0.0, **miscele):
    v = Volo(a, Aria(luogo, vento, 0.0))
    v.pilotaggio, v.miscele = pilota, {**MISCELE, **miscele}
    return v


def avanti(v, secondi):
    for _ in range(int(secondi / DT)):
        v.passo()


# ---------------------------------------------------------------- miscele
def test_differenziale_e_snap_nelle_deflessioni(f3f):
    A = np.radians(15)
    d, e = f3f.deflessioni(A), f3f.deflessioni(A, diff=0.4)
    assert e.max() == pytest.approx(0.6 * d.max()) and e.min() == pytest.approx(d.min())
    s = f3f.deflessioni(snap=np.radians(4))
    assert np.allclose(np.degrees(s[f3f.ala]), 4) and np.allclose(s[~f3f.ala], 0)


def test_il_differenziale_toglie_imbardata_contraria(f3f):
    """Entrando in virata a destra il muso scappa a sinistra: con il differenziale meno."""
    def scappa(diff):
        v = volo(f3f, diff=diff)
        v.pos[2] += 100
        v.comandi["rollio"] = 0.6
        avanti(v, 0.35)
        return float(v.om[2])                                         # imbardata a sinistra positiva
    assert scappa(0) > 0 and scappa(50) < 0.85 * scappa(0)


def test_snap_flap_segue_il_cabra(f3f):
    v = volo(f3f, snap=5)
    v.pos[2] += 100
    avanti(v, 0.5)
    assert abs(np.degrees(v.snap)) < 0.3
    v.comandi["beccheggio"] = 1.0
    avanti(v, 0.3)
    assert np.degrees(v.snap) == pytest.approx(5, abs=0.6)
    v.snap_acceso = False
    assert v.snap == 0
    v.snap_acceso, v.comandi["beccheggio"] = True, -1.0
    avanti(v, 0.3)
    assert v.snap == 0                                                # picchiando non serve


def test_snap_flap_da_piu_portanza(f3f):
    """Alla stessa incidenza, vicino allo stallo, l'ala con i flap giù porta di più."""
    al = f3f.stallo_equilibratore()[0]
    W = f3f.Vrif * np.array([np.cos(np.radians(al)), 0, np.sin(np.radians(al))])

    def CL(g):
        f3f.reset()
        st = f3f.passo(W, np.zeros(3), f3f.deflessioni(snap=np.radians(g)), 300)
        return float((st.cl * f3f.area)[f3f.ala].sum())
    assert CL(5) > 1.08 * CL(0)
    f3f.reset()


def test_butterfly_frena(f3f):
    def cala(si):
        v = volo(f3f, "Assistito", farfalla=si)
        v.pos[2] += 100
        avanti(v, 2)
        v.comandi["freni"] = 1.0
        avanti(v, 3)
        z = v.pos[2]
        avanti(v, 3)
        return v, (z - v.pos[2]) / 3
    a, chiuso = cala(False)
    b, aperto = cala(True)
    assert a.freni == 0 and b.con_farfalla and b.freni == pytest.approx(1)
    assert aperto > 1.8 * chiuso and not b.esito
    g = np.degrees(b.viste[f3f.ala])
    assert g.max() == pytest.approx(MISCELE["farf_fl"], abs=4) and g.min() < -15 and b.alzo_freni == 0
    Re = b.st.vloc * f3f.corda / f3f.m.nu
    assert 14 < np.degrees(f3f.efficace(b.st.defl, Re)[f3f.ala]).max() < 30   # per la portanza i flap a 50° contano come circa 20


def test_modelli_senza_miscele():
    v = volo(Aereo(analizza(esempio("Tuttala"))), farfalla=True, snap=5, diff=50)
    v.comandi.update(freni=1.0, beccheggio=1.0)
    avanti(v, 0.5)
    assert not v.ha_flap and not v.con_farfalla and v.snap == 0 and v.freni == 0
    v = volo(Aereo(analizza(esempio("Aliante RES"))), farfalla=True, snap=5)
    assert not v.con_farfalla and v.snap == 0                         # ha le lame


def test_le_miscele_stanno_nel_progetto(tmp_path, f3f):
    p = esempio("Aliante veloce / pendio")
    assert p.miscele == {} and Volo(f3f).miscele == MISCELE
    p.miscele = dict(snap=4.0)
    assert Progetto(**p.copia().__dict__).miscele == dict(snap=4.0)
    assert Volo(Aereo(analizza(p))).miscele["snap"] == 4


def test_limite_di_stallo_con_i_flap(f3f):
    """Con i flap giù l'ala stalla a incidenza più bassa, e «Assistito» lo sa."""
    v = volo(f3f, "Assistito")
    prima = v.stallo_ora
    v.flap = 15.0
    assert v.stallo_ora < prima - 0.5 and f3f.incidenza_stallo(0.0) == pytest.approx(f3f.stallo_equilibratore()[0])
    memoria = f3f.memoria
    f3f.incidenza_stallo(10.0)
    assert f3f.memoria is memoria                                     # il calcolo non tocca il modello in volo


# ---------------------------------------------------------------- cavo
@pytest.mark.parametrize("tipo, minima", [("Verricello", 60), ("Elastico", 45)])
@pytest.mark.parametrize("pilota", ["Diretto", "Assistito"])
def test_traino(f3f, tipo, minima, pilota):
    v = volo(f3f, pilota)
    v.partenza = tipo
    v.lancia()
    assert v.cavo and v.pos[2] < 3
    while v.cavo and v.t < 30:
        if pilota == "Diretto":                                       # le semiali non sono uguali: qualcuno deve tenere le ali livellate
            v.comandi["rollio"] = float(np.clip(-1.5 * v.assetto()[0], -1, 1))
        v.passo()
    s = v.sgancio
    assert s and not v.esito and minima < s.quota < 160 and s.tiro > 2 * f3f.massa * 9.81 and 0.1 < s.sforzo < 1.2
    # In «Diretto» nessuno abbassa il muso quando l'elastico si scarica: l'ala stalla e una semiala scende un po' di più
    assert abs(np.degrees(v.assetto()[0])) < (45 if (pilota, tipo) == ("Diretto", "Elastico") else 20)
    avanti(v, 3)
    assert v.sgancio is s and not v.esito


def test_sgancio_a_mano_e_partenze(f3f):
    v = volo(f3f)
    v.partenza = "Verricello"
    v.lancia()
    avanti(v, 2)
    v.sgancia()
    assert v.cavo is None and v.sgancio.quota > 5
    v.aria = Aria("Pendio", 7, 0)
    assert "Verricello" not in v.partenze()
    assert "Elastico" not in volo(Aereo(analizza(esempio("Trainer / divertimento")))).partenze()


# ---------------------------------------------------------------- registrazione
def test_la_polare_in_volo_ritrova_quella_calcolata(f3f):
    v = volo(f3f, "Assistito")
    v.pos[2] += 200
    avanti(v, 13)
    P = registro.polare(v.registro.dati())
    V, w = registro.calcolata(f3f.r, 1000 * f3f.massa)["crociera"]
    assert len(P) >= 3 and all(f == "crociera" and c == pytest.approx(float(np.interp(x, V, w)), rel=0.06) for x, c, f in P)
    e = registro.efficienza(v.registro.dati())[1]
    assert np.nanmedian(e) == pytest.approx(P[0][0] / P[0][1], rel=0.1)
    v.etichetta = "Prima"
    v.lancia()
    assert [q.nome for q in v.voli] == ["Prima"] and v.registro.durata < 0.1
    v.lancia()
    assert len(v.voli) == 1                                           # un volo appena cominciato non si tiene


def test_percorso():
    p, t, y, s, dt = registro.Percorso(), 0.0, -60.0, 1, 0.005
    basi = 0
    while p.stato != "finito" and t < 200:
        y1, t = y + 20 * s * dt, t + dt
        basi += p.aggiorna(t, dt, y, y1)
        y = y1
        if abs(y) > 60 + 1e-9:
            s = -int(np.sign(y))
    assert basi == 11 and len(p.tratti) == 10 and p.tratti[0] == pytest.approx(5, abs=0.02) and p.tratti[1:] == pytest.approx([6] * 9, abs=0.03)
    assert p.tempo == pytest.approx(sum(p.tratti)) == pytest.approx(59, abs=0.1)
    q = registro.Percorso()
    q.aggiorna(31.0, dt, -70.0, -70.0)                                # non è entrato in tempo: il tempo parte lo stesso
    assert q.stato == "in gara" and q.tempo == pytest.approx(1.0) and not q.tratti
    assert q.aggiorna(32.0, dt, -50.05, -49.95) and q.inizio == 30


# ---------------------------------------------------------------- scheda
def test_nella_scheda(f3f):
    from PySide6.QtWidgets import QApplication
    from planedesigner.interfaccia.registro import DialogoVoli
    from planedesigner.interfaccia.simulatore import Simulatore
    QApplication.instance() or QApplication([])
    w = Simulatore()
    r = f3f.r
    w.r, w.a = r, [r, f3f, 0.0, r.m.p.massa]
    w._monta(*w.a)
    w._tabella()
    dette = []
    w.cambiato.connect(dette.append)
    v = w.scena.volo
    assert "Verricello" in [w.part.itemText(i) for i in range(w.part.count())] and not w.m_su.isEnabled()
    w.m_snap.setValue(4)
    w.m_farf.setChecked(True)
    assert v.miscele["snap"] == 4 and dette[-1]["miscele"]["farfalla"] and w.m_su.isEnabled()
    w.c_f3f.setChecked(True)
    assert v.percorso and v.aria.luogo == "Pendio" and "Verricello" not in [w.part.itemText(i) for i in range(w.part.count())]
    avanti(v, 6)
    v.lancia()
    avanti(v, 6)
    w._comandi()
    assert w.b_voli.isEnabled() and "2 voli" in w.t_voli.text()
    d = DialogoVoli(None, [*v.voli, v.registro], registro.calcolata(r, 1750), "prova")
    assert len(d.scelti) == 2 and d.t.rowCount() == 2
    w.luogo.setCurrentText("Pianura")
    w._aria()
    assert v.percorso is None
    w.deleteLater()


def test_avviso_della_base():
    from planedesigner.interfaccia.suono import Sintesi
    s = Sintesi()
    s.base()
    x = np.concatenate([s.blocco() for _ in range(20)])[:, 0]
    assert abs(x[:8000]).max() > 0.05 and abs(x[13000:]).max() < 1e-3

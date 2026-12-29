"""Cambio di profilo in qualsiasi momento e baricentro spostato durante il volo simulato."""
import numpy as np
import pytest

from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.profili import carica, scrivi_dat
from planedesigner.calcolo.progetto import esempio
from planedesigner.calcolo.simulatore import PILOTAGGI, Aria, Volo
from planedesigner.calcolo.stabilita import con_baricentro
from planedesigner.calcolo.volo import Aereo


def aspetta(app, f, limite=60.0):
    import time
    t = time.time()
    while not f():
        app.processEvents()
        time.sleep(0.01)
        assert time.time() - t < limite, "calcolo non finito"


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def termica():
    r = analizza(esempio("Aliante da termica"))
    return r, Aereo(r)


@pytest.fixture
def finestra(app):
    from planedesigner.interfaccia.finestra import Finestra
    w = Finestra(esempio("Trainer / divertimento"))
    w.show()
    aspetta(app, lambda: w.r is not None)
    yield w
    w.modificato = False
    w.close()


# ------------------------------------------------------------------ baricentro in volo
def _in_volo(a):
    v = Volo(a, Aria("Pianura", 0, 0))
    v.pilotaggio = PILOTAGGI[2]
    for _ in range(100):
        v.passo()
    return v


def test_spostare_il_baricentro_non_sposta_il_modello(termica):
    r, a = termica
    v = _in_volo(a)
    v.om = np.array([0.3, 0.5, -0.2])
    muso = lambda: (v.pos + v.R @ -v.aereo.cg, v.vel + v.R @ np.cross(v.om, -v.aereo.cg))
    ruote, prima, assetto = v.punti + v.aereo.cg, muso(), v.R.copy()
    v.sposta_cg(con_baricentro(a, 0.012))
    for x, y in zip(prima, muso()):
        assert np.allclose(x, y)
    assert np.allclose(v.R, assetto) and np.allclose(ruote, v.punti + v.aereo.cg)
    v.sposta_cg(con_baricentro(a, 0.0))
    assert np.allclose(prima[0], muso()[0])


def test_senza_ricompensare_il_muso_segue_il_peso(termica):
    r, a = termica
    fine = {}
    for mm in (-15, 0, 15):
        v = _in_volo(a)
        v.sposta_cg(con_baricentro(a, mm / 1000))
        for _ in range(200):
            v.passo()
        fine[mm] = np.degrees(v.assetto()[1])
    assert fine[-15] < fine[0] - 2 and fine[15] > fine[0] + 2


def test_ricompensato_resta_in_assetto(termica):
    r, a = termica
    v = _in_volo(a)
    prima = v.eq0
    v.sposta_cg(con_baricentro(a, -0.015))
    v.compensa(v.prepara(con_baricentro(a, -0.015)))
    assert v.eq0 < prima - 0.5                                        # più peso davanti: serve cabrare
    for _ in range(400):
        v.passo()
    assert not v.esito and abs(np.degrees(v.assetto()[1]) - 1.5) < 3
    v.compensa(v.prepara(con_baricentro(a, 0.0)))
    assert v.eq0 == pytest.approx(prima, abs=0.05)


def test_assetti_veloci_del_nuovo_baricentro(termica):
    """Al pendio gli assetti veloci si ricordano: non devono passare da un baricentro all'altro."""
    a = termica[1]
    a._veloci = {(15.0, 0.0): (1.0, 2.0)}
    assert not hasattr(con_baricentro(a, 0.01), "_veloci") and hasattr(a, "_veloci")
    del a._veloci


def test_cursore_nel_simulatore(app, termica):
    from planedesigner.interfaccia.simulatore import Simulatore
    w = Simulatore()
    w.mostra(termica[0])
    aspetta(app, lambda: w.scena.volo is not None)
    v, mm = w.scena.volo, w.c_cg.value()
    x0, eq = v.aereo.cg[0], v.eq0
    assert mm == round(1000 * termica[0].m.cg) and not w.b_cg.isEnabled()
    w.scena.sposta(-10)
    assert v.aereo.cg[0] == pytest.approx(x0 - 0.010, abs=6e-4) and w.b_cg.isEnabled()
    aspetta(app, lambda: v.eq0 != eq)
    w.c_comp.setChecked(False)
    aspetta(app, lambda: v.eq0 == pytest.approx(eq, abs=1e-6))
    # Memorizzata e attuale tengono ognuna il suo baricentro
    w._memorizza()
    w.c_cg.setValue(mm + 5)
    w.b_alt.setChecked(True)
    assert w.c_cg.value() == mm - 10 and v.aereo.cg[0] == pytest.approx(x0 - 0.010, abs=6e-4)
    w.b_alt.setChecked(False)
    assert w.c_cg.value() == mm + 5
    dati = []
    w.cambiato.connect(dati.append)
    w._usa_cg()
    assert dati[0]["ms"] == pytest.approx(100 * termica[0].m.ms - 0.5 / termica[0].m.w.cma, abs=0.06)
    aspetta(app, lambda: not w.c_trim.occupata and not w.calcoli.occupata)


# ------------------------------------------------------------------ profili
def test_cambia_profilo_in_tutta_l_ala(app, finestra, monkeypatch):
    from planedesigner.interfaccia import finestra as F
    w = finestra

    def scegli(dove, nome):
        def prova(self):
            self.c_dove.setCurrentIndex(self.c_dove.findData(dove))
            self.cerca.setText(nome)
            assert self.scelto == nome
            self.done(1)
            return 1
        monkeypatch.setattr(F.CambiaProfilo, "exec", prova)
        w._cambia_profilo()
    scegli("ala", "sd7037")
    assert {s.profilo for s in w.p.sezioni} == {"sd7037"} and "sd7037" not in w.p.profili_personali
    coda = w.p.profilo_coda
    aspetta(app, lambda: w.r.p0.sezioni[0].profilo == "sd7037")
    scegli(1, "naca2411")                                             # calcolato, non è un file della libreria
    assert [s.profilo for s in w.p.sezioni][:2] == ["sd7037", "naca2411"] and w.p.profilo_coda == coda
    aspetta(app, lambda: w.r.p0.sezioni[1].profilo == "naca2411")
    scegli("coda", "ht14")
    assert w.p.profilo_coda == "ht14" and w.p.sezioni[0].profilo == "sd7037"
    w._storia(-1)
    assert w.p.profilo_coda == coda
    aspetta(app, lambda: w.r.p0.profilo_coda == coda and not (w.lavoro and w.lavoro.isRunning()))


def test_elenchi_e_importazione(app, tmp_path, termica):
    from planedesigner.interfaccia.profilo import CODA, LIBRERIA, CambiaProfilo
    r = termica[0]
    d = CambiaProfilo(None, r.p0, r)
    d.show()
    aspetta(app, lambda: d.righe and d.lavoro is None)
    assert d.righe[0].voto >= d.righe[-1].voto and d.scelto == r.p0.sezioni[0].profilo
    d.fonte.setCurrentText(LIBRERIA)
    assert len(d.righe) > 2000
    d.cerca.setText("nonesiste")
    assert d.scelto is None and not d.usa.isEnabled()
    d.cerca.clear()
    d.c_dove.setCurrentIndex(d.c_dove.findData(CODA))
    d.fonte.setCurrentIndex(0)
    for o in d.righe:
        assert abs(carica(o.nome).curvatura) < 2e-3, o.nome
    f = tmp_path / "mio.dat"
    scrivi_dat(f, "mio profilo", carica("mh32").coordinate)
    d.importa(f)
    assert d.scelto == "mio profilo" and "mio profilo" in d.importati
    d.done(0)


def test_usa_il_confronto(app, finestra):
    w = finestra
    w.vai(w.pro)
    w._scheda()
    w.pro.conf.setText("nonesiste")
    w.pro._confronta()
    assert not w.pro.b_conf1.isEnabled()
    w.pro.conf.setText("RG15")
    w.pro._confronta()
    w.pro.b_conf2.click()
    assert {s.profilo for s in w.p.sezioni} == {"rg15"} and "rg15" not in w.p.profili_personali
    aspetta(app, lambda: w.r.p0.sezioni[0].profilo == "rg15")


def test_flap_interni_solo_senza_coda(app):
    """La scheda compare con la tuttala e sparisce, da linguette, menu e «Avanti», se il modello ha la coda; se era aperta si resta in Analisi."""
    from planedesigner.interfaccia.finestra import Finestra
    w = Finestra(esempio("Tuttala"))
    k = next(i for i in range(w.schede.count()) if w.schede.widget(i).widget() is w.fli)
    primo, bb = w.righe[w.gruppo[k]]
    aspetta(app, lambda: w.r is not None)
    assert not bb[k - primo].isHidden() and w.azioni[k].isVisible() and "Flap interni" in w.voci[w.gruppo[k]].toolTip()
    w.vai(w.stb)
    assert "Flap interni" in w.b_avanti.text()
    w.b_avanti.click()
    assert w.schede.currentIndex() == k
    w._risultati(analizza(esempio("Aliante da termica")))
    assert w.schede.currentIndex() == primo and bb[k - primo].isHidden() and not w.azioni[k].isVisible()
    assert "Flap interni" not in w.voci[w.gruppo[k]].toolTip()
    w.vai(w.stb)
    assert "Struttura" in w.b_avanti.text()
    w.b_avanti.click()
    assert w.schede.currentWidget().widget() is w.stru
    assert w._vicina(-1) == k - 1
    w._risultati(analizza(esempio("Tuttala dritta")))
    assert not bb[k - primo].isHidden()
    aspetta(app, lambda: not w.lavoro.isRunning())
    w.close()


def test_rollio_uguale_dappertutto(app):
    """Riquadro in alto, Confronto e Parti mobili danno lo stesso rollio alla stessa velocità; accanto al rollio voluto c'è la velocità."""
    from planedesigner.calcolo.confronto import numeri
    from planedesigner.calcolo.mobili import effetto, rollio_pieno
    from planedesigner.interfaccia.finestra import Finestra
    from planedesigner.interfaccia.pagine import n
    w = Finestra(esempio("Aliante veloce / pendio"))
    testo = lambda: w.kpi["Rollio"][1].text()
    aspetta(app, lambda: w.r is not None and "°/s" in testo())
    r = w.r
    vero = abs(effetto(Aereo(r), r.extra["V_rollio"], alettoni=r.m.p.alettone_gradi).rollio)
    assert rollio_pieno(r) == pytest.approx(vero, rel=1e-3) and testo() == f"{n(vero, 0)}°/s"
    assert numeri(r)["rollio"] == pytest.approx(vero, rel=1e-3) and vero < 0.75 * r.extra["rollio"]
    w.vai(w.mob)
    aspetta(app, lambda: w.mob.r is r)
    assert w.mob.t_voluto.text() == f"Rollio voluto a {n(1.3 * r.Vs)} m/s"
    w._mostra_rollio((None, 1.0))                                     # il risultato di un progetto vecchio non si scrive
    assert testo() == f"{n(vero, 0)}°/s"
    w._risultati(analizza(esempio("Aliante RES")))
    assert testo() == "—"
    aspetta(app, lambda: not w.lavoro.isRunning())
    w.close()

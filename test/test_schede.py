"""Virata, carichi, motore, confronto, taratura, radio, vortici e disegno del simulatore."""
import json
from types import SimpleNamespace as NS

import numpy as np
import pytest

from planedesigner.calcolo import motore as MO
from planedesigner.calcolo.confronto import VOCI, dati_versione, numeri
from planedesigner.calcolo.fusoliera import elica
from planedesigner.calcolo.galleria import circolazione, estremita, passo_vortice, velocita, vortici
from planedesigner.calcolo.involucro import involucro, punto
from planedesigner.calcolo.prestazioni import G0, analizza
from planedesigner.calcolo.progetto import CATEGORIE, Progetto, esempio
from planedesigner.calcolo.radio import regolazioni
from planedesigner.calcolo.taratura import leggi_volo, pesi, prevista, tara
from planedesigner.calcolo.virata import caduta_inclinato, raggio_minimo, stretta, termica
from planedesigner.calcolo.volo import Aereo


@pytest.fixture(scope="module")
def modelli():
    return {c: analizza(esempio(c)) for c in CATEGORIE}


# ------------------------------------------------------------------ virata
def test_virata_leggi_di_scala(modelli):
    r = modelli["Aliante da termica"]
    (V0, w0), (V, w) = caduta_inclinato(r, 0), caduta_inclinato(r, 60)
    assert np.allclose(V / V0, np.sqrt(2)) and np.allclose(w / w0, 2**1.5)
    t = termica(r, 2.0, 25.0)
    assert t.V**2 / (G0 * np.tan(np.radians(t.gradi))) == pytest.approx(t.R, rel=0.02)
    assert termica(r, 4.0, 25.0).sale > t.sale and termica(r, 2.0, 60.0).R > t.R


def test_virata_stretta_ai_limiti(modelli):
    r = modelli["Aliante veloce / pendio"]
    q = stretta(r, 2 * r.Vs)
    assert q.limite == "stallo" and q.n[-1] == pytest.approx(4) and np.all(np.diff(q.R) < 0)
    assert stretta(r, 6 * r.Vs).n[-1] == pytest.approx(r.m.p.n_max)
    assert float(raggio_minimo(r, 2 * r.Vs)) == pytest.approx(q.R[-1])


# ------------------------------------------------------------------ carichi
def test_diagramma_di_manovra(modelli):
    for r in modelli.values():
        q = involucro(r, 5)
        assert (q.V_manovra / r.Vs) ** 2 == pytest.approx(q.regge)
        assert punto(r, q, q.V_manovra, 0).margine == pytest.approx(1)
        assert punto(r, q, 2 * r.Vs, 0).raffica == pytest.approx(1)
        assert np.all(np.diff(q.raffica_su) > 0)


# ------------------------------------------------------------------ motore
def test_equilibrio_motore_elica():
    g = NS(kv=1000, r=0.09, i0=0.5, imax=20, celle=3, mah=2200, ri=0.004, D=10 * 0.0254, P=4.5 * 0.0254)
    q = MO.lavoro(g, 0.0)
    kt = 60 / (2 * np.pi * g.kv)
    assert float(q.Q) == pytest.approx(kt * (float(q.I_motore) - g.i0), rel=1e-3)
    assert 0.8 < float(q.T) / G0 < 1.4                                # taglia comune: circa 1 kg con 3 celle e 10x4,5
    v = MO.lavoro(g, np.linspace(0, 15, 20))
    assert np.all(np.diff(v.T) < 0) and np.all(np.diff(v.I) < 0) and np.all(np.diff(v.n) > 0)
    assert np.all(v.resa_motore < 1) and np.all(v.resa < 0.9)


def test_proposta_motore(modelli):
    for c, r in modelli.items():
        if not r.m.p.motore:
            continue
        p = r.m.p.copia()
        for k, v in MO.proponi(r).items():
            setattr(p, k, v)
        q = MO.analizza_motore(r, MO.gruppo(p))
        assert 0.95 < q.T0 / (p.spinta / 1000 * G0) < 1.3 and q.I0 <= p.mot_imax and q.Vmax and not q.avvisi, c
        assert p.ventola or elica(p, 1.225).D == pytest.approx(p.elica_d * 0.0254)


# ------------------------------------------------------------------ confronto
def test_versioni_nel_progetto(tmp_path, modelli):
    p = esempio()
    p.versioni = [dict(nome="Prima", dati=dati_versione(p))]
    p.versioni.append(dict(nome="Dopo", dati=dati_versione(p)))
    assert p.versioni[1]["dati"]["versioni"] == []
    p.salva(tmp_path / "p.json")
    q = Progetto.apri(tmp_path / "p.json")
    assert [v["nome"] for v in q.versioni] == ["Prima", "Dopo"] and Progetto.da_dict(q.versioni[0]["dati"]).sezioni == p.sezioni
    n = numeri(modelli["Aliante da termica"])
    assert set(n) == {v[0] for v in VOCI} and n["LD"] == modelli["Aliante da termica"].LD_max


def test_progetti_vecchi():
    d = esempio().a_dict()
    for k in ("versioni", "misure", "elica_d", "mot_kv"):
        d.pop(k)
    assert Progetto.da_dict(json.loads(json.dumps(d))).misure == {}


# ------------------------------------------------------------------ taratura
def test_taratura_ritrova_la_resistenza(modelli):
    r = analizza(esempio())
    p = r.m.p
    V, M = np.array([1.3, 1.8, 2.4]) * r.Vs, 1.15 * p.massa
    p.misure = dict(punti=[[v, float(prevista(r, v, M, 27.0)), M] for v in V])
    q = tara(r)
    assert q.extra == pytest.approx(27, abs=0.1) and q.dopo < 1e-6 < q.prima and q.usati == 3
    # La stessa correzione messa nel progetto cambia davvero la polare così
    s = p.copia()
    s.resistenza_extra = 27.0
    s = analizza(s)
    assert np.interp(9, s.inviluppo.V, s.inviluppo.caduta) == pytest.approx(float(prevista(r, 9, p.massa, 27)), rel=1e-3)
    p.misure = dict(punti=[[500, 1, 0]])
    assert tara(r).extra is None


def test_pesi_veri_danno_le_densita():
    p = esempio()
    p.misure = dict(ala=480.0, totale=1000.0)
    r = analizza(p)
    c = pesi(r).cambi
    assert c["massa"] == 1000 and c["densita_ala"] * r.m.w.S * 100 == pytest.approx(480, rel=0.01) and "densita_fus" not in c


def test_volo_da_csv(tmp_path):
    t = np.arange(0, 60, 0.5)
    f = tmp_path / "volo.csv"
    f.write_text("Tempo (s);Quota (m);Velocità (km/h)\n" + "\n".join(f"{a:.1f};{200 - 0.6 * a:.2f};{36 + 0.2 * np.sin(a):.2f}".replace(".", ",") for a in t))
    q = leggi_volo(f)
    assert len(q) >= 5 and all(abs(v - 10) < 0.1 and abs(w - 0.6) < 0.05 for v, w, _ in q)
    f.write_text("a;b\n1;2\n")
    with pytest.raises(ValueError):
        leggi_volo(f)


# ------------------------------------------------------------------ radio
def test_regolazioni_radio(modelli):
    for c, r in modelli.items():
        q = regolazioni(Aereo(r))
        D = q.diff
        assert (D is None) == (c == "Aliante RES")                     # senza alettoni non c'è differenziale
        if D is None:
            continue
        assert np.all(np.diff(D.rollio) < 0) and np.all(np.diff(D.imbardata) > 0), c         # meno corsa in giù: meno rollio e meno imbardata contraria
        assert all(x.su > 0 and x.mm_su > 0 for x in q.righe)
        assert D.rapporto == 1 if r.m.p.senza_coda or c == "Acrobatico" else D.rapporto < 1
        assert next(f for f in q.fasi if f.nome == "crociera").eq == pytest.approx(-0.0, abs=1.0)


# ------------------------------------------------------------------ vortici marginali
def test_vortici_marginali(modelli):
    r = modelli["Delta"]
    a = Aereo(r)
    st = a.statico(10.0, 6.0, 0, 0, 0, 0, 0)
    dx, sx = (next(v for v in estremita(a, st) if v.nome == "Ala" and v.P[1] * k > 0) for k in (1, -1))
    assert dx.G == pytest.approx(sx.G, rel=1e-3) and dx.G > 0 and dx.P[1] == pytest.approx(r.m.p.apertura / 2000, rel=0.02)
    # Teorema di Stokes: girando attorno a mezza scia, lontano a valle, si ritrova la circolazione
    G, x, H, I = circolazione(a, st), dx.P[0] + 3 * a.b, 1.5 * a.b, 0
    q = np.array([[x, 0, -H], [x, H, -H], [x, H, H], [x, 0, H]])
    for A, B in zip(q, np.roll(q, -1, 0)):
        X = A + (B - A) * ((np.arange(400) + 0.5) / 400)[:, None]
        I += ((velocita(a, st, G, X) - st.V / st.V_ms) @ (B - A)).mean() * st.V_ms
    assert I == pytest.approx(dx.G, rel=0.03)
    # Più incidenza, vortice più forte ed elica più stretta; senza portanza non c'è
    piu = a.statico(10.0, 10.0, 0, 0, 0, 0, 0)
    forte = max(estremita(a, piu), key=lambda v: v.G)
    assert forte.G > 1.3 * dx.G and passo_vortice(forte, 10.0, 0.05) < passo_vortice(dx, 10.0, 0.05)
    X, forza = vortici(a, st, dx.P[0] + 1.0)
    assert len(X) == len(forza) == 12 and np.isfinite(X).all()


@pytest.fixture(scope="module")
def qt():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_visuale_in_coda_senza_scatti(qt):
    """Con quadri di durata irregolare la visuale resta alla stessa distanza dal modello, e disegnare due volte non la sposta."""
    from planedesigner.calcolo.simulatore import DT, Aria, Volo
    from planedesigner.calcolo.volo import Aereo
    from planedesigner.interfaccia.simulatore import RITARDO, Scena
    s = Scena()
    s.volo = v = Volo(Aereo(analizza(esempio())), Aria("Pianura", 0, 0))
    v.R, v.vel, x0 = np.eye(3), np.array([-15.0, 0, 0]), v.pos.copy()
    s.camera, t, d = 1, 0.0, []
    for dt in np.random.default_rng(3).uniform(0.012, 0.045, 80):
        t += dt
        s.trascorso, passi = s.trascorso + dt, int(t / DT)
        s.resto = t - passi * DT
        v.pos = x0 + v.vel * passi * DT
        s.pos = v.pos + s.resto * v.vel
        C = s._camera()[0]
        assert np.allclose(C, s._camera()[0])
        d.append(C[0] - s.pos[0])
    assert np.ptp(d[50:]) < 0.01
    assert d[-1] == pytest.approx(2.6 * v.aereo.b + 15 * RITARDO, abs=0.02)


@pytest.mark.parametrize("visuale", [0, 2])
def test_si_vede_se_il_modello_si_muove(qt, visuale):
    """Contro il cielo non ci sono riferimenti: il modello in salita sta più in alto del centro, senza tremare né uscire dallo schermo; da fermo torna al centro."""
    from planedesigner.calcolo.simulatore import DT, Aria, Volo
    from planedesigner.calcolo.volo import Aereo
    from planedesigner.interfaccia.simulatore import Scena
    s = Scena()
    s.resize(1000, 600)
    s.volo = v = Volo(Aereo(analizza(esempio())), Aria("Pianura", 0, 0))
    v.R, x0, viste = np.eye(3), np.array([5.0, 40, 40]), []
    for V in (0.0, 15.0, 60.0):
        s.camera, s.cam, t, y = visuale, None, 0.0, []
        v.vel = np.array([0, 0, V])
        for dt in np.random.default_rng(3).uniform(0.012, 0.045, 50):
            t += dt
            s.trascorso, passi = s.trascorso + dt, int(t / DT)
            s.resto = t - passi * DT
            v.pos = x0 + v.vel * passi * DT
            s.pos = v.pos + s.resto * v.vel
            s.C, s.B, s.f = s._camera()
            y.append(300 - s._proietta(s.pos)[1])
        assert abs(np.diff(y[30:], 2)).max() < 2
        viste.append(y[-1])
    assert abs(viste[0]) < 1 and all(30 < q < 200 for q in viste[1:])


@pytest.mark.parametrize("luogo", ["Pianura", "Pendio"])
def test_terreno_a_strisce(qt, luogo):
    """Diviso tra i thread o in un pezzo solo il terreno è identico, e ogni raggio verso il basso lo trova."""
    from planedesigner.calcolo.simulatore import Aria
    from planedesigner.interfaccia.scenario import Scenario
    s = Scenario(Aria(luogo, 7, 0))
    s._prato()
    s.finisci()
    B = np.array([[0, 1.0, 0], [0.6, 0, 0.8], [0.8, 0, -0.6]])
    u, v = np.linspace(-0.6, 0.6, 90), np.linspace(0.4, -0.4, 60)
    C = [-130.0, 5.0, 70.0]
    tutto = s._striscia(u, v, C, B, 900.0, 4)
    assert np.array_equal(tutto, np.concatenate([s._striscia(u, q, C, B, 900.0, 4) for q in np.array_split(v, 3)]))
    assert (tutto[..., 3] == 255).all()


def test_il_pendio_nasconde_cio_che_sta_dietro(qt):
    """Dal ciglio non si vede chi sta ai piedi del pendio, dal basso non si vede il pianoro; in pianura si vede tutto."""
    from planedesigner.calcolo.simulatore import Aria
    from planedesigner.interfaccia.scenario import Scenario
    s = Scenario(Aria("Pendio", 7, 0))
    s._prato()
    s.finisci()
    occhio, valle = np.array([0.0, 0, 1.7]), np.array([-160.0, 0, -30])
    piede, alto, pianoro = [-101.0, 0, -39.9], [-60.0, 0, 10], [120.0, 0, 0]
    assert (s.coperto(occhio, [piede, alto, pianoro])[0] > 0).tolist() == [True, False, False]
    assert s.coperto(valle, [pianoro])[0][0] > 10 and s.ciglio(valle, pianoro, 1.0) is False
    assert s.ciglio(occhio, alto, 1.0) is None
    # Lo stesso giudizio del terreno disegnato: un raggio verso il punto coperto incontra prima il pendio
    for C, P in ((occhio, piede), (valle, pianoro), (occhio, [-160.0, 0, -39.5])):
        D = np.asarray(P, float) - C
        d = [(z + m * (C[0] - a) - C[2]) / (D[2] - m * D[0]) for a, b, z, m in s.piani if D[2] - m * D[0] < -1e-9]
        x = [(C[0] + q * D[0], q, k) for q, k in zip(d, [p for p in s.piani if D[2] - p[3] * D[0] < -1e-9])]
        prima = any(0 < q < 0.99 and k[0] <= u <= k[1] for u, q, k in x)
        assert prima == bool(s.coperto(C, [P])[0][0] > 0)
    # La parte di schermo libera sta sopra la linea del ciglio
    B = np.array([[0, 1.0, 0], [0, 0, 1.0], [-1.0, 0, 0]])
    r = s.sopra((-50.0, -20.0), 800, 600, B, 500.0).boundingRect()
    assert r.top() == 0 and r.bottom() == pytest.approx(300 + 500 * 0.4)
    p = Scenario(Aria("Pianura", 7, 0))
    p._prato()
    p.finisci()
    assert p.ciglio(occhio, [200.0, 0, 0], 1.0) is None


def test_rollio_e_salita_sul_cruscotto():
    from planedesigner.calcolo.simulatore import Aria, Volo
    from planedesigner.calcolo.volo import Aereo
    v = Volo(Aereo(analizza(esempio())), Aria("Pianura", 0, 0))
    v.pilotaggio, v.pos[2], v.comandi["rollio"] = "Diretto", 200.0, 1.0
    for _ in range(100):
        v.passo()
    s = v.strumenti()
    assert s["rollio"] == pytest.approx(-np.degrees(v.om[0])) and s["rollio"] > 20 and v.assetto()[0] > 0
    assert abs(s["salita"] - v.vel[2]) <= abs(v.salita - v.vel[2]) + 1e-9          # il numero segue più da vicino del tono


def test_finestra_foamcut_divide_in_tratti(tmp_path):
    import json
    import time

    from PySide6.QtWidgets import QApplication

    from planedesigner.calcolo.prestazioni import analizza
    from planedesigner.calcolo.progetto import esempio
    from planedesigner.interfaccia.foamcut import DialogoFoamCut
    r = analizza(esempio("Aliante veloce / pendio"))
    d = DialogoFoamCut(None, r.p0, r)

    def aspetta():
        fine = time.time() + 20
        while d.tratti is None and time.time() < fine:
            QApplication.processEvents()
            time.sleep(0.01)
        return len(d.tratti[0].y) - 1
    for i, si in enumerate((True, True, False, False)):              # il passo centine solo dove le centine ci sono
        d.met.setCurrentIndex(i)
        assert d.passo.isHidden() != si
    assert not d.ok.isEnabled()                                      # finché i tratti non sono pronti
    fini = aspetta()
    assert d.ok.isEnabled() and f"{fini} tratti" in d.esito.text()
    d.scarto.setValue(1.0)
    assert d.tratti is None
    grossi = aspetta()
    assert grossi < fini
    d.salva(tmp_path / "a.json")
    assert len(json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))["segments"]) == grossi
    assert r.p0.taglio_scarto == 1.0


def test_zoom_della_visuale(qt):
    """+ e - ingrandiscono la visuale in uso, 0 la riporta normale; ognuna ricorda il suo e ci sono dei limiti."""
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from planedesigner.calcolo.simulatore import Aria, Volo
    from planedesigner.calcolo.volo import Aereo
    from planedesigner.interfaccia.simulatore import ZOOM, Simulatore
    w = Simulatore()
    s = w.scena
    s.volo = Volo(Aereo(analizza(esempio())), Aria("Pianura", 0, 0))
    s.pos, s.camera = s.volo.pos.copy(), 0
    premi = lambda k, t="": s.keyPressEvent(QKeyEvent(QEvent.KeyPress, k, Qt.NoModifier, t))
    f0 = s._camera()[2]
    premi(Qt.Key_Plus, "+")
    assert s._camera()[2] == pytest.approx(1.15 * f0) and w.t_zoom.text() == "1,1×"
    s.camera = 1
    assert s.zoom == 1
    s.camera = 0
    for _ in range(40):
        premi(Qt.Key_Minus, "-")
    assert s.zoom == ZOOM[0]
    premi(Qt.Key_0, "0")
    assert s.zoom == 1 and s._camera()[2] == pytest.approx(f0) and w.t_zoom.text() == "1,0×"


def test_scheda_flap_interni(qt):
    """La tuttala riceve i settaggi con un clic; il modello con coda legge perché la scheda è vuota."""
    from planedesigner.calcolo.prestazioni import analizza
    from planedesigner.calcolo.progetto import esempio
    from planedesigner.interfaccia.flap_interni import FlapInterni, _prepara
    w, dati = FlapInterni(), []
    w.cambiato.connect(dati.append)
    r = analizza(esempio("Tuttala"))
    _prepara(r, lambda *_: None)
    w.mostra(r)
    assert not w.w_l.isHidden() and w.vuota.isHidden() and "neutra" in w.n_l.text()
    w.c_l.setValue(15)
    assert "alza il muso" in w.v_l.text()
    w.c_l.setValue(80)
    assert "abbassa il muso" in w.v_l.text()
    w.b_usa.click()
    assert "corsa prevista" not in w.v_b.text()                   # 5,5° più l'assetto: bastano i 15° del modello
    assert dati[0]["flap_interni"] and dati[0]["miscele"]["farfalla"]
    r = analizza(esempio("Trainer / divertimento"))
    _prepara(r, lambda *_: None)
    w.mostra(r)
    assert w.w_l.isHidden() and not w.vuota.isHidden()


def test_ottimizza_parti_mobili(qt):
    """La scheda confronta prima e dopo, scrive il progetto solo con «Usa» e scarta il risultato se il progetto cambia."""
    from planedesigner.calcolo.ottimizza_mobili import ottimizza_mobili
    from planedesigner.interfaccia.mobili import Mobili
    w, dati = Mobili(), []
    w.cambiato.connect(dati.append)
    p = esempio("Trainer / divertimento")
    r = analizza(p)
    w.mostra(r)
    assert w.t_ott.isHidden() and w.voluto.value() > 20
    o = ottimizza_mobili(p)
    w._trovato(o)
    assert not w.t_ott.isHidden() and w.t_ott.rowCount() > 6 and not dati
    w.b_usa.click()
    assert dati[0]["alettone_gradi"] == o.progetto.alettone_gradi and w.t_ott.isHidden()
    w._trovato(o)
    p2 = p.copia()
    p2.massa += 100
    w.mostra(analizza(p2))
    assert w.ott is None and w.t_ott.isHidden()
    w._trovato(o)
    assert w.ott is None

"""Radiocomando: calibrazione guidata, comandi, collegamento al simulatore. Il controllo è finto: qui non serve averne uno."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planedesigner.interfaccia import hid
from planedesigner.interfaccia import radiocomando as R


class Finto:
    """Otto canali come una radio EdgeTX; l'elevatore è al contrario e il motore sta sul terzo canale."""
    nome, uso, nomi, n_pulsanti = "Radio di prova", 4, list("XYZ") + ["Rx", "Ry", "Rz", "S1", "S2"], 6

    def __init__(self):
        self.stick, self.tasti, self.vivo = dict(rollio=0.0, beccheggio=0.0, imbardata=0.0, gas=0.0), [False] * 6, True

    leva = -1.0                                                       # interruttore trasmesso come asse

    def apri(self):
        return True

    def chiudi(self):
        pass

    def leggi(self):
        s = self.stick
        x = [0.8 * s["rollio"] + 0.03, -0.9 * s["beccheggio"], 2 * s["gas"] - 1, s["imbardata"], self.leva, 0.0, 0.0, 0.0]
        return (x, list(self.tasti)) if self.vivo else None


def insegna(d, senza=()):
    """Segue la guida come farebbe una persona."""
    g = R.Guida(8)
    giro = lambda k, x, n=40: (d.stick.__setitem__(k, x), [g.leggi(d.leggi()[0]) for _ in range(n)])
    giro("rollio", 0.0)
    assert not g.avanti
    for k in d.stick:
        for x in (-1.0 if k != "gas" else 0.0, 1.0, 0.0):
            giro(k, x)
    assert g.avanti
    g.prosegui()
    giro("gas", 0.0)
    g.prosegui()
    for k, *_ in R.COMANDI:
        assert g.passo == "impara" and R.COMANDI[g.i][0] == k
        if k in senza:
            assert g.salta
            g.prosegui()
            continue
        giro(k, 1.0)
        giro(k, 1.0 if k == "gas" else 0.0)                  # il motore resta su: non deve disturbare il passo dopo
    assert g.finita
    d.stick["gas"] = 0.0
    return R.Regolazione(g.voci)


def test_calibrazione_guidata():
    d = Finto()
    r = insegna(d)
    assert {k: v["asse"] for k, v in r.voci.items()} == dict(rollio=0, beccheggio=1, imbardata=3, gas=2) and r.pronta
    assert all(abs(x) < 1e-6 for x in r.valori(d.leggi()[0]).values())
    d.stick.update(rollio=0.5, beccheggio=1.0, imbardata=-1.0, gas=0.25)
    v = r.valori(d.leggi()[0])
    assert v["rollio"] == pytest.approx(0.5, abs=0.02) and v["beccheggio"] == pytest.approx(1) and v["imbardata"] == pytest.approx(-1) and v["gas"] == pytest.approx(0.25)
    r.inverti("rollio")
    assert r.valori(d.leggi()[0])["rollio"] == pytest.approx(-0.5, abs=0.02)


def test_comandi_saltati_e_memoria(tmp_path):
    d, f = Finto(), tmp_path / "a" / "radio.json"
    r = insegna(d, ("imbardata", "gas"))
    assert r.pronta and set(r.voci) == {"rollio", "beccheggio"}
    R.salva(d.nome, r, f)
    R.salva("Un'altra", R.Regolazione(), f)
    assert R.carica(d.nome, f).voci == r.voci and not R.carica("Mai vista", f).pronta
    f.write_text("rotto")
    assert not R.carica(d.nome, f).pronta


def test_collegato_e_scollegato(tmp_path):
    d, f = Finto(), tmp_path / "radio.json"
    presenti = []
    q = R.Radiocomando(lambda: presenti, f)
    assert not q.aggiorna() and q.comandi() == {}
    presenti.append(d)
    assert q.aggiorna() and not q.in_uso                              # va calibrato
    q.memorizza(insegna(d))
    d.stick["rollio"] = 1.0
    assert q.comandi()["rollio"] == pytest.approx(1)
    d.vivo = False
    assert q.comandi() == {} and q.d is None
    d.vivo = True
    assert q.aggiorna() and q.in_uso                                  # la calibrazione è stata ricordata


def test_ricerca_vera_non_si_rompe():
    """Senza radio collegata l'elenco può essere vuoto, ma la chiamata al sistema deve funzionare."""
    for d in hid.cerca():
        assert d.nome and d.nomi and all(a < b for a, b in d.campo)
        d.chiudi()


def test_nel_simulatore(tmp_path):
    from PySide6.QtWidgets import QApplication
    from planedesigner.calcolo.prestazioni import analizza
    from planedesigner.calcolo.progetto import esempio
    from planedesigner.calcolo.simulatore import PILOTAGGI, Volo
    from planedesigner.calcolo.volo import Aereo
    from planedesigner.interfaccia.simulatore import Simulatore
    QApplication.instance() or QApplication([])
    w, d = Simulatore(), Finto()
    s = w.scena
    s.volo = Volo(Aereo(analizza(esempio("Trainer / divertimento"))))
    s.radio = q = R.Radiocomando(lambda: [d] if d.vivo else [], tmp_path / "radio.json")
    s._radio(0.016)
    assert "va calibrato" in w.t_radio.text() and not s.volo.lineare
    q.memorizza(insegna(d))
    q.regola.voci["fase"] = dict(asse=4, basso=-1.0, centro=0.0, alto=1.0)      # calibrazione salvata prima degli interruttori
    d.leva = 1.0
    d.stick.update(rollio=0.7, beccheggio=0.2, gas=0.6)
    s._radio(0.016)
    s._comandi(0.016)
    c = s.volo.comandi
    assert c["rollio"] == pytest.approx(0.7, abs=0.02) and c["gas"] == pytest.approx(0.6, abs=0.01) and s.volo.lineare
    assert s.volo.pilotaggio == PILOTAGGI[2] and s.volo.fase == list(s.volo.aereo.fasi())[-1]
    w.c_radio.setChecked(False)
    s._radio(0.016)
    assert not s.volo.lineare
    w.c_radio.setChecked(True)
    s.pausa = False
    s._radio(0.016)
    d.vivo = False
    s._radio(0.016)
    assert s.pausa and "Nessun" in w.t_radio.text()
    w.deleteLater()


def test_finestra_dei_canali(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    d = Finto()
    q = R.Radiocomando(lambda: [d], tmp_path / "radio.json")
    w = R.DialogoRadio(None, q)
    w._passo()
    assert len(w.canali) == 8 and "Calibra" in w.testo.text() and not w.b_avanti.isVisibleTo(w)
    w._calibra()
    w._passo()
    assert w.b_avanti.isVisibleTo(w) and not w.b_avanti.isEnabled()
    w.guida = None
    q.memorizza(insegna(d))
    d.stick["rollio"] = 1.0
    w._passo()
    assert w.barre["rollio"].x == pytest.approx(1)
    w._inverti("rollio")
    w._passo()
    assert w.barre["rollio"].x == pytest.approx(-1) and np.isfinite(w.barre["gas"].x)
    w.done(0)


# ---------------------------------------------------------------- interruttori
def assegna(d, funzione, mosse, occupati=(0, 1, 2, 3)):
    """mosse = [(funzione che muove il controllo, letture in cui resta lì)]."""
    m = R.Impara(funzione, occupati)
    for f, quante in [(lambda: None, 40), *mosse, (lambda: None, 200)]:
        f()
        for _ in range(quante):
            m.leggi(*d.leggi())
    return m


def tasti(d, *su):
    return lambda: d.tasti.__setitem__(slice(None), [i in su for i in range(6)])


def test_impara_gli_interruttori():
    d = Finto()
    m = assegna(d, "fase", [(tasti(d, 2), 30), (tasti(d), 30), (tasti(d, 3), 30)])           # tre posizioni con due pulsanti
    assert m.esito == dict(bit=[2, 3], posizioni=[[1, 0], [0, 0], [0, 1]], voci=["termica", "crociera", "veloce"])
    tasti(d)()
    m = assegna(d, "fase", [(tasti(d, 4), 60)])                                               # due posizioni
    assert m.esito["bit"] == [4] and m.esito["voci"] == ["crociera", "termica"]
    tasti(d)()
    m = assegna(d, "pilotaggio", [(tasti(d, 5), 15), (tasti(d), 5)])                          # pulsante a molla
    assert m.esito["voci"] == [R.NULLA, R.SEGUENTE]
    leva = lambda x: lambda: setattr(d, "leva", x)
    m = assegna(d, "pilotaggio", [(leva(0.0), 30), (leva(1.0), 30)])                          # un asse che salta
    assert m.esito["asse"] == 4 and np.allclose(m.esito["posizioni"], [-1, 0, 1]) and m.esito["voci"] == ["Assistito", "Stabilizzato", "Diretto"]
    m = assegna(d, "fase", [(lambda: d.stick.update(rollio=1.0), 30)])                        # uno stick già in uso non conta
    assert m.esito is None and m.errore is None
    m = assegna(d, "freni", [(leva(-1 + 0.25 * i), 20) for i in range(9)])                    # una manopola no
    assert m.errore


def test_segnali_che_ballano():
    """Quello che cambia da solo non si prende per un interruttore."""
    d, giro = Finto(), [0]

    class Balla(Finto):
        def leggi(self):
            giro[0] += 1
            x, b = d.leggi()
            b[0] = giro[0] % 4 < 2
            return x, b
    m = assegna(Balla(), "corse", [(tasti(d, 1), 40)])
    assert m.esito["bit"] == [1] and m.esito["voci"] == ["Normali", "Piene"]


def test_dati_fuori_standard():
    """Selettori a croce e dati del costruttore diventano segnali; uno che non risponde non stacca la radio."""
    class Prova(hid.Dispositivo):
        valori = dict(x=255, t=1, croce=0b0101, c=None)

        def _valore(self, e):
            if self.valori[e] is None:
                raise OSError
            return self.valori[e]
    d = Prova(None, "Prova", 4, [("x", "X", 0, 255), ("c", "Canale", 0, 100)], ["t"], [("croce", 4), ("c", 2)])
    d.aperto = True
    assert d.leggi() == ([1.0, -1.0], [True, True, False, True, False, False, False]) and len(d.segnali) == 7
    d.valori = d.valori | dict(x=None)
    assert d.leggi() is None


def test_elementi_dell_interlink():
    """La radio dell'utente: cinque assi, cinque pulsanti, un byte di tipo insolito e i dati del costruttore."""
    E = [(66, "k", 7, 4, 0, 1, 1), (37, "u", 1, 0x41, 0, 255, 8), (38, "v", 0xFF00, 0x30, 0, 255, 8)]
    E += [(27 + i, f"b{i}", 9, i + 1, 0, 1, 1) for i in range(5)] + [(32 + i, f"a{i}", 1, 0x30 + i, 0, 255, 8) for i in range(5)]
    assi, pulsanti, altri = hid._ordina(E)
    assert [q[0] for q in assi] == ["a0", "a1", "a2", "a3", "a4", "u"] and pulsanti == [f"b{i}" for i in range(5)] and altri == [("u", 8), ("v", 8)]
    assert hid._ordina(E[:3])[0] == []                                # senza assi veri non è un radiocomando


def test_potenziometro_dei_flap(tmp_path):
    from PySide6.QtWidgets import QApplication
    from planedesigner.calcolo.prestazioni import analizza
    from planedesigner.calcolo.progetto import esempio
    from planedesigner.calcolo.simulatore import Volo
    from planedesigner.calcolo.volo import Aereo
    from planedesigner.interfaccia.simulatore import Simulatore
    QApplication.instance() or QApplication([])
    d, f = Finto(), tmp_path / "radio.json"
    q = R.Radiocomando(lambda: [d], f)
    w = R.DialogoRadio(None, q)
    q.memorizza(insegna(d))

    def gira(x, n=1):
        d.leva = x
        for _ in range(n):
            w._passo()
    w.inter._assegna("flap")
    for x in np.linspace(0, 1, 20):
        gira(x)
    for x in np.linspace(1, -0.9, 40):
        gira(x)
    d.stick["rollio"] = 1.0                                           # uno stick toccato per sbaglio non conta
    gira(-0.9, 100)
    v = R.carica(d.nome, f).voci["flap"]
    assert w.inter.impara is None and v["asse"] == 4 and v["alto"] == pytest.approx(-0.9) and v["basso"] == pytest.approx(1.0) and "15°" in w.inter.flap.ora.text()
    w.inter.flap.giu.setValue(12)
    gira(0.05)
    assert R.carica(d.nome, f).voci["flap"]["giu"] == 12 and q.regola.flap(q.assi) == 0
    w._calibra()
    w.guida.voci, w.guida.passo = {k: x for k, x in q.regola.voci.items() if k != "flap"}, "fine"
    w._passo()
    assert "flap" in q.regola.voci                                    # rifare gli stick non lo cancella
    m = R.ImparaManopola()
    for x in [*np.linspace(-1, 1, 20), *[0.0] * 200]:
        m.leggi([x])
    assert m.errore and m.esito is None
    w.done(0)

    s = Simulatore()
    s.scena.volo = v = Volo(Aereo(analizza(esempio("Aliante da termica"))))
    s.scena.radio, d.stick["rollio"] = q, 0.0
    q.impegnato = False
    d.leva = -0.9
    s.scena._radio(0.016)
    assert v.comandi["flap"] == pytest.approx(12) and v.eq0 == pytest.approx(v.aereo.planata(v.velocita_volo(), 12.0)[1], abs=0.15)
    v.imposta_fase("termica")                                         # si somma a quelli della fase
    assert v.comandi["flap"] == pytest.approx(15)
    d.leva = 0.05
    s.scena._radio(0.016)
    a, e = v._assetto_volo(3.0)
    assert v.comandi["flap"] == 3 and (v.alfa0, v.eq0) == (a, e)
    s.deleteLater()


def test_interruttori_nel_simulatore(tmp_path):
    from PySide6.QtWidgets import QApplication
    from planedesigner.calcolo.prestazioni import analizza
    from planedesigner.calcolo.progetto import esempio
    from planedesigner.calcolo.simulatore import Volo
    from planedesigner.calcolo.volo import Aereo
    from planedesigner.interfaccia.simulatore import Simulatore
    QApplication.instance() or QApplication([])
    w, d, f = Simulatore(), Finto(), tmp_path / "radio.json"
    s = w.scena
    s.camera = 0
    s.volo = v = Volo(Aereo(analizza(esempio("Aliante da termica"))))
    r = insegna(d)
    r.interruttori = dict(fase=dict(bit=[2, 3], posizioni=[[1, 0], [0, 0], [0, 1]], voci=["termica", "crociera", "veloce"]), pilotaggio=dict(bit=[4], posizioni=[[0], [1]], voci=["Diretto", "Assistito"]),
                          visuale=dict(bit=[5], posizioni=[[0], [1]], voci=[R.NULLA, R.SEGUENTE]), freni=dict(asse=4, posizioni=[-1.0, 1.0], voci=["chiusi", "aperti"]),
                          rilancia=dict(bit=[0], posizioni=[[0], [1]], voci=[R.NULLA, "rilancia"]))
    R.salva(d.nome, r, f)
    assert R.carica(d.nome, f).interruttori == r.interruttori and R.carica(d.nome, f).voci == r.voci
    s.radio = R.Radiocomando(lambda: [d], f)

    def passa(*su, leva=-1.0):
        tasti(d, *su)()
        d.leva = leva
        for _ in range(3):
            s._radio(0.016)
            s._comandi(0.016)
    passa()
    assert (v.fase, v.pilotaggio, v.comandi["freni"], s.camera) == ("crociera", "Diretto", 0, 0)
    passa(2, 4, leva=1.0)
    assert (v.fase, v.pilotaggio, v.comandi["freni"]) == ("termica", "Assistito", 1) and w.pil.currentText() == "Assistito"
    passa(3)
    assert (v.fase, v.pilotaggio, v.comandi["freni"]) == ("veloce", "Diretto", 0)
    passa(5)
    passa()
    assert s.camera == 1                                              # tenuto premuto conta una volta sola
    v.t = 9.0
    passa(0)
    assert v.t < 1                                                    # rilanciato
    s.radio.impegnato = True
    passa(2)
    assert v.fase == "crociera"                                       # con la finestra dei canali aperta non comandano
    w.deleteLater()


def test_finestra_degli_interruttori(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    d = Finto()
    q = R.Radiocomando(lambda: [d], tmp_path / "radio.json")
    w = R.DialogoRadio(None, q)
    q.memorizza(insegna(d))
    w.inter._assegna("fase")
    for su, n in (((), 40), ((2,), 30), ((), 30), ((3,), 200)):
        tasti(d, *su)()
        for _ in range(n):
            w._passo()
    riga = w.inter.righe["fase"]
    assert w.inter.impara is None and [c.currentText() for c in riga.scelte] == ["termica", "crociera", "veloce"] and "pulsante 3, 4" in riga.testo.text()
    assert riga.scelte[2].styleSheet() and not riga.scelte[0].styleSheet()
    w.inter._cambia("fase", 0, "veloce")
    assert R.carica(d.nome, tmp_path / "radio.json").interruttori["fase"]["voci"][0] == "veloce"
    w._calibra()                                                      # rifare gli stick non cancella gli interruttori
    w.guida.voci, w.guida.passo = dict(q.regola.voci), "fine"
    w._passo()
    assert "fase" in q.regola.interruttori
    w.inter._togli("fase")
    w._passo()
    assert not riga.scelte and riga.testo.text() == "non assegnato"
    w.done(0)


# ---------------------------------------------------------------- suono
def _ascolta(blocchi=40, **k):
    from planedesigner.interfaccia.suono import Sintesi
    s = Sintesi()
    s.regola(**k)
    x = np.concatenate([s.blocco() for _ in range(blocchi)])[20 * 1024:, 0]
    return s, x, np.fft.rfftfreq(len(x), 1 / 44100), abs(np.fft.rfft(x * np.hanning(len(x))))


def test_suono_del_motore_ai_giri_dell_elica():
    """La nota più forte è il passaggio delle pale: due per giro; chi si avvicina la sente più acuta."""
    for n, avvicina in ((120.0, 0.0), (150.0, 0.0), (120.0, 30.0)):
        _, _, f, X = _ascolta(giri=n, giri_max=150.0, avvicina=avvicina)
        assert f[X.argmax()] == pytest.approx(2 * n / (1 - avvicina / 343), rel=0.03)


def test_suono_del_vento_con_la_velocita():
    forza, tono = [], []
    for V in (8.0, 16.0, 30.0):
        _, x, f, X = _ascolta(V=V)
        forza.append(x.std())
        tono.append((f * X).sum() / X.sum())
    assert forza[0] < 0.5 * forza[1] < 0.4 * forza[2] and tono[0] < tono[1] < tono[2]
    assert _ascolta(V=16.0, distanza=100.0)[1].std() < 0.3 * forza[1]


def test_suono_senza_scatti_e_silenzio():
    s, x, *_ = _ascolta(V=60.0, giri=200.0, giri_max=150.0)
    assert abs(x).max() <= 1 and np.isfinite(x).all()
    s.tace()
    y = np.concatenate([s.blocco() for _ in range(30)])[:, 0]
    assert abs(np.diff(np.r_[x[-1], y])).max() < 1.0 and abs(y[-1024:]).max() < 1e-3


def _vario(v, secondi=6.0):
    from planedesigner.interfaccia.suono import BLOCCO, HZ, Sintesi
    s = Sintesi()
    s.vario = v
    return np.concatenate([s.blocco() for _ in range(int(secondi * HZ / BLOCCO))])[:, 0], HZ


@pytest.mark.parametrize("v, nota, periodo", [(1.0, 842, 0.856), (3.0, 998, 0.496), (8.0, 1161, 0.15), (-3.0, 691, None), (0.0, None, None), (-1.5, None, None)])
def test_variometro_come_varios3(v, nota, periodo):
    """Frequenze, soglie e cadenza dello sketch VarioS3.ino: bip in salita, tono continuo sotto -2 m/s, silenzio in mezzo."""
    x, hz = _vario(v)
    if nota is None:
        assert abs(x).max() == 0
        return
    f = np.fft.rfftfreq(len(x), 1 / hz)[abs(np.fft.rfft(x * np.hanning(len(x)))).argmax()]
    assert f == pytest.approx(nota, abs=8)
    acceso = np.convolve(abs(x), np.ones(400) / 400, "same") > 0.05
    inizi = np.flatnonzero(np.diff(acceso.astype(int)) == 1) / hz
    if periodo is None:
        assert len(inizi) <= 1 and acceso[2000:-2000].all()
    else:
        assert np.diff(inizi).mean() == pytest.approx(periodo, rel=0.02)
    assert abs(np.diff(x)).max() < 0.1                                # niente schiocchi


def test_sibilo_sale_con_la_velocita():
    from planedesigner.interfaccia.suono import nota_sibilo
    forza = []
    for V in (20.0, 35.0):
        _, x, f, X = _ascolta(V=V, corda=0.2)
        k = nota_sibilo(V, 0.2)
        banda = (abs(f - k) < 60)
        forza.append((X[banda] ** 2).sum())
        assert X[banda].max() > 4 * np.median(X[(abs(f - k) > 150) & (abs(f - k) < 300)])
    assert forza[1] > 3 * forza[0] and nota_sibilo(35, 0.2) > 2 * nota_sibilo(20, 0.2)


def test_suono_segue_il_volo():
    """Tirando soffia di più, stallo e aerofreni sono più cupi, a tutto gas il motore è più ricco, da lontano restano i bassi."""
    tono = lambda f, X: (f * X**2).sum() / (X**2).sum()
    forza = lambda **k: _ascolta(V=15.0, **k)[1].std()
    assert forza(carico=4.0) > 1.4 * forza() and forza(freni=1.0) > 1.5 * forza()
    timbro = lambda **k: tono(*_ascolta(V=15.0, **k)[2:])
    assert max(timbro(stacco=0.6), timbro(freni=1.0)) < 0.8 * timbro() and timbro(distanza=150.0) < 0.9 * timbro()

    def ricco(gas):
        _, _, f, X = _ascolta(giri=120.0, giri_max=150.0, gas=gas)
        return (X[f > 400] ** 2).sum() / (X[f < 300] ** 2).sum()
    assert ricco(1.0) > 1.3 * ricco(0.0)


def test_suono_nelle_due_orecchie():
    """Da vicino il vento avvolge, da lontano arriva da un punto; il motore è al centro."""
    from planedesigner.interfaccia.suono import Sintesi

    def uguali(**k):
        s = Sintesi()
        s.regola(**k)
        x = np.concatenate([s.blocco() for _ in range(40)])[20 * 1024:]
        return np.corrcoef(x.T)[0, 1]
    assert uguali(V=20.0) < 0.4 and uguali(V=20.0, distanza=200.0) > 0.9 and uguali(giri=100.0, giri_max=150.0) > 0.99


def test_eco_del_terreno():
    """Da terra il suono arriva due volte: nello spettro restano i vuoti dove le due strade si annullano."""
    k = dict(V=20.0, distanza=40.0)
    _, _, f, A = _ascolta(120, **k)
    _, _, _, B = _ascolta(120, quota=20.0, **k)
    giu = np.sqrt(40.0**2 - 18.3**2)
    T = (np.hypot(giu, 21.7) - 40.0) / 343
    media = lambda n: np.mean([(B[abs(f - (j + n) / T) < 25] ** 2).sum() / (A[abs(f - (j + n) / T) < 25] ** 2).sum() for j in range(1, 6)])
    assert media(0.0) > 3 * media(0.5)

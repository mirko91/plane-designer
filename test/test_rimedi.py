"""Correzioni automatiche degli avvisi su deriva, stallo in punta ed elevoni."""
import os
import time

import pytest

from planedesigner.calcolo.pianta import aggiorna
from planedesigner.calcolo.prestazioni import analizza, elevoni_crociera, elevoni_massimi
from planedesigner.calcolo.progetto import Progetto, esempio
from planedesigner.calcolo.rimedi import CNB, RIMEDI, RISERVA, STALLO_PIU, _area, allarga_punta, ha, rimedia, si_rovescia
from planedesigner.calcolo.serie import riserva_punta


def _senza(quale, r):
    return not ha(r, quale)


@pytest.mark.parametrize("cat", ["Aliante da termica", "Motoaliante", "Trainer / divertimento", "Tuttala dritta", "Acrobatico"])
def test_deriva_piccola(cat):
    """Cresce solo la deriva, quanto basta: l'ala non si tocca."""
    p = esempio(cat)
    p.vvt *= 0.45
    prima = p.a_dict()
    o = rimedia(p, "deriva")
    r = analizza(o.progetto)
    assert p.a_dict() == prima                                        # il progetto passato resta com'era
    assert _senza("deriva", r) and CNB <= r.m.Cn_beta < 1.35 * CNB and len(r.avvisi) < len(analizza(p).avvisi)
    assert o.progetto.sezioni == p.sezioni and "dm²" in o.testo


def test_deriva_a_mano():
    p = esempio("Trainer / divertimento")
    p.coda_auto, p.bv, p.crv, p.ctv = False, 110, 90, 60
    q = rimedia(p, "deriva").progetto
    assert q.bv / p.bv == pytest.approx(q.crv / p.crv, rel=0.01) and q.bv > p.bv
    p = esempio("Aliante veloce / pendio")
    p.coda_auto, p.diedro_vcoda = False, 22
    o = rimedia(p, "deriva")
    assert 22 < o.progetto.diedro_vcoda <= 60 and "°" in o.testo


@pytest.mark.parametrize("cat", ["Tuttala dritta", "Aliante veloce / pendio", "Tuttala", "Motoaliante"])
def test_stallo_in_punta(cat):
    p = _dritta_ellittica() if cat == "Tuttala dritta" else esempio(cat)
    if cat in ("Tuttala", "Motoaliante"):
        p.sezioni[-1].corda *= 0.5
        aggiorna(p)
    a = analizza(p)
    assert ha(a, "stallo")
    o = rimedia(p, "stallo")
    r = analizza(o.progetto)
    assert _senza("stallo", r) and riserva_punta(r) >= RISERVA and r.Vs < 1.02 * a.Vs and r.LD_max > 0.97 * a.LD_max
    assert cat != "Tuttala dritta" or "aricentro" in o.testo           # con l'ala cambia il baricentro: va detto
    assert r.m.w.S == pytest.approx(a.m.w.S, rel=0.01) and len(r.avvisi) < len(a.avvisi)


def test_profili_adattati():
    """Con un profilo solo su tutta l'ala prova anche ad adattarli lungo l'apertura."""
    p = esempio("Aliante veloce / pendio")
    for s in p.sezioni:
        s.profilo = "mh32"
    assert _senza("stallo", analizza(rimedia(p, "stallo").progetto))


def _dritta_ellittica():
    """Con l'ellisse esatta la punta stalla per prima; con il trapezio di partenza no."""
    from planedesigner.calcolo.consiglia import crea, stima_misure
    from planedesigner.calcolo.pianta import CURVE
    p = crea("Tuttala dritta", 1500, *stima_misure("Tuttala dritta", 1500), pianta="Ellittica", dimensiona_tutto=False)
    p.pianta_x, p.pianta_y = (list(map(float, v)) for v in CURVE["Ellittica"])
    aggiorna(p)
    return p


def _deriva_piccola():
    p = _dritta_ellittica()
    p.vvt = 0.0106
    return p


def test_uno_dopo_l_altro():
    p = _deriva_piccola()
    for quale in ("deriva", "stallo"):
        p = rimedia(p, quale).progetto
    assert not analizza(p).avvisi


def test_appoggio_della_deriva():
    p = esempio("Tuttala")
    p.deriva_tipo, p.braccio_v = "Centrale", 0.5
    assert ha(analizza(p), "appoggio")
    assert _senza("appoggio", analizza(rimedia(p, "appoggio").progetto))


def test_quando_non_riesce_lo_dice():
    with pytest.raises(ValueError):
        rimedia(esempio("Tuttala"), "stallo")                         # l'avviso non c'è
    p = esempio("Trainer / divertimento")
    p.vvt = 0.002
    with pytest.raises(ValueError, match="fusoliera"):
        rimedia(p, "deriva")


def test_allarga_punta_a_pari_superficie():
    for cat in ("Aliante da termica", "Aliante veloce / pendio"):
        p = esempio(cat)
        q = allarga_punta(p, 0.3)
        assert _area(q) == pytest.approx(_area(p), rel=2e-3) and q.sezioni[-1].corda > p.sezioni[-1].corda and q.sezioni[0].x_ba == 0


def _elevoni_alti(cat, apertura, profilo, ms):
    from planedesigner.calcolo.consiglia import crea, stima_misure
    p = crea(cat, apertura, *stima_misure(cat, apertura), dimensiona_tutto=False)
    p.ms = ms
    for s in p.sezioni:
        s.profilo = profilo
    return p


@pytest.mark.parametrize("cat, apertura, profilo, ms", [("Tuttala dritta", 1500, "mh45", 7.0), ("Tuttala dritta", 2000, "hs522", 7.0), ("Tuttala", 1500, "sd7037", 12.0)])
def test_elevoni_troppo_alzati(cat, apertura, profilo, ms):
    """Il profilo nuovo abbassa gli elevoni senza toccare il margine, e in volo il beccheggio si smorza e tutta cabrata non si rovescia."""
    from planedesigner.calcolo.missione import onda
    p = _elevoni_alti(cat, apertura, profilo, ms)
    prima = p.a_dict()
    o = rimedia(p, "elevoni")
    assert p.a_dict() == prima and o.progetto.ms == ms and not o.dopo.avvisi
    assert abs(elevoni_crociera(o.dopo)) < elevoni_massimi(p) < abs(elevoni_crociera(o.prima))
    assert o.dopo.LD_max > o.prima.LD_max and o.dopo.Vs <= STALLO_PIU * o.prima.Vs and onda(o.dopo) < 0 and not si_rovescia(o.dopo)
    assert "elevoni" in o.testo.lower() and analizza(Progetto.da_dict(o.progetto.a_dict())).LD_max == pytest.approx(o.dopo.LD_max)


def test_elevoni_avviso_senza_margine():
    """Ridurre il margine toglierebbe lo smorzamento: l'avviso non lo propone. Ogni rimedio ha il suo testo di aiuto."""
    from planedesigner.interfaccia.avvisi import AIUTO
    a = next(a for a in analizza(_elevoni_alti("Tuttala dritta", 1500, "mh45", 7.0)).avvisi if "Elevoni" in a)
    assert a.rimedio == "elevoni" and "margine" not in a and set(AIUTO) == set(RIMEDI)


def test_pulsante_e_annulla():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from planedesigner.interfaccia.finestra import Finestra
    f = Finestra()

    def aspetta(cosa):
        t = time.time()
        while not cosa() and time.time() - t < 30:
            app.processEvents()
        assert cosa()
    fermo = lambda: f.r is not None and f.r.p0.a_dict() == f.p.a_dict() and not (f.lavoro and f.lavoro.isRunning()) and not (f.ott and f.ott.isRunning())
    f._imposta(_deriva_piccola())
    aspetta(fermo)
    assert set(f.avv.pulsanti) == {"deriva", "stallo"}
    prima = f.p.a_dict()
    for quale in ("deriva", "stallo"):
        f.avv.pulsanti[quale].click()
        aspetta(lambda: fermo() and quale not in f.avv.pulsanti)
        assert "✓" in f.avv.testo()
    assert not f.r.avvisi and f.avv.objectName() == "fatto"
    f._storia(-1)
    aspetta(lambda: fermo() and "stallo" in f.avv.pulsanti)
    assert "✓" in f.avv.testo()                                       # è di nuovo il progetto con la sola deriva corretta
    f._storia(-1)
    aspetta(lambda: fermo() and "deriva" in f.avv.pulsanti)
    assert Progetto.da_dict(prima).a_dict() == f.p.a_dict() and "✓" not in f.avv.testo()
    f.modificato = False
    f.close()

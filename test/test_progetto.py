"""Programma semplificato: sei modelli di partenza, fusoliere essenziali, progetti vecchi e della costruzione che si aprono senza perdere dati."""
import json

import numpy as np
import pytest

from planedesigner.calcolo import fusoliera as F
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import CATEGORIE, FORME_VECCHIE, PROPOSTI, ZONE, Progetto, esempio


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_guida_propone_i_tipi(app):
    from PySide6.QtCore import Qt
    from planedesigner.interfaccia.guida import Guida
    g = Guida()
    assert [g.cat.item(i).data(Qt.UserRole) for i in range(g.cat.count())] == PROPOSTI and len(PROPOSTI) == 10
    for i, c in enumerate(PROPOSTI):
        g.cat.setCurrentRow(i)
        assert g.categoria == c


@pytest.mark.parametrize("vecchia", FORME_VECCHIE)
def test_forme_vecchie(vecchia):
    q = Progetto.da_dict({**esempio("Acrobatico").a_dict(), "fus_forma": vecchia})
    assert q.fus_forma in F.FORME and not q.verifica()
    assert analizza(q).LD_max > 1


def test_i_dati_della_costruzione_non_si_perdono(tmp_path):
    """Un progetto del ramo costruzione, aperto e risalvato qui, conserva quello che questo programma non usa."""
    d = json.loads(json.dumps(esempio().a_dict()))
    d.update(telaio={"riv_zone": [[0, 100, "Tutto", 0, 100, "Sopra"]]}, stampa={"stampante": "X"}, riv_zona="Zone scelte")
    (tmp_path / "a.json").write_text(json.dumps(d))
    p = Progetto.apri(tmp_path / "a.json")
    assert p.riv_zona == ZONE[1] and not p.verifica()
    p.copia().salva(tmp_path / "b.json")
    e = json.loads((tmp_path / "b.json").read_text())
    assert e["telaio"] == d["telaio"] and e["stampa"] == d["stampa"] and "altro" not in e


@pytest.mark.parametrize("cat", CATEGORIE)
def test_raggio_della_sezione(cat):
    p = esempio(cat)
    t = np.linspace(0.03, 1, 20)
    a, b, z, n = F.sezione(p, t)
    f = np.linspace(-3, 3, 41)
    R, z0 = F.raggio(p, t[:, None], np.cos(f), np.sin(f))
    assert np.broadcast_to(z0, (20, z0.shape[1]))[:, 0] == pytest.approx(z)
    assert abs(abs(R * np.cos(f) / a[:, None]) ** n[:, None] + abs(R * np.sin(f) / b[:, None]) ** n[:, None] - 1).max() < 1e-9


def test_scheda_parti_mobili(app):
    from planedesigner.interfaccia.mobili import Mobili
    r, w = analizza(esempio("Aliante da termica")), Mobili()
    w.mostra(r)
    ferme = w.m.maglia.facce.copy()
    assert w.quale.count() == 4 and "tocca" not in w.esito.text()
    w.c["alettoni"].setValue(150)
    assert abs(w.m.maglia.facce - ferme).max() > 3
    w._centra()
    assert abs(w.m.maglia.facce - ferme).max() < 1e-6
    w.smussi.setChecked(False)
    assert "tocca" in w.esito.text()
    w.mostra(analizza(esempio("Tuttala")))
    assert not w.c["flap"].isEnabled() and w.c["alettoni"].nome.text() == "Rollio"
    w.calcoli.ferma_tutte()

"""Lingue, condizioni d'uso al primo avvio e licenza. Mai le preferenze vere: si passa sempre `dove`."""
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
RADICE = Path(__file__).resolve().parents[1]
from PySide6.QtWidgets import QApplication

from planedesigner import licenza, lingua

TESTI = {k: json.loads((RADICE / "planedesigner" / "lingue" / f"{k}.json").read_text("utf-8")) for k in ("en", "de")}


@pytest.fixture
def cambia():
    yield lingua.imposta
    lingua.imposta("it")


def _nel_codice():
    """Tutti i testi scritti dentro `tr(...)`."""
    out = set()
    for f in (RADICE / "planedesigner").rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text("utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr" and n.args:
                a = n.args[0]
                out |= {q.value for q in ([a.body, a.orelse] if isinstance(a, ast.IfExp) else [a]) if isinstance(q, ast.Constant) and isinstance(q.value, str)}
    return out


@pytest.mark.parametrize("quale", ["en", "de"])
def test_ogni_testo_e_tradotto(quale, cambia):
    cambia(quale)
    assert not sorted(t for t in _nel_codice() if t.strip() and lingua._cerca(t) is None)


@pytest.mark.parametrize("quale", ["en", "de"])
def test_segnaposto_e_formattazione_uguali(quale):
    segni = lambda t: sorted(re.findall(r"\{\}|</?[a-z]+", t))
    assert not [k for k, v in TESTI[quale].items() if segni(k) != segni(v)]


def test_le_due_lingue_hanno_le_stesse_voci():
    assert TESTI["en"].keys() == TESTI["de"].keys()


def test_traduzione_e_ritorno(cambia):
    assert lingua.tr("Baricentro") == "Baricentro" and lingua.decimali("1.5") == "1,5"
    cambia("en")
    assert lingua.tr("Ala") == "Wing" and lingua.originale("Wing") == "Ala" and lingua.originale("La mia ala") == "La mia ala"
    assert lingua.decimali("1.5") == "1.5" and lingua.pezzo("ala destra") == "wing right"
    cambia("de")
    assert lingua.tr("Ala") == "Flügel" and lingua.minuscola("Flügel") == "Flügel" and lingua.decimali("1.5") == "1,5"


def test_i_menu_restituiscono_i_nomi_italiani(cambia):
    QApplication.instance() or QApplication([])
    from planedesigner.calcolo.progetto import TIPI_CODA
    from planedesigner.interfaccia.moduli import Scelta
    cambia("en")
    w, sentiti = Scelta(), []
    w.scelto.connect(sentiti.append)
    w.addItems(TIPI_CODA)
    assert w.itemText(0) == TIPI_CODA[0] and sentiti == [TIPI_CODA[0]]
    w.setCurrentText(TIPI_CODA[2])
    assert w.currentText() == TIPI_CODA[2] == sentiti[-1] and super(Scelta, w).currentText() != TIPI_CODA[2]


def test_scelta_della_lingua(tmp_path, monkeypatch):
    monkeypatch.delenv("PLANE_DESIGNER_LINGUA", raising=False)
    assert [lingua.scelta(s, tmp_path) for s in ("it_IT", "de_AT", "fr_FR", "")] == ["it", "de", "en", "en"]
    licenza.accetta(tmp_path)
    lingua.ricorda("de", tmp_path)
    assert lingua.scelta("it_IT", tmp_path) == "de" and licenza.accettate(tmp_path)


def test_senza_spunta_non_si_apre():
    QApplication.instance() or QApplication([])
    from planedesigner.interfaccia.consenso import Consenso
    d = Consenso("de")
    assert d.lingua == "de" and not d.avanti.isEnabled() and "Verantwortung" in d.testo.toPlainText()
    d.spunta.setChecked(True)
    assert d.avanti.isEnabled()
    d.menu.setCurrentIndex(d.menu.findData("en"))                     # altro testo: la spunta va rimessa
    assert not d.avanti.isEnabled() and "not liable" in d.testo.toPlainText()


def test_consenso_all_avvio(tmp_path, monkeypatch, cambia):
    app = QApplication.instance() or QApplication([])
    monkeypatch.delenv("PLANE_DESIGNER_LINGUA", raising=False)
    from planedesigner.interfaccia import avvio, consenso
    s = avvio.Schermata()
    monkeypatch.setattr(consenso.Consenso, "exec", lambda self: 0)
    assert not avvio.consenso(app, s, tmp_path) and not licenza.accettate(tmp_path)

    def accetta(self):
        self.menu.setCurrentIndex(self.menu.findData("en"))
        return 1
    monkeypatch.setattr(consenso.Consenso, "exec", accetta)
    assert avvio.consenso(app, s, tmp_path) and licenza.accettate(tmp_path) and lingua.codice == "en"
    monkeypatch.setattr(consenso.Consenso, "exec", lambda self: pytest.fail("già accettate"))
    assert avvio.consenso(app, s, tmp_path) and lingua.codice == "en"


def test_licenza():
    t = (RADICE / "LICENSE").read_text("utf-8")
    assert "GNU GENERAL PUBLIC LICENSE" in t and "Version 3, 29 June 2007" in t and "END OF TERMS AND CONDITIONS" in t
    assert set(licenza.CONDIZIONI) == set(lingua.LINGUE) and all(licenza.COPYRIGHT in licenza.condizioni(k) for k in lingua.LINGUE)


@pytest.mark.parametrize("quale", ["en", "de"])
def test_il_calcolo_non_cambia_con_la_lingua(quale):
    """La lingua si sceglie prima di importare: serve un altro processo."""
    codice = ("import sys\nfrom planedesigner import lingua\nlingua.imposta(sys.argv[1])\nfrom planedesigner.calcolo.progetto import esempio\n"
              "from planedesigner.calcolo.prestazioni import analizza\nfor c in ('Aliante da termica', 'Tuttala', 'Jet EDF'):\n"
              "    p = esempio(c)\n    r = analizza(p)\n    print(p.categoria, p.coda_tipo, p.long_mat, [x[0] for x in p.componenti], round(r.LD_max, 6), round(r.m.cg, 9), len(r.avvisi))\n")
    v = [subprocess.run([sys.executable, "-c", codice, k], cwd=RADICE, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, check=True).stdout for k in ("it", quale)]
    assert v[0] == v[1] and v[0]


def test_ricalco_da_ottimizzare_in_tedesco(cambia):
    """Lo scopo del ricalco si salva in italiano: letto dal testo tradotto faceva cadere il programma."""
    from PySide6.QtWidgets import QApplication

    from planedesigner.calcolo.missione import missioni
    from planedesigner.calcolo.progetto import esempio
    from planedesigner.interfaccia.ricalco import Ricalco
    app = QApplication.instance() or QApplication([])
    cambia("de")
    d = Ricalco()
    for i, m in enumerate(missioni(esempio(d.S["categoria"])), 1):
        d.fare.setCurrentIndex(i)
        assert d.S["scopo"] == f"Ottimizza per: {m}" and d.fare.currentText() != d.S["scopo"]
    d._scrivi()
    assert d.fare.currentIndex() == i and app

"""Una sola istanza del programma: la seconda avvisa la prima, e una chiusura forzata non lascia il blocco."""
import os
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE))
from PySide6.QtCore import QCoreApplication, QElapsedTimer
from PySide6.QtWidgets import QApplication, QWidget

from planedesigner.interfaccia.avvio import Unica

NOME = f"plane-designer-prova-{os.getpid()}"
SECONDA = "import sys\nfrom PySide6.QtWidgets import QApplication\nfrom planedesigner.interfaccia.avvio import Unica\napp = QApplication([])\nu = Unica(sys.argv[1])\n"


def _lancia(codice):
    return subprocess.Popen([sys.executable, "-c", SECONDA + codice, NOME], cwd=RADICE, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, stdout=subprocess.PIPE, text=True)


def test_la_seconda_istanza_richiama_la_prima():
    QApplication.instance() or QApplication([])
    u = Unica(NOME)
    assert u.prima
    u.finestra = w = QWidget()
    w.showMinimized()
    p = _lancia("print(u.prima, u.avvisa())")
    t = QElapsedTimer()
    t.start()
    while (p.poll() is None or w.isMinimized()) and t.elapsed() < 15000:
        QCoreApplication.processEvents()
    assert p.communicate()[0].split() == ["False", "True"]
    assert w.isVisible() and not w.isMinimized()
    u.ascolto.close()
    u.blocco.unlock()


def test_dopo_una_chiusura_forzata_si_riapre():
    QApplication.instance() or QApplication([])
    p = _lancia("print(u.prima, flush=True)\nimport time; time.sleep(60)")
    assert p.stdout.readline().strip() == "True"
    assert not Unica(NOME).prima
    p.kill()
    p.wait()
    u = Unica(NOME)
    assert u.prima and u.ascolto.isListening()
    u.ascolto.close()
    u.blocco.unlock()

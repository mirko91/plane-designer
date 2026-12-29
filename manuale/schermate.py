"""Schermate per manuale e pagina GitHub: python manuale/schermate.py it|en|de [nomi]

Usa il disegno senza finestra e un modello d'esempio. Le immagini vanno in manuale/immagini/<lingua>.
"""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["QT_SCALE_FACTOR"] = "1.5"
QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI.parent))
from planedesigner import lingua  # noqa: E402

L = sys.argv[1]
lingua.imposta(L)
from PySide6 import QtWidgets as Q  # noqa: E402

from planedesigner.interfaccia.tema import applica  # noqa: E402

SCHEDE = "pre dis ott mob sta gal stb sim prv".split()
FINESTRE = ["guida", "stampo"]


def main():
    chieste = sys.argv[2].split(",") if len(sys.argv) > 2 else SCHEDE + FINESTRE
    app = Q.QApplication([])
    applica(app)
    from planedesigner.calcolo.prestazioni import analizza
    from planedesigner.calcolo.progetto import esempio
    from planedesigner.interfaccia import finestra as F
    dove = QUI / "immagini" / L
    dove.mkdir(parents=True, exist_ok=True)

    def aspetta(quanto, finche=lambda: False):
        t = time.time()
        while time.time() - t < quanto and not finche():
            app.processEvents()
            time.sleep(0.01)

    def salva(w, nome):
        w.grab().toImage().save(str(dove / f"{nome}.jpg"), quality=88)

    p = esempio("Aliante veloce / pendio")
    p.nome = lingua.tr("Aliante veloce / pendio")
    if set(chieste) & set(SCHEDE):
        w = F.Finestra(p)
        w.resize(1360, 850)
        w.show()
        aspetta(3)
        for k in [k for k in SCHEDE if k in chieste]:
            s = getattr(w, {"pre": "vista", "ott": "ala"}.get(k, k))
            w.vai(s)
            aspetta(40, lambda: s not in w.vecchie)
            if k == "sim":
                s.luogo.setCurrentText("Pendio")
            if k == "mob":
                s.c["alettoni"].setValue(int(0.6 * s.c["alettoni"].maximum()))
                s.c["flap"].setValue(int(0.4 * s.c["flap"].maximum()))
            if k == "prv":
                s.vai.click()
                aspetta(25)
            aspetta(2.5)
            salva(w, k)
    if "guida" in chieste:
        from planedesigner.interfaccia.guida import Guida
        g = Guida()
        g.resize(900, 640)
        g.show()
        aspetta(1.5)
        salva(g, "guida")
    if "stampo" in chieste:
        from planedesigner.interfaccia.stampo import DialogoStampo
        d = DialogoStampo(None, p, analizza(p))
        d.show()
        aspetta(8)
        salva(d, "stampo")
    sys.stdout.flush()
    os._exit(0)                                                       # senza aspettare i calcoli in secondo piano


main()

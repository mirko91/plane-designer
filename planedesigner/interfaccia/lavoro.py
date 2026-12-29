"""Calcoli fuori dal thread dell'interfaccia, con il loro avanzamento."""
import copy
import threading
import traceback
import weakref

from PySide6.QtCore import QEvent, QObject, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import QProgressBar

from ..lingua import tr
from ..calcolo.avanzamento import nessuno, tratto
from ..calcolo.ottimizza import Interrotto
from ..calcolo.volo import Aereo


class Lavoro(QThread):
    """Esegue una funzione fuori dal thread dell'interfaccia."""
    fatto = Signal(object)
    fallito = Signal(str)
    passo = Signal(float, str)

    def __init__(self, f, con_avanzamento=False):
        super().__init__()
        self.f, self.con, self.ferma, self.quota = f, con_avanzamento, False, 0.0

    def _av(self, q, testo):
        if self.ferma:
            raise Interrotto()
        self.quota = min(max(self.quota, q), 1.0)                     # non torna mai indietro
        self.passo.emit(self.quota, testo)

    def run(self):
        try:
            self.fatto.emit(self.f(self._av) if self.con else self.f())
        except Interrotto:
            self.fallito.emit("")
        except ValueError as e:
            self.fallito.emit(str(e))
        except Exception as e:
            traceback.print_exc()
            self.fallito.emit(tr("Errore nel calcolo: {}", e))


class Calcoli(QObject):
    """Un calcolo alla volta: mentre lavora tiene solo l'ultima richiesta, così muovendo un cursore non si accumulano."""
    tutte = weakref.WeakSet()
    fallito = Signal(str)
    passo = Signal(float, str)
    finito = Signal()

    def __init__(self, padre=None):
        super().__init__(padre)
        self.lavoro, self.attesa = None, None
        Calcoli.tutte.add(self)

    @property
    def occupata(self):
        return self.lavoro is not None

    def chiedi(self, f, fatto, con_avanzamento=False):
        """`fatto` riceve il risultato di `f`; con_avanzamento: `f` riceve la funzione a cui dire a che punto è (vedi `Avanzamento`)."""
        if self.lavoro is not None:
            self.attesa = (f, fatto, con_avanzamento)
            return
        self.lavoro = q = Lavoro(f, con_avanzamento)
        q.passo.connect(self.passo)
        q.fatto.connect(fatto)
        q.fallito.connect(self.fallito)
        q.finished.connect(self._finito)
        q.start()

    def _finito(self):
        q, self.lavoro = self.lavoro, None
        q.wait()
        q.deleteLater()
        self.finito.emit()
        if self.attesa:
            a, self.attesa = self.attesa, None
            self.chiedi(*a)

    @classmethod
    def ferma_tutte(cls):
        for c in list(cls.tutte):
            c.attesa = None
            if c.lavoro is not None:
                c.lavoro.ferma = True                                 # chi dice a che punto è si interrompe subito
                c.lavoro.wait(5000)


class Avanzamento(QProgressBar):
    """Percentuale dei calcoli in corso, sopra il fondo del riquadro `padre`. Compare solo se durano: per un lampo darebbe fastidio."""
    DOPO = 250                                                       # [ms]

    def __init__(self, padre):
        super().__init__(padre, objectName="avanzamento")
        self.setRange(0, 100)
        self.setAlignment(Qt.AlignCenter)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedSize(300, 26)
        self.hide()
        padre.installEventFilter(self)                                # resta al suo posto se la finestra cambia misura
        self.stati = {}
        self.soglia = QTimer(self, singleShot=True, interval=self.DOPO)
        self.soglia.timeout.connect(self._mostra)

    def segui(self, chi, fine):
        """chi: oggetto con il segnale `passo`; fine: il segnale che ne annuncia la fine."""
        k = id(chi)
        chi.passo.connect(lambda q, t: self._passo(k, q, t))
        fine.connect(lambda: self._fine(k))

    def _passo(self, k, q, t):
        self.stati[k] = (q, t)
        if self.isVisible():
            self._scrivi()
        elif not self.soglia.isActive():
            self.soglia.start()

    def _fine(self, k):
        self.stati.pop(k, None)
        if self.stati:
            self._scrivi()
        else:
            self.soglia.stop()
            self.hide()

    def _scrivi(self):
        q, t = min(self.stati.values())                               # con più calcoli insieme conta il più indietro
        self.setValue(int(100 * q))
        self.setFormat(f"{t}: {int(100 * q)}%")

    def _mostra(self):
        if self.stati:
            self._scrivi()
            self.posa()
            self.show()
            self.raise_()

    def eventFilter(self, q, e):
        if e.type() == QEvent.Resize and self.isVisible():
            self.posa()
        return False

    def posa(self):
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 18)


def aereo_di(r, avanza=nessuno):
    """Modello a strisce del risultato, costruito una volta sola. Ogni scheda riceve la sua copia, con il suo stato di stallo."""
    with vars(r).setdefault("fila", threading.Lock()):               # due schede insieme: la seconda aspetta invece di rifarlo
        if getattr(r, "aereo", None) is None:
            a = Aereo(r, tratto(avanza, 0.0, 0.9))
            a.assetto_base()
            a.stallo_equilibratore()
            r.aereo = a
    return copy.copy(r.aereo)

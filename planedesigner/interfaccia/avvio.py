"""Avvio: icona e schermata di apertura, mostrata prima di caricare il resto del programma (che è la parte lenta)."""
import os
import sys

from PySide6.QtCore import QDir, QEventLoop, QLibraryInfo, QLocale, QLockFile, QRectF, Qt, QTimer, QTranslator
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPixmap, QSurfaceFormat
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

from .. import licenza, lingua
from ..lingua import tr
from .. import __version__
from .icone import CARTELLA

PASSI = 4


def icona_app() -> QIcon:
    """L'icona del programma, a tutte le misure che il sistema può chiedere."""
    r, out = QSvgRenderer(str(CARTELLA / "app.svg")), QIcon()
    for s in (16, 32, 64, 128, 256, 512, 1024):
        p = QPixmap(s, s)
        p.fill(Qt.transparent)
        g = QPainter(p)
        g.setRenderHint(QPainter.Antialiasing)
        r.render(g, QRectF(0, 0, s, s))
        g.end()
        out.addPixmap(p)
    return out


class Schermata(QWidget):
    """Icona, nome, versione e a che punto è l'avvio. Non usa `tema.py`: caricarlo richiede già una parte dell'attesa."""

    def __init__(self):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)              # altrimenti macOS la nasconde se durante il caricamento l'app non è in primo piano
        self.setFixedSize(460, 400)
        self.disegno, self.fatti, self.testo = QSvgRenderer(str(CARTELLA / "app.svg")), 0, ""
        s = QApplication.primaryScreen()
        if s:
            self.move(s.availableGeometry().center() - self.rect().center())

    def passo(self, testo):
        """Il prossimo passo comincia: lo scrive e si ridisegna subito, perché dopo il programma è occupato."""
        self.testo, self.fatti = testo, min(self.fatti + 1, PASSI)
        self.repaint()
        QApplication.processEvents()

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        L, H = self.width(), self.height()
        f = QLinearGradient(0, 0, 0, H)
        f.setColorAt(0, QColor("#1c4f7c"))
        f.setColorAt(1, QColor("#0f2b43"))
        q = QPainterPath()
        q.addRoundedRect(QRectF(0, 0, L, H), 22, 22)
        g.fillPath(q, f)
        self.disegno.render(g, QRectF(L / 2 - 115, 14, 230, 230))
        self._scrivi(g, 246, 34, "Plane Designer", 27, "#ffffff", True)
        self._scrivi(g, 282, 20, tr("Versione {}", __version__), 12, "#a9bfd2")
        g.setPen(Qt.NoPen)
        g.setBrush(QColor("#264762"))
        g.drawRoundedRect(QRectF(80, 328, L - 160, 6), 3, 3)
        g.setBrush(QColor("#6fb2f2"))
        g.drawRoundedRect(QRectF(80, 328, (L - 160) * self.fatti / PASSI, 6), 3, 3)
        self._scrivi(g, 344, 20, self.testo, 12, "#a9bfd2")

    def _scrivi(self, g, y, alto, testo, misura, colore, forte=False):
        f = QFont(self.font())
        f.setPixelSize(misura)
        f.setBold(forte)
        g.setFont(f)
        g.setPen(QColor(colore))
        g.drawText(QRectF(0, y, self.width(), alto), Qt.AlignCenter, tr(testo))


def _parla(app, quale):
    """Imposta la lingua, anche per i pulsanti e i menu di Qt."""
    lingua.imposta(quale)
    app.traduttore = QTranslator(app)
    if app.traduttore.load(f"qtbase_{lingua.codice}", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(app.traduttore)


def consenso(app, s, dove=None) -> bool:
    """Al primo avvio, dopo la schermata, chiede lingua e condizioni d'uso. Falso se non vengono accettate."""
    quale = lingua.scelta(QLocale.system().name(), dove)
    if not licenza.accettate(dove):
        from .consenso import Consenso
        attesa = QEventLoop()
        QTimer.singleShot(1500, attesa.quit)                          # il tempo di vedere che cosa si sta aprendo
        attesa.exec()
        s.hide()
        d = Consenso(quale)
        d.raise_()
        d.activateWindow()
        if not d.exec():
            return False
        quale = d.lingua
        lingua.ricorda(quale, dove)
        licenza.accetta(dove)
        s.show()
    _parla(app, quale)
    return True


def prepara(app):
    """Mostra la schermata, carica il programma e apre la finestra. Restituisce (finestra, schermata), None se le condizioni non sono accettate."""
    app.setApplicationName("Plane Designer")
    app.setApplicationDisplayName("Plane Designer")
    app.setWindowIcon(icona_app())
    s = Schermata()
    s.show()
    QApplication.processEvents()
    if not consenso(app, s):
        return None
    s.passo(tr("Carico i calcoli"))
    from ..calcolo import prestazioni                                 # noqa: F401
    s.passo(tr("Carico le schede"))
    from .finestra import Finestra
    from .tema import applica
    s.passo(tr("Preparo la finestra"))
    applica(app)
    f = Finestra()
    s.passo(tr("Apro il modello"))
    f.show()
    s.close()
    return f, s


class Unica:
    """Una sola istanza per utente. La prima tiene un file di blocco e ascolta; le altre la avvisano ed escono.

    Se il programma si interrompe male il blocco non resta: `QLockFile` controlla che il processo esista ancora."""

    def __init__(self, nome=None):
        self.nome = nome or f"plane-designer-{os.getuid() if hasattr(os, 'getuid') else os.environ.get('USERNAME', '')}"
        self.blocco = QLockFile(QDir.temp().filePath(self.nome + ".lock"))
        self.blocco.setStaleLockTime(0)
        self.finestra, self.ascolto = None, None
        self.prima = self.blocco.tryLock(50) or self.blocco.error() != QLockFile.LockFailedError      # senza permessi sul file si apre lo stesso
        if self.prima:
            QLocalServer.removeServer(self.nome)                      # resto di una chiusura forzata
            self.ascolto = QLocalServer()
            self.ascolto.setSocketOptions(QLocalServer.UserAccessOption)
            self.ascolto.newConnection.connect(self._chiamata)
            self.ascolto.listen(self.nome)

    def avvisa(self) -> bool:
        """Dalla seconda istanza: chiede alla prima di mostrarsi."""
        s = QLocalSocket()
        for _ in range(10):                                           # la prima può essere appena partita e non ascoltare ancora
            s.connectToServer(self.nome)
            if s.waitForConnected(200):
                s.disconnectFromServer()
                return True
        return False

    def _chiamata(self):
        while self.ascolto.hasPendingConnections():
            self.ascolto.nextPendingConnection().deleteLater()
        f = self.finestra
        if f is not None:
            f.setWindowState(f.windowState() & ~Qt.WindowMinimized)
            f.show()
            f.raise_()
            f.activateWindow()


def formato():
    """Il contesto OpenGL di tutto il programma."""
    f = QSurfaceFormat()
    f.setVersion(3, 3)
    f.setProfile(QSurfaceFormat.CoreProfile)
    f.setSamples(4)
    f.setDepthBufferSize(24)
    f.setStencilBufferSize(8)
    return f


def avvia():
    sys.setswitchinterval(2e-4)                                       # il disegno non aspetta i calcoli in secondo piano (di serie 5 ms a ogni scambio)
    QSurfaceFormat.setDefaultFormat(formato())                        # uno solo per tutta la finestra, prima che nasca
    app = QApplication(sys.argv)
    unica = Unica()
    if not unica.prima:
        if not unica.avvisa():
            print(tr("Plane Designer è già aperto, ma non risponde."), file=sys.stderr)
        sys.exit(0)
    tenuti = prepara(app)                                             # la finestra vive finché c'è questo riferimento
    if tenuti is None:
        sys.exit(0)
    unica.finestra = tenuti[0]
    sys.exit(app.exec())

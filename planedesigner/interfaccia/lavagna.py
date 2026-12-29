"""Tavolo da disegno: tracciati di linee e curve sopra un'immagine da ricalcare."""
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import QFileDialog, QInputDialog, QLayout, QMessageBox, QPushButton, QSlider, QWidget

from ..lingua import minuscola, tr
from ..calcolo.disegno import ANGOLO, CURVA, LINEA, LISCIO, spezzata
from ..calcolo.ricalco import raddrizza
from .icone import icona
from .pagine import n
from .tema import ACCENTO, INCHIOSTRO, STACCATO
from .vista3d import tavola

NODI, IMMAGINE, MISURA = "nodi", "immagine", "misura"
TIPI = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")


_raddrizzate = {}


def leggi_immagine(f, quad=None, lati=None):
    """(immagine, pixel per mm) da un file, con la prospettiva corretta se c'è `quad` (vedi `ricalco.raddrizza`); (None, 0) se non si apre."""
    k = (str(f), str(quad), str(lati))
    if k in _raddrizzate:
        return _raddrizzate[k]
    r = QImageReader(str(f))
    r.setAutoTransform(True)
    i, s = r.read(), 0.0
    if i.isNull():
        return None, 0.0
    if quad:
        i = i.convertToFormat(QImage.Format_RGBA8888)
        A, s = raddrizza(np.frombuffer(i.constBits(), np.uint8).reshape(i.height(), i.bytesPerLine())[:, :4 * i.width()].reshape(i.height(), i.width(), 4), quad, lati)
        A = np.ascontiguousarray(A)
        i = QImage(A.data, A.shape[1], A.shape[0], 4 * A.shape[1], QImage.Format_RGBA8888).copy()
        while len(_raddrizzate) > 2:                                  # ci vuole quasi un secondo: le ultime si ricordano
            _raddrizzate.pop(next(iter(_raddrizzate)))
        _raddrizzate[k] = i, s
    return i, s


def separa_bordi(lav, nome, i, aria):
    """Il bordo d'uscita non passa mai davanti a quello d'attacco; all'ultimo nodo si possono toccare."""
    a, b = lav.curve["ba"], lav.curve["bu"]
    N, altro = (a, b) if nome == "ba" else (b, a)
    q = N[i]
    v = float(np.interp(q[0], [w[0] for w in altro], [w[1] for w in altro]))
    aria = aria if i == 0 else 0.0
    q[1] = min(q[1], v - aria) if nome == "ba" else max(q[1], v + aria)


class Lavagna(QWidget):
    """Con `alzata` u va verso l'alto e v verso destra (la deriva vista di fianco). Coordinate in mm: u verso destra, v in alto (o in basso con giu=True). I nodi sono quelli di `calcolo/disegno.py`."""
    modificata = Signal()                   # nodi cambiati, a mouse rilasciato
    immagine = Signal(dict)                 # sfondo cambiato
    selezione = Signal()

    def __init__(self, titolo, giu=False, specchia=(), tondo=(False, False), alzata=False):
        super().__init__()
        self.alzata, self.senso = alzata, 1                           # senso = -1: l'asse orizzontale va verso sinistra
        self.setMinimumSize(320, 190)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setAcceptDrops(True)
        self.titolo, self.verso, self.specchia, self.tondo = titolo, -1 if giu else 1, specchia, tondo
        self.curve, self.nomi, self.colori, self.fissi = {}, {}, {}, lambda nome, i: (False, False)
        self.liberi = set()                                           # tracciati con inizio e fine propri, senza estremità tonde
        self.fondo, self.img, self.file, self.quad = {}, None, None, None
        self.riserva = None                                           # ((u, v), (u, v)) da far vedere comunque quando c'è l'immagine
        self.modo, self.scelto, self.presa, self.punti, self.sopra = NODI, None, None, [], None
        self.k, self.ox, self.oy, self.vista_libera = 1.0, 0.0, 0.0, False
        self.extra = lambda g, lav: None

    # ------------------------------------------------------------ dati
    def metti(self, curve, fondo):
        """curve: {nome: nodi}; fondo: {file, x, y, k, op, specchio} con x, y = angolo in alto a sinistra e k = mm per pixel.

        Al posto di x, y, k ci può essere T, la matrice 2x3 da pixel a (u, v): serve quando l'immagine è girata. quad e lati correggono la prospettiva."""
        if self.presa is not None:
            return
        self.curve = {k: [list(q) for q in v] for k, v in curve.items()}
        if self.scelto and (self.scelto[0] not in curve or self.scelto[1] >= len(curve[self.scelto[0]])):
            self.scelto = None
        self.fondo = dict(fondo)
        if (fondo.get("file"), fondo.get("quad")) != (self.file, self.quad):
            self.file, self.quad, self.img = fondo.get("file"), fondo.get("quad"), None
            if self.file:
                self.img = leggi_immagine(self.file, self.quad, fondo.get("lati"))[0]
        if not self.vista_libera:
            self._inquadra()
        self.update()

    @staticmethod
    def _leggi(f):
        return leggi_immagine(f)[0]

    def _linea(self, nome):
        return spezzata(self.curve[nome], (False, False) if nome in self.liberi else self.tondo)

    def _estremi(self):
        P = np.concatenate([self._linea(k) for k in self.curve])
        for nome in self.specchia:
            P = np.concatenate([P, self._linea(nome) * [1, -1]])
        return P.min(0), P.max(0)

    def _inquadra(self):
        if not self.curve or self.width() < 10:
            return
        a, b = self._estremi()
        if self.img is not None and self.riserva:                     # nell'immagine il pezzo può essere più grande del contorno di partenza
            a, b = np.minimum(a, self.riserva[0]), np.maximum(b, self.riserva[1])
        d = np.maximum(b - a, 1)
        if self.alzata:
            self.k = min((self.width() - 60) / d[1], (self.height() - 80) / d[0])
            self.ox, self.oy = self.width() / 2 - self.senso * self.k * (a[1] + b[1]) / 2, self.height() / 2 + 8 + self.k * (a[0] + b[0]) / 2
            return
        self.k = min((self.width() - 60) / d[0], (self.height() - 80) / d[1])
        self.ox = self.width() / 2 - self.senso * self.k * (a[0] + b[0]) / 2
        self.oy = self.height() / 2 + 8 + self.verso * self.k * (a[1] + b[1]) / 2

    def inquadra(self):
        self.vista_libera = False
        self._inquadra()
        self.update()

    def resizeEvent(self, e):
        if not self.vista_libera:
            self._inquadra()

    def _S(self, u, v):
        if self.alzata:
            return self.ox + self.senso * self.k * np.asarray(v, float), self.oy - self.k * np.asarray(u, float)
        return self.ox + self.senso * self.k * np.asarray(u, float), self.oy - self.verso * self.k * np.asarray(v, float)

    def _M(self, pos):
        if self.alzata:
            return np.array([(self.oy - pos.y()) / self.k, self.senso * (pos.x() - self.ox) / self.k])
        return np.array([self.senso * (pos.x() - self.ox) / self.k, self.verso * (self.oy - pos.y()) / self.k])

    # ------------------------------------------------------------ immagine
    def apri(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("Immagine: {}", minuscola(self.titolo)), str(Path(self.file).parent) if self.file else "",
                                           tr("Immagini (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff)"))
        if f:
            self.carica(f)

    def carica(self, f):
        i = self._leggi(f)
        if i is None:
            QMessageBox.warning(self, tr("Immagine non aperta"), tr("Non riesco a leggere {}. Usa un file PNG o JPG.", Path(f).name))
            return
        # All'inizio l'immagine è larga quanto il disegno e centrata: poi la si mette in scala
        a, b = self._estremi()
        k = float((b[0] - a[0]) / i.width())
        self.fondo = dict(file=str(f), x=float(a[0]), y=float((a[1] + b[1]) / 2 + self.verso * k * i.height() / 2), k=k, op=0.6, specchio=False)
        self.file, self.quad, self.img = str(f), None, i
        self.immagine.emit(dict(self.fondo))
        self.update()

    def togli_immagine(self):
        self.fondo, self.file, self.quad, self.img = {}, None, None, None
        self.immagine.emit({})
        self.update()

    def imposta(self, **v):
        if self.fondo:
            self.fondo.update(v)
            self.immagine.emit(dict(self.fondo))
            self.update()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and Path(e.mimeData().urls()[0].toLocalFile()).suffix.lower() in TIPI:
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.carica(e.mimeData().urls()[0].toLocalFile())

    def _scala(self):
        """Due punti segnati sull'immagine e la loro distanza vera danno la scala."""
        a, b = self.punti
        self.punti = []
        d = float(np.hypot(*(b - a)))
        self.cambia_modo(NODI)
        if d < 1e-6 or not self.fondo:
            return
        vera, ok = QInputDialog.getDouble(self, tr("Scala dell'immagine"), tr("Distanza vera tra i due punti [mm]:"), round(d, 1), 0.1, 100000, 1)
        if ok:
            f = vera / d
            if T := self.fondo.get("T"):
                return self.imposta(T=[[r[0] * f, r[1] * f, float(q + (r[2] - q) * f)] for r, q in zip(T, a)])
            self.imposta(k=self.fondo["k"] * f, x=float(a[0] + (self.fondo["x"] - a[0]) * f), y=float(a[1] + (self.fondo["y"] - a[1]) * f))

    # ------------------------------------------------------------ nodi
    def cambia_modo(self, m):
        self.modo, self.punti = m, []
        self.selezione.emit()
        self.update()

    def _sotto(self, pos, r=11):
        """Nodo sotto il mouse."""
        meglio = None
        for nome, N in self.curve.items():
            for i, q in enumerate(N):
                x, y = self._S(q[0], q[1])
                d = np.hypot(x - pos.x(), y - pos.y())
                if d < r and (meglio is None or d < meglio[0]):
                    meglio = (d, nome, i)
        return meglio and meglio[1:]

    def _su_curva(self, pos, r=9):
        """(tracciato, punto) più vicino al mouse."""
        meglio = None
        for nome in self.curve:
            Q = self._linea(nome)
            a, b, p = Q[:-1], Q[1:], self._M(pos)
            t = np.clip(((p - a) * (b - a)).sum(1) / np.maximum(((b - a) ** 2).sum(1), 1e-12), 0, 1)
            P = a + t[:, None] * (b - a)
            d = np.hypot(*(P - p).T) * self.k
            j = int(d.argmin())
            if d[j] < r and (meglio is None or d[j] < meglio[0]):
                meglio = (d[j], nome, P[j])
        return meglio and meglio[1:]

    def aggiungi(self, nome, punto):
        N = self.curve[nome]
        i = next((i for i, q in enumerate(N) if q[0] > punto[0]), None)
        if not i:
            return
        dritto = N[i - 1][3] == LINEA
        N.insert(i, [float(punto[0]), float(punto[1]), ANGOLO if dritto else LISCIO, N[i - 1][3]])
        self.scelto = (nome, i)
        self._finito()

    def togli(self):
        if self.scelto:
            nome, i = self.scelto
            if 0 < i < len(self.curve[nome]) - 1:
                self.curve[nome].pop(i)
                self.scelto = None
                self._finito()

    def cambia_nodo(self):
        if self.scelto:
            q = self.curve[self.scelto[0]][self.scelto[1]]
            q[2] = LISCIO if q[2] == ANGOLO else ANGOLO
            self._finito()

    def cambia_tratto(self):
        """Dritto o curvo il tratto che parte dal nodo scelto (per l'ultimo, quello che arriva)."""
        if self.scelto:
            N = self.curve[self.scelto[0]]
            q = N[min(self.scelto[1], len(N) - 2)]
            q[3] = LINEA if q[3] == CURVA else CURVA
            self._finito()

    def _finito(self):
        self.selezione.emit()
        self.modificata.emit()
        self.update()

    def _sposta(self, m):
        nome, i = self.scelto
        N, q = self.curve[nome], self.curve[nome][i]
        fx, fy = self.fissi(nome, i)
        passo = 0.002 * (N[-1][0] - N[0][0])
        if not fx:
            u = m[0]
            if i:
                u = max(u, N[i - 1][0] + passo)
            if i < len(N) - 1:
                u = min(u, N[i + 1][0] - passo)
            if nome in self.liberi:                                   # dentro la lunghezza degli altri
                u = float(np.clip(u, 0, max(v[-1][0] for k, v in self.curve.items() if k not in self.liberi)))
            elif i == len(N) - 1:                                     # la fine è la stessa per tutti i tracciati
                u = max([u] + [v[-2][0] + passo for k, v in self.curve.items() if k not in self.liberi])
                for k, v in self.curve.items():
                    if k not in self.liberi:
                        v[-1][0] = u
            q[0] = float(u)
        if not fy:
            q[1] = float(m[1])
            if nome in self.specchia:
                q[1] = max(q[1], 0.0)
        self.legame(nome, i)
        self.update()

    def legame(self, nome, i):
        """Vincoli tra tracciati: sostituito da chi usa la lavagna."""

    # ------------------------------------------------------------ mouse e tastiera
    def mousePressEvent(self, e):
        self.setFocus()
        pos = e.position()
        self._da = pos
        if e.button() != Qt.LeftButton or e.modifiers() & Qt.AltModifier:
            self.presa = "vista"
        elif self.modo == MISURA:
            self.punti.append(self._M(pos))
            if len(self.punti) == 2:
                self._scala()
        elif self.modo == IMMAGINE and self.fondo:
            self.presa = "immagine"
        else:
            self.scelto = self._sotto(pos)
            self.presa = "nodo" if self.scelto else "vista"
            self._mosso = False
            self.selezione.emit()
        self.update()

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self.presa is None:
            self.sopra = self._sotto(pos) if self.modo == NODI else None
            self.setCursor(Qt.CrossCursor if self.modo == MISURA else Qt.SizeAllCursor if self.modo == IMMAGINE or self.sopra else Qt.ArrowCursor)
            self.update()
            return
        d = pos - self._da
        if self.presa == "nodo":
            if self._mosso or abs(d.x()) + abs(d.y()) > 3:
                self._mosso = True
                self._sposta(self._M(pos))
            return
        self._da = pos
        if self.presa == "vista":
            self.ox, self.oy, self.vista_libera = self.ox + d.x(), self.oy + d.y(), True
        elif self.presa == "immagine":
            u, v = self._M(pos) - self._M(pos - d)
            if T := self.fondo.get("T"):
                self.fondo["T"] = [[*T[0][:2], T[0][2] + float(u)], [*T[1][:2], T[1][2] + float(v)]]
            else:
                self.fondo["x"] += float(u)
                self.fondo["y"] += float(v)
        self.update()

    def mouseReleaseEvent(self, e):
        p, self.presa = self.presa, None
        if p == "nodo" and self._mosso:
            self._finito()
        elif p == "immagine":
            self.immagine.emit(dict(self.fondo))

    def mouseDoubleClickEvent(self, e):
        if self.modo == NODI and not self._sotto(e.position()):
            c = self._su_curva(e.position())
            if c:
                self.presa = None
                self.aggiungi(*c)

    def wheelEvent(self, e):
        f = 1.0015 ** e.angleDelta().y()
        p = e.position()
        k = float(np.clip(self.k * f, 0.01, 200))
        f, self.k, self.vista_libera = k / self.k, k, True
        self.ox, self.oy = p.x() + (self.ox - p.x()) * f, p.y() + (self.oy - p.y()) * f
        self.update()

    def keyPressEvent(self, e):
        passo = {Qt.Key_Left: (0, -self.senso), Qt.Key_Right: (0, self.senso), Qt.Key_Up: (1, 0), Qt.Key_Down: (-1, 0)}.get(e.key()) if self.alzata else {Qt.Key_Left: (-self.senso, 0), Qt.Key_Right: (self.senso, 0), Qt.Key_Up: (0, self.verso), Qt.Key_Down: (0, -self.verso)}.get(e.key())
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.togli()
        elif e.key() == Qt.Key_Escape and self.modo != NODI:          # se non c'è niente da lasciare, Esc arriva alla scheda
            self.cambia_modo(NODI)
        elif passo and self.scelto:                                  # frecce: 1 mm, con Maiusc 0,1 mm
            q = self.curve[self.scelto[0]][self.scelto[1]]
            self._sposta(np.array(q[:2]) + np.array(passo) * (0.1 if e.modifiers() & Qt.ShiftModifier else 1))
            self._finito()
        else:
            super().keyPressEvent(e)

    # ------------------------------------------------------------ disegno
    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        g.setRenderHint(QPainter.SmoothPixmapTransform)
        W, H = self.width(), self.height()
        tavola(g, self.rect())
        if self.img is not None and self.fondo:
            self._sfondo(g)
        self._reticolo(g, W, H)
        self._linee(g, W, H)

    def _sfondo(self, g):
        f = self.fondo
        if T := f.get("T"):
            (x0, y0), (x1, y1), (x2, y2) = (self._S(*(np.array(T) @ [*q, 1])) for q in ((0, 0), (1, 0), (0, 1)))
            g.save()
            g.setOpacity(f.get("op", 0.6))
            g.setTransform(QTransform(x1 - x0, y1 - y0, x2 - x0, y2 - y0, x0, y0), True)
            if f.get("specchio"):
                g.translate(self.img.width(), 0)
                g.scale(-1, 1)
            g.drawImage(0, 0, self.img)
            g.restore()
            return
        x, y = self._S(f["x"], f["y"])
        R = QRectF(x, y, f["k"] * self.img.width() * self.k, f["k"] * self.img.height() * self.k)
        g.setOpacity(f.get("op", 0.6))
        if f.get("specchio"):
            g.save()
            g.translate(R.center())
            g.scale(-1, 1)
            g.drawImage(QRectF(-R.width() / 2, -R.height() / 2, R.width(), R.height()), self.img)
            g.restore()
        else:
            g.drawImage(R, self.img)
        g.setOpacity(1)

    def _reticolo(self, g, W, H):
        # Reticolo: passo in mm che resta leggibile a ogni ingrandimento
        passo = next(p for p in (1, 5, 10, 50, 100, 500, 1000, 5000, 1e5) if p * self.k >= 24)
        self._passo = passo
        g.setPen(QPen(QColor(255, 255, 255, 18), 1))
        for i in range(int(np.ceil(-self.ox / self.k / passo)), int((W - self.ox) / self.k / passo) + 1):
            g.drawLine(QPointF(self.ox + i * passo * self.k, 0), QPointF(self.ox + i * passo * self.k, H))
        for i in range(int(np.ceil(-self.oy / self.k / passo)), int((H - self.oy) / self.k / passo) + 1):
            g.drawLine(QPointF(0, self.oy + i * passo * self.k), QPointF(W, self.oy + i * passo * self.k))
        g.setPen(QPen(QColor(255, 255, 255, 70), 1, Qt.DashDotLine))
        g.drawLine(QPointF(0, self.oy), QPointF(W, self.oy))

    def _linee(self, g, W, H):
        self.extra(g, self)
        linea = lambda Q: QPolygonF([QPointF(*q) for q in np.stack(self._S(Q[:, 0], Q[:, 1]), 1)])
        for nome in self.curve:
            Q, c = self._linea(nome), QColor(self.colori.get(nome, "#ffffff"))
            g.setBrush(Qt.NoBrush)
            if nome in self.specchia:
                g.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 110), 1.4))
                g.drawPolyline(linea(Q * [1, -1]))
            g.setPen(QPen(c, 2))
            g.drawPolyline(linea(Q))
        if self.modo == NODI:
            for nome, N in self.curve.items():
                c = QColor(self.colori.get(nome, "#ffffff"))
                for i, q in enumerate(N):
                    x, y = self._S(q[0], q[1])
                    scelto = self.scelto == (nome, i)
                    r = 6 if scelto or self.sopra == (nome, i) else 4.5
                    g.setPen(QPen(QColor("white") if scelto else c, 1.6))
                    g.setBrush(QColor(ACCENTO) if scelto else QColor("white"))
                    if q[2] == ANGOLO:
                        g.drawRect(QRectF(x - r, y - r, 2 * r, 2 * r))
                    else:
                        g.drawEllipse(QPointF(x, y), r, r)
        g.setPen(QPen(QColor(STACCATO), 2))
        for q in self.punti:
            x, y = self._S(*q)
            g.drawLine(QPointF(x - 8, y), QPointF(x + 8, y))
            g.drawLine(QPointF(x, y - 8), QPointF(x, y + 8))
        f = g.font()
        f.setPixelSize(12)
        g.setFont(f)
        g.setPen(QColor(255, 255, 255, 230))
        t = self.titolo
        if self.file and self.img is None:
            t += tr("  ·  non trovo più l'immagine {}", Path(self.file).name)
        self._scritta(g, 16, 22, t)
        g.setPen(QColor(255, 255, 255, 170))
        if self.modo == MISURA:
            t = tr("Segna due punti dell'immagine di cui conosci la distanza")
        elif self.modo == IMMAGINE:
            t = tr("Trascina per spostare l'immagine")
        elif self.scelto:
            nome, i = self.scelto
            q = self.curve[nome][i]
            t = tr("{}: x {}  y {} mm · {}", self.nomi.get(nome, nome), n(q[0]), n(q[1]), q[2])
        else:
            t = tr("quadretto {} mm · doppio clic su una linea: nuovo nodo", format(self._passo, "g"))
        self._scritta(g, 16, H - 12, t)

    def _scritta(self, g, x, y, t):
        if self.img is not None:                                      # sopra una foto chiara il bianco non si legge
            f, penna = g.fontMetrics(), g.pen()
            g.setPen(Qt.NoPen)
            g.setBrush(QColor(15, 43, 67, 190))
            g.drawRoundedRect(QRectF(x - 7, y - f.ascent() - 3, f.horizontalAdvance(t) + 14, f.height() + 6), 6, 6)
            g.setPen(QColor(255, 255, 255, max(penna.color().alpha(), 220)))
        g.drawText(x, y, tr(t))


class Fila(QLayout):
    """Pulsanti in fila che vanno a capo quando la larghezza non basta."""

    def __init__(self, w, aria=5):
        super().__init__(w)
        self.voci, self.aria = [], aria
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, v):
        self.voci.append(v)

    def count(self):
        return len(self.voci)

    def itemAt(self, i):
        return self.voci[i] if 0 <= i < len(self.voci) else None

    def takeAt(self, i):
        return self.voci.pop(i) if 0 <= i < len(self.voci) else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, L):
        return self._disponi(QRect(0, 0, L, 0), False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        return QSize(max((v.minimumSize().width() for v in self.voci), default=0), max((v.sizeHint().height() for v in self.voci), default=0))

    def setGeometry(self, R):
        super().setGeometry(R)
        self._disponi(R, True)

    def _disponi(self, R, vero):
        x, y, alta = R.x(), R.y(), 0
        for v in self.voci:
            if v.widget() is not None and v.widget().isHidden():
                continue
            m = v.sizeHint()
            if x > R.x() and x + m.width() > R.right() + 1:
                x, y, alta = R.x(), y + alta + self.aria, 0
            alta = max(alta, m.height())
            if vero:
                v.setGeometry(QRect(x, y, m.width(), m.height()))
            x += m.width() + self.aria
        return y + alta - R.y()


class Barretta(QWidget):
    """Comandi di una lavagna: immagine, nodo scelto, inquadratura."""

    def __init__(self, lavagne):
        super().__init__()
        self.lavagne, self.attiva = lavagne, lavagne[0]
        l = Fila(self)
        self.b = {}

        def bottone(nome, testo, aiuto, f, **kw):
            b = QPushButton(tr(testo), **kw)
            b.setToolTip(tr(aiuto))
            b.setFocusPolicy(Qt.TabFocus)
            b.clicked.connect(f)
            b.setStyleSheet("padding:4px 8px")
            l.addWidget(b)
            self.b[nome] = b
        bottone("apri", tr("Immagine…"), tr("Apri una foto o un trittico da ricalcare; puoi anche trascinare il file sul disegno"), lambda: self.attiva.apri())
        bottone("misura", tr("Scala"), tr("Segna due punti dell'immagine e scrivi la loro distanza vera"), lambda si: self.attiva.cambia_modo(MISURA if si else NODI), checkable=True)
        bottone("sposta", tr("Sposta"), tr("Trascina l'immagine sotto il disegno"), lambda si: self.attiva.cambia_modo(IMMAGINE if si else NODI), checkable=True)
        bottone("specchio", tr("Specchia"), tr("Gira l'immagine: il naso deve stare a sinistra"), lambda: self.attiva.imposta(specchio=not self.attiva.fondo.get("specchio", False)))
        bottone("via", tr("Togli"), tr("Toglie l'immagine dal progetto"), lambda: self.attiva.togli_immagine())
        self.op = QSlider(Qt.Horizontal)
        self.op.setRange(10, 100)
        self.op.setFixedWidth(70)
        self.op.setToolTip(tr("Opacità dell'immagine"))
        self.op.setAccessibleName(tr("Opacità dell'immagine"))
        self.op.valueChanged.connect(lambda v: (self.attiva.fondo.update(op=v / 100), self.attiva.update()) if self.attiva.fondo else None)
        self.op.sliderReleased.connect(lambda: self.attiva.imposta(op=self.op.value() / 100))
        l.addWidget(self.op)
        for q in lavagne:
            q.selezione.connect(lambda q=q: self._attiva(q))
            q.immagine.connect(lambda _, q=q: self._attiva(q))
        bottone("nodo", tr("Angolo"), tr("Il nodo scelto diventa uno spigolo o torna liscio"), lambda: self.attiva.cambia_nodo())
        bottone("tratto", tr("Linea"), tr("Il tratto che parte dal nodo scelto diventa dritto o curvo"), lambda: self.attiva.cambia_tratto())
        bottone("togli", tr("Togli nodo"), tr("Anche con il tasto Canc"), lambda: self.attiva.togli())
        bottone("inquadra", tr("Inquadra"), tr("Mostra tutto il disegno"), lambda: [q.inquadra() for q in lavagne])
        self.aggiorna()

    def _attiva(self, q):
        self.attiva = q
        self.aggiorna()

    def aggiorna(self):
        q = self.attiva
        con = bool(q.fondo)
        for k in ("misura", "sposta", "specchio", "via"):
            self.b[k].setEnabled(con)
        self.op.setEnabled(con)
        self.op.blockSignals(True)
        self.op.setValue(int(100 * q.fondo.get("op", 0.6)) if con else 60)
        self.op.blockSignals(False)
        self.b["misura"].setChecked(q.modo == MISURA)
        self.b["sposta"].setChecked(q.modo == IMMAGINE)
        s = q.scelto
        for k in ("nodo", "tratto"):
            self.b[k].setEnabled(bool(s))
        self.b["togli"].setEnabled(bool(s) and 0 < s[1] < len(q.curve[s[0]]) - 1)
        if s:
            N = q.curve[s[0]]
            self.b["nodo"].setText(tr("Rendi liscio") if N[s[1]][2] == ANGOLO else tr("Rendi angolo"))
            self.b["tratto"].setText(tr("Tratto curvo") if N[min(s[1], len(N) - 2)][3] == LINEA else tr("Tratto dritto"))
        if len(self.lavagne) > 1:
            self.b["apri"].setText(tr("Immagine {}…", minuscola(q.titolo.split()[0])))


class SchedaIntera(QWidget):
    """Scheda il cui disegno può prendersi tutta la finestra. Chi la estende mette i comandi in `self.sinistra` e `self.b_intera` dove vuole."""
    intera = Signal(bool)                   # l'ascolta la finestra, che poi chiama a_tutta

    def __init__(self):
        super().__init__()
        self.sinistra = None
        self.b_intera = QPushButton(checkable=True)
        self.b_intera.setIcon(icona("intera", INCHIOSTRO))
        self.b_intera.setAccessibleName(tr("Finestra intera"))
        self.b_intera.setFocusPolicy(Qt.TabFocus)
        self.b_intera.setToolTip(tr("Lascia solo il disegno, il più grande possibile. Esc per tornare"))
        self.b_intera.clicked.connect(self.intera)

    def a_tutta(self, si):
        """Chiamata dalla finestra quando il disegno la prende tutta o la lascia."""
        self.sinistra.setVisible(not si)
        self.b_intera.setChecked(si)
        self._scritta()

    def _scritta(self):
        """Con poco posto resta solo l'icona, così il pulsante non allarga la scheda."""
        si = self.b_intera.isChecked()
        largo = si or self.width() - self.sinistra.width() > 400
        self.b_intera.setText("" if not largo else tr("Esci da finestra intera") if si else tr("Finestra intera"))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._scritta()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.b_intera.isChecked():
            self.intera.emit(False)
        else:
            super().keyPressEvent(e)

"""Modelli e linee delle viste disegnati dalla scheda grafica in un'immagine, che QPainter mette sotto a quote e scritte.

Una tela sola per tutta l'app, con un suo contesto fuori schermo. Dove la scheda non c'è (`gpu.disponibile()` falso) chi chiama disegna con QPainter:
le funzioni restituiscono False e non toccano niente. Il risultato deve restare uguale nei due modi, salvo che qui la profondità è esatta."""
import numpy as np
from PySide6.QtCore import QPointF, QSize
from PySide6.QtGui import QOffscreenSurface, QOpenGLContext
from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat, QOpenGLVertexArrayObject

from ..lingua import tr
from . import gpu

VERTICI = """#version 330 core
layout(location=0) in vec3 p;  layout(location=1) in vec4 c;  layout(location=2) in vec2 d;
uniform vec4 vista;  out vec4 colore;  noperspective out vec2 fuori;
void main() { colore = c;  fuori = d;  gl_Position = vec4((p.x - vista.x) * vista.z - 1.0, (p.y - vista.y) * vista.w - 1.0, p.z, 1.0); }"""
# d = (distanza dall'asse, mezza larghezza) in punti veri: il bordo delle linee sfuma in un punto. Per le facce la mezza larghezza è enorme
COLORI = """#version 330 core
in vec4 colore;  noperspective in vec2 fuori;  out vec4 esce;
void main() { float a = colore.a * clamp(fuori.y + 0.5 - abs(fuori.x), 0.0, 1.0);  esce = vec4(colore.rgb * a, a); }"""
UNO, UNO_MENO_ALFA, BIT_COLORE = 1, 0x0303, 0x4000
_tela = None


def _nastri(x0, y0, x1, y1, z0, z1, colori, largo):
    """Ogni segmento diventa un rettangolo di due triangoli: (n·6, 9). `largo` in punti veri; colori (n, 4) da 0 a 1."""
    dx, dy = x1 - x0, y1 - y0
    L = np.maximum(np.hypot(dx, dy), 1e-6)
    m = largo / 2 + 1.0
    nx, ny = -dy / L * m, dx / L * m
    n = len(x0)
    V = np.empty((n, 6, 9), np.float32)
    for k, (a, s) in enumerate(((0, 1), (0, -1), (1, -1), (0, 1), (1, -1), (1, 1))):
        V[:, k, 0], V[:, k, 1], V[:, k, 2] = (x1 if a else x0) + s * nx, (y1 if a else y0) + s * ny, z1 if a else z0
        V[:, k, 7] = s * m
    V[:, :, 3:7] = colori[:, None]
    V[:, :, 8] = largo / 2
    return V.reshape(-1, 9)


class Tela:
    def __init__(self):
        self.c = QOpenGLContext()
        self.c.setFormat(gpu.formato())
        self.s = QOffscreenSurface()
        self.s.setFormat(gpu.formato())
        self.s.create()
        if not self.c.create() or not self.c.makeCurrent(self.s):
            raise RuntimeError(tr("contesto OpenGL non creato"))
        try:
            self.g = self.c.functions()
            self.p = gpu.Pittore._programma(VERTICI, COLORI)
            self.vao, self.b = QOpenGLVertexArrayObject(), QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
            self.vao.create()
            self.b.create()
            self.b.setUsagePattern(QOpenGLBuffer.StreamDraw)
            self.vao.bind()
            self.b.bind()
            self.p.bind()
            for i, (da, quanti) in enumerate(((0, 3), (3, 4), (7, 2))):
                self.p.enableAttributeArray(i)
                self.p.setAttributeBuffer(i, gpu.FLOAT, 4 * da, quanti, 36)
            self.vao.release()
            self.b.release()
            self.p.release()
            self.i_vista = self.p.uniformLocation("vista")
        finally:
            self.c.doneCurrent()
        self.fogli = {}                                              # riquadri già pronti, per misura

    def _foglio(self, w, h, profondo):
        """Riquadro su cui disegnare e quello da leggere, a misure arrotondate: girando il modello cambiano a ogni quadro."""
        k = (-(-w // 128) * 128, -(-h // 128) * 128, profondo)
        if k in self.fogli:
            self.fogli[k] = self.fogli.pop(k)                        # l'ultimo usato in fondo
        else:
            while len(self.fogli) >= 6:
                self.fogli.pop(next(iter(self.fogli)))
            f = QOpenGLFramebufferObjectFormat()
            piano = QOpenGLFramebufferObject(QSize(*k[:2]), f)
            if profondo:
                f.setAttachment(QOpenGLFramebufferObject.Depth)
                f.setSamples(4)
                self.fogli[k] = QOpenGLFramebufferObject(QSize(*k[:2]), f), piano
            else:
                self.fogli[k] = piano, piano
        return self.fogli[k], k

    def disegna(self, g, strati, dens, W, H):
        """strati: liste di (vertici, con_profondità) in punti veri. Disegna con `g`, che lavora in punti logici."""
        V = np.concatenate([v for v, _ in strati])
        x0, y0 = np.maximum(np.floor(V[:, :2].min(0)) - 1, 0).astype(int).tolist()
        x1, y1 = np.minimum(np.ceil(V[:, :2].max(0)) + 1, [np.ceil(W * dens), np.ceil(H * dens)]).astype(int).tolist()
        if x1 <= x0 or y1 <= y0:
            return
        profondo = any(q for _, q in strati)
        prima = QOpenGLContext.currentContext()                       # il simulatore può averlo lasciato attivo
        dove = prima.surface() if prima else None
        if not self.c.makeCurrent(self.s):
            raise RuntimeError(tr("contesto OpenGL perso"))
        try:
            (f, piano), (w, h, _) = self._foglio(x1 - x0, y1 - y0, profondo)
            q = self.g
            f.bind()
            q.glViewport(0, 0, w, h)
            q.glClearColor(0, 0, 0, 0)
            q.glDepthMask(True)
            q.glClear(BIT_COLORE | (gpu.BIT_PROFONDITA if profondo else 0))
            q.glEnable(gpu.MISTO)
            q.glBlendFunc(UNO, UNO_MENO_ALFA)
            self.p.bind()
            q.glUniform4f(self.i_vista, float(x0), float(y0), 2.0 / w, 2.0 / h)
            self.vao.bind()
            self.b.bind()
            self.b.allocate(V.tobytes(), V.nbytes)
            da = 0
            for v, z in strati:
                (q.glEnable if z else q.glDisable)(gpu.PROFONDITA)
                q.glDepthFunc(gpu.MINORE)
                q.glDrawArrays(gpu.TRIANGOLI, da, len(v))
                da += len(v)
            self.b.release()
            self.vao.release()
            self.p.release()
            f.release()
            if piano is not f:
                QOpenGLFramebufferObject.blitFramebuffer(piano, f)
            I = piano.toImage(False)                                 # la prima riga letta è già quella in alto
        finally:
            self.c.doneCurrent()
            if dove is not None:
                prima.makeCurrent(dove)
        I.setDevicePixelRatio(dens)
        g.drawImage(QPointF(x0 / dens, y0 / dens), I)


def _pronta():
    """La tela, o None se si disegna con il processore."""
    global _tela
    if _tela is None:
        try:
            _tela = Tela() if gpu.disponibile() else False
        except RuntimeError:
            _tela = False
    return _tela or None


def attiva():
    return _pronta() is not None


def _misure(g):
    d = g.device()
    k = d.devicePixelRatioF()
    logici = 1 if hasattr(d, "mapToGlobal") else k                   # un'immagine dà le sue misure in punti veri
    return k, d.width() / logici, d.height() / logici


def facce(g, X, Y, w, luce, tagli, taglio, spesso) -> bool:
    """Facce quadrangolari già proiettate (punti logici; w cresce verso chi guarda) con il loro colore RGB 0-255 e i tagli delle parti mobili."""
    t = _pronta()
    if t is None:
        return False
    k, W, H = _misure(g)
    n = len(X)
    basso, alto = float(w.min()), float(w.max())
    Z = 0.98 - 1.96 * (w - basso) / max(alto - basso, 1e-6)
    P = np.stack([X * k, Y * k, Z], 2)
    V = np.empty((n, 6, 9), np.float32)
    V[:, :, :3] = P[:, [0, 1, 2, 0, 2, 3]]
    V[:, :, 3:6] = luce[:, None] / 255
    V[:, :, 6], V[:, :, 7], V[:, :, 8] = 1, 0, 1e6
    strati = [(V.reshape(-1, 9), True)]
    i, j = np.where(tagli)
    if len(i):
        a, b = P[i, j], P[i, (j + 1) % 4]
        su = 0.002                                                   # appena sopra la pelle
        c = np.tile(np.array([taglio.redF(), taglio.greenF(), taglio.blueF(), taglio.alphaF()]), (len(i), 1))
        strati.append((_nastri(a[:, 0], a[:, 1], b[:, 0], b[:, 1], a[:, 2] - su, b[:, 2] - su, c, spesso * k), True))
    t.disegna(g, strati, k, W, H)
    return True


def righe(g, gruppi) -> bool:
    """Segmenti in punti logici: gruppi di (x0, y0, x1, y1, QColor o RGBA 0-255 per segmento, larghezza)."""
    t = _pronta()
    if t is None:
        return False
    k, W, H = _misure(g)
    strati = []
    for x0, y0, x1, y1, c, largo in gruppi:
        if len(x0):
            c = np.tile(np.array(c.getRgbF()), (len(x0), 1)) if hasattr(c, "getRgbF") else np.asarray(c, float) / 255
            strati.append((_nastri(x0 * k, y0 * k, x1 * k, y1 * k, 0.0, 0.0, c, largo * k), False))
    if strati:
        t.disegna(g, strati, k, W, H)
    return True

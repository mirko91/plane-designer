"""Scheda Galleria: il modello, o una sua sezione, fermo nel vento."""
from time import perf_counter
from types import SimpleNamespace as NS

import numpy as np
from PySide6.QtCore import QLineF, QPointF, QRectF, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QStackedWidget, QVBoxLayout, QWidget

from ..lingua import tr
from ..calcolo.galleria import campo_profilo, estremita, filetti, nome_parte, passo_vortice, sezione_in_galleria, sezioni_destre, vortici
from .lavoro import Calcoli, aereo_di
from .pagine import Tabella, n, riquadro, scorri, segmenti
from .stallo import colori_carico, rampa
from .tema import CARICO, RAGGIO, STACCATO, VENTO, VORTICE, Grafico, SERIE
from . import tela
from .vista3d import dipingi, maglia, muovi, svelta, tavola

FASCE = 10                                                          # tinte dei filetti
V0, V1 = 0.72, 1.28                                                 # velocità ai due capi della scala, per il modello


def scala_vento(v, v0=V0, v1=V1):
    """La scala di `VENTO` ha 1 al centro: qui si stringe attorno alle variazioni che ci sono davvero."""
    v = np.asarray(v, float)
    return np.where(v < 1, 1 - (1 - v) / (1 - v0), 1 + 0.9 * (v - 1) / (v1 - 1))


class Animata(QWidget):
    """Base dei due disegni: l'orologio gira solo quando si vede."""
    PASSO = 40                                                      # ms tra un fotogramma e l'altro

    def __init__(self):
        super().__init__()
        self.setMinimumSize(340, 320)
        self.orologio = QTimer(self, interval=self.PASSO, timerType=Qt.PreciseTimer)
        self.orologio.timeout.connect(self._avanza)
        self.t, self.moto = 0.0, True

    def _avanza(self):
        self.t += 0.04
        self.update()

    def showEvent(self, e):
        if self.moto:
            self.orologio.start()

    def hideEvent(self, e):
        self.orologio.stop()

    def anima(self, si):
        self.moto = si
        self.orologio.start() if si and self.isVisible() else self.orologio.stop()

    def _legenda(self, g, H, testo, estremi, v0, v1, voci=()):
        f = g.font()
        f.setPixelSize(12)
        g.setFont(f)
        gr = QLinearGradient(16, 0, 196, 0)
        for a, c in zip(np.linspace(0, 1, 12), rampa(VENTO, scala_vento(np.linspace(v0, v1, 12), v0, v1))):
            gr.setColorAt(float(a), QColor(*c.astype(int)))
        g.fillRect(QRectF(16, H - 27, 180, 9), gr)
        g.setPen(QColor(255, 255, 255, 230))
        g.drawText(16, H - 34, tr(testo))
        g.drawText(202, H - 18, tr(estremi))
        m = g.fontMetrics()
        x, y = 224 + m.horizontalAdvance(estremi), H - 18
        if x + sum(m.horizontalAdvance(t) + 30 for _, t in voci) > self.width():
            x, y = 16, H - 56                                       # finestra stretta: una riga sopra
        for c, t in voci:
            g.fillRect(QRectF(x, y - 9, 10, 9), QColor(c))
            g.drawText(int(x + 15), y, tr(t))
            x += 30 + m.horizontalAdvance(t)


class Tunnel(Animata):
    """Il modello nel vento: filetti colorati secondo la velocità, che passano davanti e dietro."""
    PASSO = 16

    def __init__(self):
        super().__init__()
        self.az, self.el, self.zoom = -38.0, 20.0, 1.0
        self.M = self.X = None
        # Mentre si gira o si ingrandisce si disegna la maglia rada; quando ci si ferma torna quella fitta
        self.gira = False
        self.quiete = QTimer(self, interval=150, singleShot=True)
        self.quiete.timeout.connect(self._fermo)
        self.filetti = self.vortici = True
        self.Y = None                                               # fili dei vortici marginali
        self.setCursor(Qt.OpenHandCursor)
        caso = np.random.default_rng(1)
        self.fasi = caso.uniform(0, 1, (400, 3))
        self.ora = 0.0

    def _avanza(self):
        """Il tempo segue l'orologio vero: i filetti scorrono uguali anche se si perde qualche fotogramma."""
        ora = perf_counter()
        self.t += min(ora - self.ora, 0.1)
        self.ora = ora
        self.update()

    def mostra_filetti(self, si):
        self.filetti, self.fondo = si, None
        self.update()

    def mostra_vortici(self, si):
        self.vortici, self.fondo = si, None
        self.update()

    def modello(self, r):
        self.M, self.rada = maglia(r), maglia(r, rada=True)
        F = self.M.facce.reshape(-1, 3)
        self.centro = (F.max(0) + F.min(0)) / 2
        self.lato_ = max(np.ptp(F[:, 0]), np.ptp(F[:, 1]))
        self.colori, self.X, self.Y, self.fondo, self.facce = None, None, None, None, self.M.facce
        self.facce_rade, self.colori_radi = self.rada.facce, None

    def stato(self, a, st, X, v, T, Y, forza):
        self.facce, self.facce_rade = (muovi(M, a, st.defl) for M in (self.M, self.rada))
        self.colori, self.colori_radi = (colori_carico(a, st, M) for M in (self.M, self.rada))
        self.X, self.v, self.T = 1000 * X, v, 1000 * T
        # Più il vortice è forte, più i suoi fili si vedono. Riferimento: portanza massima dell'ala
        self.Y, self.forza = 1000 * Y, np.clip(np.abs(forza) / (0.45 * a.S / a.b * st.V_ms), 0.12, 1)
        self.fondo = None
        self.update()

    def resizeEvent(self, e):
        self.fondo = None

    def _assi(self):
        a, e = np.radians(self.az), np.radians(self.el)
        dx = np.array([np.sin(a), np.cos(a), 0])
        verso = np.array([-np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)])
        su = np.cross(verso, dx)
        return dx, su * (1 if su[2] >= 0 else -1), verso

    def _proietta(self, P):
        dx, su, verso = self._assi()
        W, H = self.width(), self.height()
        k = 0.78 * min(W, H * 1.55) / self.lato_ * self.zoom
        Q = P - self.centro
        return W / 2 + Q @ dx * k, H / 2 - Q @ su * k, Q @ verso

    def _prepara(self):
        """Disegna una volta sola il modello e i filetti fermi, e trova quali tratti restano nascosti."""
        W, H, d = self.width(), self.height(), self.devicePixelRatioF()
        self.fondo = QPixmap(int(W * d), int(H * d))
        self.fondo.setDevicePixelRatio(d)
        self.fondo.fill(Qt.transparent)
        g = QPainter(self.fondo)
        g.setRenderHint(QPainter.Antialiasing)
        tavola(g, self.rect())
        dx, su, verso = self._assi()
        M, facce, colori = (self.rada, self.facce_rade, self.colori_radi) if self.gira and not svelta() else (self.M, self.facce, self.colori)
        x, y, w = self._proietta(facce)
        # Profondità del modello su una griglia di 4 px, per nascondere i filetti che gli passano dietro
        C = 4
        nx, ny = W // C + 2, H // C + 2
        Z = np.full(nx * ny, -1e9)
        grande = np.maximum(np.ptp(x, axis=1), np.ptp(y, axis=1)) / C  # campioni quanti ne servono: uno per casella
        passi = np.array([2, 4, 8, 16, 32])
        quali = np.minimum(np.searchsorted(passi, grande), len(passi) - 1)
        for k in np.unique(quali):
            f = quali == k
            a, b = (q.ravel() for q in np.meshgrid(*[np.linspace(0, 1, passi[k] + 1)] * 2))
            P = np.stack([(1 - a) * (1 - b), a * (1 - b), a * b, (1 - a) * b])
            gx, gy, gz = (x[f] @ P).ravel(), (y[f] @ P).ravel(), (w[f] @ P).ravel()
            ok = (gx >= 0) & (gy >= 0) & (gx < W) & (gy < H)
            np.maximum.at(Z, (gy[ok] / C).astype(int) * nx + (gx[ok] / C).astype(int), gz[ok])
        if self.X is not None:
            fx, fy, fw = self._proietta(self.X)
            i = np.clip((fy / C).astype(int), 0, ny - 1) * nx + np.clip((fx / C).astype(int), 0, nx - 1)
            self.visto = fw > Z[i] - 2
            self.f = np.clip(((scala_vento(self.v) - 0) / 1.9 * FASCE).astype(int), 0, FASCE - 1)
            self.tinte = [QColor(*c.astype(int)) for c in rampa(VENTO, (np.arange(FASCE) + 0.5) / FASCE * 1.9)]
            self.px = fx, fy
            self.vis = self.visto[:, 1:] & self.visto[:, :-1]
            self.mosso = (self.T[:, 1:] > 0) | (self.T[:, :-1] > 0)
        if self.Y is not None and len(self.Y):
            vx, vy, vw = self._proietta(self.Y)
            i = np.clip((vy / C).astype(int), 0, ny - 1) * nx + np.clip((vx / C).astype(int), 0, nx - 1)
            v = vw > Z[i] - 2
            self.vy, self.vis_y = (vx, vy), v[:, 1:] & v[:, :-1]
        dipingi(g, M, x, y, w, verso, su, dx, colori, facce)
        if self.X is not None and self.filetti and not self.gira:
            self._linee(g, self._tratti(*self.px, self.vis & ~self.mosso, 46, 1.0))   # la traccia dei filetti fermi non cambia mai
        if self._con_vortici() and not self.gira:
            self._linee(g, self._spirali(self.vis_y, 170, 1.3))
        g.end()

    def paintEvent(self, _):
        if self.M is None:
            g = QPainter(self)
            tavola(g, self.rect())
            return
        if self.fondo is None:
            self._prepara()
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        g.drawPixmap(0, 0, self.fondo)
        H, linee = self.height(), []
        if self.X is not None and self.filetti:
            linee += self._filetti()
        if self._con_vortici():
            K, N = self.vis_y.shape
            fase = (np.arange(N)[None] - self.t * 42 + 60 * (np.arange(K)[:, None] * 0.382 % 1)) % 60
            linee += self._spirali(self.vis_y & (fase < 14), 255, 2.6)
        self._linee(g, linee)
        self._legenda(g, H, tr("velocità dell'aria sul vento"), tr("da {} a {} volte", n(V0, 2), n(V1, 2)), V0, V1, (*(((VORTICE, tr("vortici marginali")),) if self._con_vortici() else ()), (CARICO[-1][1], tr("vicino allo stallo")), (STACCATO, tr("staccato"))))

    def _con_vortici(self):
        return self.vortici and self.Y is not None and len(self.Y) > 0

    @staticmethod
    def _linee(g, gruppi):
        """Gruppi di segmenti (x0, y0, x1, y1, colore, spessore), con la scheda grafica o con QPainter."""
        if tela.righe(g, gruppi):
            return
        g.setBrush(Qt.NoBrush)
        for *q, c, sp in gruppi:
            g.setPen(QPen(c, sp))
            g.drawLines([QLineF(*k) for k in np.stack(q, 1).tolist()])

    def _spirali(self, quali, alfa, sp):
        (fx, fy), out, gpu = self.vy, [], svelta()
        for f in np.unique(self.forza):
            i, j = np.where(quali & (self.forza[:, None] == f))
            if len(i):
                c = QColor(VORTICE)
                # QPainter sovrappone i tratti corti e li ravviva; la scheda grafica no, e i vortici sembrerebbero più deboli
                c.setAlpha(int(alfa * (f ** 0.5 if gpu else f)))
                out.append((fx[i, j], fy[i, j], fx[i, j + 1], fy[i, j + 1], c, sp))
        return out

    def _filetti(self):
        (L, N), out = self.X.shape[:2], []
        fx, fy = self.px
        if (self.T > 0).any():
            # Dietro le zone staccate il filo oscilla, come i fili di lana in una galleria vera
            s, q = np.arange(N)[None], self.fasi[:L]
            onda = lambda k, w0: np.sin(s * k - self.t * w0 + 6.28 * q[:, [0]]) + 0.5 * np.sin(s * k * 1.9 - self.t * w0 * 1.7 + 6.28 * q[:, [1]])
            sc = 0.78 * min(self.width(), self.height() * 1.55) / self.lato_ * self.zoom
            fx, fy = fx + self.T * sc * onda(0.40, 9), fy + self.T * sc * onda(0.47, 11)
        # Tratti accesi che scorrono: 7 passi accesi ogni 24, sfasati da un filo all'altro
        fase = (np.arange(N - 1)[None] - self.t * 21 + 24 * self.fasi[:L, [2]]) % 24
        if self.mosso.any():
            out += self._tratti(fx, fy, self.vis & self.mosso & (fase >= 7), 46, 1.0)
        return out + self._tratti(fx, fy, self.vis & (fase < 7), 235, 1.7)

    def _tratti(self, fx, fy, quali, alfa, sp):
        out = []
        for k in range(FASCE):
            i, j = np.where(quali & (self.f[:, :-1] == k))
            if len(i):
                c = QColor(self.tinte[k])
                c.setAlpha(alfa)
                out.append((fx[i, j], fy[i, j], fx[i, j + 1], fy[i, j + 1], c, sp))
        return out

    def mousePressEvent(self, e):
        self._p = e.position()

    def mouseMoveEvent(self, e):
        d = e.position() - self._p
        self._p = e.position()
        self.az -= d.x() * 0.4                                      # il lato vicino segue il mouse
        self.el = float(np.clip(self.el + d.y() * 0.4, -88, 88))
        self._girato()

    def wheelEvent(self, e):
        self.zoom = float(np.clip(self.zoom * 1.0015 ** e.angleDelta().y(), 0.4, 8))
        self._girato()

    def _girato(self):
        self.gira, self.fondo = True, None
        self.quiete.start()
        self.update()

    def _fermo(self):
        self.gira, self.fondo = False, None
        self.update()


class Sezione(Animata):
    """Flusso attorno a un profilo: colore = velocità, particelle trascinate dal vento."""
    V0, V1 = 0.3, 1.9

    def __init__(self):
        super().__init__()
        self.c = self.img = None
        self.caso = np.random.default_rng(2)
        self.p = np.stack([self.caso.uniform(-0.75, 2.35, 900), self.caso.uniform(-0.88, 0.88, 900)], 1)
        self.eta = self.caso.uniform(0, 3, 900)
        self.scia = [self.p.copy() for _ in range(5)]

    def stato(self, c):
        self.c = c
        m = np.linalg.norm(c.v, axis=2)
        I = rampa(VENTO, scala_vento(m, self.V0, self.V1)) * 0.62
        I = np.ascontiguousarray(np.dstack([I, np.full(m.shape, 255)])[::-1].astype(np.uint8))
        self.img = QImage(I.data, I.shape[1], I.shape[0], 4 * I.shape[1], QImage.Format_RGBA8888).copy()
        self.update()

    def _vel(self, P):
        c = self.c
        i = np.clip((P[:, 0] - c.x[0]) / (c.x[1] - c.x[0]), 0, len(c.x) - 1.001)
        j = np.clip((P[:, 1] - c.y[0]) / (c.y[1] - c.y[0]), 0, len(c.y) - 1.001)
        a, b = i.astype(int), j.astype(int)
        u, v = (i - a)[:, None], (j - b)[:, None]
        return (1 - v) * ((1 - u) * c.v[b, a] + u * c.v[b, a + 1]) + v * ((1 - u) * c.v[b + 1, a] + u * c.v[b + 1, a + 1])

    def _avanza(self):
        if self.c is not None:
            dt = 0.016
            self.scia = [self.p.copy()] + self.scia[:4]
            self.p = self.p + dt * self._vel(self.p)
            self.eta -= dt
            via = (self.p[:, 0] > self.c.x[-1]) | (self.eta < 0) | (abs(self.p[:, 1]) > 0.9)
            k = int(via.sum())
            self.p[via] = np.stack([np.where(self.caso.random(k) < 0.7, -0.75, self.caso.uniform(-0.75, 2.2, k)), self.caso.uniform(-0.88, 0.88, k)], 1)
            self.eta[via] = self.caso.uniform(1, 3.5, k)
            for s in self.scia:
                s[via] = self.p[via]
        super()._avanza()

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        g.setRenderHint(QPainter.SmoothPixmapTransform)
        tavola(g, self.rect())
        if self.c is None:
            return
        W, H, c = self.width(), self.height(), self.c
        k = max(W / (c.x[-1] - c.x[0]), H / (c.y[-1] - c.y[0]))
        ox, oy = W / 2 - k * (c.x[-1] + c.x[0]) / 2, H / 2
        # Riquadro stretto: si taglia la scia, non il naso del profilo
        ox = min(max(ox, 0.12 * k - k * np.min(c.profilo[:, 0])), -k * c.x[0])
        g.drawImage(QRectF(ox + k * c.x[0], oy - k * c.y[-1], k * np.ptp(c.x), k * np.ptp(c.y)), self.img)
        S = lambda q: QPolygonF([QPointF(ox + k * a, oy - k * b) for a, b in q])
        corpo = QPainterPath()
        corpo.addPolygon(S(c.corpo))
        g.save()
        fuori = QPainterPath()
        fuori.addRect(QRectF(self.rect()))
        t = QPainterPath()
        t.addRoundedRect(QRectF(self.rect()), RAGGIO, RAGGIO)
        g.setClipPath((fuori - corpo) & t)
        F = [ox + k * s[:, 0] for s in self.scia], [oy - k * s[:, 1] for s in self.scia]
        for i in range(4):
            g.setPen(QPen(QColor(255, 255, 255, (190, 130, 80, 40)[i]), 1.3))
            g.drawLines([QLineF(*q) for q in np.stack([F[0][i], F[1][i], F[0][i + 1], F[1][i + 1]], 1).tolist()])
        g.restore()
        if c.bolla is not None:
            rosso = QColor(STACCATO)
            g.setPen(Qt.NoPen)
            rosso.setAlpha(70)
            g.setBrush(QColor(20, 26, 34, 190))
            g.drawPolygon(S(c.bolla))
            g.setBrush(rosso)
            g.drawPolygon(S(c.bolla))
            self._vortici(g, S(c.bolla), k, ox, oy)
        g.setPen(QPen(QColor("#ffffff"), 1.4))
        g.setBrush(QColor("#dfe8f1"))
        g.drawPolygon(S(c.profilo))
        self._legenda(g, H, tr("velocità dell'aria sul vento"), tr("da {} a {} volte", n(self.V0, 1), n(self.V1, 1)), self.V0, self.V1, ((STACCATO, tr("flusso staccato (forma indicativa)")),) if c.bolla is not None else ())

    def _vortici(self, g, poligono, k, ox, oy):
        """Riccioli dentro la zona separata: servono a riconoscerla, non sono calcolati."""
        g.save()
        p = QPainterPath()
        p.addPolygon(poligono)
        g.setClipPath(p)
        g.setBrush(Qt.NoBrush)
        R = poligono.boundingRect()
        q = np.random.default_rng(5).random((26, 4))
        for a, b, c, d in q:
            x = R.x() + ((a + self.t * (0.10 + 0.12 * c)) % 1) * R.width()
            y = R.y() + b * R.height()
            r = (0.012 + 0.03 * d) * k
            g.setPen(QPen(QColor(255, 255, 255, 110), 1.2))
            g.drawArc(QRectF(x - r, y - r, 2 * r, 2 * r), int(-self.t * (3 + 3 * c) * 57.3 * 16), 250 * 16)
        g.restore()


class Galleria(QWidget):
    CURSORI = [("V", tr("Velocità del vento"), " m/s", 1), ("alfa", tr("Incidenza"), "°", 2), ("beta", tr("Imbardata"), "°", 1), ("al", tr("Alettoni"), "°", 1), ("eq", tr("Equilibratore"), "°", 2),
               ("di", tr("Direzionale"), "°", 1), ("fl", tr("Flap"), "°", 1)]

    def __init__(self):
        super().__init__()
        self.r, self.a, self.st = None, None, None
        self.calcoli = Calcoli(self)
        self.calcoli.fallito.connect(lambda t: self.nota.setText(tr(t)))
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        sx = QWidget()
        v = QVBoxLayout(sx)
        v.setContentsMargins(0, 0, 0, 0)
        w, q = riquadro(tr("Vento e comandi"))
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        self.w, self.righe = {}, {}
        for i, (k, nome, un, div) in enumerate(self.CURSORI):
            c, e, val = QSlider(Qt.Horizontal), QLabel(nome), QLabel()
            c.setAccessibleName(nome)
            val.setAlignment(Qt.AlignRight)
            val.setFixedWidth(62)
            c.valueChanged.connect(self._muovi)
            for j, x in enumerate((e, c, val)):
                g.addWidget(x, i, j)
            self.w[k], self.righe[k] = (c, val, un, div), (e, c, val)
        q.addLayout(g)
        r = QHBoxLayout()
        b1, b2 = QPushButton(tr("Centra i comandi")), QPushButton(tr("Equilibra"))
        b1.clicked.connect(lambda: self._metti(beta=0, al=0, eq=0, di=0, fl=0))
        b2.setToolTip(tr("Trova l'elevatore che annulla il momento a questa incidenza"))
        b2.clicked.connect(self._equilibra)
        r.addWidget(b1)
        r.addWidget(b2)
        q.addLayout(r)
        r = QHBoxLayout()
        self.c_fil, self.c_vor, self.c_moto = (QCheckBox(tr(t), checked=True) for t in (tr("Filetti"), tr("Vortici"), tr("Movimento")))
        self.c_vor.setToolTip(tr("Vortici che si staccano dalle estremità di ala e piani di coda: più la superficie porta, più sono forti"))
        self.c_vor.toggled.connect(lambda si: self.tunnel.mostra_vortici(si))
        self.c_fil.toggled.connect(lambda si: self.tunnel.mostra_filetti(si))
        self.c_moto.toggled.connect(lambda si: (self.tunnel.anima(si), self.sez.anima(si)))
        r.addWidget(self.c_fil)
        r.addWidget(self.c_vor)
        r.addWidget(self.c_moto)
        r.addStretch(1)
        q.addLayout(r)
        v.addWidget(w)
        w, q = riquadro(tr("Bilancia"))
        self.t = Tabella(["", tr("Forza"), tr("Coefficiente")])
        q.addWidget(self.t)
        self.nota = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.nota)
        v.addWidget(w)
        v.addStretch(1)
        s = scorri(sx)
        s.setFixedWidth(372)
        l.addWidget(s)
        d = QVBoxLayout()
        self.pagine = QStackedWidget()
        testa, self.b = segmenti((tr("Modello"), tr("Sezione")), self._pagina)
        self.parti, self.b_parte = segmenti((tr("Ala"), tr("Coda")), self._parte)
        # Superficie mostrata (0 ala, 1 coda) e, per ognuna, la sezione scelta: None = la più vicina allo stallo
        self.parte, self.posti = 0, [None, None]
        riga = QHBoxLayout()
        riga.addWidget(testa)
        self.t_sez = QLabel(objectName="nota")
        self.pos = QSlider(Qt.Horizontal)
        self.pos.setMinimumWidth(110)
        self.pos.setAccessibleName(tr("Posizione della sezione"))
        self.pos.setToolTip(tr("Dal centro alla punta della superficie scelta"))
        self.pos.valueChanged.connect(self._scorri)
        riga.addSpacing(8)
        self.t_modello = QLabel(tr("Trascina per girare, rotella per ingrandire"), objectName="nota")
        self.t_modello.setWordWrap(True)
        riga.addWidget(self.t_modello, 1)
        d.addLayout(riga)
        riga.addStretch(0)
        riga = QHBoxLayout()                                          # riga a parte: con la finestra al minimo non ci stanno tutti
        riga.addWidget(self.parti)
        riga.addWidget(self.pos, 1)
        d.addLayout(riga)
        self.t_sez.setWordWrap(True)
        d.addWidget(self.t_sez)
        self.tunnel, self.sez = Tunnel(), Sezione()
        self.pagine.addWidget(self.tunnel)
        z = QWidget()
        zz = QVBoxLayout(z)
        zz.setContentsMargins(0, 0, 0, 0)
        zz.addWidget(self.sez, 5)
        self.g_cp = Grafico(tr("Pressione lungo la corda"), tr("posizione [% corda]"), "cp", cifre=(0, 2))
        self.g_cp.w.invertY(True)
        zz.addWidget(self.g_cp, 3)
        self.pagine.addWidget(z)
        d.addWidget(self.pagine, 1)
        l.addLayout(d, 1)
        self._pagina(0)

    def _parte(self, i):
        self.parte = i
        self._muovi()

    def _scorri(self, v):
        self.posti[self.parte] = v
        self._muovi()

    def _mostra_parti(self):
        """La scelta tra ala e coda serve solo se il modello ha un piano orizzontale oltre all'ala."""
        self.parti.setVisible(self.pagine.currentIndex() == 1 and self.r is not None and not self.r.m.p.senza_coda)

    def _pagina(self, i):
        self.pagine.setCurrentIndex(i)
        self._mostra_parti()
        for w in (self.pos, self.t_sez):
            w.setVisible(i == 1)
        self.t_modello.setVisible(i == 0)
        self.c_fil.setEnabled(i == 0)
        self.c_vor.setEnabled(i == 0)
        self._muovi()

    # ------------------------------------------------------------ dati
    def mostra(self, r):
        prima, self.r = self.r is None, r
        self.a = None
        self.tunnel.modello(r)
        p = r.m.p
        if p.senza_coda:
            self.parte = 0
            self.b_parte[0].setChecked(True)
        self.b_parte[1].setText(tr("Canard") if p.config == "Canard" else tr("Coda"))
        self._mostra_parti()
        for x in self.righe["fl"]:
            x.setVisible(not p.senza_coda)
        lim = dict(V=(3, int(min(4.5 * r.Vs, 70))), alfa=(-12, 28), beta=(-20, 20), al=(-25, 25), eq=(-30, 30), di=(-30, 30), fl=(-10, 20))
        for k, (c, *_, div) in self.w.items():
            b = QSignalBlocker(c)
            c.setRange(lim[k][0] * div, lim[k][1] * div)
            del b
        if prima:
            self._metti(V=round(r.V_eff), alfa=4, beta=0, al=0, eq=0, di=0, fl=0)
        else:
            self._muovi()

    def _metti(self, **v):
        for k, x in v.items():
            c, _, _, div = self.w[k]
            b = QSignalBlocker(c)
            c.setValue(round(x * div))
            del b
        self._muovi()

    def valori(self):
        return {k: c.value() / div for k, (c, _, _, div) in self.w.items()}

    def _muovi(self, *_):
        for c, val, un, div in self.w.values():
            val.setText(f"{n(c.value() / div, 1 if div > 1 else 0)}{un}")
        if self.r is None:
            return
        r, v, sezione, parte, posto = self.r, self.valori(), self.pagine.currentIndex() == 1, self.parte, self.posti[self.parte]
        if r.m.p.senza_coda:
            v["fl"] = 0.0

        def f(av):
            a = aereo_di(r, av)
            st = a.statico(v["V"], v["alfa"], v["beta"], v["al"], v["eq"], v["di"], v["fl"])
            q = NS(r=r, a=a, st=st)
            if sezione:
                q.parte, q.strisce = parte, sezioni_destre(a)[parte]
                q.posto = int(np.argmax(st.carico[q.strisce])) if posto is None else min(posto, len(q.strisce) - 1)
                q.sez, q.quale = sezione_in_galleria(a, st, q.strisce[q.posto]), nome_parte(a, q.strisce[q.posto])
                q.campo = campo_profilo(q.sez)
            else:
                X, vel, T = filetti(a, st)
                q.fili = X, vel, T, *vortici(a, st, float(X[..., 0].max()))
                q.punte = estremita(a, st)
            return q
        self.calcoli.chiedi(f, self._pronto, True)

    def _pronto(self, q):
        if q.r is not self.r:
            return
        self.a, self.st, st, a = q.a, q.st, q.st, q.a
        z = lambda v, d: n(round(v, d) + 0.0, d)                      # niente «−0»
        grammi = lambda N: f"{z(1000 * N / 9.80665, 0)} g"
        nm = lambda M: tr("{} N·cm", z(100 * M, 1))
        ld = st.CL / st.CD if st.CD > 1e-6 else 0
        self.t.riempi([(tr("Portanza"), grammi(st.L), n(st.CL, 3)), (tr("Resistenza"), grammi(st.R), n(st.CD, 4)), (tr("Efficienza"), "", n(ld)), (tr("Forza laterale"), grammi(st.Y), z(st.CY, 3)),
                       (tr("Beccheggio (+ cabra)"), nm(st.M[1]), z(st.Cm, 3)), (tr("Rollio (+ a destra)"), nm(-st.M[0]), z(st.Cl, 3)), (tr("Imbardata (+ a destra)"), nm(-st.M[2]), z(st.Cn, 3))])
        s = float((a.area * st.distacco)[a.ala].sum() / a.area[a.ala].sum())
        peso = 1000 * a.massa
        self.nota.setText(tr("Il modello pesa {} g: qui la portanza ne regge {}%. Momenti attorno al baricentro.", n(peso, 0), n(100 * 1000 * st.L / 9.80665 / peso, 0)) + (tr("<br><b>Ala stallata</b> per il {}% della superficie.", n(100 * s, 0)) if s > 0.02 else ""))
        if hasattr(q, "punte"):
            v = max((p for p in q.punte if p.nome == "Ala"), key=lambda p: abs(p.G))
            if abs(v.G) > 0.01:
                self.nota.setText(self.nota.text() + tr("<br>Vortici all'estremità dell'ala: circolazione {} m²/s. A {} cm dal centro l'aria fa un giro ogni {} m.", n(abs(v.G), 2), n(28 * v.corda, 0), n(passo_vortice(v, st.V_ms, 0.28 * v.corda), 1)))
        if hasattr(q, "fili"):
            self.tunnel.stato(a, st, *q.fili)
        elif hasattr(q, "campo") and q.parte == self.parte:
            if self.posti[q.parte] is None:
                self.posti[q.parte] = q.posto
            b = QSignalBlocker(self.pos)
            self.pos.setRange(0, len(q.strisce) - 1)
            self.pos.setValue(self.posti[q.parte])
            del b
            z = q.sez
            nome, eta = q.quale
            self.t_sez.setText(tr("{}, {}% · {} · incidenza efficace {}° · Re {}k · cl {} su {}", nome, n(100 * eta, 0), z.nome, n(np.degrees(z.alfa)), n(z.Re / 1000, 0), n(z.cl, 2), n(z.clmax, 2)))
            self.sez.stato(q.campo)
            c = q.campo
            self.g_cp.pulisci()
            k = np.argmin(c.xcp[:])
            co = (c.xcp >= -0.02) & (c.xcp <= 1.0)
            for sel, col, nome in ((np.arange(len(c.xcp)) >= k, SERIE[0], tr("dorso")), (np.arange(len(c.xcp)) < k, SERIE[1], tr("ventre"))):
                self.g_cp.linea(100 * c.xcp[sel & co], np.maximum(c.cp[sel & co], -8), col, nome)
            self.g_cp.spazio()

    def _equilibra(self):
        r, v = self.r, self.valori()
        if r is None:
            return
        self.calcoli.chiedi(lambda: aereo_di(r).equilibrio(v["V"], v["alfa"], 0 if r.m.p.senza_coda else v["fl"])[1], lambda e: self._metti(eq=e, al=0, di=0, beta=0))

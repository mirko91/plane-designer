"""Paesaggio del simulatore: cielo, nuvole, montagne, prato e alberi, dipinti con QPainter e numpy (senza OpenGL)."""
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap, QPolygonF, QRadialGradient

from ..lingua import tr
from ..calcolo.avanzamento import nessuno
from . import pilota
from .tema import CIELO, LIVREA, MODELLO, ORIZZONTE, PRATO, PRATO_SCURO
from .vista3d import FUSOLIERA, OGIVA, VANO

SOLE = np.array([-0.45, -0.52, 0.73])                               # direzione verso il sole: dietro le spalle del pilota
SOLE = SOLE / np.linalg.norm(SOLE)
LUCE_SOLE, LUCE_CIELO, LUCE_PRATO = np.array([1.08, 1.02, 0.92]), np.array([0.92, 1.0, 1.12]), np.array([0.85, 1.0, 0.70])
LATO = 1024                                                         # [m] lato della tessera di terreno, 1 m per punto
STRISCE = min(max((os.cpu_count() or 2) // 2, 1), 3)                  # di più rallenta: si contendono il GIL
SQUADRA = ThreadPoolExecutor(STRISCE, "terreno")
_rgb = lambda c: np.array(QColor(c).getRgb()[:3], np.float32)


def vernicia(M, p):
    """Livrea da modello vero: sopra chiaro con le estremità colorate, sotto scuro a strisce, così in volo si capisce l'assetto.

    Aggiunge a M il colore di ogni faccia e `fuori`: +1 o -1, il verso per cui la normale esce dal guscio.
    """
    sopra, punte, sotto, strisce, fus, capottina, fascia = (_rgb(c) for c in LIVREA)
    F = M.facce
    n, c = np.cross(F[:, 2] - F[:, 0], F[:, 3] - F[:, 1]), F.mean(1)
    M.livrea = np.zeros((len(F), 3), np.float32) + fus
    M.fuori = np.ones(len(F))
    for q in M.parti:
        i = np.arange(q.dove.start, q.dove.stop)
        u = q.apertura
        C = np.where(q.dorso[:, None], np.where((u > 0.74)[:, None], punte, sopra), np.where((((u * 7).astype(int) % 2 == 1) & (u > 0.3))[:, None], strisce, sotto))
        if q.nome.startswith("deriva"):
            C = np.where((u > 0.45)[:, None], punte, sopra)
        M.livrea[i] = C
        # Le normali del dorso guardano tutte dallo stesso lato: basta il verso medio
        su = i[q.dorso]
        centro_su, centro_giu = c[su].mean(0), c[i[~q.dorso]].mean(0)
        verso = np.sign((n[su] @ (centro_su - centro_giu)).sum()) or 1.0
        M.fuori[i] = verso
    i = np.where(M.tipo == FUSOLIERA)[0]
    L = p.fus_lunghezza
    fuori = (n[i, 1] * c[i, 1] + n[i, 2] * (c[i, 2] - np.interp(c[i, 0], *_asse(c[i])))).sum()
    M.fuori[i] = np.sign(fuori) or 1.0
    nz = n[i, 2] * M.fuori[i] / (np.linalg.norm(n[i], axis=1) + 1e-9)
    x = c[i, 0]
    M.vetri = np.zeros(len(F), bool)                                  # la capottina è solo dipinta
    M.vetri[i[(x > 0.62 * p.x_ala) & (x < p.x_ala + 0.12 * p.sezioni[0].corda) & (nz > 0.35)]] = True
    M.livrea[M.vetri] = capottina
    M.livrea[i[(x > 0.72 * L) & (x < 0.80 * L)]] = fascia
    M.livrea[i[x < 0.035 * L]] = fascia
    if M.lame:                                                        # sopra come l'ala, sotto rosse: aperte si vedono anche da dietro
        i = np.arange(M.lame.dove.start, M.lame.dove.stop)
        M.livrea[i] = np.where(M.lame.sotto[:, None], punte, sopra)
        M.livrea[i[M.tipo[i] == VANO]] = _rgb(MODELLO[VANO])
    if M.bocche:                                                      # prese d'aria e ugello: normali già in fuori
        i = np.arange(M.bocche.start, M.bocche.stop)
        M.fuori[i], M.vetri[i] = 1.0, False
        M.livrea[i] = np.where((M.tipo[i] == VANO)[:, None], _rgb(MODELLO[VANO]), fus)
    if M.motore:
        i, e = np.arange(M.motore.dove.start, M.motore.dove.stop), M.motore.elica
        dentro = 1000 * np.array([e.x - e.verso * 0.3 * e.R, 0, e.z])
        M.fuori[i] = np.sign((n[i] * (c[i] - dentro)).sum(1))
        M.livrea[i[M.tipo[i] == OGIVA]] = punte
    return M


def _asse(c):
    """Quota media della fusoliera lungo x."""
    b = np.linspace(c[:, 0].min(), c[:, 0].max() + 1e-6, 14)
    k = np.clip(np.digitize(c[:, 0], b) - 1, 0, 12)
    z = np.array([c[k == j, 2].mean() if (k == j).any() else 0.0 for j in range(13)])
    return (b[1:] + b[:-1]) / 2, z


def _rumore(caso, lato, passi):
    """Rumore morbido e periodico tra 0 e 1, somma di più scale (frattale)."""
    out, peso = np.zeros((lato, lato), np.float32), 0.0
    for p, a in passi:
        k = lato // p
        G = caso.random((k, k)).astype(np.float32)
        t = np.arange(lato) / p
        i, f = t.astype(int), (t % 1).astype(np.float32)
        f = f * f * (3 - 2 * f)
        A = G[i % k] * (1 - f)[:, None] + G[(i + 1) % k] * f[:, None]
        out += a * (A[:, i % k] * (1 - f) + A[:, (i + 1) % k] * f)
        peso += a
    return out / peso


def _pixmap(I):
    I = np.ascontiguousarray(np.clip(I, 0, 255).astype(np.uint8))
    return QPixmap.fromImage(QImage(I.data, I.shape[1], I.shape[0], 4 * I.shape[1], QImage.Format_RGBA8888).copy())


class Scenario:
    def __init__(self, aria):
        self.luogo = aria.luogo
        self.aria = aria
        self.caso = np.random.default_rng(11)
        self.pronto = False
        self._piante()

    def finisci(self):
        """Dopo `_prato`, che è il pezzo lungo e gira in secondo piano: le immagini di Qt si fanno solo nel thread dell'interfaccia."""
        aria = self.aria
        self._nuvole()
        self.dettaglio = (_rumore(self.caso, 256, ((4, 1), (2, 1), (16, 0.7))) - 0.5) * 0.55
        # Il pendio è una fila di piani inclinati: ogni raggio si interseca con tutti
        x = np.linspace(-100, 0, 13) if self.luogo == "Pendio" else np.array([])
        nodi = np.concatenate([[-1e5], x, [1e5]])
        z = aria.quota(nodi, 0 * nodi)
        self.piani = [(a, b, c, (d - c) / (b - a)) for a, b, c, d in zip(*(q.tolist() for q in (nodi, nodi[1:], z, z[1:])))]
        self.nodi = np.stack([x, aria.quota(x, 0 * x)], 1)            # gli spigoli del pendio: gli unici che possono nascondere qualcosa
        self.pronto = True

    # ------------------------------------------------------------ ciò che il pendio nasconde
    def coperto(self, C, P):
        """Per ogni punto P (n, 3): di quanti metri sta sotto la linea di vista radente al pendio (positivo = nascosto) e lo spigolo che lo copre."""
        P = np.atleast_2d(P)
        if not len(self.nodi):
            return np.full(len(P), -np.inf), np.zeros(len(P), int)
        dn, dp = self.nodi[:, 0] - C[0], P[:, [0]] - C[0]
        in_mezzo = (dn * dp > 0) & (abs(dn) < abs(dp))
        with np.errstate(divide="ignore", invalid="ignore"):
            z = np.where(in_mezzo, C[2] + (self.nodi[:, 1] - C[2]) / dn * dp, -np.inf)
        k = z.argmax(1)
        return z[np.arange(len(P)), k] - P[:, 2], k

    def ciglio(self, C, P, raggio):
        """Spigolo del pendio (x, z rispetto a C) che copre in parte un oggetto con centro P: None se si vede tutto, False se è nascosto tutto."""
        q, k = self.coperto(C, P)
        if q[0] < -2 * raggio:                                        # la linea di vista è inclinata: un po' di margine
            return None
        return False if q[0] > 2 * raggio else (float(self.nodi[k[0], 0] - C[0]), float(self.nodi[k[0], 1] - C[2]))

    @staticmethod
    def sopra(ciglio, W, H, B, f):
        """Parte dello schermo sopra lo spigolo `ciglio`, come contorno a cui limitare il disegno."""
        dx, dz = ciglio
        n = B @ (np.array([-dz, 0.0, dx]) * np.sign(dx))              # semispazio visibile, negli assi di chi guarda
        Q = np.array([[0, 0], [W, 0], [W, H], [0, H]], float)
        s = n[0] * (Q[:, 0] - W / 2) - n[1] * (Q[:, 1] - H / 2) + n[2] * f
        out = []
        for i in range(4):
            j = (i + 1) % 4
            if s[i] >= 0:
                out.append(QPointF(*Q[i]))
            if (s[i] >= 0) != (s[j] >= 0):
                out.append(QPointF(*(Q[i] + (Q[j] - Q[i]) * s[i] / (s[i] - s[j]))))
        libero = QPainterPath()
        if out:
            libero.addPolygon(QPolygonF(out))
            libero.closeSubpath()
        return libero

    # ------------------------------------------------------------ preparazione
    def _piante(self):
        """Boschetti e alberi sparsi, lontani dalla pista e dal ciglio."""
        c = self.caso
        P = [c.uniform(-460, 460, (90, 2))]
        for _ in range(11):
            P.append(c.uniform(-440, 440, 2) + c.normal(0, 26, (24, 2)))
        P = np.concatenate(P)
        via = (np.hypot(P[:, 0], P[:, 1]) < 75) | (np.abs(P[:, 0] - 12) < 34) & (np.abs(P[:, 1]) < 190)
        if self.luogo == "Pendio":
            via |= (P[:, 0] > -115) & (P[:, 0] < 90)
        P = P[~via]
        self.alberi = np.column_stack([P, self.aria.quota(P[:, 0], P[:, 1]) + 0 * P[:, 0], c.uniform(5, 13, len(P)), c.integers(0, 6, len(P))])
        self.figure, self.velate = [self._albero(k) for k in range(6)], {}
        pilota.viste()
        self.pose = {}

    def _pilota(self, guarda, d, h, velo):
        """Il pilota visto da chi sta in direzione `d` (dal pilota), alto h punti; ricordato finché cambia poco."""
        verso = float(np.arctan2(d[1], d[0]))
        s, lato = pilota.scegli(guarda, verso)
        spicchio = round(verso / (2 * np.pi) * 36) % 36               # il sole gira intorno a chi guarda: basta ogni 10°
        k = next((i for i, m in enumerate((184, 92, 46)) if h > m), 3)
        chiave = s, lato, spicchio, k, velo
        if chiave not in self.pose:
            a = spicchio * np.pi / 18
            sole = np.array([-np.sin(a) * SOLE[0] + np.cos(a) * SOLE[1], SOLE[2], np.cos(a) * SOLE[0] + np.sin(a) * SOLE[1]])
            I = pilota.colora(s, lato, sole, LUCE_SOLE, LUCE_CIELO, LUCE_PRATO)
            I[..., :3] = I[..., :3] * (1 - velo / 10) + _rgb(ORIZZONTE) * (velo / 10)
            q = QImage(I.tobytes(), I.shape[1], I.shape[0], 4 * I.shape[1], QImage.Format_RGBA8888).convertToFormat(QImage.Format_ARGB32_Premultiplied)
            if len(self.pose) > 200:
                self.pose.clear()
            self.pose[chiave] = QPixmap.fromImage(q.scaledToHeight(368 >> k, Qt.SmoothTransformation) if k else q)
        return self.pose[chiave]

    def _ombra_pilota(self, g, proietta):
        """Ombra a terra: gambe, busto e testa stesi sul prato dalla parte opposta al sole."""
        via, lungo = -SOLE[:2] / SOLE[2], np.linspace(0, 1.72, 12)
        largo = np.interp(lungo, [0, 0.5, 0.95, 1.1, 1.38, 1.47, 1.53, 1.62, 1.72], [0.17, 0.16, 0.16, 0.24, 0.20, 0.07, 0.08, 0.09, 0.02])
        fianco = np.array([-via[1], via[0]]) / np.hypot(*via)
        g.setPen(Qt.NoPen)
        for k in (1.35, 1.1, 0.85):                                   # tre strati: il bordo sfuma
            c = lungo[:, None] * via
            P = np.concatenate([c + (k * largo)[:, None] * fianco, (c - (k * largo)[:, None] * fianco)[::-1]])
            x, y, w = proietta(np.column_stack([P, self.aria.quota(P[:, 0], P[:, 1]) + 0 * P[:, 0]]))
            if w.min() > 0.3:
                g.setBrush(QColor(18, 30, 14, 42))
                g.drawPolygon(QPolygonF([QPointF(*q) for q in zip(x, y)]))

    def _albero(self, k):
        """Chioma fatta di tante macchie: scure sotto, chiare verso il sole."""
        c, q = self.caso, QPixmap(192, 256)
        q.fill(Qt.transparent)
        g = QPainter(q)
        g.setRenderHint(QPainter.Antialiasing)
        g.setPen(Qt.NoPen)
        g.setBrush(QColor("#4d3c2c"))
        g.drawRect(QRectF(90, 200, 12, 54))
        base = np.array([[52, 82, 44], [62, 96, 48], [74, 104, 52], [36, 66, 48], [40, 74, 50], [46, 78, 46]][k], float)
        N = 340
        if k < 3:                                                     # latifoglia: chioma tonda a lobi
            lobi = np.column_stack([c.uniform(46, 146, 9), c.uniform(48, 160, 9), c.uniform(26, 46, 9)])
            i = c.integers(0, 9, N)
            a, r = c.uniform(0, 2 * np.pi, N), np.sqrt(c.random(N))
            x, y, s = lobi[i, 0] + lobi[i, 2] * r * np.cos(a), lobi[i, 1] + lobi[i, 2] * r * np.sin(a), c.uniform(5, 14, N)
        else:                                                         # conifera: cono a palchi
            h = np.sort(c.random(N)) ** 0.8
            largo = 8 + 66 * h * (0.72 + 0.28 * ((h * 8) % 1))
            x, y, s = 96 + largo * c.uniform(-1, 1, N), 12 + 208 * h, c.uniform(4, 9, N)
        chiaro = 0.62 + 0.55 * np.clip(0.5 - 0.35 * (x - 96) / 60 - 0.45 * (y - 115) / 100, 0, 1)
        for i in np.argsort(chiaro + c.uniform(-0.12, 0.12, N)):
            g.setBrush(QColor(*np.clip(base * (chiaro[i] + c.uniform(-0.07, 0.07)) * [1.08, 1.05, 0.9], 0, 255).astype(int).tolist()))
            g.drawEllipse(QPointF(x[i], y[i]), s[i], s[i] * 0.8)
        g.end()
        return [q] + [q.scaled(192 // d, 256 // d, Qt.KeepAspectRatio, Qt.SmoothTransformation) for d in (2, 4, 8)]

    def _prato(self, avanza=nessuno):
        """Tessera del terreno vista dall'alto: erba, campi, strada, pista falciata e ombre degli alberi."""
        c, L = self.caso, LATO
        A, B = _rgb(PRATO), _rgb(PRATO_SCURO)
        n1 = _rumore(c, L, ((256, 1), (128, 1), (32, 0.7), (8, 0.6), (2, 0.5)))
        avanza(0.35, tr("Preparo il paesaggio"))
        T = B + (A - B) * np.clip((n1[..., None] - 0.28) / 0.45, 0, 1)
        x, y = np.meshgrid(*[np.arange(L, dtype=np.float32) - L / 2] * 2, indexing="ij")     # T[x, y]
        storto = 26 * (_rumore(c, L, ((128, 1),)) - 0.5)
        # Campi coltivati oltre i 190 m, ognuno con il suo colore e i suoi solchi
        tinte = np.array([[186, 170, 98], [142, 120, 82], [112, 142, 70], [166, 160, 84], [96, 124, 62], [150, 146, 92]], np.float32)
        ix, iy = np.floor((x + storto) / 128).astype(np.int32), np.floor((y + storto.T) / 170).astype(np.int32)
        quale = (ix * 7 + iy * 13) % 11
        campo = (np.maximum(abs(x), abs(y)) > 185) & (quale < 6)
        solchi = 1 + 0.05 * np.sin((x if L else y) * 1.6 + (quale % 2).astype(np.float32) * y * 1.2)
        F = tinte[quale % 6] * solchi[..., None] * (0.86 + 0.28 * n1[..., None])
        bordo = np.minimum(((x + storto) % 128), 128 - ((x + storto) % 128))
        T = np.where((campo & (bordo > 3))[..., None], F, T)
        avanza(0.55, tr("Preparo il paesaggio"))
        # Strada bianca
        d = np.abs(x - 95 - 18 * np.sin(y * 2 * np.pi / 512))
        if self.luogo != "Pendio":
            T += (np.array([188, 176, 152], np.float32) - T) * np.clip(2.6 - d, 0, 1)[..., None] * 0.85
            pista = np.clip(np.minimum(7 - np.abs(x - 12), 120 - np.abs(y)), 0, 1)
            righe = np.where((y // 6) % 2 == 0, np.float32(1.07), np.float32(0.97))
            T = T * (1 - pista[..., None]) + (np.array([136, 166, 92], np.float32) * righe[..., None] * (0.92 + 0.16 * n1[..., None])) * pista[..., None]
        # Ombre sotto gli alberi, allungate dalla parte opposta al sole
        o = np.ones((L, L), np.float32)
        for ax, ay, _, h, _ in self.alberi:
            sx, sy = -SOLE[:2] / SOLE[2] * h * 0.42
            i0, j0, r = int(ax + sx + L / 2), int(ay + sy + L / 2), int(h * 0.6) + 2
            if r < i0 < L - r and r < j0 < L - r:
                gx, gy = np.meshgrid(np.arange(-r, r + 1), np.arange(-r, r + 1), indexing="ij")
                k = np.clip(1.25 - np.hypot(gx, gy) / (h * 0.42), 0, 1)
                o[i0 - r:i0 + r + 1, j0 - r:j0 + r + 1] *= 1 - 0.45 * k
        T *= o[..., None]
        avanza(0.75, tr("Preparo il paesaggio"))
        self.tessera = np.empty((6, L, L, 3), np.uint8)
        for k in range(6):
            m = 2**k
            q = np.rint(np.clip(T.reshape(L // m, m, L // m, m, 3).mean((1, 3)) if k else T, 0, 255)).astype(np.uint8)
            self.tessera[k] = np.repeat(np.repeat(q, m, 0), m, 1)
        # Un numero solo per punto (RGBA in 4 byte): si legge molto più in fretta di tre
        self.tessera = np.dstack([self.tessera.reshape(-1, L, 3), np.full((6 * L, L, 1), 255, np.uint8)]).reshape(-1, 4).copy().view(np.uint32).ravel()

    def _nuvole(self):
        """Cumuli di bel tempo: base piatta e grigia, cima bianca."""
        c, self.nuvole = self.caso, []
        for k in range(5):
            H, W = 128, 256                                          # misure della forma; i punti sono il doppio, perché con lo zoom si guardano da vicino
            n = _rumore(c, 512, ((128, 1), (64, 0.8), (32, 0.55), (16, 0.35), (8, 0.2), (4, 0.1)))[:2 * H]
            y, x = np.mgrid[0:2 * H, 0:2 * W] / 2
            forma = 1 - ((x - W / 2) / (W * 0.44)) ** 2 - np.where(y < 88, ((y - 88) / 74) ** 2, ((y - 88) / 26) ** 2)
            a = np.clip((n - 0.62 + 0.55 * forma) * 3.6, 0, 1) * np.clip(forma * 4 + 0.6, 0, 1)
            luce = np.clip(1.04 - 0.30 * np.clip((y - 40) / 70, 0, 1) + 0.35 * (n - 0.5), 0.6, 1)
            I = np.dstack([255 * luce, 255 * np.minimum(luce * 1.01, 1), 255 * np.minimum(luce * 1.03, 1), 235 * a])
            self.nuvole.append(_pixmap(I))
        self.posti = np.column_stack([np.linspace(0, 2 * np.pi, 20)[:-1] + c.uniform(-0.1, 0.1, 19), c.uniform(0.07, 0.62, 19), c.uniform(0.16, 0.36, 19), c.integers(0, 5, 19)])
        t = np.linspace(0, 2 * np.pi, 361)
        onde = lambda ff, seme: sum(np.sin(f * t + q) / f**0.75 for f, q in zip(ff, np.random.default_rng(seme).uniform(0, 6, len(ff))))
        a, b = onde((3, 5, 8, 13, 21, 34, 55), 2), onde((4, 7, 11, 18, 40), 5)
        self.monti = [(t, 0.055 + 0.030 * a, "#9db4c9"), (t, 0.022 + 0.011 * b, "#86a08f")]

    # ------------------------------------------------------------ disegno
    def cielo(self, g, W, H, B, f, t, vento):
        av = B[2]
        y0 = H / 2 + f * np.tan(np.arcsin(np.clip(av[2], -0.999, 0.999)))
        gr = QLinearGradient(0, y0 - max(0.9 * f, 0.9 * H), 0, y0)
        gr.setColorAt(0, QColor(CIELO))
        gr.setColorAt(0.65, QColor("#94bde2"))
        gr.setColorAt(1, QColor(ORIZZONTE))
        sopra = QRectF(0, 0, W, np.clip(y0 + 0.06 * f, 0, H))         # più in basso copre tutto il terreno
        g.fillRect(sopra, gr)

        def dove(d):
            q = B @ d
            return (W / 2 + f * q[0] / q[2], H / 2 - f * q[1] / q[2]) if q[2] > 0.05 else None
        s = dove(SOLE)
        if s:
            r = 0.9 * f
            q = QRadialGradient(QPointF(*s), r)
            for a, c in ((0, QColor(255, 252, 235, 255)), (0.03, QColor(255, 250, 228, 235)), (0.06, QColor(255, 246, 214, 120)), (0.35, QColor(255, 244, 214, 45)), (1, QColor(255, 244, 214, 0))):
                q.setColorAt(a, c)
            g.fillRect(QRectF(s[0] - r, s[1] - r, 2 * r, 2 * r) & sopra, q)
        g.setRenderHint(QPainter.SmoothPixmapTransform)              # senza, ingrandendo le nuvole diventano quadrettoni
        for az, el, gr, k in self.posti:
            az = az + 0.0012 * vento * t
            s = dove(np.array([np.cos(az) * np.cos(el), np.sin(az) * np.cos(el), np.sin(el)]))
            w = 1.5 * gr * f * (0.45 + el)
            if s and -w < s[0] < W + w and -w < s[1] < H + w:
                g.drawPixmap(QRectF(s[0] - w, s[1] - w / 2, 2 * w, w), self.nuvole[int(k)], QRectF(self.nuvole[int(k)].rect()))
        # Montagne: il profilo è una funzione della sola direzione
        g.setPen(Qt.NoPen)
        for a, h, colore in self.monti:
            D = np.stack([np.cos(a), np.sin(a), np.maximum(h, 0.004)], 1) @ B.T
            ok = D[:, 2] > 0.05
            x, y = W / 2 + f * D[:, 0] / np.maximum(D[:, 2], 0.05), H / 2 - f * D[:, 1] / np.maximum(D[:, 2], 0.05)
            i = np.where(ok & (x > -0.5 * W) & (x < 1.5 * W))[0]
            if len(i) > 1:
                i = i[np.argsort(x[i])]
                P = [QPointF(x[i[0]], y0 + 3)] + [QPointF(*q) for q in zip(x[i], y[i])] + [QPointF(x[i[-1]], y0 + 3)]
                q = QLinearGradient(0, y0 - 0.1 * f, 0, y0)
                q.setColorAt(0, QColor(colore))
                q.setColorAt(1, QColor(ORIZZONTE))
                g.setBrush(q)
                g.drawPolygon(QPolygonF(P))

    def terreno(self, W, H, C, B, f):
        """Un raggio ogni pochi punti: dove tocca terra si legge il colore del prato, più sfocato in lontananza.

        Il conto è diviso in strisce affidate ad altri thread (numpy lascia libero il GIL): intanto si dipinge il cielo.
        Restituisce la funzione che aspetta le strisce e disegna.
        Tutto in singola precisione: gli scalari sono numeri di Python perché quelli di numpy porterebbero i conti in doppia."""
        C, f = [float(c) for c in C], float(f)
        k = max(int(np.ceil(np.sqrt(W * H / 105000))), 1)
        nx, ny = W // k + 1, H // k + 1
        # Sopra l'orizzonte non c'è terreno: si parte dalla prima riga utile
        orizzonte = H / 2 + f * np.tan(np.arcsin(np.clip(B[2, 2], -0.999, 0.999)))
        j0 = 0 if self.luogo == "Pendio" else int(np.clip(orizzonte / k, 0, ny))
        if j0 >= ny:
            return lambda g: None
        u = ((np.arange(nx) + 0.5) * k - W / 2) / f
        v = (H / 2 - (np.arange(j0, ny) + 0.5) * k) / f
        strisce = [SQUADRA.submit(self._striscia, u, q, C, B, f, k) for q in np.array_split(v, STRISCE) if len(q)]

        def disegna(g):
            J = np.ascontiguousarray(np.concatenate([q.result() for q in strisce]))
            q = QImage(J.data, nx, ny - j0, 4 * nx, QImage.Format_RGBA8888)
            g.setRenderHint(QPainter.SmoothPixmapTransform)
            g.drawImage(QRectF(0, j0 * k, nx * k, (ny - j0) * k), q)
        return disegna

    def _striscia(self, u, v, C, B, f, k):
        """Colori RGBA di alcune righe del terreno; trasparente dove il raggio non lo tocca."""
        F, M = np.float32, LATO - 1
        u, v = u.astype(F)[None], v.astype(F)[:, None]
        forma = (v.size, u.size)
        Dx, Dy, Dz = ((u * F(B[0, j]) + (v * F(B[1, j]) + F(B[2, j]))).ravel() for j in range(3))
        # Vale il primo piano che il raggio incontra nel suo tratto
        d, pend = np.full(Dx.size, np.inf, F), None

        def incontra(piani, Dx, Dz, d, pend):
            for a, b, z, m in piani:
                den = Dz - m * Dx if m else Dz
                s = (z + m * (C[0] - a) - C[2]) / den
                x = C[0] + s * Dx
                ok = (den < -1e-5) & (s > 0) & (s < d) & (x >= a - 0.01) & (x <= b + 0.01)
                np.copyto(d, s, where=ok)
                if pend is not None:
                    np.copyto(pend, F(m), where=ok)
        with np.errstate(divide="ignore", invalid="ignore"):
            incontra([q for q in self.piani if not q[3]], Dx, Dz, d, None)
            ripidi = [q for q in self.piani if q[3]]
            if ripidi:                                               # solo i raggi che attraversano la fascia del pendio, larga e alta quanto i suoi piani
                pend = np.zeros(Dx.size, F)
                quote = [q[2] for q in ripidi] + [ripidi[-1][2] + ripidi[-1][3] * (ripidi[-1][1] - ripidi[-1][0])]
                x0, x1 = (ripidi[0][0] - C[0]) / Dx, (ripidi[-1][1] - C[0]) / Dx
                z0, z1 = (min(quote) - C[2]) / Dz, (max(quote) - C[2]) / Dz
                entra = np.maximum(np.minimum(x0, x1), np.minimum(z0, z1))
                q = np.flatnonzero(~(entra > np.minimum(np.maximum(x0, x1), np.maximum(z0, z1)) * 1.001 + 0.1) & (entra < d + 1))
                if len(q):
                    dq, pq = d[q], pend[q]
                    incontra(ripidi, Dx[q], Dz[q], dq, pq)
                    d[q], pend[q] = dq, pq
        i = np.flatnonzero(d < 6000)
        J = np.zeros((Dx.size, 4), np.uint8)
        if not len(i):
            return J.reshape(*forma, 4)
        if tutti := len(i) == len(d):                                # caso comune: niente cielo in queste righe
            i = slice(None)
        d = d[i]
        x, y = C[0] + d * Dx[i], C[1] + d * Dy[i]
        alto = max(C[2] - float(self.aria.quota(C[0], C[1])), 0.5)
        passo = d * (k / f * 0.8) * np.sqrt(np.maximum(d / alto, 1))
        lv = np.minimum(np.log2(np.maximum(passo, 0.5)) + 0.5, 5).astype(np.int32)
        dove = lambda X, Y: (X & M) * LATO + (Y & M)
        X, Y = (np.floor(q).astype(np.int32) + LATO // 2 for q in (x, y))
        leggi = lambda k: self.tessera.take(k).view(np.uint8).reshape(-1, 4).astype(F)
        I = leggi(lv * (LATO * LATO) + dove(X, Y))
        # Da vicino un punto della tessera copre molti punti dello schermo: si sfuma tra i quattro attorno
        q = np.flatnonzero(passo < 0.7)
        if len(q):
            xs, ys = x[q] + F(LATO / 2 - 0.5), y[q] + F(LATO / 2 - 0.5)
            X, Y = np.floor(xs), np.floor(ys)
            fx, fy = (xs - X)[:, None], (ys - Y)[:, None]
            X, Y = X.astype(np.int32), Y.astype(np.int32)
            P, Q = leggi(dove(X, Y)), leggi(dove(X + 1, Y))
            P += (leggi(dove(X, Y + 1)) - P) * fy
            Q += (leggi(dove(X + 1, Y + 1)) - Q) * fy
            I[q] = P + (Q - P) * fx
        # Da vicino i fili d'erba, che oltre qualche decina di metri si confondono
        luce = np.ones(len(d), F)
        for scala, svanisce in ((14, 5), (2.3, 1)):
            q = np.flatnonzero(passo * svanisce < 1.1)
            if len(q):
                n = self.dettaglio.take(((x[q] * scala).astype(np.int32) & 255) * 256 + ((y[q] * scala).astype(np.int32) & 255))
                luce[q] += n * np.minimum(1.1 - passo[q] * svanisce, 1)
        if pend is not None:
            p = pend[i]
            luce *= np.clip((1 - p * float(SOLE[0] / SOLE[2])) / np.sqrt(1 + p * p), 0.4, 1.15)
        velo = 1 - np.exp(d * (-1 / 1100))
        luce *= 1 - velo
        I *= luce[:, None]
        I += velo[:, None] * np.append(_rgb(ORIZZONTE), F(0))
        np.clip(I, 0, 255, out=I)
        I[:, 3] = 255
        if tutti:
            J = I.astype(np.uint8)
        else:
            J[i] = I.astype(np.uint8)
        return J.reshape(*forma, 4)

    def _velata(self, k, misura, velo):
        """L'albero k schiarito dall'aria come il terreno alla stessa distanza (velo in decimi). Opaco: con la trasparenza si vedeva il prato attraverso."""
        q = self.figure[k][misura]
        if velo < 1:
            return q
        if (k, misura, velo) not in self.velate:
            q = QPixmap(q)
            g, c = QPainter(q), QColor(ORIZZONTE)
            c.setAlphaF(velo / 10)
            g.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            g.fillRect(q.rect(), c)
            g.end()
            self.velate[k, misura, velo] = q
        return self.velate[k, misura, velo]

    @staticmethod
    def _sagoma(g, q, x, y, h, largo, libero):
        """Una figura in piedi alta h punti, con la base in (x, y); `libero` è la parte di schermo che il pendio non copre, None se non la tocca."""
        if libero is not None:
            g.save()
            g.setClipPath(libero)
        g.drawPixmap(QRectF(x - largo * h / 2, y - h, largo * h, h), q, QRectF(q.rect()))
        if libero is not None:
            g.restore()

    def oggetti(self, g, W, H, C, B, proietta, f, da=0.0, a=np.inf, guarda=(0.0, 0.4)):
        """Alberi e pilota a distanza tra `da` e `a` lungo la vista: quelli davanti al modello si dipingono dopo di lui. `guarda`: direzione e altezza dello sguardo del pilota [rad]."""
        T = self.alberi
        x, y, w = proietta(T[:, :3])
        h = T[:, 3] * f / np.maximum(w, 1e-3)
        ok = (w > 3) & (x > -h) & (x < W + h) & (h > 2) & (y > -h) & (y - h < H) & (h < 4 * H) & (w >= da) & (w < a)
        nascosto, spigolo = self.coperto(C, T[:, :3])
        ok &= nascosto < 1.3 * T[:, 3]
        liberi = {}

        def libero(q, k):
            """Parte di schermo sopra lo spigolo k; serve solo a chi ha la base coperta."""
            if q < -1:
                return None
            if k not in liberi:
                liberi[k] = self.sopra((float(self.nodi[k, 0] - C[0]), float(self.nodi[k, 1] - C[2])), W, H, B, f)
            return liberi[k]
        for i in np.where(ok)[0][np.argsort(-w[ok])]:
            q = self._velata(int(T[i, 4]), 0 if h[i] > 130 else 1 if h[i] > 64 else 2 if h[i] > 32 else 3, min(round(10 * (1 - np.exp(-w[i] / 1100))), 6))
            self._sagoma(g, q, x[i], y[i], h[i], 0.75, libero(nascosto[i], int(spigolo[i])))
        x, y, w = proietta(np.array([0.0, 0.0, 0.0]))
        h = pilota.ALTO * f / max(float(w), 1e-3)
        if da <= w < a and w > 1.5 and -h < x < W + h and h > 2:
            q, k = self.coperto(C, np.zeros(3))
            if q[0] < 2.3:
                sopra = libero(q[0], int(k[0]))
                if sopra is None and h > 12:
                    self._ombra_pilota(g, proietta)
                lisce = g.renderHints() & QPainter.SmoothPixmapTransform
                g.setRenderHint(QPainter.SmoothPixmapTransform)
                self._sagoma(g, self._pilota(guarda, C, h * g.device().devicePixelRatioF(), min(round(10 * (1 - np.exp(-float(w) / 1100))), 6)), x, y, h, 2 * pilota.MEZZO / pilota.ALTO, sopra)
                g.setRenderHint(QPainter.SmoothPixmapTransform, bool(lisce))

"""Tavola del modello: pianta quotata, fianco, fronte e vista libera (senza OpenGL)."""
from types import SimpleNamespace as NS

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from ..lingua import minuscola, tr
from ..calcolo.mobili import lama
from ..calcolo.esporta import anelli_fusoliera, maglia_elica, maglia_jet, maglie_modello
from ..calcolo.prestazioni import Risultati, distanza_coda
from .tema import MODELLO, RAGGIO, TAVOLA, TAGLIO

ALA, CODA, FUSOLIERA, ALA_MOBILE, FLAP, CODA_MOBILE, OGIVA, PALE, FRENO, VANO = range(10)       # posizioni in MODELLO


def tavola(g, r):
    """Fondo blu con gli angoli arrotondati; quello che segue resta dentro la sagoma."""
    q = QPainterPath()
    q.addRoundedRect(QRectF(r), RAGGIO, RAGGIO)
    g.setClipPath(q)
    g.fillRect(r, QColor(TAVOLA))


ANGOLI = {"Pianta": (0, 90), "Fianco": (90, 0), "Fronte": (0, 0), "Libera": (-35, 28)}


def maglia(r, rada=False, pale=True, media=False):
    """Facce del modello [mm] con tono, tagli delle parti mobili e lato di uscita dalla fusoliera; `parti` dice dove sta ogni superficie.

    Con il motore ci sono anche ogiva ed elica (`motore`); pale=False toglie le pale, per chi le disegna mentre girano.
    media=True: un terzo delle facce, per il modello in primo piano mentre vola."""
    F, K, T, D, legenda, parti = [], [], [], [], {}, []
    n0 = 0
    for q in maglie_modello(r, 6 if rada else 12 if media else 36, 7 if rada else 10 if media else 14, rada or media):
        ala = q.nome.startswith("ala")
        tono = np.full(len(q.facce), ALA if ala else CODA)
        for c in dict.fromkeys(q.mobile):
            if c:
                k = FLAP if c == "flap" else ALA_MOBILE if ala else CODA_MOBILE
                legenda[c if ala else "timoni"] = k
                tono[q.mobile == c] = k
        parti.append(NS(nome=q.nome, dove=slice(n0, n0 + len(q.facce)), corda=q.corda, dorso=q.dorso, apertura=q.apertura, mobile=q.mobile))
        n0 += len(q.facce)
        F.append(q.facce)
        K.append(tono)
        T.append(q.tagli)
        D.append(np.tile([0, *q.lato], (len(q.facce), 1)))
    A = np.array(anelli_fusoliera(r.m.p, 16, 14) if rada else anelli_fusoliera(r.m.p, 24, 20) if media else anelli_fusoliera(r.m.p))
    B = np.roll(A, -1, axis=1)
    F.append(np.stack([A[:-1], B[:-1], B[1:], A[1:]], 2).reshape(-1, 4, 3))
    K.append(np.full(len(F[-1]), FUSOLIERA))
    T.append(np.zeros((len(F[-1]), 4), bool))
    D.append(np.zeros((len(F[-1]), 3)))
    lati = {1 if q.nome == "ala destra" else -1: d[0] for q, d in zip(parti, D) if q.nome in ("ala destra", "ala sinistra")}
    lame = _lame(r, sum(len(f) for f in F), rada or media, lati)
    if lame:
        legenda["aerofreni"] = FRENO
        for X, Y in zip((F, K, T, D), (lame.facce, lame.tipo, lame.tagli, lame.lato)):
            X.append(Y)
    e, motore = maglia_elica(r.m.p, r.m.rho, rada), None
    if e:
        n0 = sum(len(f) for f in F)
        for f, tono in ((e.piastra, FUSOLIERA), (e.ogiva, OGIVA)) + (((e.pale, PALE),) if pale else ()):
            F.append(f)
            K.append(np.full(len(f), tono))
            T.append(np.zeros((len(f), 4), bool))
            D.append(np.tile([e.elica.verso, 0.0, 0.0], (len(f), 1)))
        motore = NS(dove=slice(n0, n0 + len(e.piastra) + len(e.ogiva)), elica=e.elica)
    j, bocche = maglia_jet(r.m.p, rada or media), None
    if j:                                                             # prese d'aria e ugello dei jet
        n0 = sum(len(f) for f in F)
        for f, tono, lato in ((j.pelle, FUSOLIERA, j.lato_pelle), (j.buio, VANO, j.lato_buio)):
            F.append(f)
            K.append(np.full(len(f), tono))
            T.append(np.zeros((len(f), 4), bool))
            D.append(lato)
        bocche = slice(n0, n0 + len(j.pelle) + len(j.buio))
    return NS(facce=np.concatenate(F), tipo=np.concatenate(K), tagli=np.concatenate(T), lato=np.concatenate(D), legenda=legenda, parti=parti, motore=motore, lame=lame, bocche=bocche)


def _lame(r, n0, rada, lati):
    """Aerofreni delle due semiali: incavo scuro nel dorso (fermo) e lama sopra, una faccia per lato, chiusa. None se non ci sono.

    Le facce partono da n0 nella maglia; `lati`: lato di uscita dalla fusoliera di ogni semiala, come in `maglia`; `d` e `n` servono a girarla: distanza di ogni vertice dietro la cerniera [mm] e normale del dorso."""
    n, k = (4, 1) if rada else (12, 3)
    if not (q := lama(r, n, k)):
        return None
    fondo = lama(r, n, k, 0.15)[0]
    i, j = (v.ravel() for v in np.meshgrid(np.arange(n), np.arange(k), indexing="ij"))
    I, J = np.stack([i, i, i + 1, i + 1], 1), np.stack([j, j + 1, j + 1, j], 1)      # normale verso l'alto a destra
    F, tipo, T, D, L, N, mossa, sotto = [], [], [], [], [], [], [], []
    for lato in (1, -1):
        for P, tono, giu in ((fondo, VANO, False), (q[0], FRENO, False), (q[0], FRENO, True)):
            v = np.array([0, 1, 2, 3] if giu == (lato < 0) else [3, 2, 1, 0])      # l'altro lato e il sotto girano al contrario
            a, b = I[:, v], J[:, v]
            F.append(P[a, b] * [1, lato, 1])
            L.append(q[1][b])
            N.append(q[2][a] * [1, lato, 1])
            bordo = (a == 0) & (np.roll(a, -1, 1) == 0) | (a == n) & (np.roll(a, -1, 1) == n) | (b == 0) & (np.roll(b, -1, 1) == 0) | (b == k) & (np.roll(b, -1, 1) == k)
            T.append(bordo & (tono != VANO))
            tipo.append(np.full(len(a), tono))
            D.append(np.tile(lati[lato], (len(a), 1)))
            mossa.append(np.full(len(a), tono != VANO))
            sotto.append(np.full(len(a), giu))
    F, mossa = np.concatenate(F), np.concatenate(mossa)
    return NS(facce=F, tipo=np.concatenate(tipo), tagli=np.concatenate(T), lato=np.concatenate(D), dove=slice(n0, n0 + len(F)), sotto=np.concatenate(sotto),
              mosse=n0 + np.flatnonzero(mossa), d=np.concatenate(L)[mossa], n=np.concatenate(N)[mossa])


def strisce(a, nome):
    """Strisce dell'Aereo che appartengono a una parte della maglia («ala destra», «stabilizzatore sinistro», «deriva»…)."""
    ids = np.asarray(a.m.s_ala if nome.startswith("ala ") else next(k for f, k in zip(a.m.t.sup, a.i_coda) if nome.startswith(f.nome.lower())))
    y = a.pos[ids, 1] * (1 if nome.endswith(("destra", "destro")) else -1 if nome.endswith(("sinistra", "sinistro")) else 0)
    return ids[y >= 0]


def con_freni(defl, freni):
    """Deflessioni [rad] delle strisce e, in fondo, quella degli aerofreni: in su, quindi negativa."""
    return np.append(np.asarray(defl, float), -freni)


def muovi(M, a, defl, freni=0.0):
    """Facce [mm] con le parti mobili girate attorno alla cerniera; `a` è l'Aereo, `defl` la deflessione di ogni striscia [rad], `freni` quanto si alzano gli aerofreni [rad]."""
    defl = con_freni(defl, freni)
    if not hasattr(M, "giro"):
        M.giro = []
        for q in M.parti:
            k = np.where(q.mobile != "")[0] + q.dove.start
            if len(k) and q.nome:
                C = M.facce[k].mean(1)
                S = strisce(a, q.nome)                                # solo le sue: ala e piano di coda possono stare alla stessa quota
                i = S[np.argmin(((C[:, None, 1:] - 1000 * a.pos[None, S, 1:]) ** 2).sum(2), axis=1)]
                tutta = a.cern[i] == 0                                # stabilizzatore tutto mobile: perno al 25%
                xc = 1000 * (a.pos[i, 0] + np.where(tutta, 0, a.cern[i] - 0.25) * a.corda[i])
                d = M.facce[k][..., 0] - xc[:, None]
                if q.nome.startswith("ala "):                         # sull'ala la cerniera è una retta sola: vale per ogni vertice, non a strisce
                    d = M.facce[k][..., 0] - a.p.x_ala - 1000 * a.m.cerniere.x(np.maximum(abs(M.facce[k][..., 1]) / 1000 - a.m.w.y0, 0))
                d = np.where(tutta[:, None], d, np.maximum(d, 0))
                # Due strisce vicine hanno normali e cerniere un po' diverse: nei vertici in comune si usa la media, o girando si aprono fessure
                _, g = np.unique(np.rint(M.facce[k].reshape(-1, 3) * 100).astype(np.int64), axis=0, return_inverse=True)
                g, X = g.ravel(), np.column_stack([np.repeat(a.norm[i], 4, 0), d.ravel()])
                X = np.stack([np.bincount(g, x) for x in X.T], 1)[g] / np.bincount(g)[g][:, None]
                if q.nome.startswith("ala "):                         # normali dalla striscia più vicina, angolo da una tutta della stessa parte
                    i, parte = i.copy(), q.mobile[k - q.dove.start]
                    for nome in dict.fromkeys(parte):
                        j, s = parte == nome, a.strisce_di(S, nome)
                        i[j] = s[np.argmin(abs(C[j, None, 1] - 1000 * a.pos[None, s, 1]), axis=1)]
                M.giro.append((k, i, X[:, 3].reshape(-1, 4), X[:, :3].reshape(-1, 4, 3)))
        if M.lame:                                                    # si comportano come una striscia in più, l'ultima
            q = M.lame
            M.giro.append((q.mosse, np.full(len(q.mosse), len(a.pos)), q.d, q.n))
    F = M.facce.copy()
    for k, i, d, n in M.giro:
        F[k] -= (d * np.sin(defl[i])[:, None])[..., None] * n
        F[k, :, 0] -= d * (1 - np.cos(defl[i]))[:, None]
    return F


def piega(M, a):
    """(facce, 4, 2): quanto si alza ogni vertice dell'ala per freccia unitaria all'estremità sinistra e destra. Coda e fusoliera restano ferme."""
    out = np.zeros((*M.facce.shape[:2], 2))
    for q in [q for q in M.parti if (q.nome or "").startswith("ala")] + ([M.lame] if M.lame else []):
        y = M.facce[q.dove][..., 1] / 1000
        u = np.clip((abs(y) - a.m.w.y0) / a.m.w.semi, 0, 1)
        f = u * u * (6 - 4 * u + u * u) / 3                       # mensola con carico uniforme: vicina al primo modo
        out[q.dove] = np.stack([f * (y < 0), f * (y > 0)], -1)
    return out


def svelta():
    """True se disegna la scheda grafica: la maglia fitta va bene anche mentre si gira."""
    from . import tela
    return tela.attiva()


def dipingi(g, M, X, Y, w, verso, su, destra, colori=None, facce=None, spesso=1.3, luce=None, solo=None):
    """Disegna una maglia già proiettata. X, Y = schermo e w = vicinanza all'osservatore, per vertice; colori = RGB per faccia al posto dei toni.

    luce: RGB già illuminato di ogni faccia, al posto della luce semplice; solo: facce da disegnare (maschera)."""
    F = M.facce if facce is None else facce
    if luce is None:
        n = np.cross(F[:, 2] - F[:, 0], F[:, 3] - F[:, 1])
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
        chiaro = np.abs(n @ (0.75 * verso + 0.35 * su + 0.25 * destra)).clip(0, 1)
        if colori is None:
            colori = np.array([QColor(c).getRgb()[:3] for c in MODELLO], float)[M.tipo]
        luce = colori * (0.50 + 0.50 * chiaro[:, None])
    if solo is None:
        from . import tela                                            # `gpu` usa `muovi` di questo modulo
        if tela.facce(g, X, Y, w, luce, M.tagli, QColor(TAGLIO), spesso):
            return
    C = luce.astype(int).tolist()
    taglio, con_tagli = QPen(QColor(TAGLIO), spesso), M.tagli.any(1)
    # Prima le superfici che escono dal lato nascosto della fusoliera, poi la fusoliera, poi le altre; in ogni gruppo prima il lontano
    gruppo = np.sign(np.round(M.lato @ verso, 6))
    vicine = w.mean(1)
    if M.lame:                                                       # stanno sul dorso: dopo la pelle dell'ala se si guarda da sopra, prima se da sotto
        vicine[M.lame.dove] += np.sign(verso[2]) * 0.08 * np.ptp(F[..., 1])
    ordine = np.lexsort((vicine, gruppo))
    if solo is not None:
        ordine = ordine[solo[ordine]]
    # Liste e non array: leggere i vertici uno a uno da numpy costa più che disegnarli
    con_tagli, prima = con_tagli.tolist(), None
    for i, x, y in zip(ordine.tolist(), X[ordine].tolist(), Y[ordine].tolist()):
        if C[i] != prima:
            prima = C[i]
            c = QColor(*prima)
            penna = QPen(c, 0.8)
            g.setBrush(c)
        g.setPen(penna)
        P = [QPointF(a, b) for a, b in zip(x, y)]
        g.drawPolygon(P)
        if con_tagli[i]:
            g.setPen(taglio)
            for j in np.where(M.tagli[i])[0]:
                g.drawLine(P[j], P[(j + 1) % 4])


class Vista(QWidget):
    def __init__(self):
        super().__init__()
        self.colori = self.colori_radi = None                # RGB per faccia, al posto dei toni delle parti
        # Mentre si gira o si ingrandisce si disegna la maglia rada; quando ci si ferma torna quella fitta
        self.gira = False
        self.quiete = QTimer(self, interval=150, singleShot=True)
        self.quiete.timeout.connect(lambda: self._girato(False))
        self.setMinimumSize(420, 320)
        self.r, self.facce = None, None
        self.modo, self.az, self.el, self.zoom = "Pianta", 0.0, 90.0, 1.0
        fuori = QHBoxLayout(self)
        fuori.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        fuori.setContentsMargins(14, 14, 14, 14)
        gruppo = QWidget(objectName="segmenti")
        gruppo.setAttribute(Qt.WA_StyledBackground)
        gruppo.setCursor(Qt.ArrowCursor)
        fuori.addWidget(gruppo)
        l = QHBoxLayout(gruppo)
        l.setContentsMargins(3, 3, 3, 3)
        l.setSpacing(2)
        self.b = {}
        for n in ANGOLI:
            b = QPushButton(tr(n), checkable=True, checked=n == "Pianta")
            b.clicked.connect(lambda _, n=n: self.imposta(n))
            l.addWidget(b)
            self.b[n] = b
        self.setToolTip("")
        self.setCursor(Qt.OpenHandCursor)

    def imposta(self, nome):
        self.modo = nome
        self.az, self.el = ANGOLI[nome]
        self.zoom = 1.0
        for n, b in self.b.items():
            b.setChecked(n == nome)
        self.update()

    def mostra(self, r: Risultati):
        self.r, M = r, maglia(r)
        self.maglia, self.facce, self.legenda, self.colori = M, M.facce, M.legenda, None
        self.rada, self.colori_radi = maglia(r, rada=True), None
        self.centro = (self.facce.reshape(-1, 3).max(0) + self.facce.reshape(-1, 3).min(0)) / 2
        self.update()

    def _base(self):
        a, e = np.radians(self.az), np.radians(self.el)
        dx = np.array([np.sin(a), np.cos(a), 0])             # destra dello schermo
        verso = np.array([-np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)])   # verso l'osservatore
        if abs(self.el) > 89:
            verso = np.array([0, 0, 1.0])
            return np.array([0, 1.0, 0]), np.array([-1.0, 0, 0]), verso
        return dx, np.cross(verso, dx) * (1 if np.cross(verso, dx)[2] >= 0 else -1), verso

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        tavola(g, self.rect())
        if self.facce is None:
            return
        dx, su, verso = self._base()
        M, colori = (self.rada, self.colori_radi) if self.gira and not svelta() else (self.maglia, self.colori)
        P = M.facce - self.centro
        u, v, w = P @ dx, P @ su, P @ verso
        if self.modo == "Libera":
            sc = 0.86 * min(W, H * 1.5) / max(np.ptp(self.facce[..., 1]), np.ptp(self.facce[..., 0])) * self.zoom
        else:
            sc = 0.80 * min(W / max(np.ptp(u), 1), (H - 135) / max(np.ptp(v), 1)) * self.zoom
        ox, oy = W / 2, H / 2 + 18
        self._proj = lambda q: QPointF(ox + (np.asarray(q, float) - self.centro) @ dx * sc, oy - (np.asarray(q, float) - self.centro) @ su * sc)
        g.setPen(QPen(QColor(255, 255, 255, 14), 1))
        m = 100 * sc
        while m < 26:
            m *= 5
        for i in range(int(W / m) + 2):
            g.drawLine(QPointF((ox % m) + (i - 1) * m, 0), QPointF((ox % m) + (i - 1) * m, H))
        for i in range(int(H / m) + 2):
            g.drawLine(QPointF(0, (oy % m) + (i - 1) * m), QPointF(W, (oy % m) + (i - 1) * m))
        dipingi(g, M, ox + u * sc, oy - v * sc, w, verso, su, dx, colori)
        if self.maglia.motore:
            self._disco(g, self.maglia.motore.elica, verso)
        self._annota(g, W, H)

    def _disco(self, g, e, verso):
        """Il cerchio spazzato dall'elica; di fronte anche la misura."""
        a = np.linspace(0, 2 * np.pi, 73)
        R = 500 * e.D
        g.setPen(QPen(QColor(255, 255, 255, 120), 1, Qt.DashLine))
        g.setBrush(Qt.NoBrush)
        if abs(verso[0]) > 0.05:                                    # di taglio sarebbe solo una riga
            g.drawPolygon(QPolygonF([self._proj([1000 * e.x_pale, R * np.cos(q), 1000 * e.z + R * np.sin(q)]) for q in a]))
        if self.modo == "Fronte" and self.zoom == 1:
            f = QFont(self.font())
            f.setPixelSize(12)
            g.setFont(f)
            t = tr("elica stimata Ø {} mm ({}×{} pollici)", format(1000 * e.D, ".0f"), format(e.D / 0.0254, ".0f"), format(e.passo / 0.0254, ".0f"))
            q = self._proj([1000 * e.x_pale, 0, 1000 * e.z - R])
            g.setPen(QColor(255, 255, 255, 220))
            g.drawText(QPointF(q.x() - g.fontMetrics().horizontalAdvance(t) / 2, q.y() + 18), tr(t))

    # ------------------------------------------------------------ quote
    def _quota(self, g, a, b, testo, scarto):
        """Linea di quota tra due punti schermo, spostata di `scarto` px in perpendicolare."""
        d = np.array([b.x() - a.x(), b.y() - a.y()])
        L = np.hypot(*d) or 1
        n = np.array([-d[1], d[0]]) / L * scarto
        A, B = a + QPointF(*n), b + QPointF(*n)
        g.setPen(QPen(QColor(255, 255, 255, 90), 1))
        g.drawLine(a, A)
        g.drawLine(b, B)
        g.setPen(QPen(QColor(255, 255, 255, 220), 1))
        g.drawLine(A, B)
        t = d / L * 7
        r = n / abs(scarto) * 3
        for q, s in ((A, 1), (B, -1)):
            g.drawLine(q, q + QPointF(*(s * t + r)))
            g.drawLine(q, q + QPointF(*(s * t - r)))
        m = (A + B) / 2
        g.save()
        g.translate(m)
        ang = np.degrees(np.arctan2(d[1], d[0]))
        ang = ang - 180 if ang > 90 else ang + 180 if ang <= -90 else ang
        g.rotate(ang)
        tw = g.fontMetrics().horizontalAdvance(testo) + 10
        g.fillRect(QRectF(-tw / 2, -9, tw, 18), QColor(TAVOLA))
        g.drawText(QRectF(-tw / 2, -9, tw, 18), Qt.AlignCenter, tr(testo))
        g.restore()

    def _annota(self, g, W, H):
        r, p, w, t = self.r, self.r.m.p, self.r.m.w, self.r.m.t
        f = QFont(self.font())
        f.setPixelSize(12)
        g.setFont(f)
        P = self._proj
        x0, s = p.x_ala, p.sezioni
        cg = [x0 + 1000 * r.m.cg, 0, p.z_ala]
        pn = [x0 + 1000 * (w.xba + r.m.hn * w.cma), 0, p.z_ala]
        cm = lambda v: tr("{} mm", format(v, ".0f"))
        L = p.fus_lunghezza
        if self.modo == "Pianta" and self.zoom == 1:
            b, y0 = s[-1].y, 1000 * w.y0                              # semiala, e quanto la sua radice dista dalla mezzeria
            yy = P([0, 0, 0])
            alto = min(yy.y(), P([x0, 0, 0]).y(), P([self.facce[..., 0].min(), 0, 0]).y())
            a1, a2 = P([x0 + s[-1].x_ba, -b - y0, 0]), P([x0 + s[-1].x_ba, b + y0, 0])
            q = alto - 16
            self._quota(g, QPointF(a1.x(), q), QPointF(a2.x(), q), tr("apertura {}", cm(2 * (b + y0))), 0.01)
            i = max(1, len(s) // 3)
            for k, lato in ((0, 0.14), (len(s) - 1, 1.0)):
                y = b * lato if k == 0 else b
                c = np.interp(y, [q.y for q in s], [q.corda for q in s]) if k else s[0].corda
                xb = np.interp(y, [q.y for q in s], [q.x_ba for q in s]) if k else 0
                self._quota(g, P([x0 + xb, y + y0, 0]), P([x0 + xb + c, y + y0, 0]), cm(c), -26 if k else 0.01)
            o = next((f for f in t.sup if f.ruolo != "v"), None)
            if o:
                bh = o.q.b * 1000 * np.cos(np.radians(o.diedro)) + distanza_coda(p, o)
                davanti = t.tipo == "Canard"
                xt = 1000 * (o.x_ca + float(o.q.ba(0)) + (0 if davanti else o.q.cr))
                if not davanti:
                    self._quota(g, P([xt, -bh / 2, 0]), P([xt, bh / 2, 0]), f"{minuscola(tr(o.nome))} {cm(bh)}", 22)
                ya = bh / 2 + 0.10 * b + y0
                self._quota(g, P([x0 + 1000 * w.xca, ya, 0]), P([1000 * o.x_ca, ya, 0]), tr("braccio {}", cm(1000 * t.l)), 0.01)
        if self.modo == "Fianco" and self.zoom == 1:
            y = max(P([0, 0, -p.fus_altezza / 2]).y(), P([0, 0, 0]).y()) + 40
            if self.maglia.motore:
                e = self.maglia.motore.elica
                y = max(y, P([0, 0, 1000 * e.z - 260 * e.D]).y() + 16)   # sotto la pala
            y = min(y, H - 92)                                        # sopra le scritte in basso
            self._quota(g, QPointF(P([0, 0, 0]).x(), y), QPointF(P([L, 0, 0]).x(), y), tr("fusoliera {}", cm(L)), 0.01)
            self._quota(g, QPointF(P([0, 0, 0]).x(), y + 26), QPointF(P([x0, 0, 0]).x(), y + 26), cm(x0), 0.01)
        c = P(cg)
        g.setPen(QPen(QColor("#15202b"), 1.2))
        g.setBrush(QColor("white"))
        g.drawEllipse(c, 7, 7)
        g.setBrush(QColor("#15202b"))
        g.drawPie(QRectF(c.x() - 7, c.y() - 7, 14, 14), 0, 90 * 16)
        g.drawPie(QRectF(c.x() - 7, c.y() - 7, 14, 14), 180 * 16, 90 * 16)
        n = P(pn)
        g.setPen(QPen(QColor("#ffb199"), 2.5))
        g.drawLine(n + QPointF(-6, -6), n + QPointF(6, 6))
        g.drawLine(n + QPointF(-6, 6), n + QPointF(6, -6))
        g.setPen(QColor(255, 255, 255, 230))
        y = H - 16
        g.drawText(16, y - 20, tr("◑ baricentro: {} mm dal bordo d'attacco alla radice", format(1000 * r.m.cg, ".0f")))
        # Colori delle parti mobili, in basso a destra dove le quote non arrivano
        x = W - 16
        for nome, tono in reversed(self.legenda.items()):
            nome = tr(nome)
            x -= g.fontMetrics().horizontalAdvance(nome)
            g.drawText(int(x), y, nome)
            x -= 15
            g.fillRect(QRectF(x, y - 9, 10, 10), QColor(MODELLO[tono]))
            x -= 14
        g.setPen(QColor("#ffb199"))
        g.drawText(16, y, tr("✕ punto neutro: {} mm", format(1000 * (w.xba + r.m.hn * w.cma), ".0f")))

    def mousePressEvent(self, e):
        self._p = e.position()

    def mouseMoveEvent(self, e):
        d = e.position() - self._p
        self._p = e.position()
        if abs(d.x()) + abs(d.y()) == 0 or self.facce is None:
            return
        if self.modo != "Libera":
            az, el = self.az, min(self.el, 88)
            self.imposta("Libera")
            self.az, self.el = az, el
        self.az -= d.x() * 0.4                                      # il lato vicino segue il mouse
        self.el = float(np.clip(self.el + d.y() * 0.4, -88, 88))
        self._girato(True)

    def _girato(self, si):
        self.gira = si
        if si:
            self.quiete.start()
        self.update()

    def wheelEvent(self, e):
        self.zoom = float(np.clip(self.zoom * 1.0015 ** e.angleDelta().y(), 0.4, 12))
        self._girato(True)

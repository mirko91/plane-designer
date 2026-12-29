"""Anteprima di longherone e baionetta: ala dall'alto, zona del giunto e sezione a una distanza scelta."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QSlider, QVBoxLayout, QWidget

from ..lingua import tr
from ..calcolo.esporta import geometria_longherone, gioco_baionetta, stazioni
from .pagine import n
from .tema import ANIMA, LONGHERONE, MODELLO, SERIE, STACCATO
from .vista3d import tavola

BAIONETTA = MODELLO[3]


class Disegno(QWidget):
    scelta = Signal(float)                                   # distanza dalla mezzeria [mm] indicata sulla pianta

    def __init__(self):
        super().__init__()
        self.r, self.v, self.scala = None, 0.0, None
        self.setMinimumSize(330, 430)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setCursor(Qt.PointingHandCursor)

    def mostra(self, r):
        self.r, self.G = r, geometria_longherone(r)
        self.sez, self.prof, _ = stazioni(r, 30)
        self.gioco = gioco_baionetta(r, self.G)
        self.update()

    # ------------------------------------------------------------ mouse
    def _indica(self, e):
        q = e.position()
        if self.scala and q.y() < self.alto:
            self.scelta.emit(float(np.clip(abs(q.x() - self.width() / 2) / self.scala - self.G.y0, 0, self.G.y[-1])))

    mousePressEvent = _indica

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self._indica(e)

    # ------------------------------------------------------------ disegno
    def _testo(self, g, x, y, s, colore="white", lato=Qt.AlignLeft, forte=False, largo=400):
        f = QFont(self.font())
        f.setPixelSize(13 if forte else 12)
        f.setBold(forte)
        g.setFont(f)
        g.setPen(QColor(colore))
        x0 = x - (largo if lato == Qt.AlignRight else largo / 2 if lato == Qt.AlignHCenter else 0)
        g.drawText(QRectF(x0, y - 9, largo, 18), lato | Qt.AlignVCenter, tr(s))

    def _nota(self, g, x, y, largo, s):
        """Testo su più righe che finisce in basso a y."""
        f = QFont(self.font())
        f.setPixelSize(12)
        g.setFont(f)
        g.setPen(QColor("white"))
        g.drawText(QRectF(x, y - 64, largo, 64), Qt.AlignLeft | Qt.AlignBottom | Qt.TextWordWrap, tr(s))

    @staticmethod
    def _figura(g, punti, riempi=None, bordo=None, spesso=1.0, stile=Qt.SolidLine):
        g.setPen(QPen(QColor(bordo), spesso, stile) if bordo else Qt.NoPen)
        g.setBrush(QColor(riempi) if riempi else Qt.NoBrush)
        g.drawPolygon(QPolygonF([QPointF(*map(float, q)) for q in punti]))

    @staticmethod
    def _quota(g, x0, x1, y):
        g.setPen(QPen(QColor("white"), 1))
        g.drawLine(QPointF(x0, y), QPointF(x1, y))
        for x in (x0, x1):
            g.drawLine(QPointF(x, y - 4), QPointF(x, y + 4))

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        tavola(g, self.rect())
        if self.r is None:
            return
        W, H = self.width(), self.height()
        self.alto = 0.36 * H
        g.setPen(QPen(QColor(255, 255, 255, 40), 1))
        g.drawLine(QPointF(0, self.alto), QPointF(W, self.alto))
        g.drawLine(QPointF(W / 2, self.alto), QPointF(W / 2, H))
        for x, y, w, h, f in ((0, 0, W, self.alto, self._pianta), (0, self.alto, W / 2, H - self.alto, self._giunto), (W / 2, self.alto, W / 2, H - self.alto, self._sezione)):
            g.save()
            g.setClipRect(QRectF(x, y, w, h), Qt.IntersectClip)
            f(g, x, y, w, h)
            g.restore()

    def _pianta(self, g, x0, y0, W, H):
        G, p = self.G, self.r.m.p
        ba = np.array([p.x_ala + s.x_ba for s in self.sez])
        bu = ba + [s.corda for s in self.sez]
        k = self.scala = min((W - 60) / (2 * (G.y[-1] + G.y0)), (H - 88) / max(bu.max() - ba.min(), 1))
        cy = y0 + 42 + (H - 88) / 2 - k * (bu.max() + ba.min()) / 2
        P = lambda sg, y, x: (W / 2 + sg * k * (y + G.y0), cy + k * x)
        col = QColor(MODELLO[0])
        for sg in (1, -1):
            col.setAlpha(45)
            self._figura(g, [P(sg, *q) for q in zip(G.y, ba)] + [P(sg, *q) for q in zip(G.y[::-1], bu[::-1])], col, MODELLO[0], 1.2)
            # Mai più sottili di due punti sullo schermo, altrimenti in un'ala grande non si vedono
            if p.long_tipo == "Tubo":
                L = max(p.tubo_d / 2, 1 / k)
                for _, A, B in G.tubi:
                    self._figura(g, [P(sg, A[1], A[0] - L), P(sg, B[1], B[0] - L), P(sg, B[1], B[0] + L), P(sg, A[1], A[0] + L)], LONGHERONE)
            else:
                L = max(p.long_larg / 2, 1 / k)
                self._figura(g, [P(sg, v, p.x_ala + G.linea.x(v) + d) for v, d in ((0, -L), (G.fine, -L), (G.fine, L), (0, L))], LONGHERONE)
            (xa, ya, _), (xb, yb, _) = G.bai
            L = max(p.bai_d / 2, 2 / k)
            self._figura(g, [P(sg, ya, xa - L), P(sg, yb, xb - L), P(sg, yb, xb + L), P(sg, ya, xa + L)], STACCATO if self.gioco < 0 else BAIONETTA)
            g.setPen(QPen(QColor("white"), 1, Qt.DashLine))
            c = lambda v: (np.interp(v, G.y, ba), np.interp(v, G.y, bu))
            if p.bai_y > 0 or G.y0 or sg > 0:
                g.drawLine(*(QPointF(*P(sg, p.bai_y, q)) for q in c(p.bai_y)))
        a, b = c(self.v)
        g.setPen(QPen(QColor(SERIE[1]), 2))
        g.drawLine(QPointF(*P(1, self.v, a - 12 / k)), QPointF(*P(1, self.v, b + 12 / k)))
        self._testo(g, x0 + 16, y0 + 18, tr("Ala dall'alto"), forte=True)
        x, y = x0 + 16, y0 + H - 16
        for colore, s in ((LONGHERONE, tr("longherone")), (STACCATO if self.gioco < 0 else BAIONETTA, "baionetta"), (SERIE[1], tr("sezione mostrata"))):
            g.fillRect(QRectF(x, y - 5, 10, 10), QColor(colore))
            self._testo(g, x + 16, y, s)
            x += 34 + g.fontMetrics().horizontalAdvance(s)

    def _giunto(self, g, x0, y0, W, H):
        """Taglio lungo il longherone attorno al giunto. Le quote partono dall'asse della baionetta, così il diedro non sposta il disegno."""
        G, p = self.G, self.r.m.p
        A, B = G.bai
        centrale = p.bai_y <= 0
        fine = G.y[-1]
        # Con le semiali distanziate le misure partono dalle radici: in mezzo passa solo la baionetta
        y0_ = G.y0 if centrale else 0.0
        a, b = (-1.25 * p.bai_l if centrale else max(p.bai_y - 1.25 * p.bai_l, 0)), min(p.bai_y + 1.25 * p.bai_l, fine)
        a = max(a, -fine)
        t = np.unique(np.concatenate([np.linspace(a, b, 80), [0.0] if a < 0 else []]))
        a, b = a - y0_, b + y0_
        y = abs(t)
        c = lambda q: np.interp(y, G.y, q)
        asse = A[2] + (B[2] - A[2]) * (y - A[1]) / max(B[1] - A[1], 1e-9)
        su, giu, sp = c(G.z + G.su) - asse, c(G.z + G.giu) - asse, c(G.sp)
        kx = (W - 40) / (b - a)
        piu, meno = max(su.max(), p.bai_d / 2) + G.pelle[0], min(giu.min(), -p.bai_d / 2) - G.pelle[1]
        kz = min((H - 148) / (piu - meno), 4 * kx)
        cy = y0 + 40 + (H - 148) / 2 + kz * (piu + meno) / 2
        vero = lambda y: y + np.sign(y) * y0_
        P = lambda y, z: (x0 + 20 + kx * (y - a), cy - kz * z)

        def fascia(s, i, *q):
            for k in ((t <= 0, t >= 0) if y0_ else (t == t,)):
                X = vero(t[k])
                if y0_:
                    X[np.where(t[k] == 0)[0]] = y0_ if t[k][-1] > 0 else -y0_
                self._figura(g, [P(*v) for v in zip(X, s[k])] + [P(*v) for v in zip(X[::-1], i[k][::-1])], *q)
        col = QColor(MODELLO[0])
        col.setAlpha(45)
        fascia(su + G.pelle[0], giu - G.pelle[1], col, MODELLO[0])
        self._testo(g, x0 + 16, y0 + 18, tr("Giunto, lungo il longherone") if W > 230 else tr("Giunto"), forte=True, largo=W - 24)
        angolo = 2 * np.degrees(np.arctan2(B[2] - A[2], B[1] - A[1])) if centrale else 0
        s = tr("Ø {} mm", n(p.bai_d)) + (tr(", piegata di {}°", n(angolo)) if abs(angolo) > 0.05 else tr(", dritta")) + tr("; altezza ingrandita {} volte", n(kz / kx, 1))
        self._nota(g, x0 + 16, y0 + H - 10, W - 24, s)
        g.setClipRect(QRectF(x0 + 20, y0, W - 40, H), Qt.IntersectClip)
        lati = (1, -1) if centrale else (1,)
        R = p.bai_d / 2
        da, al = -B[1] - y0_ if centrale else A[1], B[1] + y0_
        # Le solette si disegnano dopo la baionetta: se non entra si vede dove si sovrappongono
        barra = lambda: self._figura(g, [P(da, R), P(al, R), P(al, -R), P(da, -R)], STACCATO if self.gioco < 0 else BAIONETTA)
        if p.long_tipo == "Tubo":
            for sg in lati:
                for _, C, D in G.tubi:
                    v, u = np.array([C[1], D[1]]), np.array([C[1], D[1]]) + y0_
                    z = np.array([C[2], D[2]]) - (A[2] + (B[2] - A[2]) * (v - A[1]) / max(B[1] - A[1], 1e-9))
                    for a_, q in ((p.tubo_d / 2, LONGHERONE), (min(p.tubo_di, p.tubo_d) / 2, ANIMA)):
                        self._figura(g, [P(sg * u[0], z[0] + a_), P(sg * u[1], z[1] + a_), P(sg * u[1], z[1] - a_), P(sg * u[0], z[0] - a_)], q)
            barra()
        else:
            fascia(su - sp, giu + sp, ANIMA)
            barra()
            fascia(su, su - sp, LONGHERONE)
            fascia(giu + sp, giu, LONGHERONE)
        g.setPen(QPen(QColor("white"), 1, Qt.DashLine))
        yg = P(p.bai_y + y0_, 0)[0]
        for v in {p.bai_y + y0_, p.bai_y - y0_}:
            g.drawLine(QPointF(P(v, 0)[0], P(0, piu)[1] - 8), QPointF(P(v, 0)[0], P(0, meno)[1] + 8))
        q = min(P(0, meno)[1] + 18, y0 + H - 92)
        self._quota(g, yg, P(al, 0)[0], q)
        self._testo(g, (yg + P(al, 0)[0]) / 2, q + 13, tr("{} mm", n(B[1] - p.bai_y, 0)), lato=Qt.AlignHCenter)

    def _sezione(self, g, x0, y0, W, H):
        G, p, y = self.G, self.r.m.p, self.v
        i = int(np.clip(np.searchsorted(G.y, y, side="right") - 1, 0, len(G.y) - 2))
        w = (y - G.y[i]) / (G.y[i + 1] - G.y[i])
        c = lambda q: (1 - w) * q[i] + w * q[i + 1]
        corda = c(np.array([s.corda for s in self.sez]))
        # Contorno nelle quote della sezione: x dall'asse del longherone, z dall'asse del profilo
        K = c([q.coordinate for q in self.prof]) * corda
        K = K - [float(G.linea.frazione(y, corda, c(np.array([s.x_ba for s in self.sez])))) * corda, 0]
        # Ingrandita attorno al longherone: solette e anima sono spesse pochi decimi
        k = min((H - 125) / max(np.ptp(K[:, 1]), 1), (W - 40) / min(corda, max(2.2 * np.ptp(K[:, 1]), 2 * p.long_larg, 2 * p.bai_d)))
        ox, oy = x0 + W / 2, y0 + 36 + (H - 125) / 2 + k * (K[:, 1].max() + K[:, 1].min()) / 2
        P = lambda x, z: (ox + k * x, oy - k * z)
        ret = lambda a, b, s, t, col: self._figura(g, [P(a, s), P(b, s), P(b, t), P(a, t)], col)
        col = QColor(MODELLO[0])
        col.setAlpha(45)
        self._figura(g, [P(*q) for q in K], col, MODELLO[0], 1.4)
        su, giu, sp = c(G.su), c(G.giu), c(G.sp)
        A, B = G.bai
        dentro = A[1] <= y <= B[1]
        mezzo = (su + giu) / 2
        testo = []

        def barra():
            z = A[2] + (B[2] - A[2]) * (y - A[1]) / max(B[1] - A[1], 1e-9) - c(G.z)
            g.setPen(Qt.NoPen)
            g.setBrush(QColor(STACCATO if self.gioco < 0 else BAIONETTA))
            g.drawEllipse(QPointF(*P(0, z)), k * p.bai_d / 2, k * p.bai_d / 2)
            testo.append(tr("baionetta Ø {} mm", n(p.bai_d)))

        if p.long_tipo == "Tubo":
            if any(C[1] <= y <= D[1] for _, C, D in G.tubi):
                g.setPen(Qt.NoPen)
                for R, q in ((p.tubo_d / 2, LONGHERONE), (min(p.tubo_di, p.tubo_d) / 2, ANIMA)):
                    g.setBrush(QColor(q))
                    g.drawEllipse(QPointF(*P(0, mezzo)), k * R, k * R)
                testo.append(tr("tubo Ø {}/{} mm", n(p.tubo_d), n(p.tubo_di)))
            else:
                testo.append(tr("il tubo qui non c'è"))
            if dentro:
                barra()
        else:
            L = p.long_larg / 2
            # Al giunto due anime ai lati della baionetta
            for m in ((-1, 1) if dentro else (0,)):
                e = m * (max(p.long_larg, p.bai_d + 1) + p.anima_sp) / 2
                if su - sp > giu + sp:
                    ret(e - p.anima_sp / 2, e + p.anima_sp / 2, su - sp, giu + sp, ANIMA)
            if dentro:
                barra()
            ret(-L, L, su, su - sp, LONGHERONE)
            ret(-L, L, giu + sp, giu, LONGHERONE)
            testo.append(tr("solette {} × {} mm", n(p.long_larg), n(sp, 2)))
        self._testo(g, x0 + 16, y0 + 18, tr("Sezione a {} mm", n(y, 0)), forte=True, largo=W - 24)
        self._nota(g, x0 + 16, y0 + H - 10, W - 24, tr("corda {} mm, altezza interna {} mm, ", n(corda, 0), n(su - giu)) + ", ".join(testo))


class Anteprima(QWidget):
    """Disegno con il cursore della sezione e il giudizio sull'ingombro della baionetta."""

    def __init__(self):
        super().__init__()
        self.y = None                                        # None = subito fuori dal giunto
        l = QVBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        self.d = Disegno()
        self.d.scelta.connect(self._muovi)
        l.addWidget(self.d, 1)
        k = QHBoxLayout()
        k.addWidget(QLabel(tr("Sezione")))
        self.c = QSlider(Qt.Horizontal)
        self.c.setRange(0, 1000)
        self.c.setToolTip(tr("Distanza dalla radice della semiala. Puoi anche cliccare o trascinare sull'ala vista dall'alto"))
        self.c.valueChanged.connect(lambda v: self._muovi(v / 1000 * self.d.G.y[-1]) if self.d.r else None)
        k.addWidget(self.c, 1)
        self.t = QLabel()
        self.t.setFixedWidth(70)
        self.t.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        k.addWidget(self.t)
        l.addLayout(k)
        self.nota = QLabel(wordWrap=True)
        l.addWidget(self.nota)

    def _muovi(self, y):
        self.y = y
        self._aggiorna()

    def _aggiorna(self):
        d = self.d
        d.v = float(min(d.r.m.p.bai_y if self.y is None else self.y, d.G.y[-1]))
        b = self.c.blockSignals(True)
        self.c.setValue(round(1000 * d.v / d.G.y[-1]))
        self.c.blockSignals(b)
        self.t.setText(tr("{} mm", n(d.v, 0)))
        d.update()

    def mostra(self, r):
        self.d.mostra(r)
        p, G, s = r.m.p, self.d.G, self.d.gioco
        tubo = p.long_tipo == "Tubo"
        dove = tr("nel tubo") if tubo else tr("tra le solette")
        av = []
        if s < -1e-6:
            av.append(tr("La baionetta non entra {}: mancano {} mm", dove, n(-2 * s if tubo else -s, 1)) + (tr(" di diametro.") if tubo else tr(" sul lato più stretto.")))
        if G.bai[1][1] > G.y[-1]:
            av.append(tr("La baionetta è più lunga della semiala."))
        if tubo:
            fine = max((B[1] for _, _, B in G.tubi), default=0)
            if fine < G.y[-1] - 1:
                av.append(tr("Il tubo si ferma a {} mm dalla radice: oltre, il profilo è troppo sottile.", n(fine, 0)) if fine else tr("Il tubo non sta nel profilo in nessun pannello."))
        q = G.linea
        nota = tr("Longherone e baionetta sono sullo stesso asse, perpendicolare alla mezzeria: una linea sola da una semiala all'altra.") if q.dritto else (
            tr("Con questa freccia una linea perpendicolare uscirebbe dall'ala: il longherone è inclinato di {}° in ogni semiala. La baionetta va piegata, oppure "
               "servono due sedi inclinate.", n(abs(q.freccia))))
        if q.spostato:
            nota += tr(" Alla radice sta al {}% della corda invece che al {}%, dove uscirebbe dal profilo.", n(100 * q.pos, 0), n(p.long_pos, 0))
        if not q.intero:
            nota += tr(" Finisce a {} mm dalla radice: oltre, la punta è troppo arretrata e il carico è minimo.", n(q.fine, 0))
        bene = tr("La baionetta entra {}, ", dove) + (tr("con almeno {} mm di spazio per lato.", n(s)) if s > 0.05 else tr("di misura e senza gioco."))
        self.nota.setText("<br>".join("⚠ " + q for q in av) or bene)
        self.nota.setText(self.nota.text() + "<br>" + nota)
        self._aggiorna()

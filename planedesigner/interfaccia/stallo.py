"""Scheda Stallo: dove si stacca il flusso su ala e piani di coda al crescere dell'incidenza."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QSlider, QStyle, QStyleOptionSlider, QVBoxLayout, QWidget

from ..lingua import tr
from ..calcolo.avanzamento import tratto
from ..calcolo.galleria import EQUILIBRATORE, carico_locale, giudizio, scansione, superfici
from .lavoro import Calcoli, aereo_di
from .moduli import Scelta
from .pagine import Tabella, n, riquadro, scorri
from .tema import CARICO, INCHIOSTRO, MODELLO, TENUE, SERIE, STACCATO, Grafico
from .vista3d import Vista

GRIGIO = "#8593a1"


def rampa(scala, v):
    """Colori RGB (0-255) dei valori v lungo una scala di `tema.py`."""
    x = [a for a, _ in scala]
    C = np.array([QColor(c).getRgb()[:3] for _, c in scala], float)
    return np.stack([np.interp(v, x, C[:, k]) for k in range(3)], -1)


def colori_carico(aereo, st, maglia, sbiadito=False):
    """Colore di ogni faccia: vicinanza al clmax della striscia e, sul lato in depressione, zona dove il flusso è staccato."""
    C = np.array([QColor(c).getRgb()[:3] for c in MODELLO], float)[maglia.tipo]
    rosso = np.array(QColor(STACCATO).getRgb()[:3], float)
    for q in maglia.parti:
        car, x, verso = carico_locale(aereo, st, q.nome, q.apertura)
        c = rampa(CARICO, car)
        via = np.clip((q.corda - x) / 0.06 + 0.5, 0, 1) * (x < 0.985) * (q.dorso == (verso >= 0))
        C[q.dove] = c + (rosso - c) * via[:, None]
    return C


class Mappa(Vista):
    """Il modello colorato secondo il carico, con il segno dove comincia lo stallo."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(340, 300)
        self.segni, self.testo = [], ""

    def _annota(self, g, W, H):
        g.setPen(QColor(255, 255, 255, 230))
        f = g.font()
        f.setPixelSize(12)
        g.setFont(f)
        for P, testo, acceso in self.segni:
            for y in (P[1], -P[1]) if abs(P[1]) > 5 else (P[1],):
                q = self._proj([P[0], y, P[2]])
                g.setPen(QPen(QColor(255, 255, 255, 255 if acceso else 150), 2))
                g.setBrush(Qt.NoBrush)
                g.drawEllipse(q, 11, 11)
            l = g.fontMetrics().horizontalAdvance(testo)
            q = self._proj(P)
            g.drawText(QPointF(np.clip(q.x() - l / 2, 6, W - l - 6), q.y() - 17), tr(testo))
        g.setPen(QColor(255, 255, 255, 230))
        g.drawText(16, H - 40, tr(self.testo))
        gr = QLinearGradient(16, 0, 196, 0)
        for a, c in CARICO:
            gr.setColorAt(a, QColor(c))
        barra = 180 if W > 420 else 96
        gr.setFinalStop(16 + barra, 0)
        g.fillRect(QRectF(16, H - 27, barra, 9), gr)
        g.drawText(22 + barra, H - 18, tr("vicino allo stallo"))
        x = 22 + barra + g.fontMetrics().horizontalAdvance(tr("vicino allo stallo")) + 18
        g.fillRect(QRectF(x, H - 27, 10, 9), QColor(STACCATO))
        g.drawText(x + 15, H - 18, tr("flusso staccato"))


class Fasce(QWidget):
    """Sotto il cursore, una fascia per superficie: come si carica al crescere dell'incidenza e dove comincia a stallare."""
    scelta = Signal(int)
    RIGA = 40

    def __init__(self, cursore):
        super().__init__()
        self.cursore, self.s, self.voci = cursore, None, []
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr("Fai clic su una fascia per portare il cursore a quell'incidenza"))
        cursore.valueChanged.connect(self.update)

    def mostra(self, s):
        self.s = s
        self.voci = [q for q in s.sup if not q.nome.startswith("Deriva")]
        self.setFixedHeight(self.RIGA * len(self.voci) + 20)
        self.update()

    def _binario(self):
        """Primo e ultimo punto toccati dal centro della maniglia del cursore."""
        o = QStyleOptionSlider()
        self.cursore.initStyleOption(o)
        L = self.cursore.style().subControlRect(QStyle.CC_Slider, o, QStyle.SC_SliderHandle, self.cursore).width()
        return L / 2, self.width() - L / 2

    def _x(self, alfa):
        a, b = self._binario()
        return a + (b - a) * (alfa - self.s.alfe[0]) / (self.s.alfe[-1] - self.s.alfe[0])

    def mousePressEvent(self, e):
        if self.s is not None:
            a, b = self._binario()
            alfe = self.s.alfe
            self.scelta.emit(int(round(np.clip(alfe[0] + (e.position().x() - a) / (b - a) * (alfe[-1] - alfe[0]), alfe[0], alfe[-1]))))

    def paintEvent(self, _):
        if self.s is None:
            return
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        f = g.font()
        f.setPixelSize(12)
        g.setFont(f)
        m, s = g.fontMetrics(), self.s
        a, b = self._binario()
        i = int(np.clip(self.cursore.value() - s.alfe[0], 0, len(s.alfe) - 1))
        fine = np.linspace(s.alfe[0], s.alfe[-1], 141)
        for k, q in enumerate(self.voci):
            y = self.RIGA * k
            c = float(q.carico[i])
            via = c >= 1
            g.setPen(QColor(INCHIOSTRO))
            g.drawText(QPointF(a, y + 14), tr(q.nome))
            g.setPen(QColor(STACCATO if via else TENUE))
            g.drawText(QPointF(a + m.horizontalAdvance(tr(q.nome) + "  "), y + 14), tr("in stallo") if via else tr("al {}% del limite", n(100 * c, 0)))
            t = tr("stalla a {}°", n(q.primo.alfa)) if q.primo else tr("non stalla")
            g.setPen(QColor(TENUE))
            g.drawText(QPointF(b - m.horizontalAdvance(t), y + 14), tr(t))
            car = np.interp(fine, s.alfe, q.carico)
            gr = QLinearGradient(a, 0, b, 0)
            for u, v, col in zip(np.linspace(0, 1, len(fine)), car, rampa(CARICO, np.clip(car, 0, 1))):
                gr.setColorAt(u, QColor(STACCATO) if v >= 1 else QColor(*(int(z) for z in col)))
            forma = QPainterPath()
            forma.addRoundedRect(QRectF(a, y + 20, b - a, 11), 4, 4)
            g.fillPath(forma, gr)
            if q.primo:
                g.setPen(QPen(QColor(INCHIOSTRO), 2))
                x = self._x(q.primo.alfa)
                g.drawLine(QPointF(x, y + 18), QPointF(x, y + 33))
        fondo = self.RIGA * len(self.voci)
        g.setPen(QColor(TENUE))
        for v in range(int(np.ceil(s.alfe[0] / 5)) * 5, int(s.alfe[-1]) + 1, 5):
            t = f"{v}°".replace("-", "−")
            g.drawText(QPointF(self._x(v) - m.horizontalAdvance(t) / 2, fondo + 12), tr(t))
        # Una riga sola attraversa le fasce: l'incidenza scelta vale per tutto il modello
        x = self._x(s.alfe[i])
        for k in range(len(self.voci)):
            y = self.RIGA * k
            g.setPen(QPen(QColor("white"), 5, Qt.SolidLine, Qt.RoundCap))
            g.drawLine(QPointF(x, y + 19), QPointF(x, y + 32))
            g.setPen(QPen(QColor(SERIE[0]), 2.5, Qt.SolidLine, Qt.RoundCap))
            g.drawLine(QPointF(x, y + 19), QPointF(x, y + 32))


class Stallo(QWidget):
    def __init__(self):
        super().__init__()
        self.r, self.a, self.s = None, None, None
        self.calcoli = Calcoli(self)
        self.calcoli.fallito.connect(lambda t: self.esito.setText(tr(t)))
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        sx = QWidget()
        v = QVBoxLayout(sx)
        v.setContentsMargins(0, 0, 0, 0)
        w, q = riquadro(tr("Prova di stallo"))
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        self.fase, self.eq = Scelta(), Scelta()
        self.eq.addItems(EQUILIBRATORE)
        self.eq.setToolTip(tr("In equilibrio: a ogni incidenza l'elevatore sta dove serve per tenerla. È il caso dello stallo in volo livellato"))
        for i, (t, c) in enumerate(((tr("Flap della fase"), self.fase), ("Equilibratore", self.eq))):
            g.addWidget(QLabel(tr(t)), i, 0)
            g.addWidget(c, i, 1)
            c.activated.connect(self._ricalcola)
        q.addLayout(g)
        self.t_alfa = QLabel()
        self.cursore = QSlider(Qt.Horizontal)
        self.cursore.setAccessibleName(tr("Incidenza"))
        self.cursore.valueChanged.connect(self._stato)
        self.cursore.setToolTip(tr("Alza o abbassa il muso di tutto il modello. Ala e piano di coda si vedono insieme, alla stessa incidenza"))
        self.fasce = Fasce(self.cursore)
        self.fasce.scelta.connect(self.cursore.setValue)
        self.t_volo = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.t_alfa)
        q.addWidget(self.t_volo)
        q.addWidget(self.cursore)
        q.addWidget(self.fasce)
        v.addWidget(w)
        w, q = riquadro(tr("Dove stalla"))
        self.esito = QLabel(wordWrap=True)
        q.addWidget(self.esito)
        self.t = Tabella([tr("Inizio dello stallo"), tr("Dove"), tr("Incidenza"), tr("Velocità di volo")])
        q.addWidget(self.t)
        q.addWidget(QLabel(tr("Volo livellato, carico 1 g. Dove = percentuale della semiala, dalla radice."), objectName="nota", wordWrap=True))
        v.addWidget(w)
        self.g_cl = Grafico(tr("Portanza del modello"), tr("incidenza [°]"), "CL", cifre=(1, 2))
        self.g_cl.setMinimumHeight(230)
        v.addWidget(self.g_cl)
        v.addStretch(1)
        a = scorri(sx)
        a.setFixedWidth(372)
        l.addWidget(a)
        d = QGridLayout()
        self.mappa = Mappa()
        self.g_ala = Grafico(tr("Ala: portanza e limite del profilo"), tr("posizione [%]"), "cl", cifre=(0, 2))
        self.g_coda = Grafico(tr("Piano di coda"), tr("posizione [%]"), "cl", cifre=(0, 2))
        d.addWidget(self.mappa, 0, 0, 1, 2)
        for i, w in enumerate((self.g_ala, self.g_coda)):
            d.addWidget(w, 1, i)
            d.setColumnStretch(i, 1)
        d.setRowStretch(0, 5)
        d.setRowStretch(1, 4)
        l.addLayout(d, 1)

    def mostra(self, r):
        self.r = r
        p = r.m.p
        fasi = [("crociera", 0.0)] if p.senza_coda else [(k, float(getattr(p, f"flap_{k}"))) for k in ("termica", "crociera", "veloce")]
        k = max(self.fase.currentIndex(), 0)
        self.fase.clear()
        for nome, g in fasi:
            self.fase.addItem(f"{tr(nome)} ({n(g)}°)", g)
        self.fase.setCurrentIndex(min(k, len(fasi) - 1))
        self.fase.setEnabled(len(fasi) > 1)
        self.mappa.mostra(r)
        self._ricalcola()

    def _ricalcola(self, *_):
        r, g, c = self.r, self.fase.currentData(), self.eq.currentText()
        if r is None:
            return
        self.esito.setText(tr("Calcolo in corso…"))

        def f(av):
            a = aereo_di(r, tratto(av, 0.0, 0.4))
            return r, a, scansione(a, g, c, avanza=tratto(av, 0.4, 1.0))
        self.calcoli.chiedi(f, self._pronto, True)

    def _pronto(self, q):
        r, self.a, self.s = q
        if r is not self.r:
            return
        s, prima = self.s, self.cursore.maximum() > 99 or self.cursore.minimum() == self.cursore.value() == 0
        b = QSignalBlocker(self.cursore)
        v = self.cursore.value()
        self.cursore.setRange(int(s.alfe[0]), int(s.alfe[-1]))
        self.cursore.setValue(v)
        del b
        self.esito.setText("<br><br>".join(giudizio(s, self.a)))
        self.t.riempi([(q.nome, "–", "–", "–") if q.primo is None else (q.nome, f"{n(100 * q.primo.eta, 0)}%", f"{n(q.primo.alfa)}°", f"{n(q.primo.V)} m/s") for q in s.sup if not q.nome.startswith("Deriva")])
        self.fasce.mostra(s)
        if prima:
            self._al_punto()
        self._stato()

    def _al_punto(self):
        """Il primo grado d'incidenza con il flusso già staccato in modo visibile."""
        p = self.s.sup[0].primo
        if p:
            i = next((i for i in range(p.i, len(self.s.stati)) if self.s.stati[i].distacco_x[self.a.ala].min() < 0.8), p.i)
            self.cursore.setValue(int(self.s.alfe[i]))
            self._stato()

    def _stato(self, *_):
        s, a = self.s, self.a
        if s is None:
            return
        i = int(np.clip(self.cursore.value() - s.alfe[0], 0, len(s.alfe) - 1))
        st = s.stati[i]
        self.t_alfa.setText(tr("Incidenza di tutto il modello: <b>{}°</b>", n(s.alfe[i], 0)))
        self.t_volo.setText(tr("Velocità {} m/s · elevatore {}°", n(st.V_ms), n(st.eq)))
        self.mappa.colori, self.mappa.colori_radi = (colori_carico(a, st, M) for M in (self.mappa.maglia, self.mappa.rada))
        self.mappa.segni = []
        for q in s.sup:
            if q.primo and not q.nome.startswith("Deriva"):
                P = 1000 * a.pos[q.primo.striscia] * [1, 1, 1]
                P[1] = abs(P[1])
                self.mappa.segni.append((P, f"{tr(q.nome)}: {n(q.primo.alfa)}°", s.alfe[i] >= q.primo.alfa))
        quota = float((a.area * (st.distacco_x < 0.97))[a.ala].sum() / a.area[a.ala].sum())
        self.mappa.testo = tr("Incidenza {}°   CL {}   ala staccata al {}%", n(s.alfe[i], 0), n(st.CL, 2), n(100 * quota, 0)) + ("" if st.livellato else tr("   (velocità fuori dai limiti del volo livellato)"))
        self.mappa.update()
        for g in (self.g_ala, self.g_coda, self.g_cl):
            g.pulisci()
        sup = [q for q in superfici(a)]
        orizz = next((q for q in sup[1:] if not q[0].startswith("Deriva")), None)
        self.g_coda.setVisible(orizz is not None)
        for g, voce in ((self.g_ala, sup[0]), (self.g_coda, orizz)):
            if voce is None:
                continue
            nome, ids, eta = voce
            if g is self.g_coda:
                g.titolo.setText(tr("{}: portanza e limite", nome))
            ids = ids[a.pos[ids, 1] > 0]
            ids = ids[np.argsort(eta[ids])]
            g.linea(100 * eta[ids], st.cl[ids], SERIE[0], "cl")
            g.linea(100 * eta[ids], st.clmax[ids], GRIGIO, tr("limite del profilo"), True)
            k = ids[int(np.argmax(st.carico[ids]))]
            c = float(st.carico[k])
            g.punto(100 * eta[k], st.cl[k], STACCATO if c >= 1 else INCHIOSTRO, tr("staccato") if c >= 1 else tr("{}% del limite", n(100 * c, 0)), (0.5, 1.2))
            alto, basso = max(st.clmax[ids].max(), st.cl[ids].max(), 0.1), min(st.clmax[ids].min(), st.cl[ids].min(), 0)
            g.spazio(0.12, x=(0, 100), y=(basso * 1.05, alto * 1.05))
        self.g_cl.linea(s.alfe, s.CL, SERIE[0], "CL")
        self.g_cl.punto(s.alfa_max, s.CLmax, INCHIOSTRO, tr("massimo {}", n(s.CLmax, 2)), (0.5, 1.2))
        self.g_cl.punto(s.alfe[i], st.CL, SERIE[1])
        self.g_cl.spazio()

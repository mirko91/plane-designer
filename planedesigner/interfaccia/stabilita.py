"""Scheda Stabilità: baricentro di prova, modi naturali e risposta a comandi fermi."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QStyle, QStyleOptionSlider, QVBoxLayout, QWidget

from ..lingua import tr
from ..calcolo.stabilita import CORTO, FASCE, FUGOIDE, OLANDESE, a_motore, analizza, consigli, fascia, risposta
from .lavoro import Calcoli, aereo_di
from .moduli import Scelta
from .pagine import Tabella, n, riquadro, scorri
from .tema import GIUDIZIO, INCHIOSTRO, MARGINE, SERIE, TENUE, Grafico

GRIGIO = "#8593a1"
AIUTI = {"Corto periodo": tr("Il muso oscilla in fretta attorno al baricentro, a velocità quasi costante"), "Fugoide": tr("Onda lenta: il modello scende e accelera, poi sale e rallenta"),
         "Rollio": tr("Quanto in fretta si ferma la rotazione quando lasci gli alettoni"), "Rollio olandese": tr("La coda scodinzola mentre le ali dondolano"),
         "Spirale": tr("Lasciato inclinato, il modello si raddrizza oppure stringe piano la virata"), "Divergenza": tr("Il muso si allontana dall'assetto senza tornare")}


class Fascia(QWidget):
    """Sotto il cursore: margine statico a ogni posizione del baricentro, con punto neutro e baricentro del progetto."""

    def __init__(self, cursore):
        super().__init__()
        self.cursore, self.r = cursore, None
        self.setFixedHeight(66)
        cursore.valueChanged.connect(self.update)

    def mostra(self, r):
        self.r = r
        self.update()

    def paintEvent(self, _):
        if self.r is None:
            return
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        f = g.font()
        f.setPixelSize(12)
        g.setFont(f)
        m, w, c = self.r.m, self.r.m.w, self.cursore
        o = QStyleOptionSlider()
        c.initStyleOption(o)
        L = c.style().subControlRect(QStyle.CC_Slider, o, QStyle.SC_SliderHandle, c).width() / 2
        a, b = L, self.width() - L
        X = lambda mm: a + (b - a) * (mm - c.minimum()) / max(c.maximum() - c.minimum(), 1)
        posto = lambda ms: 1000 * (w.xba + (m.hn - ms) * w.cma)
        forma = QPainterPath()
        forma.addRoundedRect(QRectF(a, 4, b - a, 14), 5, 5)
        g.save()
        g.setClipPath(forma)
        for (m0, m1, _), col in zip(FASCE, MARGINE):
            x0, x1 = X(posto(m1)), X(posto(m0))
            g.fillRect(QRectF(max(x0, a - 1), 4, min(x1, b + 1) - max(x0, a - 1), 14), QColor(col))
        g.restore()
        fm = g.fontMetrics()
        for mm, testo, y, tratto in ((posto(0), tr("punto neutro"), 34, Qt.SolidLine), (1000 * m.cg, tr("progetto"), 34, Qt.DashLine)):
            x = X(mm)
            g.setPen(QPen(QColor(INCHIOSTRO), 1.6, tratto))
            g.drawLine(QPointF(x, 1), QPointF(x, 22))
            l = fm.horizontalAdvance(testo)
            # Le due scritte stanno su righe diverse quando i segni sono vicini
            if testo == "progetto" and abs(x - X(posto(0))) < 84:
                y += 16
            g.setPen(QColor(TENUE))
            g.drawText(QPointF(float(np.clip(x - l / 2, 0, self.width() - l)), y), tr(testo))
        ms = m.hn - (c.value() / 1000 - w.xba) / w.cma
        k = fascia(ms)
        x = X(c.value())
        for col, sp in (("white", 5), (SERIE[0], 2.5)):
            g.setPen(QPen(QColor(col), sp, Qt.SolidLine, Qt.RoundCap))
            g.drawLine(QPointF(x, 3), QPointF(x, 19))
        g.setBrush(QColor(MARGINE[k]))
        g.setPen(Qt.NoPen)
        g.drawRoundedRect(QRectF(a, self.height() - 11, 10, 10), 2, 2)
        g.setPen(QColor(INCHIOSTRO))
        g.drawText(QPointF(a + 16, self.height() - 2), tr(FASCE[k][2]))


class Stabilita(QWidget):
    cambiato = Signal(dict)

    def __init__(self):
        super().__init__()
        self.r, self.q, self.scelta_v = None, None, False
        self.calcoli = Calcoli(self)
        self.calcoli.fallito.connect(lambda t: self.esito.setText(tr(t)))
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        sx = QWidget()
        s = QVBoxLayout(sx)
        s.setContentsMargins(0, 0, 0, 0)
        w, q = riquadro(tr("Assetto di prova"))
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        self.fase = Scelta()
        self.fase.activated.connect(self._ricalcola)
        g.addWidget(QLabel(tr("Flap della fase")), 0, 0)
        g.addWidget(self.fase, 0, 1)
        q.addLayout(g)
        self.t_v, self.c_v = QLabel(), QSlider(Qt.Horizontal)
        self.c_v.setAccessibleName(tr("Velocità di volo"))
        self.c_v.valueChanged.connect(self._velocita)
        self.t_cg, self.c_cg = QLabel(), QSlider(Qt.Horizontal)
        self.c_cg.setAccessibleName(tr("Baricentro di prova"))
        self.c_cg.setToolTip(tr("In mm dal bordo d'attacco alla radice. Prova altre posizioni: il progetto non cambia finché non premi «Usa nel progetto»"))
        self.c_cg.valueChanged.connect(self._baricentro)
        self.fascia = Fascia(self.c_cg)
        for c in (self.t_v, self.c_v, self.t_cg, self.c_cg, self.fascia):
            q.addWidget(c)
        b = QHBoxLayout()
        self.b_usa, self.b_torna = QPushButton(tr("Usa nel progetto")), QPushButton(tr("Torna al progetto"))
        self.b_usa.clicked.connect(self._usa)
        self.b_torna.clicked.connect(lambda: self.c_cg.setValue(self._mm()))
        b.addWidget(self.b_usa)
        b.addWidget(self.b_torna)
        q.addLayout(b)
        self.nota = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.nota)
        s.addWidget(w)
        w, q = riquadro(tr("Come si comporta da solo"))
        self.esito = QLabel(wordWrap=True)
        q.addWidget(self.esito)
        self.t = Tabella([tr("Modo"), tr("Tempo"), tr("Smorz."), tr("Esito")])
        q.addWidget(self.t)
        q.addWidget(QLabel(tr("Tempo: periodo dell'oscillazione. Dove non oscilla, ½ = tempo in cui il disturbo si dimezza, ×2 = in cui raddoppia. Smorzamento: 0 oscilla per sempre, 1 torna senza oscillare; i minimi sono tratteggiati nel grafico."),
                           objectName="nota", wordWrap=True))
        s.addWidget(w)
        w, q = riquadro(tr("Derivate di stabilità"))
        self.d = Tabella([tr("Per radiante"), tr("Valore"), tr("Stabile se")])
        q.addWidget(self.d)
        s.addWidget(w)
        s.addWidget(QLabel(tr("Calcolo per piccoli movimenti, comandi fermi e aria calma. Le inerzie vengono dalle masse della scheda Fusoliera. Gli smorzamenti minimi sono quelli degli aerei veri: "
                           "per un modello sono un'indicazione."), objectName="nota", wordWrap=True))
        s.addStretch(1)
        a = scorri(sx)
        a.setFixedWidth(372)
        l.addWidget(a)
        dx = QGridLayout()
        self.g_m = Grafico(tr("Momento di beccheggio"), tr("incidenza [°]"), tr("Cm"), cifre=(1, 3))
        self.g_b = Grafico(tr("Muso alzato di 5°"), tr("tempo [s]"), tr("gradi"), cifre=(1, 1))
        self.g_l = Grafico(tr("Ala giù di 10° e raffica di lato"), tr("tempo [s]"), tr("gradi"), cifre=(1, 1))
        self.g_z = Grafico(tr("Smorzamento alle varie velocità"), "V [m/s]", tr("smorzamento"), cifre=(1, 2))
        for i, c in enumerate((self.g_b, self.g_l, self.g_m, self.g_z)):
            dx.addWidget(c, i // 2, i % 2)
            dx.setColumnStretch(i % 2, 1)
        l.addLayout(dx, 1)

    # ------------------------------------------------------------ dati
    def _mm(self):
        return int(round(1000 * self.r.m.cg))

    def mostra(self, r):
        self.r = r
        m, w, p = r.m, r.m.w, r.m.p
        fasi = [("crociera", 0.0)] if p.senza_coda else [(k, float(getattr(p, f"flap_{k}"))) for k in ("termica", "crociera", "veloce")]
        k = self.fase.currentIndex() if self.fase.count() == len(fasi) else len(fasi) // 2
        self.fase.clear()
        for nome, g in fasi:
            self.fase.addItem(f"{tr(nome)} ({n(g)}°)", g)
        self.fase.setCurrentIndex(k)
        self.fase.setEnabled(len(fasi) > 1)
        posto = lambda ms: 1000 * (w.xba + (m.hn - ms) * w.cma)
        blocchi = QSignalBlocker(self.c_v), QSignalBlocker(self.c_cg)
        v = self.c_v.value()
        self.c_v.setRange(int(np.ceil(11 * r.Vs)), int(30 * r.Vs))
        self.c_v.setValue(v if self.scelta_v else int(round(10 * max(r.V_eff, 1.25 * r.Vs))))
        cg = self._mm()
        self.c_cg.setRange(min(int(posto(0.27)), cg), max(int(posto(-0.05)), cg))
        self.c_cg.setValue(cg)
        del blocchi
        self.fascia.mostra(r)
        self._ricalcola()

    def _velocita(self, *_):
        self.scelta_v = True
        self._ricalcola()

    def _baricentro(self, *_):
        self._ricalcola()

    def _sposta(self):
        """Spostamento del baricentro [m]; il progetto può avere decimi di mm che il cursore non mostra."""
        d = self.c_cg.value() - self._mm()
        return d / 1000

    def _usa(self):
        p, w = self.r.p0, self.r.m.w
        if p.cg_auto:
            self.cambiato.emit({"ms": round(100 * (self.r.m.ms - self._sposta() / w.cma), 1)})
        else:
            self.cambiato.emit({"cg": float(self.c_cg.value())})

    def _ricalcola(self, *_):
        r = self.r
        if r is None:
            return
        V, dx, flap = self.c_v.value() / 10, self._sposta(), self.fase.currentData()
        ms = r.m.ms - dx / r.m.w.cma
        self.t_v.setText(tr("Velocità: <b>{} m/s</b>", n(V)))
        self.t_cg.setText(tr("Baricentro: <b>{} mm</b>, margine statico <b>{}%</b>", self.c_cg.value(), n(100 * ms)))
        for b in (self.b_usa, self.b_torna):
            b.setEnabled(dx != 0)
        self.calcoli.chiedi(lambda av: (r, analizza(aereo_di(r, av), V, flap, dx)), self._pronto, True)

    # ------------------------------------------------------------ risultati
    def _pronto(self, coppia):
        r, q = coppia
        if r is not self.r:
            return
        self.q, t = q, q.t
        self.esito.setText("<br><br>".join(consigli(q)))
        nome = tr("elevoni") if r.m.p.senza_coda else tr("equilibratore")
        volo = tr("volo livellato, motore al {}% della spinta", n(100 * t.gas, 0)) if a_motore(q.a) else tr("planata a motore spento, efficienza {}" if r.m.p.categoria == "Motoaliante" else "planata, efficienza {}", n(-1 / np.tan(t.gamma))) if t.gamma < -1e-3 else ""
        self.nota.setText(tr("Incidenza {}°, {} {}°, {}.", n(np.degrees(t.alfa)), nome, n(np.degrees(t.eq)), volo) if t.ok else "")
        righe = []
        for m in q.modi:
            tempo = f"{n(m.periodo)} s" if m.periodo else f"½ {self._t(-m.lam)}" if m.lam < 0 else f"×2 {self._t(m.lam)}"
            righe.append((m.nome, tempo, "–" if m.zeta is None else n(m.zeta, 2)))
        self.t.riempi([(*u, v[1]) for u, v in zip(righe, q.voti)])
        for i, (m, v) in enumerate(zip(q.modi, q.voti)):
            self.t.item(i, 3).setForeground(QColor(GIUDIZIO[v[0]]))
            self.t.item(i, 0).setToolTip(AIUTI.get(m.nome, ""))
        self.d.riempi([] if q.L is None else [(a, n(getattr(q.L.der, k), 3), s) for a, k, s in (
            (tr("Beccheggio, Cmα"), "Cma", tr("negativa")), (tr("Beccheggio, Cmq"), "Cmq", tr("negativa")), (tr("Imbardata, Cnβ"), "Cnb", tr("positiva")),
            (tr("Effetto diedro, Clβ"), "Clb", tr("negativa")), (tr("Rollio, Clp"), "Clp", tr("negativa")), (tr("Imbardata, Cnr"), "Cnr", tr("negativa")))])
        self._grafici()

    @staticmethod
    def _t(lam):
        T = np.log(2) / max(lam, 1e-9)
        return f"{n(T, 2 if T < 1 else 1 if T < 10 else 0)} s" if T < 100 else tr("oltre 100 s")

    def _grafici(self):
        q, t = self.q, self.q.t
        for g in (self.g_m, self.g_b, self.g_l, self.g_z):
            g.pulisci()
        g = self.g_m
        g.linea(q.alfe[[0, -1]], [0, 0], GRIGIO, None, spessore=1)
        g.linea(q.alfe, q.Cm, SERIE[0], tr("Cm a comandi fermi"))
        if t.ok:
            g.punto(np.degrees(t.alfa), 0, INCHIOSTRO, tr("equilibrio"))
        g.spazio()
        modi = {m.nome: m for m in q.modi}
        if q.L is not None:
            lento = max((m.periodo or 0 for m in q.modi[:2]), default=0)
            x = np.linspace(0, float(np.clip(2.5 * lento, 6, 30)), 500)
            taglia = lambda y: np.where(np.maximum.accumulate(abs(y)) < 40, y, np.nan)        # oltre, i piccoli movimenti non valgono più
            for nome, y, c in zip((tr("assetto"), tr("incidenza")), risposta(q.L, t, "beccheggio", x), SERIE):
                self.g_b.linea(x, taglia(y), c, nome)
            x = np.linspace(0, float(np.clip(4 * (modi["Rollio olandese"].periodo if "Rollio olandese" in modi else 2), 4, 12)), 500)
            for nome, y, c in zip((tr("inclinazione"), tr("derapata")), risposta(q.L, t, "lato", x), SERIE):
                self.g_l.linea(x, taglia(y), c, nome)
            for g in (self.g_b, self.g_l):
                g.linea(g.curve[0][1][[0, -1]], [0, 0], GRIGIO, None, spessore=1)
                g.spazio()
        g = self.g_z
        alto = 0.3
        for (nome, z), c in zip(q.zeta.items(), SERIE):
            if np.isfinite(z).any():
                g.linea(q.V, z, c, nome.lower())
                alto = max(alto, float(np.nanmax(z)))
        for z, y, c in zip((CORTO[0], FUGOIDE, OLANDESE), q.zeta.values(), SERIE):
            if np.isfinite(y).any():
                g.linea(q.V[[0, -1]], [z, z], c, None, True, spessore=1)
        basso = min([0.0, *(float(np.nanmin(z)) for z in q.zeta.values() if np.isfinite(z).any())])
        g.linea([t.V, t.V], [basso, alto], GRIGIO, tr("velocità scelta"), spessore=1)
        g.spazio()

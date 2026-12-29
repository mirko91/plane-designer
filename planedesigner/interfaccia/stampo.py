"""Finestra degli stampi di ala e piani di coda, e dei plug per laminarli: misure, anteprima in pianta e in sezione, file STEP."""
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSlider,
                               QVBoxLayout, QWidget)

from ..lingua import maiuscola, tr
from ..calcolo import stampo as T
from .lavoro import Calcoli, Lavoro
from .longherone import Disegno as _Disegno
from .moduli import Numero, Scelta
from .pagine import n
from .tema import MODELLO, SERIE
from .vista3d import tavola

GIU, SU, TUBO, CAVO = MODELLO[3], MODELLO[1], SERIE[3], MODELLO[0]
# (titolo, [(chiave, etichetta, scelte o (min, max, passo, decimali, unità), aiuto)])
CAMPI = [
    ("Stampo", [
        ("lati", tr("Lato"), T.LATI, tr("La sinistra è lo specchio esatto della destra")),
        ("meta", tr("Semistampi"), T.META, ""),
        ("posa", tr("Nel file"), T.POSA, tr("Aperti: ogni pezzo ha il fondo a quota zero, pronto per la stampante o la fresa. Chiusi: per controllare l'accoppiamento nel CAD")),
        ("spessore", tr("Spessore sotto la cavità"), (T.SPESSORE_MINIMO, 200, 1, 1, "mm"), tr("Dal punto più profondo del profilo al fondo. Il fondo è piano: lo spessore totale è uguale dalla radice alla punta")),
        ("base", tr("Spessore della base"), (T.SPESSORE_MINIMO, 200, 1, 1, "mm"), tr("Dal piano di divisione, nel punto più alto, alla faccia che appoggia sul banco. Le sedi dei tubi stanno qui dentro")),
        ("flangia", tr("Flangia"), (10, 200, 1, 0, "mm"), tr("Attorno al profilo e oltre la punta. I fianchi sono dritti, quindi dove la pianta è curva è più larga")),
        ("chiusa", tr("Radice"), T.RADICE, tr("Chiusa: la cavità finisce con la faccia di radice vera, diedro compreso, e il pezzo esce già finito. Aperta: prosegue e il laminato si rifila")),
        ("radice", tr("Prolunga alla radice"), (5, 100, 1, 0, "mm"), tr("La cavità prosegue oltre la radice ed è aperta: il laminato si rifila lì")),
        ("bordo", tr("Bordo d'uscita minimo"), (0.1, 5, 0.1, 1, "mm"), tr("Come nell'esportazione STEP: vale per i profili appuntiti"))]),
    ("Divisione per la stampa", [
        ("divisione", tr("Stampo"), T.DIVISIONE, tr("Uguali: tutti della stessa lunghezza, mai oltre quella scelta. A misura: tutti lunghi quanto scelto, l'ultimo è il resto. I tubi di rinforzo li allineano")),
        ("tronco", tr("Lunghezza del pezzo"), (40, 3000, 5, 0, "mm"), tr("Lungo l'apertura. Per pezzi più larghi del piatto conviene stamparli in piedi: questa diventa l'altezza di stampa"))]),
    ("Labbro al bordo d'attacco", [
        ("labbro_l", tr("Larghezza"), (0.5, 20, 0.5, 1, "mm"), tr("Sporge dalla flangia su tutti e due i semistampi: si carteggia il laminato senza arrotondare il bordo")),
        ("labbro_h", tr("Altezza"), (0, 10, 0.1, 1, "mm"), tr("0 = senza labbro. Prima di chiudere lo stampo va portato a filo della flangia"))]),
    ("Canale per la resina", [
        ("canale_d", tr("Diametro"), (0, 30, 0.5, 1, "mm"), tr("Metà in ogni semistampo: chiusi formano un tubo lungo il bordo d'uscita. 0 = senza canale")),
        ("canale_dist", tr("Distanza dal bordo d'uscita"), (0, 30, 0.5, 1, "mm"), tr("0 = tangente: la resina in eccesso esce direttamente nel canale"))]),
    ("Fori di chiusura", [
        ("fori_d", tr("Diametro"), (0, 20, 0.5, 1, "mm"), tr("0 = senza fori. Attraversano tutti e due i semistampi nella stessa posizione")),
        ("fori_plug", tr("Nel plug"), T.FORI_PLUG, tr("Fori passanti: per infilare spine o viti cerate, così lo stampo laminato esce già forato. Nessuno: flangia liscia, i fori si fanno dopo")),
        ("fori_passo", tr("Passo massimo"), (15, 500, 5, 0, "mm"), ""),
        ("fori_dist", tr("Distanza dal profilo"), (4, 150, 1, 1, "mm"), tr("Dal bordo d'attacco e dal margine del canale al centro del foro"))]),
    ("Tubi di rinforzo", [
        ("tubi_n", tr("Numero"), (0, 10, 1, 0, ""), tr("Sedi passanti dalla radice alla punta, parallele e alla stessa quota")),
        ("tubi_tipo", tr("Sezione"), T.TUBI, ""),
        ("tubi_d", tr("Diametro"), (2, 60, 0.5, 1, "mm"), tr("Misura esterna del tubo")),
        ("tubi_l", tr("Larghezza"), (2, 80, 0.5, 1, "mm"), tr("Misura esterna del tubo")),
        ("tubi_h", tr("Altezza"), (2, 60, 0.5, 1, "mm"), tr("Misura esterna del tubo")),
        ("tubi_gioco", tr("Gioco"), (0, 2, 0.05, 2, "mm"), tr("Sul diametro o sul lato, per infilare e incollare il tubo")),
        ("tubi_da", tr("Primo tubo"), (0, 100, 1, 0, tr("% corda")), tr("Posizione alla radice. I tubi sono paralleli tra loro: con ali rastremate, verso la punta quelli esterni passano sotto la flangia")),
        ("tubi_a", tr("Ultimo tubo"), (0, 100, 1, 0, tr("% corda")), tr("Posizione alla radice"))]),
]
# Nei plug le stesse misure danno l'elemento opposto: (titolo o chiave) -> testo, aiuto
SOLO_STAMPO, SOLO_PLUG = ("posa", "spessore"), ("base", "fori_plug")
NEL_PLUG = {
    "Stampo": tr("Plug"), "Labbro al bordo d'attacco": tr("Solco per il labbro"), "Canale per la resina": tr("Cordone per il canale della resina"),
    "meta": (tr("Mezzi plug"), tr("Il plug inferiore serve per laminare lo stampo inferiore")),
    "chiusa": (tr("Radice"), tr("Chiusa: l'ala in rilievo finisce con la faccia di radice vera, diedro compreso. Aperta: prosegue fino al fianco, e il pezzo stampato si rifila")),
    "radice": (tr("Prolunga alla radice"), tr("L'ala in rilievo prosegue oltre la radice, fino al fianco del plug")),
    "divisione": (tr("Plug"), None),
    "labbro_l": (tr("Larghezza"), tr("Nel plug è un solco: lo stampo laminato avrà il labbro che sporge dalla flangia")),
    "labbro_h": (tr("Profondità"), tr("0 = senza solco. Diventa l'altezza del labbro nello stampo")),
    "canale_d": (tr("Diametro"), tr("Mezzo cordone in ogni plug: nello stampo diventa mezzo canale. 0 = senza")),
    "canale_dist": (tr("Distanza dal bordo d'uscita"), None),
    "fori_d": (tr("Diametro"), tr("0 = senza. Stesse posizioni nei due plug e negli stampi esportati")),
    "fori_dist": (tr("Distanza dal profilo"), tr("Dal bordo d'attacco e dal margine del cordone al centro del foro")),
}


class Disegno(_Disegno):
    """Pianta del semistampo (o plug) inferiore e sezione dei due, leggermente aperti."""

    def __init__(self):
        QWidget.__init__(self)
        self.P, self.y = None, 0.0
        self.setMinimumSize(460, 430)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def mostra(self, P):
        self.P = P
        self.update()

    def mousePressEvent(self, e):
        pass

    mouseMoveEvent = mousePressEvent

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        tavola(g, self.rect())
        if self.P is None:
            return
        P, h = self.P, H * 0.52
        self._testo(g, 16, 18, tr("Pianta"), forte=True)
        self._pianta_stampo(g, P, 16, 36, W - 32, h - 66)
        x = 16
        for c, t in ((TUBO, tr("tubi")), (GIU, tr("cordone") if P.plug else tr("canale")), (SU, tr("solco") if P.plug else tr("labbro")), (CAVO, tr("fori"))):
            g.fillRect(int(x), int(h - 19), 10, 10, QColor(c))
            self._testo(g, x + 16, h - 14, t)
            x += 34 + g.fontMetrics().horizontalAdvance(tr(t))
        self._testo(g, 16, h + 18, tr("Sezione a {} mm dalla {}", n(self.y, 0), tr("punta sinistra") if P.D.unico else tr("radice")), forte=True)
        self._sezione_stampo(g, P, 16, h + 36, W - 32, H - h - 50)

    def _pianta_stampo(self, g, P, x0, y0, W, H):
        X = [q[0] for q in P.angoli]
        k = min(W / P.misure[0], H / (max(X) - min(X)))
        ox, oy = x0 + (W - k * P.misure[0]) / 2, y0 + (H - k * (max(X) - min(X))) / 2
        f = lambda A: [(ox + k * (y - P.y0), oy + k * (x - min(X))) for x, y in np.asarray(A)[:, :2]]
        yr = 0 if P.chiusa else P.y0
        self._figura(g, f(P.angoli), "#385975", "white")
        self._figura(g, f(np.vstack([[P.ba[0, 0], yr], P.ba[:, :2], P.bu[::-1, :2], [P.bu[0, 0], yr]])), "#22405c", "white")
        linea = lambda A, c, w, stile=Qt.SolidLine: (g.setPen(QPen(QColor(c), w, stile)), g.drawPolyline([QPointF(*q) for q in f(A)]))
        s = P.s
        if s.canale_d > 0:
            m = (P.bu[:, :2] + P.fine[:, :2]) / 2 + ([s.canale_dist / 2, 0] if s.canale_dist else [0, 0])
            linea(np.vstack([[m[0, 0], P.y0], m, [m[-1, 0], P.y1]]), GIU, max(k * s.canale_d, 1.5))
        if s.labbro_h > 0:
            m = P.ba[:, :2] - [s.labbro_l / 2, 0]
            linea(np.vstack([[m[0, 0], yr], m]), SU, max(k * s.labbro_l, 1.5))
        for t in P.tubi:
            c = QColor(TUBO)
            c.setAlpha(150)
            linea([(t.a, P.y0), (t.b, P.y1)], c, max(k * t.l, 1.5))
        for y in P.tagli:
            linea([(P.lati[i][0] + P.lati[i][1] * y, y) for i in (0, 1)], "white", 1.5, Qt.DashLine)
        if P.tagli:                                                   # numero di ogni pezzo, come nei nomi del file
            confini = [P.y0, *P.tagli, P.y1]
            for i, (a, b) in enumerate(zip(confini, confini[1:])):
                m = (a + b) / 2
                (cx, cy), = f([((P.lati[0][0] + P.lati[0][1] * m + P.lati[1][0] + P.lati[1][1] * m) / 2, m)])
                self._testo(g, cx - 4, cy + 5, str(i + 1), forte=True)
        g.setPen(Qt.NoPen)
        g.setBrush(QColor(CAVO))
        for x, y in f(P.fori) if P.fori else ():
            r = max(k * s.fori_d / 2, 2)
            g.drawEllipse(QPointF(x, y), r, r)
        linea([(P.lati[i][0] + P.lati[i][1] * self.y, self.y) for i in (0, 1)], MODELLO[5], 2)

    def _sezione_stampo(self, g, P, x0, y0, W, H):
        A = {q: T.sezione(P, q, self.y) for q in ("inferiore", "superiore")}
        aperto = 2 * P.s.labbro_h + 0.06 * P.misure[1]
        if P.plug:                                                    # le due mezze ali si guardano: sotto quella superiore, sopra quella inferiore
            aperto += A["superiore"][:, 1].max() - A["inferiore"][:, 1].min()
            A = {q: A[q] for q in ("superiore", "inferiore")}
        ordine = [(q, dict(inferiore=GIU, superiore=SU)[q], aperto * i) for i, q in enumerate(A)]
        tutti = np.concatenate([A[q] + [0, dz] for q, _, dz in ordine])
        (a, c), (b, d) = tutti.min(0), tutti.max(0)
        k = min(W / (b - a), H / (d - c))
        ox, oy = x0 + (W - k * (b - a)) / 2, y0 + (H - k * (d - c)) / 2
        for nome, colore, dz in ordine:
            f = lambda B: [(ox + k * (x - a), oy + k * (d - z - dz)) for x, z in B]
            q = P.skin[nome]
            self._figura(g, f(A[nome]), colore, "white")
            for t in P.tubi:
                x = t.a + (t.b - t.a) * (self.y - P.y0) / (P.y1 - P.y0)
                z = q.segno * (q.fondo + q.verso * (T.PARETE + t.h / 2))
                (cx, cy), = f([(x, z)])
                g.setPen(QPen(QColor(TUBO), 1.5))
                g.setBrush(QColor("#22405c"))
                if P.s.tubi_tipo == T.TUBI[0]:
                    g.drawEllipse(QPointF(cx, cy), k * t.l / 2 * t.obl, k * t.h / 2)
                else:
                    self._figura(g, [(cx + i * k * t.l / 2 * t.obl, cy + j * k * t.h / 2) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], "#22405c", TUBO, 1.5)


class DialogoStampo(QDialog):
    def __init__(self, padre, p, r, plug=False):
        super().__init__(padre)
        self.plug = plug
        self.setWindowTitle(tr("{} di ala e coda in STEP", tr('Plug') if plug else tr('Stampi')))
        self.p, self.r, self.lavoro, self.P = p, r, None, None
        self.nome_, self.modifiche = "ala", {}
        l = QVBoxLayout(self)
        l.addWidget(QLabel(tr("Due mezzi modelli in positivo su cui laminare gli stampi: stesse misure degli stampi in STEP, con ala e cordone in rilievo.") if plug else tr("Due mezzi stampi in negativo per ogni superficie, coricati sul banco: fondo piano e spessore uguale dalla radice alla punta."), wordWrap=True))
        riga = QHBoxLayout()
        riga.setSpacing(16)
        self.w, self.e, s = {}, {}, T.scelte(p)
        modulo = QWidget()
        g = QGridLayout(modulo)
        g.setContentsMargins(0, 0, 10, 0)
        self.superficie = Scelta()
        self.superficie.addItems([q.capitalize().replace(" v", " V") for q in T.superfici(r)])
        self.superficie.setToolTip(tr("Ogni superficie ha le sue misure e il suo file"))
        g.addWidget(QLabel(tr("<b>Superficie</b>")), 0, 0)
        g.addWidget(self.superficie, 0, 1)
        i = 1
        for titolo, campi in CAMPI:
            g.addWidget(QLabel(f"<b>{NEL_PLUG.get(titolo, tr(titolo)) if plug else tr(titolo)}</b>"), i, 0, 1, 2)
            i += 1
            for k, testo, tipo, aiuto in campi:
                v = getattr(s, k)
                if plug and k in NEL_PLUG:
                    testo, aiuto = NEL_PLUG[k][0], NEL_PLUG[k][1] or aiuto
                if isinstance(tipo, list):
                    w = Scelta()
                    w.addItems(tipo)
                    w.setCurrentText(v)
                    w.currentIndexChanged.connect(self._cambia)
                else:
                    w = Numero(*tipo)
                    w.setValue(v)
                    w.valueChanged.connect(self._cambia)
                w.setToolTip(tr(aiuto))
                e = QLabel(tr(testo), toolTip=aiuto)
                g.addWidget(e, i, 0)
                g.addWidget(w, i, 1)
                self.w[k], self.e[k] = w, e
                if k in (SOLO_STAMPO if plug else SOLO_PLUG):         # il valore resta, così le scelte dell'altra finestra non si perdono
                    w.hide()
                    e.hide()
                i += 1
        g.setRowStretch(i, 1)
        self.scorri = QScrollArea(widgetResizable=True, frameShape=QFrame.NoFrame, horizontalScrollBarPolicy=Qt.ScrollBarAlwaysOff)
        self.scorri.setWidget(modulo)
        self.scorri.setFixedWidth(modulo.sizeHint().width() + 24)
        riga.addWidget(self.scorri)
        destra = QVBoxLayout()
        self.disegno = Disegno()
        destra.addWidget(self.disegno, 1)
        self.cursore = QSlider(Qt.Horizontal, minimum=0, maximum=1000, value=300)
        self.cursore.valueChanged.connect(self._sposta)
        c = QHBoxLayout()
        c.addWidget(QLabel(tr("Sezione")))
        c.addWidget(self.cursore, 1)
        destra.addLayout(c)
        self.esito_ = QLabel(objectName="nota", wordWrap=True)
        self.esito_.setMinimumHeight(54)
        self.esito_.setAlignment(Qt.AlignTop)
        destra.addWidget(self.esito_)
        riga.addLayout(destra, 1)
        l.addLayout(riga, 1)
        self.barra = QProgressBar(minimum=0, maximum=100, visible=False)
        l.addWidget(self.barra)
        b = QHBoxLayout()
        self.adatta = QPushButton(visible=False)
        self.adatta.clicked.connect(lambda: self.w["base" if plug else "spessore"].setValue(self.P.serve))
        self.annulla, self.ok = QPushButton(tr("Annulla la finestra")), QPushButton(tr("Esporta"), objectName="primario")
        self.annulla.clicked.connect(self.reject)
        self.ok.clicked.connect(self._esporta)
        self.ok.setDefault(True)
        for w in (self.adatta, None, self.annulla, self.ok):
            b.addWidget(w) if w else b.addStretch(1)
        l.addLayout(b)
        self.calcoli = Calcoli(self)
        self.calcoli.fallito.connect(self._fallito)
        self.resize(1080, 760)
        self.superficie.currentIndexChanged.connect(self._scegli)
        self._cambia()

    def _scegli(self, i):
        """Passa a un'altra superficie con le sue misure; quelle appena scritte non si perdono."""
        self.modifiche[self.nome_] = vars(self.scelte())
        self.nome_ = T.superfici(self.r)[i]
        s = {**vars(T.scelte(self.p, self.nome_)), **self.modifiche.get(self.nome_, {})}
        for k, w in self.w.items():
            w.blockSignals(True)
            if k == "meta":                                           # le sue voci cambiano nome con la superficie: conta la posizione
                w.setCurrentIndex(T.META.index(s[k]))
            else:
                w.setCurrentText(s[k]) if isinstance(w, Scelta) else w.setValue(s[k])
            w.blockSignals(False)
        self._cambia()

    def scelte(self):
        return T.NS(**{k: T.META[w.currentIndex()] if k == "meta" else w.currentText() if isinstance(w, Scelta) else int(w.value()) if k == "tubi_n" else w.value() for k, w in self.w.items()})

    def _cambia(self, *_):
        s, r, nome = self.scelte(), self.r, self.nome_
        tondo, tubi = s.tubi_tipo == T.TUBI[0], s.tubi_n > 0
        for k, si in dict(tubi_d=tondo, tubi_l=not tondo, tubi_h=not tondo).items():
            self.w[k].setVisible(si)
            self.e[k].setVisible(si)
        self.e["tronco"].setText(tr("Lunghezza massima") if s.divisione == T.DIVISIONE[1] else tr("Lunghezza del pezzo"))
        for k, si in dict(radice=s.chiusa == T.RADICE[0], tronco=s.divisione != T.DIVISIONE[0], labbro_l=s.labbro_h > 0, canale_dist=s.canale_d > 0, fori_passo=s.fori_d > 0, fori_dist=s.fori_d > 0, fori_plug=s.fori_d > 0,
                          **{k: tubi for k in ("tubi_tipo", "tubi_d", "tubi_l", "tubi_h", "tubi_gioco", "tubi_da", "tubi_a")}).items():
            self.w[k].setEnabled(si)
        self.ok.setEnabled(False)
        self.calcoli.chiedi(lambda: T.progetta(r, s, nome, self.plug), self._pronto)

    def _fallito(self, e):
        self.P = None
        self.adatta.hide()
        self.esito_.setText(tr("Non riesco a disegnare {}: {}", tr('il plug') if self.plug else tr('lo stampo'), e))

    def _pronto(self, P):
        self.P = P
        a, b = (P.D.meta[k] for k in ("inferiore", "superiore"))
        for i, t in enumerate((tr("{} e {}", a, b), tr("solo {}", a), tr("solo {}", b))):
            self.w["meta"].setItemText(i, maiuscola(t))
        self.w["lati"].setEnabled(P.D.specchio)
        for k in ("lati", "chiusa", "radice"):                        # da punta a punta non c'è un lato e nemmeno una radice
            self.w[k].setVisible(not P.D.unico)
            self.e[k].setVisible(not P.D.unico)
        self._sposta()
        self.disegno.mostra(P)
        lungo, largo, alto = P.misure
        che, uno = (tr("Plug"), tr("mezzo plug")) if self.plug else (tr("Stampo"), tr("semistampo"))
        t = tr("{} unico da punta a punta: nella coda a T lo stabilizzatore è un pezzo solo. ", che) if P.D.unico else ""
        t += tr("Ogni {}: {} × {} mm; spessore {} {} mm, {} {} mm. {} fori.", uno, n(lungo, 0), n(largo, 0), a, n(alto['inferiore']), b, n(alto['superiore']), len(P.fori))
        if P.tagli:
            L = np.diff([P.y0, *P.tagli, P.y1])
            t += tr(" {} pezzi per {} da {} mm", len(L), uno, n(L[0], 0)) + (tr(", l'ultimo da {} mm.", n(L[-1], 0)) if L[0] - L[-1] > 0.5 else ".")
        self.esito_.setText("\n".join(["⚠ " + q for q in P.errori + P.avvisi] + [t] + P.note))
        serve = P.serve > (P.s.base if self.plug else P.s.spessore) + 0.01
        self.adatta.setVisible(serve)
        self.adatta.setText(tr("Usa {} mm di spessore", n(P.serve)))
        self.ok.setEnabled(not P.errori and self.lavoro is None)

    def _sposta(self, *_):
        if self.P is not None:
            self.disegno.y = self.cursore.value() / 1000 * self.P.semi
            self.disegno.update()

    def _esporta(self):
        f, _ = QFileDialog.getSaveFileName(self, tr("Plug in STEP") if self.plug else tr("Stampi in STEP"), tr("{} - {} {}.step", self.p.nome, tr('plug') if self.plug else tr('stampi'), tr(self.nome_)), tr("STEP (*.step *.stp)"))
        if f:
            self.salva(f)

    def salva(self, f):
        """Scrive il file in secondo piano; la finestra si chiude da sola quando è pronto."""
        r, s, nome, plug = self.r, self.scelte(), self.nome_, self.plug
        self.lavoro = q = Lavoro(lambda av: T.esporta(r, s, f, av, nome, plug), True)
        self.nome, self.esito = Path(f).name, None
        q.passo.connect(self._passo)
        q.fatto.connect(lambda _: setattr(self, "esito", True))
        q.fallito.connect(lambda e: setattr(self, "esito", e))
        q.finished.connect(self._finito)
        self._passo(0, tr("Preparo il plug") if plug else tr("Preparo lo stampo"))
        self._occupata(True)
        q.start()

    def _passo(self, q, t):
        self.barra.setValue(int(100 * q))
        self.barra.setFormat(f"{int(100 * q)}% · {t}")

    def _occupata(self, si):
        self.barra.setVisible(si)
        self.scorri.setEnabled(not si)
        self.adatta.setEnabled(not si)
        self.ok.setEnabled(not si and self.P is not None and not self.P.errori)
        self.annulla.setText(tr("Interrompi") if si else tr("Annulla la finestra"))
        self.annulla.setEnabled(True)

    def _finito(self):
        self.lavoro.wait()
        self.lavoro = None
        if self.esito is True:
            self.p.stampi = {**self.p.stampi, **self.modifiche, self.nome_: vars(self.scelte())}
            return self.accept()
        self._occupata(False)
        if self.esito:                                                # vuoto = interrotto dall'utente
            QMessageBox.warning(self, tr("Plug non creati") if self.plug else tr("Stampi non creati"), f"{self.nome}: {self.esito}")

    def reject(self):
        """Durante l'esportazione «Interrompi», Esc e la chiusura fermano il lavoro al primo passo utile; la finestra resta aperta."""
        if self.lavoro is None:
            return super().reject()
        self.lavoro.ferma = True
        self.annulla.setEnabled(False)
        self.barra.setFormat(tr("Mi fermo appena finisce questo passo"))

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self._sposta)

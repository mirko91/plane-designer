"""Nuovo modello da una foto o da un disegno: immagini in scala, contorni da ricalcare passo per passo, dati, baricentro."""
import copy
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from ..lingua import tr
from ..calcolo import ricalco as RC
from ..calcolo.avanzamento import tratto
from ..calcolo.disegno import TONDO_ALA, spezzata
from ..calcolo.missione import consueta, missioni
from ..calcolo.prestazioni import analizza
from ..calcolo.progetto import DERIVE, PROPOSTI, TIPI_CODA, esempio
from ..calcolo.taratura import correzione, spiega
from .guida import confronto_missione
from .lavagna import TIPI, Barretta, Lavagna, leggi_immagine, separa_bordi
from .lavoro import Lavoro
from .moduli import Numero, Scelta, casella_profilo
from .pagine import Tabella, n, pianta, scorri
from .tema import ACCENTO, SERIE, STACCATO, TENUE, Grafico
from .vista3d import Vista, tavola

PASSI = ["Modello", "Pianta", "Fianco", "Ala", "Fusoliera", "Piano orizzontale", "Deriva", "Dati", "Risultato"]
MODELLO, PIANTA, FIANCO, ALA, FUS, ORIZZ, DERIVA, DATI, FINE = range(9)
TIENI = "Tieni la forma: baricentro e prestazioni"                        # salvato nel progetto in italiano, come «Ottimizza per: …»; si traduce solo a schermo
NOMI = dict(naso="naso", coda="coda", a="A", b="B", q0="1", q1="2", q2="3", q3="4")
COLORI = dict(naso=SERIE[1], coda=SERIE[1], a=SERIE[2], b=SERIE[2])


class Foto(QWidget):
    """Immagine con i punti da trascinare al loro posto; le coordinate dei punti sono pixel dell'immagine."""
    mossi = Signal()
    aperta = Signal(str)

    def __init__(self, vuoto):
        super().__init__()
        self.setMinimumSize(320, 240)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.vuoto, self.img, self.punti, self.righe, self.presa = vuoto, None, {}, [], None
        self.k, self.ox, self.oy, self.libera = 1.0, 0.0, 0.0, False

    def metti(self, img, punti, righe):
        """righe: coppie di punti da unire."""
        if img is not self.img:
            self.libera = False
        self.img, self.punti, self.righe = img, punti, righe
        self._inquadra()
        self.update()

    def _inquadra(self):
        if self.img is not None and not self.libera:
            W, H, w, h = self.width(), self.height(), self.img.width(), self.img.height()
            self.k = min((W - 40) / w, (H - 40) / h)
            self.ox, self.oy = (W - self.k * w) / 2, (H - self.k * h) / 2

    def resizeEvent(self, e):
        self._inquadra()

    def _S(self, q):
        return QPointF(self.ox + self.k * q[0], self.oy + self.k * q[1])

    def _sotto(self, pos):
        d = {k: (self._S(q) - pos).manhattanLength() for k, q in self.punti.items()}
        k = min(d, key=d.get, default=None)
        return k if k is not None and d[k] < 22 else None

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        g.setRenderHint(QPainter.SmoothPixmapTransform)
        tavola(g, self.rect())
        if self.img is None:
            g.setPen(QColor(255, 255, 255, 190))
            g.drawText(QRectF(self.rect()).adjusted(40, 0, -40, 0), Qt.AlignCenter | Qt.TextWordWrap, tr(self.vuoto))
            return
        g.drawImage(QRectF(self.ox, self.oy, self.k * self.img.width(), self.k * self.img.height()), self.img)
        for a, b in self.righe:
            g.setPen(QPen(QColor(COLORI.get(a, STACCATO)), 1.6, Qt.DashLine))
            g.drawLine(self._S(self.punti[a]), self._S(self.punti[b]))
        f = g.font()
        f.setPixelSize(13)
        f.setBold(True)
        g.setFont(f)
        for k, q in self.punti.items():
            c, s = QColor(COLORI.get(k, STACCATO)), self._S(q)
            g.setPen(QPen(QColor("white"), 3.4))                      # croce con bordo chiaro: si vede su qualsiasi immagine, e il centro resta scoperto
            for penna in (QPen(QColor("white"), 3.6), QPen(c, 1.8)):
                g.setPen(penna)
                g.setBrush(Qt.NoBrush)
                g.drawEllipse(s, 9, 9)
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    g.drawLine(s + QPointF(4 * dx, 4 * dy), s + QPointF(14 * dx, 14 * dy))
            t = NOMI[k]
            R = QRectF(s.x() + 13, s.y() - 27, g.fontMetrics().horizontalAdvance(t) + 12, 20)
            g.setPen(Qt.NoPen)
            g.setBrush(c)
            g.drawRoundedRect(R, 6, 6)
            g.setPen(QColor("white"))
            g.drawText(R, Qt.AlignCenter, tr(t))

    def mousePressEvent(self, e):
        self._da = e.position()
        self.presa = (self._sotto(e.position()) if e.button() == Qt.LeftButton else None) or "vista"

    def mouseMoveEvent(self, e):
        if self.img is None:
            return
        if self.presa is None:
            self.setCursor(Qt.SizeAllCursor if self._sotto(e.position()) else Qt.ArrowCursor)
            return
        d, self._da = e.position() - self._da, e.position()
        if self.presa == "vista":
            self.ox, self.oy, self.libera = self.ox + d.x(), self.oy + d.y(), True
        else:
            q = self.punti[self.presa]
            self.punti[self.presa] = [float(np.clip(q[0] + d.x() / self.k, 0, self.img.width())), float(np.clip(q[1] + d.y() / self.k, 0, self.img.height()))]
        self.update()

    def mouseReleaseEvent(self, e):
        p, self.presa = self.presa, None
        if p not in (None, "vista"):
            self.mossi.emit()

    def mouseDoubleClickEvent(self, e):
        self.libera = False
        self._inquadra()
        self.update()

    def wheelEvent(self, e):
        k = float(np.clip(self.k * 1.0015 ** e.angleDelta().y(), 0.02, 40))
        f, self.k, self.libera, p = k / self.k, k, True, e.position()
        self.ox, self.oy = p.x() + (self.ox - p.x()) * f, p.y() + (self.oy - p.y()) * f
        self.update()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and Path(e.mimeData().urls()[0].toLocalFile()).suffix.lower() in TIPI:
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.aperta.emit(e.mimeData().urls()[0].toLocalFile())


class Immagine(QWidget):
    """Pagina di una vista: apre l'immagine, toglie la prospettiva, segna naso, coda e scala."""

    def __init__(self, S, nome):
        super().__init__()
        self.S, self.nome, self.raddrizzo = S, nome, False
        dall_alto = nome == "pianta"
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        w = QWidget(objectName="sezione")
        w.setAttribute(Qt.WA_StyledBackground)
        s = QVBoxLayout(w)
        s.setContentsMargins(14, 12, 14, 12)
        s.setSpacing(9)
        s.addWidget(QLabel(tr("Vista dall'alto") if dall_alto else tr("Vista di fianco"), objectName="titolo"))
        a = QPushButton(tr("Apri immagine…"))
        a.clicked.connect(self._apri)
        s.addWidget(a)
        self.b_stessa = QPushButton(tr("Usa l'immagine della pianta"))
        self.b_stessa.setToolTip(tr("Per i trittici: le viste stanno nello stesso disegno"))
        self.b_stessa.clicked.connect(lambda: self.carica(self.S["viste"]["pianta"]["file"]))
        self.b_via = QPushButton(tr("Togli"))
        self.b_via.clicked.connect(self._togli)
        s.addWidget(self.b_stessa)
        s.addWidget(self.b_via)
        self.b_scambia = QPushButton(tr("Scambia naso e coda"))
        self.b_scambia.clicked.connect(self._scambia)
        s.addWidget(self.b_scambia)
        self.foto_vera = QCheckBox(tr("È una foto: togli la prospettiva"))
        self.foto_vera.setToolTip(tr("Serve qualcosa di rettangolare e di misure note accanto al modello, sullo stesso piano: un foglio, un tavolo, delle piastrelle"))
        self.foto_vera.clicked.connect(self._prospettiva)
        s.addWidget(self.foto_vera)
        self.g_quad = QWidget()
        g = QGridLayout(self.g_quad)
        g.setContentsMargins(0, 0, 0, 0)
        self.lati = [Numero(5, 20000, 10, 0, "mm"), Numero(5, 20000, 10, 0, "mm")]
        for i, (t, c, v) in enumerate(zip((tr("Lato 1-2"), tr("Lato 2-3")), self.lati, (297, 210))):
            c.setValue(v)
            g.addWidget(QLabel(tr(t)), i, 0)
            g.addWidget(c, i, 1)
        b = QPushButton(tr("Raddrizza"), objectName="primario")
        b.clicked.connect(self._raddrizza)
        g.addWidget(b, 2, 0, 1, 2)
        s.addWidget(self.g_quad)
        self.g_scala = QWidget()
        g = QGridLayout(self.g_scala)
        g.setContentsMargins(0, 0, 0, 0)
        self.mm = Numero(5, 30000, 10, 0, "mm")
        self.mm.valueChanged.connect(self._misura)
        g.addWidget(QLabel(tr("Distanza vera A-B")), 0, 0)
        g.addWidget(self.mm, 0, 1)
        s.addWidget(self.g_scala)
        self.guida = QLabel(objectName="nota", wordWrap=True)
        s.addWidget(self.guida)
        self.esito = QLabel(wordWrap=True)
        s.addWidget(self.esito)
        s.addStretch(1)
        w.setFixedWidth(290)
        l.addWidget(w)
        self.foto = Foto((tr("Apri o trascina qui un disegno, un trittico o una foto del modello visto dall'alto.") if dall_alto else
                          tr("Apri o trascina qui la vista di fianco. Puoi anche andare avanti senza: altezza della fusoliera e deriva partono dalla forma tipica.")))
        self.foto.aperta.connect(self.carica)
        self.foto.mossi.connect(self._mossi)
        l.addWidget(self.foto, 1)

    @property
    def v(self):
        return self.S["viste"].get(self.nome)

    def _apri(self):
        v = self.v or self.S["viste"].get("pianta")
        f, _ = QFileDialog.getOpenFileName(self, tr("Immagine del modello"), str(Path(v["file"]).parent) if v else "", tr("Immagini (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff)"))
        if f:
            self.carica(f)

    def carica(self, f):
        i, _ = leggi_immagine(f)
        if i is None:
            QMessageBox.warning(self, tr("Immagine non aperta"), tr("Non riesco a leggere {}. Usa un file PNG o JPG.", Path(f).name))
            return
        self._nuova(dict(file=str(f)), i)

    def _nuova(self, v, i):
        """Punti di partenza: naso in alto nella pianta, a sinistra nel fianco."""
        w, h = i.width(), i.height()
        if self.nome == "pianta":
            v.update(naso=[0.5 * w, 0.15 * h], coda=[0.5 * w, 0.85 * h], a=[0.1 * w, 0.4 * h], b=[0.9 * w, 0.4 * h], mm=self.S["apertura"])
        else:
            v.update(naso=[0.1 * w, 0.5 * h], coda=[0.9 * w, 0.5 * h])
        self.S["viste"][self.nome], self.raddrizzo = v, False
        self.mostra()

    def _togli(self):
        self.S["viste"].pop(self.nome, None)
        self.raddrizzo = False
        self.mostra()

    def _scambia(self):
        self.v["naso"], self.v["coda"] = self.v["coda"], self.v["naso"]
        for k in ("lato",) if self.nome == "pianta" else ("fianco", "v"):   # il contorno torna a seguire l'immagine
            self.S.get("inversi", {}).pop(k, None)
        self.mostra()

    def _prospettiva(self, si):
        v = self.v
        if si:
            self.raddrizzo = True
        elif v.get("quad"):                                           # si torna all'immagine com'era
            self.carica(v["file"])
        else:
            self.raddrizzo = False
        self.mostra()

    def _raddrizza(self):
        v, lati = self.v, [c.value() for c in self.lati]
        quad = [self.foto.punti[f"q{i}"] for i in range(4)]
        try:
            i, _ = leggi_immagine(v["file"], quad, lati)
        except ValueError as e:
            QMessageBox.warning(self, tr("Non riesco a raddrizzarla"), str(e))
            return
        self._nuova(dict(file=v["file"], quad=quad, lati=lati), i)

    def _misura(self, x):
        if self.v and "mm" in self.v:
            self.v["mm"] = x
            self._testo()

    def _mossi(self):
        if not self.raddrizzo:
            self.v.update({k: list(q) for k, q in self.foto.punti.items()})
            self._testo()

    def mostra(self):
        v = self.v
        self.b_stessa.setVisible(self.nome == "fianco" and "pianta" in self.S["viste"])
        self.b_via.setVisible(bool(v))
        self.b_scambia.setVisible(bool(v) and not self.raddrizzo)
        self.foto_vera.setVisible(bool(v))
        self.foto_vera.setChecked(self.raddrizzo or bool(v and v.get("quad")))
        self.g_quad.setVisible(self.raddrizzo)
        self.g_scala.setVisible(bool(v and "mm" in v) and not self.raddrizzo)
        if not v:
            self.foto.metti(None, {}, [])
        elif self.raddrizzo:
            i, _ = leggi_immagine(v["file"])
            if i is not None:
                w, h = i.width(), i.height()
                self.foto.metti(i, {f"q{j}": [x * w, y * h] for j, (x, y) in enumerate(((0.3, 0.3), (0.7, 0.3), (0.7, 0.7), (0.3, 0.7)))}, [("q0", "q1"), ("q1", "q2"), ("q2", "q3"), ("q3", "q0")])
        else:
            i, _ = leggi_immagine(v["file"], v.get("quad"), v.get("lati"))
            con = ("naso", "coda", "a", "b") if "mm" in v else ("naso", "coda")
            self.foto.metti(i, {k: list(v[k]) for k in con}, [("naso", "coda"), *([("a", "b")] if "mm" in v else [])])
            if i is None:
                self.foto.punti, self.foto.vuoto = {}, tr("Non trovo più l'immagine {}: aprila di nuovo.", Path(v['file']).name)
                self.foto.righe = []
        if v and "mm" in v:
            b = QSignalBlocker(self.mm)
            self.mm.setValue(v["mm"])
            del b
        self._testo()

    def _testo(self):
        v = self.v
        self.esito.setText("")
        if not v:
            t = tr("Un trittico o una vista in pianta va bene così com'è, con il naso rivolto da qualsiasi parte.")
        elif self.raddrizzo:
            t = tr("Trascina i punti 1, 2, 3 e 4 sugli spigoli di un rettangolo che conosci, in giro, e scrivi i due lati. La correzione vale per il piano del rettangolo: mettilo all'altezza dell'ala, non per terra.")
        elif self.nome == "pianta":
            t = tr("Trascina «naso» e «coda» alle due estremità della fusoliera, sulla mezzeria (la coda è dove finisce la fusoliera, non il timone). Poi metti A e B su due punti di cui conosci la distanza: le punte dell'ala vanno benissimo.")
            if (L := RC.lunghezza(self.S)) > 0:
                self.esito.setText(tr("Fusoliera <b>{} mm</b>, un pixel vale {} mm.", n(L, 0), n(RC.scala(v), 2)))
        else:
            t = tr("Trascina «naso» e «coda» alle stesse due estremità della pianta: la scala viene da lì. La linea che li unisce è l'asse della fusoliera: tienila parallela all'asse del modello, anche se un punto finisce un po' sopra o sotto la punta del muso o della coda.")
        self.guida.setText(t + (tr(" Rotella = ingrandisci, trascina il fondo = sposta, doppio clic = tutta l'immagine.") if v else ""))


def _curve(nomi, colori, aiuto, **kw):
    lav = Lavagna(aiuto, **kw)
    lav.nomi, lav.colori = nomi, colori
    return lav


BORDI, TINTE = dict(ba=tr("bordo d'attacco"), bu=tr("bordo d'uscita")), dict(ba=SERIE[1], bu=SERIE[2])


class Ricalco(QDialog):
    """`progetto` è il modello creato, None se si annulla. `aperto`: il progetto della finestra, da cui si può riprendere il ricalco."""

    def __init__(self, padre=None, aperto=None):
        super().__init__(padre)
        self.setWindowTitle(tr("Nuovo modello da foto o disegno"))
        self.resize(1160, 800)
        self.progetto, self.lavoro, self.aperto = None, None, aperto
        self.S = RC.nuovo()
        l = QVBoxLayout(self)
        self.testa = QLabel(wordWrap=True)
        self.testa.setTextFormat(Qt.RichText)
        l.addWidget(self.testa)
        self.pagine = QStackedWidget()
        l.addWidget(self.pagine, 1)
        self.viste = {k: Immagine(self.S, k) for k in ("pianta", "fianco")}
        self.lav, self.num = {}, {}
        for w in (self._p_modello(), self.viste["pianta"], self.viste["fianco"],
                  self._p_bordi("ala", tr("Trascina i nodi sul bordo d'attacco e su quello d'uscita di una semiala. Metti i due nodi di radice dove i bordi incontrano la fusoliera: il tratto nascosto, tratteggiato, lo prolungo io fino alla mezzeria.")), self._p_fusoliera(),
                  self._p_bordi("h", tr("Ricalca metà del piano orizzontale. Il tratto nascosto nella fusoliera, tratteggiato, lo prolungo io fino alla mezzeria.")),
                  self._p_bordi("v", tr("Ricalca deriva e timone insieme. Metti i due nodi in basso dove i bordi incontrano la fusoliera: il tratto nascosto, tratteggiato, lo prolungo io fino all'asse."), alzata=True), self._p_dati(), self._p_fine()):
            self.pagine.addWidget(w)
        r = QHBoxLayout()
        a = QPushButton(tr("Annulla la finestra"))
        a.clicked.connect(self.reject)
        self.ind, self.av = QPushButton(tr("Indietro")), QPushButton(tr("Avanti"), objectName="primario")
        self.ind.clicked.connect(lambda: self._passo(-1))
        self.av.clicked.connect(self._avanti)
        for b in (a, self.ind, self.av):
            b.setAutoDefault(False)                                   # Invio in una casella non deve cambiare pagina
        self.t_passo = QLabel(objectName="nota")
        r.addWidget(a)
        r.addStretch(1)
        for w in (self.t_passo, self.ind, self.av):
            r.addWidget(w)
        l.addLayout(r)
        self._scrivi()
        self._vai(MODELLO)

    # ------------------------------------------------------------ pagine
    def _foglio(self, titolo):
        w = QWidget(objectName="sezione")
        w.setAttribute(Qt.WA_StyledBackground)
        l = QVBoxLayout(w)
        l.setContentsMargins(18, 14, 18, 14)
        l.setSpacing(10)
        l.addWidget(QLabel(tr(titolo), objectName="titolo"))
        return w, l

    @staticmethod
    def _griglia(l, righe):
        g = QGridLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(8)
        g.setColumnStretch(2, 1)
        for i, (t, c, a) in enumerate(righe):
            c.etichetta, c.aiuto = QLabel(tr(t)), QLabel(tr(a), objectName="nota", wordWrap=True)
            c.setFixedWidth(290)
            c.setAccessibleName(tr(t))
            for j, w in enumerate((c.etichetta, c, c.aiuto)):
                g.addWidget(w, i, j)
        l.addLayout(g)

    def _p_modello(self):
        w, l = self._foglio(tr("Che modello è?"))
        l.addWidget(QLabel(tr("Bastano una vista dall'alto e, se c'è, una di fianco. Ricalchi i contorni un pezzo alla volta e il programma ricava misure, baricentro e un modello da ottimizzare."), objectName="nota", wordWrap=True))
        self.nome, self.cat, self.coda, self.der = QLineEdit(), Scelta(), Scelta(), Scelta()
        self.cat.addItems(PROPOSTI)
        self.coda.addItems(TIPI_CODA)
        self.der.addItems(DERIVE)
        self.ap, self.massa, self.ang = Numero(200, 10000, 50, 0, "mm"), Numero(0, 60000, 50, 0, "g"), Numero(20, 60, 1, 0, "°")
        self.massa.setSpecialValueText(tr("stimata"))
        self._griglia(l, [(tr("Nome"), self.nome, ""), (tr("Tipo"), self.cat, tr("Serve per profili, motore, componenti e margine di stabilità tipici")), (tr("Apertura alare"), self.ap, tr("Anche approssimata: la scala vera la dai nel passo dopo")),
                          (tr("Massa in volo"), self.massa, tr("Pronto al volo, batteria compresa. Se non la sai resta stimata")), (tr("Tipo di coda"), self.coda, ""),
                          (tr("Angolo dei pannelli a V"), self.ang, tr("Di ogni pannello sull'orizzontale. Dall'alto i pannelli si vedono più corti: con l'angolo ne ricavo la lunghezza vera")), ("Deriva", self.der, "")])
        self.cat.scelto.connect(self._categoria)
        self.coda.scelto.connect(lambda _: (self._leggi(), self._visibili()))
        self.der.scelto.connect(lambda _: self._leggi())
        self.b_riprendi = QPushButton(tr("Riprendi il ricalco del progetto aperto"))
        self.b_riprendi.setToolTip(tr("Riapre immagini e contorni salvati nel progetto. Il modello si ricrea da lì: le modifiche fatte dopo non ci sono"))
        self.b_riprendi.clicked.connect(self._riprendi)
        self.b_riprendi.setVisible(bool(self.aperto is not None and self.aperto.ricalco))
        l.addWidget(self.b_riprendi, 0, Qt.AlignLeft)
        l.addStretch(1)
        return w

    def _barra(self, lavagne):
        b = Barretta(lavagne)
        for k in ("apri", "misura", "sposta", "specchio", "via"):      # l'immagine si sistema nelle pagine delle viste
            b.b[k].hide()
        return b

    def _tavolo(self, testo, lavagne, chiave):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        e = QLabel(testo + tr(" Doppio clic su una linea: nuovo nodo. Un nodo può essere tondo o ad angolo, un tratto dritto o curvo."), objectName="nota", wordWrap=True)
        l.addWidget(e)
        l.addWidget(self._barra(lavagne))
        r = QHBoxLayout()
        for q in lavagne:
            k = next(k for k, v in self.lav.items() if v is q)
            b = QPushButton(tr(dict(ala=tr("Passa all'altra semiala"), h=tr("Passa all'altra metà"), lato=tr("Inverti la pianta"), fianco=tr("Inverti il fianco"), v=tr("Inverti la deriva"))[k]))
            b.setToolTip(tr("Porta il contorno sull'altra metà del disegno") if k in ("ala", "h") else tr("Naso a destra o a sinistra. All'inizio segue l'immagine"))
            b.setAutoDefault(False)
            b.clicked.connect(lambda *_, k=k: self._inverti(k))
            r.addWidget(b)
        r.addStretch(1)
        l.addLayout(r)
        for q in lavagne:
            q.modificata.connect(lambda k=chiave: self._ricalcato(k))
            l.addWidget(q, 1)
        self.num[chiave] = QLabel(wordWrap=True)
        l.addWidget(self.num[chiave])
        return w

    def _p_bordi(self, k, testo, alzata=False):
        titolo = dict(ala=tr("Semiala"), h=tr("Metà piano orizzontale"), v="Deriva")[k]
        lav = self.lav[k] = _curve(BORDI, TINTE, titolo, giu=not alzata, tondo=TONDO_ALA, alzata=alzata)
        lav.legame = lambda nome, i, k=k: self._legame_bordi(lav, nome, i, k == "v" and RC.in_punta(self.S))
        lav.extra = lambda g, q, k=k: self._contorno(g, q, k)
        return self._tavolo(testo, [lav], k)

    @staticmethod
    def _legame_bordi(lav, nome, i, insieme):
        q = lav.curve[nome][i]
        q[0] = max(q[0], 0.0) if not insieme else q[0]                 # mai oltre la mezzeria
        if i == 0 and insieme:                                        # la radice della deriva in punta all'ala si sposta tutta insieme
            for N in lav.curve.values():
                N[0][0] = lav.curve[nome][0][0]
        if i == len(lav.curve[nome]) - 1:                             # la punta è una sola e non arriva mai alla radice
            u = max(q[0], *(N[0][0] + 20 for N in lav.curve.values()))
            for N in lav.curve.values():
                N[-1][0] = u
        separa_bordi(lav, nome, i, 10.0)

    def _p_fusoliera(self):
        a = self.lav["lato"] = _curve(dict(lato="fianco"), dict(lato=SERIE[0]), tr("Pianta: metà larghezza"), specchia=("lato",), tondo=RC.TONDO_FUS)
        b = self.lav["fianco"] = _curve(dict(su=tr("dorso"), giu=tr("ventre"), ala_z=tr("corda dell'ala")), dict(su=SERIE[0], giu=SERIE[3], ala_z=SERIE[1]), tr("Fianco: dorso, ventre e ala"), tondo=RC.TONDO_FUS)
        b.liberi = {"ala_z"}
        ultimo = lambda lav, nome, i: i in (0, len(lav.curve[nome]) - 1)
        a.fissi = lambda nome, i: (ultimo(a, nome, i), False)          # la posizione di naso e coda viene dalle viste
        b.fissi = lambda nome, i: (ultimo(b, nome, i), False)
        b.legame = self._legame_fianco
        a.extra, b.extra = (lambda g, q: self._contorno(g, q, "lato")), (lambda g, q: self._contorno(g, q, "fianco"))
        w = self._tavolo(tr("Ricalca la fusoliera senza ala e senza coda. Nella vista di fianco porta anche la linea arancione all'altezza della corda dell'ala."), [a, b], "fus")
        r = w.layout().itemAt(2).layout()
        self.sez = Scelta()
        self.sez.addItems(list(RC.SEZIONI_FUS))
        self.sez.scelto.connect(lambda t: self.S.update(sezione=t))
        r.addWidget(QLabel(tr("Sezione")))
        r.addWidget(self.sez)
        return w

    def _legame_fianco(self, nome, i):
        C = self.lav["fianco"].curve
        if nome == "ala_z":
            for q in C["ala_z"]:
                q[1] = C["ala_z"][i][1]
        elif i == 0:                                                  # il naso è uno solo
            C["su"][0][1] = C["giu"][0][1] = C[nome][0][1]

    def _p_dati(self):
        w, l = self._foglio(tr("Quello che nelle immagini non si vede"))
        self.pr, self.pp = casella_profilo(), casella_profilo()
        self.sv, self.di, self.de = Numero(-10, 10, 0.5, 1, "°"), Numero(-10, 30, 0.5, 1, "°"), Numero(0, 40, 0.5, 1, "°")
        self.da, self.cg, self.bat = Numero(0, 95, 5, 0, tr("% semiala")), Numero(0, 3000, 1, 0, "mm"), Numero(0, 20000, 10, 0, "g")
        self.de.setSpecialValueText(tr("uno solo"))
        self.cg.setSpecialValueText(tr("non misurato"))
        self.bat.setSpecialValueText(tr("tipica"))
        self.fare = Scelta()
        self._griglia(l, [(tr("Profilo alla radice"), self.pr, tr("Se non lo sai lascia quello tipico: cambia le prestazioni, molto meno il baricentro")), (tr("Profilo in punta"), self.pp, ""),
                          (tr("Svergolo in punta"), self.sv, tr("Negativo = punta che picchia")), (tr("Diedro"), self.di, tr("Di ogni semiala sull'orizzontale")),
                          (tr("Diedro dei pannelli esterni"), self.de, tr("Se l'ala ha un secondo diedro")), (tr("che cominciano al"), self.da, ""),
                          (tr("Baricentro misurato"), self.cg, tr("Dal bordo d'attacco alla radice, in mezzeria. Con il modello pronto al volo. Se c'è ti dico come correggerlo")),
                          (tr("Peso della batteria"), self.bat, tr("Serve a dire di quanto spostarla")), (tr("Cosa vuoi fare"), self.fare, "")])
        self.fare.scelto.connect(self._spiega_scopo)
        l.addStretch(1)
        return scorri(w)

    def _p_fine(self):
        w = QWidget()
        l = QHBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        s, q = self._foglio("Risultato")
        self.t = Tabella(["", tr("Valore")])
        self.t_cg, self.t_ott, self.avv = QLabel(wordWrap=True), QLabel(wordWrap=True), QLabel(wordWrap=True)
        for x in (self.t, self.t_cg, self.t_ott, self.avv):
            q.addWidget(x)
        q.addStretch(1)
        a = scorri(s)
        a.setFixedWidth(470)
        l.addWidget(a)
        d = QVBoxLayout()
        self.vista = Vista()
        self.g_ott = Grafico(tr("Semiala ricalcata e ottimizzata"), tr("y [mm]"), tr("x [mm]"), True, lettura=False)
        self.g_ott.w.invertY(True)
        self.g_ott.setFixedHeight(230)
        d.addWidget(self.vista, 1)
        d.addWidget(self.g_ott)
        l.addLayout(d, 1)
        return w

    # ------------------------------------------------------------ stato
    def _scrivi(self):
        """Dallo stato alle caselle."""
        S, campi = self.S, (self.cat, self.coda, self.der, self.sez, self.fare)
        for c in campi:
            c.blockSignals(True)
        self.nome.setText(tr(S["nome"]))
        self.cat.setCurrentText(S["categoria"])
        self.coda.setCurrentText(S["coda"])
        self.der.setCurrentText(S["deriva"])
        self.sez.setCurrentText(S["sezione"])
        for c, k in ((self.ap, "apertura"), (self.massa, "massa"), (self.ang, "angolo_v"), (self.sv, "svergolo"), (self.di, "diedro"), (self.de, "diedro_e"), (self.da, "diedro_da"), (self.cg, "cg"), (self.bat, "batteria")):
            c.setValue(S[k])
        self.pr.setText(tr(S["profili"][0]))
        self.pp.setText(tr(S["profili"][1]))
        p = esempio(S["categoria"])
        self.fare.clear()
        self.scopi = [TIENI, *(f"Ottimizza per: {m}" for m in missioni(p))]
        self.fare.addItems([tr(TIENI), *(tr("Ottimizza per: {}", m) for m in missioni(p))])
        self.fare.setCurrentIndex(self.scopi.index(S["scopo"]) if S.get("scopo") in self.scopi else 0)
        for c in campi:
            c.blockSignals(False)
        self._visibili()
        self._spiega_scopo()

    def _leggi(self):
        """Dalle caselle allo stato."""
        S = self.S
        S.update(nome=self.nome.text().strip(), categoria=self.cat.currentText(), coda=self.coda.currentText(), deriva=self.der.currentText(), sezione=self.sez.currentText(), scopo=self._scopo(),
                 profili=[self.pr.text().strip(), self.pp.text().strip()])
        for c, k in ((self.ap, "apertura"), (self.massa, "massa"), (self.ang, "angolo_v"), (self.sv, "svergolo"), (self.di, "diedro"), (self.de, "diedro_e"), (self.da, "diedro_da"), (self.cg, "cg"), (self.bat, "batteria")):
            c.interpretText()
            S[k] = float(c.value())

    def _categoria(self, c):
        """Un altro tipo di modello porta profili, diedro e coda tipici; nome, apertura, massa e immagini restano."""
        self._leggi()
        tieni = {k: self.S[k] for k in ("nome", "apertura", "massa", "viste", "cg", "batteria")}
        self._cambia({**RC.nuovo(c), **tieni})

    def _cambia(self, S):
        self.S.clear()                                                # le pagine delle viste tengono lo stesso dizionario
        self.S.update(S)
        self._scrivi()

    def _riprendi(self):
        self._cambia(copy.deepcopy(self.aperto.ricalco))
        self._vai(PIANTA if self.S["viste"] else ALA)

    def _visibili(self):
        p = esempio(self.S["categoria"])
        for c, si in ((self.coda, p.config == "Classica"), (self.der, p.config != "Classica"), (self.ang, p.config == "Classica" and self.S["coda"] == "A V")):
            for w in (c, c.etichetta, c.aiuto):
                w.setVisible(si)

    def _scopo(self):
        return self.scopi[max(self.fare.currentIndex(), 0)]

    def _spiega_scopo(self, *_):
        t = self._scopo()
        self.S["scopo"] = t
        if hasattr(self.fare, "aiuto"):
            p = esempio(self.S["categoria"])
            self.fare.aiuto.setText(tr("Per un modello che esiste già: la forma resta quella ricalcata.") if t == TIENI else
                                    missioni(p)[t.split(": ")[1]].testo + tr(" Parte dalla forma ricalcata e ne cambia ala, coda e parti mobili; restano apertura e profilo di radice."))

    def _attivo(self, i):
        """Le pagine che questo modello richiede."""
        return i not in (ORIZZ, DERIVA) or {ORIZZ: "h", DERIVA: "v"}[i] in RC.servono(self.S)

    # ------------------------------------------------------------ contorni
    def _fondo(self, vista, quadro, k):
        v, T = self.S["viste"].get(vista), RC.matrice(self.S, vista, quadro)
        if not T:
            return {}
        if k != "fianco" and k != "v" and self._inverso(k):            # nelle viste in pianta si passa all'altra metà del disegno: l'immagine non si specchia
            i = 1 if k == "lato" else 0
            T[i] = [-q for q in T[i]]
        return dict(file=v["file"], quad=v.get("quad"), lati=v.get("lati"), T=T, op=self.lav[k].fondo.get("op", 0.75))

    def _inverso(self, k):
        """Il contorno `k` va disegnato al contrario: come ha scelto l'utente, altrimenti con il naso dalla parte in cui sta nell'immagine."""
        if k in self.S.get("inversi", {}):
            return self.S["inversi"][k]
        v = self.S["viste"].get("pianta" if k == "lato" else "fianco")
        if k in ("ala", "h") or not v:
            return False
        d = np.subtract(v["naso"], v["coda"])
        return bool(d[0] > abs(d[1]))

    def _inverti(self, k):
        self.S["inversi"] = {**self.S.get("inversi", {}), k: not self._inverso(k)}
        self._tavoli(self.pagine.currentIndex())

    def _tavoli(self, i):
        """Porta contorni e immagine sulle lavagne della pagina."""
        T = self.S["tracce"]
        for k, curve, vista, quadro in {ALA: [("ala", ("ala",), "pianta", "ala")], ORIZZ: [("h", ("h",), "pianta", "ala")], DERIVA: [("v", ("v",), "fianco", "fianco")],
                                        FUS: [("lato", ("lato",), "pianta", "fus"), ("fianco", ("su", "giu", "ala_z"), "fianco", "fianco")]}.get(i, []):
            lav, fondo = self.lav[k], self._fondo(vista, quadro, k)
            if k == "v" and fondo:                                    # sulla lavagna alzata la prima coordinata è la quota
                fondo["T"] = fondo["T"][::-1]
            L, x = T["su"][-1][0], [q[1] for v in T["ala"].values() for q in v]
            lav.riserva = dict(ala=((0, min(x) - 0.06 * L), (0, max(x) + 0.06 * L)), h=((0, 0.75 * L), (0.24 * L, 1.05 * L)), v=((0, 0.70 * L), (0.27 * L, 1.05 * L))).get(k)
            lav.senso, lav.vista_libera = -1 if self._inverso(k) else 1, False
            lav.metti(T[curve[0]] if k in ("ala", "h", "v") else {c: T[c] for c in curve}, fondo)
        for b in self.pagine.widget(i).findChildren(Barretta):
            b.aggiorna()
        self._numeri()

    def _ricalcato(self, chiave):
        T = self.S["tracce"]
        copia = lambda C: {k: [list(q) for q in v] for k, v in C.items()}
        if chiave == "fus":
            T.update(copia(self.lav["lato"].curve))
            T.update(copia(self.lav["fianco"].curve))
        else:
            T[chiave] = copia(self.lav[chiave].curve)
            if chiave == "ala":                                       # la corda vista di fianco segue quella in pianta
                ala = RC.prolungato(T["ala"])
                for q, k in zip(T["ala_z"], ("ba", "bu")):
                    q[0] = ala[k][0][1]
        self._numeri()

    def _numeri(self):
        if not self.S["tracce"]:
            return
        T = RC.interi(self.S)
        for k in ("ala", "h", "v"):
            if k in T:
                S, m = RC.superficie(T[k])
                alto, cr = max(T[k][q][-1][0] for q in ("ba", "bu")), T[k]["bu"][0][1] - T[k]["ba"][0][1]
                self.num[k].setText(tr("Altezza dall'asse <b>{} mm</b>, corda in basso {} mm", n(alto, 0), n(cr, 0)) if k == "v" else
                                    tr("Apertura <b>{} mm</b>{}, superficie <b>{} dm²</b>, corda di radice {} mm, corda media {} mm", n(2 * alto, 0), tr(' vista dall’alto') if k == 'h' and self.S['coda'] == 'A V' else '', n(S), n(cr, 0), n(m, 0)))
        L = T["su"][-1][0]
        x = np.linspace(0, L, 200)
        v = {k: RC.valuta(T[k], x, RC.TONDO_FUS) for k in ("lato", "su", "giu")}
        self.num["fus"].setText(tr("Lunghezza <b>{} mm</b>, larghezza <b>{} mm</b>, altezza <b>{} mm</b>, ala {} mm {} l'asse", n(L, 0), n(2 * v['lato'].max(), 0), n((v['su'] - v['giu']).max(), 0), n(abs(T['ala_z'][0][1]), 0), 'sopra' if T['ala_z'][0][1] >= 0 else 'sotto'))

    def _contorno(self, g, lav, k):
        """Gli altri pezzi già ricalcati, in chiaro: si capisce dove ci si trova."""
        if not self.S["tracce"]:
            return
        T, linee = RC.interi(self.S), []
        if k in ("ala", "h") or (k == "v" and not RC.in_punta(self.S)):  # mentre si trascina contano i nodi sulla lavagna, non quelli già salvati
            linee += [np.array([intero[0][:2], v[0][:2]]) for v, intero in zip(lav.curve.values(), RC.prolungato(lav.curve).values()) if v[0][0] > 0]
        fus = lambda nome, s=1: spezzata(T[nome], RC.TONDO_FUS) * [1, s]
        ali = lambda q: [spezzata(T[q][b], TONDO_ALA) for b in ("ba", "bu") if q in T]
        if k in ("ala", "h"):
            linee += [fus("lato")[:, ::-1]] + ali("h" if k == "ala" else "ala")
        elif k == "v":
            linee += [fus("su")[:, ::-1], fus("giu")[:, ::-1]]
        elif k == "lato":
            linee += [q[:, ::-1] for q in ali("ala") + ali("h")]
        elif not RC.in_punta(self.S):
            linee += [q[:, ::-1] for q in ali("v")]
        for Q in linee:
            P = QPolygonF([QPointF(*q) for q in np.stack(lav._S(Q[:, 0], Q[:, 1]), 1)])
            for penna in (QPen(QColor(15, 43, 67, 120), 2.4), QPen(QColor(255, 255, 255, 190), 1.2, Qt.DashLine)):
                g.setPen(penna)
                g.drawPolyline(P)

    # ------------------------------------------------------------ passi
    def _vai(self, i):
        self.pagine.setCurrentIndex(i)
        voci = [k for k in range(len(PASSI)) if self._attivo(k)]
        self.testa.setText(" &nbsp;›&nbsp; ".join(f"<b style='color:{ACCENTO}'>{j + 1}. {tr(PASSI[k])}</b>" if k == i else f"<span style='color:{TENUE}'>{j + 1}. {tr(PASSI[k])}</span>" for j, k in enumerate(voci)))
        self.ind.setEnabled(i > 0)
        self.av.setText(tr("Crea il modello") if i == FINE else tr("Avanti"))
        if i in (PIANTA, FIANCO):
            self.viste["pianta" if i == PIANTA else "fianco"].mostra()
        elif i in (ALA, FUS, ORIZZ, DERIVA):
            self._tavoli(i)

    def _passo(self, d):
        i = self.pagine.currentIndex() + d
        while not self._attivo(i):
            i += d
        self._vai(i)

    def _avanti(self):
        i = self.pagine.currentIndex()
        if i == FINE:
            return self.accept()
        self._leggi()
        try:
            if i in (PIANTA, FIANCO) and self.viste["pianta" if i == PIANTA else "fianco"].raddrizzo:
                raise ValueError(tr("Premi «Raddrizza», oppure togli la spunta dalla prospettiva."))
            if i == FIANCO:
                RC.prepara(self.S)
            elif i == DATI:
                return self._calcola()
        except ValueError as e:
            QMessageBox.warning(self, tr("Manca qualcosa"), str(e))
            return
        self._passo(1)

    def _occupata(self, si):
        for q in (self.pagine, self.ind, self.av):
            q.setEnabled(not si)

    def _calcola(self):
        S = copy.deepcopy(self.S)
        t = S["scopo"]
        missione = None if t == TIENI else t.split(": ")[1]

        def calcola(avanza):
            o = RC.modello(S, missione, tratto(avanza, 0.0, 0.9))
            p = o.progetto
            if missione:                                              # la forma ricalcata resta tra le versioni, da confrontare
                q = o.ricalcato.a_dict()
                q["ricalco"] = {}
                p.versioni = [dict(nome=tr("Ricalcato"), dati=q)]
            p.ricalco = S
            com_e = analizza(o.ricalcato) if missione and S["cg"] else None
            return o, analizza(p, avanza=tratto(avanza, 0.9, 1.0)), com_e
        self.lavoro = Lavoro(calcola, True)
        self.lavoro.passo.connect(lambda q, t: self.t_passo.setText(f"{t}: {100 * q:.0f}%" if t else f"{100 * q:.0f}%"))
        self.lavoro.fatto.connect(self._mostra)
        self.lavoro.fallito.connect(lambda t: t and QMessageBox.warning(self, tr("Il modello non viene"), t))
        self.lavoro.finished.connect(lambda: (self._occupata(False), self.t_passo.setText("")))
        self._occupata(True)
        self.t_passo.setText(tr("Calcolo il modello"))
        self.lavoro.start()

    def _mostra(self, tutto):
        o, r, com_e = tutto
        p, w, t = o.progetto, r.m.w, r.m.t
        self.progetto = p
        coda = [] if p.senza_coda else [(tr("Coda a V") if t.tipo == "A V" else tr("Piano orizzontale"), tr("{} dm², volume {}", n(100 * (t.pan_v or t.h).S), n(t.vht, 2)))]
        self.t.riempi([(tr("Apertura e superficie"), tr("{} mm, {} dm²", n(p.apertura, 0), n(100 * w.S))), (tr("Corda media e allungamento"), tr("{} mm, {}", n(1000 * w.S / w.b, 0), n(w.AR))), (tr("Fusoliera"), tr("{} × {} × {} mm", n(p.fus_lunghezza, 0), n(p.fus_larghezza, 0), n(p.fus_altezza, 0))),
                       *coda, *([] if t.tipo == "A V" else [(tr("Deriva") if t.n_derive == 1 else tr("Derive"), tr("{} dm², volume {}", n(100 * t.Sv), n(t.vvt, 3)))]), (tr("Massa e carico alare"), tr("{} g{}, {} g/dm²", n(p.massa, 0), '' if self.S['massa'] else tr(' (stimata)'), n(p.massa / (100 * w.S), 0))),
                       (tr("Stallo"), f"{n(r.Vs)} m/s"), (tr("Efficienza massima"), tr("{} a {} m/s", n(r.LD_max), n(r.V_eff))), (tr("Caduta minima"), f"{n(r.caduta_min, 2)} m/s")])
        testo = spiega(correzione(r))
        if com_e:                                                     # il baricentro misurato è quello del modello che esiste, non dell'ottimizzato
            testo = tr("<b>Il modello com'è adesso.</b> {}<br><br><b>Quello ottimizzato.</b> {}", spiega(correzione(com_e)), testo)
        self.t_cg.setText(tr(testo))
        for x in (self.t_ott, self.g_ott):
            x.setVisible(o.ottimo is not None)
        if o.ottimo is not None:
            self.t_ott.setText(confronto_missione(o.ottimo, tr("ricalcato → ottimizzato")))
            self.g_ott.pulisci()
            pianta(self.g_ott, o.ottimo.prima, o.ottimo.prima, TENUE, tr("ricalcata"), True)
            pianta(self.g_ott, o.ottimo.dopo, o.ottimo.prima, ACCENTO, tr("ottimizzata"))
            self.g_ott.w.autoRange()
        self.avv.setText(tr("Da guardare:<br>") + "<br>".join("⚠ " + q for q in r.avvisi) if r.avvisi else tr("Nessun avviso."))
        self.vista.mostra(r)
        self._vai(FINE)

    def done(self, esito):
        if self.lavoro and self.lavoro.isRunning():
            self.lavoro.ferma = True
            self.lavoro.wait()
        if not esito:
            self.progetto = None
        super().done(esito)

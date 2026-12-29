"""Scheda Fusoliera: componenti interni e bilancio delle masse. La forma si sceglie nel pannello delle dimensioni."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QHeaderView, QCheckBox, QLabel, QLineEdit, QPushButton, QTableWidget, QVBoxLayout, QWidget

from ..lingua import originale, tr
from ..calcolo.fusoliera import anelli, ci_sta, larghezza_a, posto_ala, posto_deriva, sagome, stazioni
from ..calcolo.masse import bilancio, componenti_tipici, tondo
from .moduli import Numero, Scelta
from .pagine import Tabella, n, riquadro, scorri
from .vista3d import tavola


class Griglia(QTableWidget):
    """Tabella di valori modificabili. Regola di una colonna: None = testo, elenco = scelta, bool = spunta, altrimenti i limiti di un numero."""
    cambiata = Signal()

    def __init__(self, colonne, regole, larghezze):
        super().__init__(0, len(colonne))
        self.regole = regole
        self.setHorizontalHeaderLabels([tr(c) for c in colonne])
        self.verticalHeader().hide()
        self.setSelectionMode(QTableWidget.NoSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        h = self.horizontalHeader()
        h.setMinimumSectionSize(30)
        for i, w in enumerate(larghezze):
            if w:
                h.resizeSection(i, w)
            else:
                h.setSectionResizeMode(i, QHeaderView.Stretch)
        self.riga = -1

    def metti(self, righe):
        if self.rowCount() != len(righe):
            self.setRowCount(0)
            self.setRowCount(len(righe))
            for i in range(len(righe)):
                for j, a in enumerate(self.regole):
                    if isinstance(a, list) or a is bool:
                        w = QCheckBox() if a is bool else Scelta()
                        if a is not bool:
                            w.addItems(a)
                        (w.toggled if a is bool else w.activated).connect(lambda *_, i=i: (setattr(self, "riga", i), self.cambiata.emit()))
                        self.setCellWidget(i, j, w)
                        continue
                    w = QLineEdit() if a is None else Numero(*a)
                    w.setStyleSheet("border:none;border-radius:0;padding:0 2px")
                    (w.editingFinished if a is None else w.valueChanged).connect(self.cambiata)
                    q = w if a is None else w.lineEdit()
                    q.cursorPositionChanged.connect(lambda *_, i=i: setattr(self, "riga", i))
                    self.setCellWidget(i, j, w)
                self.setRowHeight(i, 28)
            self.setFixedHeight(28 * len(righe) + self.horizontalHeader().sizeHint().height() + 4)
        for i, r in enumerate(righe):
            for j, v in enumerate(r):
                w = self.cellWidget(i, j)
                b = QSignalBlocker(w)
                if self.regole[j] is None:
                    if w.text() != tr(v):
                        w.setText(tr(v))
                        w.setCursorPosition(0)
                elif isinstance(w, QCheckBox):
                    w.setChecked(bool(v))
                elif isinstance(w, Scelta):
                    w.setCurrentText(v)
                else:
                    w.setValue(v)
                del b

    def leggi(self):
        val = lambda w: originale(w.text()) if isinstance(w, QLineEdit) else w.isChecked() if isinstance(w, QCheckBox) else w.currentText() if isinstance(w, Scelta) else w.value()
        return [[val(w) for j in range(self.columnCount()) for w in [self.cellWidget(i, j)]] for i in range(self.rowCount())]


class Disegno(QWidget):
    """Fianco e pianta della fusoliera con i componenti, trascinabili lungo l'asse."""
    spostato = Signal(int, float)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(320, 340)
        self.r, self.b, self.presa, self.x_tmp = None, None, None, None
        self.setMouseTracking(True)

    def mostra(self, r, b):
        self.r, self.b = r, b
        self.x_tmp = None
        self.update()

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        tavola(g, self.rect())
        if self.r is None:
            return
        p, b, t = self.r.m.p, self.b, self.r.m.t
        f = QFont(self.font())
        f.setPixelSize(12)
        g.setFont(f)
        L = p.fus_lunghezza
        sin = min([0] + [c[2] - c[3] / 2 for c in p.componenti])
        self.sc = sc = (W - 50) / (L - sin)
        self.ox = ox = 25 - sin * sc
        X = lambda x: ox + x * sc
        tt = np.linspace(0, 1, 160) ** 1.5
        a, su, giu = (1000 * np.asarray(q) for q in sagome(p, tt))
        h, zc = (su - giu) / 2, (su + giu) / 2
        alto = max((h + abs(zc)).max(), 25)
        yf, yp, alto_pianta = H * 0.27, H * 0.58, max(a.max(), 5)
        kz = min(sc, H * 0.17 / alto)
        g.setPen(QColor(255, 255, 255, 170))
        g.drawText(16, 22, tr("Fianco") + ("" if abs(kz - sc) < 1e-9 else tr("  (altezze ridotte per stare nel riquadro)")))
        g.drawText(16, int(yp - H * 0.17) - 4, tr("Pianta"))
        self.zone = []
        colori = [QColor("#84b9f3"), QColor("#f4b280"), QColor("#7fd6c2"), QColor("#f2d17a"), QColor("#e3a5c4"), QColor("#a9b8f0")]
        for vista, y0, meta, centro in (("f", yf, h, zc), ("p", yp, a, 0 * a)):
            g.setPen(QPen(QColor(255, 255, 255, 60), 1, Qt.DashDotLine))
            g.drawLine(QPointF(X(0), y0), QPointF(X(L), y0))
            su = [QPointF(X(q * L), y0 - (c + m) * kz) for q, c, m in zip(tt, centro, meta)]
            giu = [QPointF(X(q * L), y0 - (c - m) * kz) for q, c, m in zip(tt, centro, meta)]
            g.setPen(QPen(QColor("#dfeaf5"), 1.6))
            g.setBrush(QColor(255, 255, 255, 26))
            g.drawPolygon(QPolygonF(su + giu[::-1]))
            # Corda dell'ala alla radice
            c0 = p.sezioni[0].corda
            g.setPen(QPen(QColor("#dfeaf5"), 3))
            yw = y0 - (p.z_ala * kz if vista == "f" else 0)
            g.setOpacity(0.35)
            g.drawLine(QPointF(X(p.x_ala), yw), QPointF(X(p.x_ala + c0), yw))
            g.setOpacity(1)
            for i, (nome, massa, x, l, la, al, z) in enumerate(p.componenti):
                if self.presa == i and self.x_tmp is not None:
                    x = self.x_tmp
                ok = l <= 0 or ci_sta(p, x, l, la, al, z, tondo(nome))
                col = colori[i % len(colori)] if ok else QColor("#ff6b6b")
                g.setPen(QPen(col, 1.4))
                g.setBrush(QColor(col.red(), col.green(), col.blue(), 110))
                yy, hh = (y0 - z * kz, al) if vista == "f" else (y0, la)
                R = QRectF(X(x - l / 2), yy - hh * kz / 2, max(l * sc, 5), max(hh * kz, 5))
                g.drawRect(R)
                self.zone.append((R.adjusted(-3, -3, 3, 3), i))
                if vista == "f":
                    g.setPen(QColor(255, 255, 255, 210))
                    n_ = str(i + 1)
                    g.drawText(R, Qt.AlignCenter, tr(n_)) if R.width() > 14 else g.drawText(QPointF(R.x(), R.y() - 4), tr(n_))
        # Larghezze all'ala e alla deriva, sulla pianta
        g.setPen(QPen(QColor(255, 255, 255, 200), 1))
        for q, nome in ((posto_ala(p), "ala"), (posto_deriva(p), "deriva")):
            if q is not None:
                l = larghezza_a(p, q)
                g.drawLine(QPointF(X(q * L), yp - l / 2 * kz), QPointF(X(q * L), yp + l / 2 * kz))
                testo = tr("{} {} mm", nome, format(l, ".0f"))
                lt = g.fontMetrics().horizontalAdvance(testo)
                g.drawText(QPointF(min(X(q * L) + 6, W - lt - 8), yp + alto_pianta * kz + 16), tr(testo))
        # Baricentri
        for x, col, testo, dy in ((b.voluto, "#ffffff", tr("voluto"), 0), (b.x, "#ffd27f", tr("reale"), 16)):
            g.setPen(QPen(QColor(col), 1.4, Qt.DashLine if dy else Qt.SolidLine))
            g.drawLine(QPointF(X(x), yf - H * 0.20), QPointF(X(x), yp + H * 0.15))
            g.drawText(QPointF(X(x) + 5, yf - H * 0.20 + 10 + dy), tr("baricentro {}", testo))
        # Sezioni alle stazioni
        g.setPen(QColor(255, 255, 255, 170))
        yb = H - 52
        g.drawText(16, int(yb - 44), tr("Sezioni alle stazioni"))
        S = stazioni(p)
        passo = (W - 40) / len(S)
        k = min(0.42 * passo / max(a.max(), 1), 34 / max(h.max(), 1))
        for i, q in enumerate(S):
            y, z = 1000 * anelli(p, [q[0]], 72)[0].T
            z = z - (z.max() + z.min()) / 2
            cx = 20 + passo * (i + 0.5)
            g.setPen(QPen(QColor("#dfeaf5"), 1.2))
            g.setBrush(QColor(255, 255, 255, 26))
            g.drawPolygon(QPolygonF([QPointF(cx + u * k, yb - v * k) for u, v in zip(y, z)]))
            g.setPen(QColor(255, 255, 255, 170))
            g.drawText(QRectF(cx - passo / 2, H - 17, passo, 14), Qt.AlignCenter, f"{q[0] * L:.0f}")

    def _sotto(self, pos):
        for R, i in reversed(getattr(self, "zone", [])):
            if R.contains(pos):
                return i
        return None

    def mousePressEvent(self, e):
        self.presa = self._sotto(e.position())
        if self.presa is not None:
            self._dx = (e.position().x() - self.ox) / self.sc - self.r.m.p.componenti[self.presa][2]

    def mouseMoveEvent(self, e):
        if self.presa is None or not e.buttons():
            self.setCursor(Qt.SizeHorCursor if self._sotto(e.position()) is not None else Qt.ArrowCursor)
            return
        self.x_tmp = round((e.position().x() - self.ox) / self.sc - self._dx)
        self.update()

    def mouseReleaseEvent(self, e):
        if self.presa is not None and self.x_tmp is not None:
            self.spostato.emit(self.presa, float(self.x_tmp))
        self.presa = None


class Fusoliera(QWidget):
    cambiato = Signal(dict)

    def __init__(self):
        super().__init__()
        self.r = None
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        sx = QWidget()
        s = QVBoxLayout(sx)
        s.setContentsMargins(0, 0, 0, 0)
        w, q = riquadro(tr("Bilancio delle masse"))
        self.esito = QLabel(wordWrap=True)
        q.addWidget(self.esito)
        self.t = Tabella(["", tr("Massa"), tr("Dal naso")])
        q.addWidget(self.t)
        g = QGridLayout()
        self.num = {}
        for i, (k, e, a, aiuto) in enumerate((("densita_ala", tr("Ala finita"), (1, 200, 1, 1, "g/dm²"), tr("Servi, longherone e rivestimento compresi, per dm² di ala")),
                                              ("densita_coda", tr("Coda"), (1, 100, 1, 1, "g/dm²"), tr("Piani di coda finiti, per dm²")),
                                              ("densita_fus", "Fusoliera", (1, 100, 1, 1, "g/dm²"), tr("Per dm² di superficie esterna")),
                                              ("zavorra_x", tr("Zavorra a"), (-50, 5000, 5, 0, "mm"), tr("Distanza dal naso della sede del piombo")))):
            c = Numero(*a)
            c.valueChanged.connect(lambda v, k=k: self.cambiato.emit({k: v}))
            c.setToolTip(tr(aiuto))
            g.addWidget(QLabel(tr(e)), i // 2, 2 * (i % 2))
            g.addWidget(c, i // 2, 2 * (i % 2) + 1)
            self.num[k] = c
        q.addLayout(g)
        r = QHBoxLayout()
        self.b_massa, self.b_bat = QPushButton(tr("Usa questa massa")), QPushButton(tr("Sposta la batteria"))
        self.b_massa.setToolTip(tr("Copia la massa totale, zavorra compresa, nel campo Massa in volo"))
        self.b_massa.clicked.connect(lambda: self.cambiato.emit(dict(massa=float(round(self.b.totale)))))
        self.b_bat.clicked.connect(self._batteria)
        r.addWidget(self.b_massa)
        r.addWidget(self.b_bat)
        q.addLayout(r)
        s.addWidget(w)

        w, q = riquadro(tr("Componenti"))
        q.addWidget(QLabel(tr("Misure in mm. Trascina i blocchi nel disegno per spostarli; in rosso quelli che non entrano."), objectName="nota", wordWrap=True))
        m = (-300, 9999, 1, 0)
        self.comp = Griglia(["nome", "g", "x", tr("lung."), tr("larg."), tr("alt."), "z"], [None, (0, 20000, 1, 0), m, (0, 3000, 1, 0), (0, 1000, 1, 0), (0, 1000, 1, 0), m], [0, 44, 46, 44, 42, 40, 40])
        self.comp.cambiata.connect(lambda: self.cambiato.emit(dict(componenti=self.comp.leggi())))
        q.addWidget(self.comp)
        r = QHBoxLayout()
        for t, f in ((tr("Aggiungi"), self._piu), (tr("Togli"), self._meno), (tr("Tipici"), self._tipici)):
            b = QPushButton(tr(t))
            b.clicked.connect(f)
            r.addWidget(b)
        q.addLayout(r)
        s.addWidget(w)

        s.addStretch(1)
        a = scorri(sx)
        a.setFixedWidth(402)
        l.addWidget(a)
        self.dis = Disegno()
        self.dis.spostato.connect(self._trascinato)
        l.addWidget(self.dis, 1)

    # ------------------------------------------------------------ modifiche
    def _riga(self, tab, tot):
        return tab.riga if 0 <= tab.riga < tot else tot - 1

    def _piu(self):
        c = self.comp.leggi()
        c.append([tr("Nuovo"), 20, round(self.r.m.p.fus_lunghezza * 0.3), 30, 20, 12, 0])
        self.cambiato.emit(dict(componenti=c))

    def _meno(self):
        c = self.comp.leggi()
        if c:
            c.pop(self._riga(self.comp, len(c)))
            self.cambiato.emit(dict(componenti=c))

    def _tipici(self):
        self.cambiato.emit(dict(componenti=componenti_tipici(self.r.m.p)))

    def _trascinato(self, i, x):
        c = [list(q) for q in self.r.m.p.componenti]
        c[i][2] = x
        self.cambiato.emit(dict(componenti=c))

    def _batteria(self):
        c = [list(q) for q in self.r.m.p.componenti]
        for q in c:
            if q[0] == self.b.batteria:
                q[2] = round(self.b.x_batteria)
                break
        self.cambiato.emit(dict(componenti=c))

    # ------------------------------------------------------------ risultati
    def mostra(self, r):
        self.r, p = r, r.m.p
        self.b = b = bilancio(r)
        for k, c in self.num.items():
            q = QSignalBlocker(c)
            c.setValue(getattr(p, k))
            del q
        self.comp.metti([list(c) for c in p.componenti])
        self.t.riempi([(tr(v.nome) + (tr(" (stima)") if v.stimata else ""), f"{n(v.massa, 0)} g", tr("{} mm", n(v.x, 0))) for v in b.voci] +
                      [(tr("Totale senza zavorra"), f"{n(b.massa, 0)} g", tr("{} mm", n(b.x, 0))), (tr("Baricentro voluto"), "", tr("{} mm", n(b.voluto, 0)))])
        piccola = max(1.0, 0.004 * b.massa)                             # sotto lo 0,4% del peso non conta
        if not np.isfinite(b.zavorra):
            t = tr("La zavorra in questa posizione non può correggere il baricentro: spostala più lontano.")
        elif b.zavorra < piccola:
            t = tr("<b>In equilibrio</b>: non serve zavorra.")
        else:
            t = tr("Servono <b>{} g di zavorra</b> a {} mm dal naso ({}).", n(b.zavorra, 0), n(b.x_zavorra, 0), tr('muso') if b.x_zavorra < b.voluto else tr('coda'))
        if b.batteria and b.zavorra >= piccola:
            t += tr(" Oppure sposta «{}» a {} mm", b.batteria, n(b.x_batteria, 0)) + ("." if b.batteria_ok else tr(", dove però non entra."))
        if abs(b.totale - p.massa) > 0.05 * p.massa:
            t += tr("<br>⚠ La massa in volo inserita è {} g, la somma delle parti {} g.", n(p.massa, 0), n(b.totale, 0))
        fuori = [tr(v.nome) for v in b.voci if not v.ok]
        if fuori:
            t += tr("<br>⚠ Non entra nella fusoliera: ") + ", ".join(fuori) + "."
        self.esito.setText(tr(t))
        self.b_bat.setEnabled(bool(b.batteria and b.batteria_ok and b.zavorra >= piccola))
        self.dis.mostra(r, b)

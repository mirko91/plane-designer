"""Scheda Parti mobili: si muovono i comandi e si vede che cosa si sposta, se tocca e che effetto ha."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from ..lingua import minuscola, tr
from ..calcolo.prestazioni import tratto_alettoni, tratto_flap, tratto_freni
from ..calcolo import ottimizza_mobili as O
from ..calcolo.mobili import aerofreno, controllo, effetto, gira, parti_mobili, sezione, sezione_freno, striscia_di, tocca
from .lavoro import Calcoli, aereo_di
from .moduli import Numero, Scelta
from .pagine import Tabella, colonne, n, riquadro
from .tema import GIUDIZIO, MODELLO, STACCATO
from .vista3d import ALA_MOBILE, Vista, muovi, tavola

VERSI = {"alettoni": (tr("a sinistra"), tr("a destra")), "equilibratore": (tr("su"), tr("giù")), "direzionale": (tr("a sinistra"), tr("a destra")), "flap": (tr("su"), tr("giù")), "freni": (tr("chiusi"), tr("aperti"))}


def confronto_mobili(o) -> list:
    """Righe (che cosa, prima, dopo) dell'ottimizzazione: solo le parti che il modello ha."""
    a, b, r = o.prima.p0, o.progetto, []
    deg = lambda v: f"{n(v, 0)}°"
    S = [{s.nome: s for s in x} for x in o.servi]
    if tratto_alettoni(a):
        nome = tr("Elevoni") if a.senza_coda else tr("Alettoni")
        r += [(tr("{}, da", nome), f"{n(a.alettone_da, 0)}%", f"{n(b.alettone_da, 0)}%"), (tr("Profondità di flap e ") + minuscola(nome) if tratto_flap(a) else tr("{}, profondità", nome), f"{n(a.flap_corda, 0)}%", f"{n(b.flap_corda, 0)}%"),
              (tr("{}, corsa", nome), deg(a.alettone_gradi), deg(b.alettone_gradi)), (tr("Rollio a {} m/s [°/s]", n(1.3 * o.dopo.Vs)), n(o.rollio[0], 0), n(o.rollio[1], 0))]
    if not a.senza_coda and tratto_flap(a):
        r += [(tr("Flap in {}", t), f"{n(getattr(a, k))}°", f"{n(getattr(b, k))}°") for k, t in (("flap_termica", tr("termica")), ("flap_veloce", tr("velocità"))) if getattr(a, k) != getattr(b, k)]
    for nome, campo in (("Equilibratore", "eq_corda"), ("Stabilizzatore mobile", None), ("Pannello coda a V", "eq_corda"), ("Direzionale", "dir_corda")):
        if nome in S[1]:
            if campo:
                r.append((tr("{}, profondità", nome), f"{n(100 * getattr(a, campo), 0)}%", f"{n(100 * getattr(b, campo), 0)}%"))
            r.append((tr("{}, corsa", nome), deg(S[0][nome].corsa), deg(S[1][nome].corsa)))
    if o.freni:
        r += [(tr("Aerofreni"), f"{n(a.freni_da, 0)}–{n(a.freni_a, 0)}%", f"{n(b.freni_da, 0)}–{n(b.freni_a, 0)}%"), (tr("Planata con aerofreni"), n(o.freni.prima[0]), n(o.freni.dopo[0]))]
    r += [(tr("Servo {} [kg·cm]", minuscola(tr(k))), n(S[0][k].richiesta), n(s.richiesta)) for k, s in S[1].items() if k in S[0]]
    return r


def motivi_mobili(o) -> str:
    """Perché queste misure, e che cosa non torna ancora."""
    p, x, out = o.progetto, o.note, []
    if tratto_alettoni(p):
        out.append(tr("Ala: {}°/s di rollio a 1,3 volte lo stallo, con meno resistenza e meno carico sui servi possibile.", n(o.rollio[1], 0)))
    if p.senza_coda:
        out.append(tr("Elevoni: {}° servono per arrivare allo stallo con il baricentro avanti.", n(o.cabra, 0)) if o.cabra <= p.alettone_gradi + 0.5 else
                   tr("Elevoni: {}° bastano per lo stallo con il baricentro indicato; di più farebbero avvitare il modello tutto cabrato. Con il baricentro molto avanti ne "
                      "servirebbero {}.", n(p.alettone_gradi, 0), n(o.cabra, 0)))
    elif "cabra" in x:
        out.append(tr("Elevatore: bastano {}° per {} con il baricentro avanti; il resto è margine.", n(o.cabra, 0), tr('volare piano') if p.config == 'Canard' else tr('arrivare allo stallo')))
    if (d := x.get("direzionale")) and d.serve:
        out.append(tr("Direzionale: {}° contro l'imbardata degli alettoni, {}° per tenere una scivolata.", n(d.alettoni, 0), n(d.scivolata, 0)) if d.alettoni >= 1 else
                   tr("Direzionale: {}° per tenere una scivolata; la corsa in più serve a virare o manovrare.", n(d.scivolata, 0)))
    if o.costo < 0.997:
        out.append(tr("Resistenza secondo la missione: −{}%.", n(100 * (1 - o.costo))))
    elif tratto_alettoni(p):
        out.append(tr("La resistenza cambia meno dello 0,3%: il guadagno sta in comandi e servi."))
    guai = {"rollio": tr("il rollio voluto non si raggiunge entro la corsa massima"), "cabra": tr("l'elevatore non basta: serve una coda più grande"), "direzione": tr("il direzionale non basta: serve una deriva più grande"),
            "coda": tr("la coda a V non basta: serve più grande")}
    out += [tr("⚠ Attenzione: {}.", guai[k]) for k, si in o.basta.items() if not si]
    if o.freni and not o.freni.basta:
        out.append(tr("⚠ Gli aerofreni non bastano per una planata ripida: falli più larghi."))
    out += [tr("⚠ Le misure nuove per {} facevano nascere un avviso: restano quelle di prima.", 'l’ala' if k == 'ala' else tr('la coda')) for k in o.scartati]
    out += [tr("⚠ {}: controlla lo spazio per muoversi, tocca prima di fine corsa.", k) for k in o.tocca]
    return "<br>".join(out)


class Modello(Vista):
    """Il modello intero con le parti mobili girate."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(340, 240)
        self.imposta("Libera")

    def imposta(self, nome):
        super().imposta(nome)
        if nome == "Libera":                                          # da dietro, dove si vedono i bordi d'uscita
            self.az, self.el, self.zoom = 148.0, 32.0, 1.15

    def mostra(self, r, aereo):
        self.ferme = None
        super().mostra(r)
        self.ferme, self.aereo = (self.maglia.facce, self.rada.facce), aereo

    def gira_parti(self, defl, freni=0.0):
        for M, F in zip((self.maglia, self.rada), self.ferme):
            M.facce = F                                               # si gira sempre dalla posizione neutra
            M.facce = muovi(M, self.aereo, defl, freni)
        self.update()

    def _annota(self, g, W, H):
        g.setPen(QColor(255, 255, 255, 200))
        g.drawText(16, H - 16, tr("Trascina per girare, rotella per ingrandire"))


class Taglio(QWidget):
    """Sezione alla cerniera: in alto il profilo intero, sotto l'ingrandimento."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(340, 240)
        self.z, self.gradi, self.corsa, self.area, self.titolo = None, 0.0, (0, 0), 0.0, ""

    def mostra(self, z, gradi, corsa, titolo):
        self.z, self.gradi, self.corsa, self.titolo = z, gradi, corsa, titolo
        self.area = tocca(z, gradi)
        self.update()

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        tavola(g, self.rect())
        if self.z is None:
            return
        W, H, z = self.width(), self.height(), self.z
        fissa, mobile, dito = QColor(MODELLO[0]), QColor(MODELLO[ALA_MOBILE]), QPen(QColor(255, 255, 255, 130), 1, Qt.DashLine)

        def disegna(R, centro, sc, fantasmi):
            g.save()
            g.setClipRect(R, Qt.IntersectClip)
            o = R.center()
            P = lambda A: QPolygonF([QPointF(o.x() + (x - centro[0]) * sc, o.y() - (y - centro[1]) * sc) for x, y in A])
            g.setPen(Qt.NoPen)
            g.setBrush(fissa)
            g.drawPolygon(P(z.fissa))
            g.setBrush(mobile)
            ora = P(gira(z.mobile, z.perno, self.gradi))
            g.drawPolygon(ora)
            g.setBrush(Qt.NoBrush)
            if fantasmi:
                g.setPen(dito)
                for k in self.corsa:
                    g.drawPolygon(P(gira(z.mobile, z.perno, k)))
            if self.area > 1e-3 * z.corda:
                g.setPen(Qt.NoPen)
                g.setBrush(QColor(STACCATO))
                g.drawPolygon(P(z.fissa).intersected(ora))
            g.setPen(QPen(QColor("white"), 1.5))
            g.setBrush(QColor(MODELLO[5]))
            q = P([z.perno])[0]
            g.drawEllipse(q, 4 if fantasmi else 6, 4 if fantasmi else 6)
            g.restore()
        c = z.corda
        alto = 0.40 * H
        disegna(QRectF(0, 26, W, alto), (z.x0 + c / 2, z.fissa[:, 1].mean()), min(0.88 * W / c, 0.9 * alto / (0.45 * c)), True)
        h = float(np.ptp(z.fissa[[0, -1], 1]))
        centro, vista = getattr(z, "vista", None) or ((z.perno[0] + 0.3 * h, z.perno[1] - 0.45 * h), 1.9 * h)
        disegna(QRectF(0, alto + 34, W, H - alto - 60), centro, (H - alto - 60) / max(vista, 2), False)
        g.setPen(QPen(QColor(255, 255, 255, 40), 1))
        g.drawLine(QPointF(0, alto + 30), QPointF(W, alto + 30))
        g.setPen(QColor(255, 255, 255, 230))
        g.drawText(14, 20, tr(self.titolo))
        g.drawText(14, H - 10, tr("ingrandimento alla cerniera") + (tr("  ·  qui tocca") if self.area > 1e-3 * c else ""))


class Mobili(QWidget):
    cambiato = Signal(dict)

    def __init__(self):
        super().__init__()
        self.r, self.a, self.parti, self.freno, self.vecchio = None, None, [], None, None
        sx, dx = colonne(self, 392)
        w, q = riquadro(tr("Comandi"))
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        self.c, self.val = {}, {}
        for i, (k, nome) in enumerate((("alettoni", tr("Alettoni")), ("equilibratore", tr("Equilibratore")), ("direzionale", tr("Direzionale")), ("flap", tr("Flap")), ("freni", tr("Aerofreni")))):
            s, v, e = QSlider(Qt.Horizontal), QLabel(), QLabel(nome)
            s.setAccessibleName(nome)
            s.valueChanged.connect(self._muovi)
            v.setFixedWidth(104)
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.c[k], self.val[k] = s, v
            for j, x in enumerate((e, s, v)):
                g.addWidget(x, i, j)
            s.nome = e
        q.addLayout(g)
        b = QHBoxLayout()
        self.centro, self.prova = QPushButton(tr("Tutto al centro")), QPushButton(tr("Muovi da solo"), checkable=True)
        self.prova.setToolTip(tr("Porta i comandi avanti e indietro per tutta la corsa, uno alla volta"))
        self.centro.clicked.connect(self._centra)
        self.prova.toggled.connect(self._prova)
        b.addWidget(self.centro)
        b.addWidget(self.prova)
        b.addStretch(1)
        q.addLayout(b)
        sx.addWidget(w)

        w, q = riquadro(tr("Ottimizza le parti mobili"))
        q.addWidget(QLabel(tr("Cerca la parte più piccola che fa il suo lavoro con una corsa ragionevole: meno coppia ai servi, comandi giusti già prima di costruire."), objectName="nota", wordWrap=True))
        b = QHBoxLayout()
        self.voluto = Numero(5, 600, 5, 0, "°/s")
        self.voluto.setFixedWidth(100)
        self.voluto.setToolTip(tr("Velocità di rollio a comando pieno, a 1,3 volte la velocità di stallo del modello. Si parte da un valore tipico per il tipo di modello"))
        self.voluto.setAccessibleName(tr("Rollio voluto"))
        self.voluto.valueChanged.connect(lambda _: setattr(self, "scelto", True))
        self.t_voluto = QLabel(tr("Rollio voluto"))
        b.addWidget(self.t_voluto)
        b.addWidget(self.voluto)
        b.addStretch(1)
        q.addLayout(b)
        self.b_ott = QPushButton(tr("Ottimizza le parti mobili"), objectName="primario")
        self.b_ott.clicked.connect(self._ottimizza)
        q.addWidget(self.b_ott)
        self.t_ott, self.n_ott = Tabella(["", tr("Ora"), tr("Proposta")]), QLabel(objectName="nota", wordWrap=True)
        self.n_ott.setTextFormat(Qt.RichText)
        self.b_usa = QPushButton(tr("Usa queste misure"))
        self.b_usa.setToolTip(tr("Scrive nel progetto misure, corse e leve dei servi. «Annulla» torna indietro"))
        self.b_usa.clicked.connect(self._usa)
        for c in (self.t_ott, self.n_ott, self.b_usa):
            q.addWidget(c)
            c.hide()
        sx.addWidget(w)

        w, q = riquadro(tr("Spazio per muoversi"))
        self.t = Tabella([tr("Parte"), tr("Serve"), tr("Libera"), tr("Smusso")])
        for i, testo in enumerate(("", tr("Quanto deve scendere con tutti i comandi sommati"), tr("Quanto scende prima di toccare la parte fissa"), tr("Inclinazione del fronte, sotto la cerniera"))):
            self.t.horizontalHeaderItem(i).setToolTip(tr(testo))
        q.addWidget(self.t)
        self.esito = QLabel(wordWrap=True)
        q.addWidget(self.esito)
        b = QHBoxLayout()
        self.gioco, self.smussi = Numero(0, 3, 0.1, 1, "mm"), QCheckBox(tr("Fronte smussato"), checked=True)
        self.gioco.setValue(0.5)
        self.gioco.setFixedWidth(86)
        self.gioco.valueChanged.connect(self._controlla)
        self.smussi.toggled.connect(self._controlla)
        b.addWidget(QLabel(tr("Gioco")))
        b.addWidget(self.gioco)
        b.addSpacing(10)
        b.addWidget(self.smussi)
        b.addStretch(1)
        q.addLayout(b)
        q.addWidget(QLabel(tr("La cerniera è sul dorso. Gioco e smusso qui servono a provare: nello STEP si scelgono all'esportazione. Le corse si cambiano nella scheda Servi."), objectName="nota", wordWrap=True))
        sx.addWidget(w)

        w, q = riquadro(tr("Effetto in volo"))
        b = QHBoxLayout()
        self.v = Numero(3, 80, 1, 0, "m/s")
        self.v.setFixedWidth(90)
        self.v.valueChanged.connect(self._effetto)
        b.addWidget(QLabel(tr("Velocità di volo")))
        b.addWidget(self.v)
        b.addStretch(1)
        q.addLayout(b)
        self.e = Tabella([tr("Partendo dal volo equilibrato"), ""])
        q.addWidget(self.e)
        self.guasto = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.guasto)
        sx.addWidget(w)
        sx.addStretch(1)

        self.m, self.taglio = Modello(), Taglio()
        dx.addWidget(self.m, 0, 0)
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        b = QHBoxLayout()
        self.quale, self.dove, self.t_dove = Scelta(), QSlider(Qt.Horizontal), QLabel()
        self.quale.setAccessibleName(tr("Parte mobile"))
        self.quale.setMinimumWidth(150)
        self.dove.setAccessibleName(tr("Posizione della sezione"))
        self.dove.setRange(0, 100)
        self.dove.setValue(50)
        self.t_dove.setFixedWidth(64)
        self.quale.currentIndexChanged.connect(self._sezione)
        self.dove.valueChanged.connect(self._sezione)
        b.addWidget(QLabel(tr("Sezione di")))
        b.addWidget(self.quale)
        b.addWidget(self.dove, 1)
        b.addWidget(self.t_dove)
        l.addLayout(b)
        l.addWidget(self.taglio, 1)
        dx.addWidget(w, 1, 0)
        dx.setRowStretch(0, 1)
        dx.setRowStretch(1, 1)
        self.calcoli = Calcoli(self)
        self.calcoli.fallito.connect(self.guasto.setText)
        self.ott, self.ricerca, self.scelto = None, Calcoli(self), False
        self.ricerca.fallito.connect(self._non_va)
        self.quiete = QTimer(self, singleShot=True, interval=120)
        self.quiete.timeout.connect(self._effetto)
        self.orologio = QTimer(self, interval=33)
        self.orologio.timeout.connect(self._avanza)
        self.tempo = 0.0

    # ------------------------------------------------------------ comandi
    def gradi(self):
        """Deflessioni [gradi] chieste dai comandi. Elevatore positivo in giù, come nel calcolo."""
        return {k: s.value() / 10 for k, s in self.c.items()}

    def _centra(self):
        self.prova.setChecked(False)
        for s in self.c.values():
            s.setValue(0)

    def _prova(self, si):
        self.tempo = 0.0
        (self.orologio.start if si else self.orologio.stop)()

    def hideEvent(self, e):
        self.prova.setChecked(False)
        super().hideEvent(e)

    def _avanza(self):
        """Ogni comando fa un giro completo in 2,4 secondi, poi tocca al successivo."""
        K = [k for k, s in self.c.items() if s.isEnabled()]
        self.tempo += 0.033
        i, u = divmod(self.tempo / 2.4, 1)
        for j, k in enumerate(K):
            x = float(np.sin(2 * np.pi * u)) if j == int(i) % len(K) else 0.0
            self.c[k].setValue(round(x * (self.c[k].maximum() if x > 0 else -self.c[k].minimum())))

    def _muovi(self, *_):
        if self.a is None:
            return
        d = self.gradi()
        for k, v in d.items():
            self.val[k].setText(f"{n(abs(v), 0)}° {VERSI[k][v > 0]}" if abs(v) >= 0.5 else tr(VERSI[k][0]) if k == "freni" else tr("al centro"))
        self.defl = self.a.deflessioni(*np.radians([d[k] for k in ("alettoni", "equilibratore", "direzionale", "flap")]))
        self.m.gira_parti(self.defl, np.radians(d["freni"]))
        self._sezione()
        self.quiete.start()

    # ------------------------------------------------------------ sezione e spazio
    def _sezione(self, *_):
        i = self.quale.currentIndex()
        parti = self.parti + ([self.freno] if self.freno else [])
        if self.a is None or not 0 <= i < len(parti):
            return
        m = parti[i]
        s = m.a + (m.b - m.a) * (0.02 + 0.96 * self.dove.value() / 100)
        self.t_dove.setText(tr("{} mm", format(s, ".0f")))
        if m is self.freno:
            g = self.gradi()["freni"]
            self.taglio.mostra(sezione_freno(m, s), -g, (0, -m.corsa), tr("Aerofreno: {}° su", n(g, 0)) if g >= 0.5 else tr("Aerofreno: chiuso"))
            return
        g = float(np.degrees(self.defl[self.strisce[i]]))
        z = sezione(m, s, self.gioco.value(), self.smussi.isChecked())
        self.taglio.mostra(z, g, (-m.corsa, m.corsa), f"{tr(m.nome)}: {n(abs(g), 0)}° {tr('giù') if g > 0 else tr('su')}" if abs(g) >= 0.5 else tr("{}: neutro", m.nome))

    def _controlla(self, *_):
        if self.r is None:
            return
        C = controllo(self.r, self.gioco.value(), self.smussi.isChecked(), self.parti)
        self.t.riempi([(c.parte.nome, f"{c.serve:.0f}°", f"{c.libera:.0f}°", f"{c.parte.smusso if self.smussi.isChecked() else 0:.0f}°") for c in C])
        guai = [tr("{}: tocca dopo {}°, ne servono {}.", c.parte.nome, format(c.libera, ".0f"), format(c.serve, ".0f")) for c in C if c.libera < c.serve - 0.5]
        tocca_ = bool(guai)
        guai += [tr("{}: in pianta la cerniera è dritta, ma in altezza segue il dorso e si scosta di {} mm da una retta (a {} mm dalla radice). Una cerniera rigida si "
                    "inceppa, il nastro si adatta: altrimenti dividila in due pezzi o falla finire lì.", c.parte.nome, n(c.parte.scarto, 1), format(c.parte.piega, ".0f")) for c in C if not c.dritta]
        self.esito.setText("\n".join(guai) or tr("Tutte le parti hanno spazio per la corsa intera e la cerniera dritta."))
        self.esito.setStyleSheet(f"color:{GIUDIZIO[0 if tocca_ else 1 if guai else 2]}")
        self._sezione()

    # ------------------------------------------------------------ ottimizzazione
    def _ottimizza(self):
        if self.r is None:
            return
        self._esito(None)
        self.b_ott.setEnabled(False)
        p, v = self.r.p0.copia(), self.voluto.value() if self.scelto and tratto_alettoni(self.r.m.p) else None
        self.ricerca.chiedi(lambda av: O.ottimizza_mobili(p, v, av), self._trovato, True)

    def _trovato(self, o):
        self.b_ott.setEnabled(True)
        if self.r is not None and o.prima.p0.a_dict() == self.r.p0.a_dict():      # intanto il progetto può essere cambiato
            self._esito(o)

    def _non_va(self, testo):
        self.b_ott.setEnabled(True)
        self.n_ott.setText(tr(testo))
        self.n_ott.setVisible(bool(testo))

    def _esito(self, o):
        self.ott = o
        for c in (self.t_ott, self.n_ott, self.b_usa):
            c.setVisible(o is not None)
        if o is None:
            return
        righe = confronto_mobili(o)
        self.t_ott.riempi(righe)
        cambia = any(a != b for _, a, b in righe)
        self.b_usa.setVisible(cambia)
        self.n_ott.setText(motivi_mobili(o) if cambia else tr("Le parti mobili vanno già bene così.<br>") + motivi_mobili(o))

    def _usa(self):
        d = O.cambiati(self.ott)
        self._esito(None)
        self.cambiato.emit(d)

    # ------------------------------------------------------------ effetto
    def _effetto(self, *_):
        if self.a is None:
            return
        a, V, d = self.a, self.v.value(), self.gradi()
        self.calcoli.chiedi(lambda: effetto(a, V, **d), self._pronto)

    def _pronto(self, e):
        self.guasto.setText("")
        verso = lambda v, su, giu, d=0: "0" if abs(v) < 0.5 * 10**-d else f"{n(abs(v), d)} {su if v > 0 else giu}"
        self.e.riempi([(tr("Velocità di rollio [°/s]"), verso(e.rollio, tr("a destra"), tr("a sinistra"))),
                       (tr("Spinta iniziale in beccheggio [°/s²]"), verso(e.becca, tr("a cabrare"), tr("a picchiare"))),
                       (tr("Spinta iniziale in imbardata [°/s²]"), verso(e.imbarda, tr("a destra"), tr("a sinistra"))),
                       (tr("Portanza rispetto al peso"), tr("{} volte", n(e.n, 2))),
                       (tr("Resistenza in più (CD)"), n(e.dCD, 4))])

    prima = staticmethod(aereo_di)                                   # (r, avanza)

    def mostra(self, r):
        self.r, p = r, r.m.p
        self.a = aereo_di(r)
        if self.ott is not None and self.ott.prima.p0.a_dict() != r.p0.a_dict():
            self._esito(None)
        if self.vecchio != (p.nome, p.categoria):
            self.scelto = False
        for c in (self.voluto, self.t_voluto):
            c.setVisible(tratto_alettoni(p) is not None)
        self.t_voluto.setText(tr("Rollio voluto a {} m/s", n(1.3 * r.Vs)))
        if not self.scelto:
            b = QSignalBlocker(self.voluto)
            self.voluto.setValue(round(O.rollio_tipico(r)))
            del b
        self.parti = parti_mobili(r)
        self.freno = aerofreno(r)
        self.strisce = [striscia_di(self.a, m) for m in self.parti]
        self.m.mostra(r, self.a)
        lim = np.degrees(self.a.corse())
        flap = 0 if not any(m.nome == "Flap" for m in self.parti) else max((m.corsa for m in self.parti if m.nome == "Flap"), default=0)
        for (k, s), v in zip(self.c.items(), map(float, (*lim, flap, p.freni_gradi if tratto_freni(p) else 0))):
            s.blockSignals(True)
            if k == "alettoni" and not (p.senza_coda or tratto_alettoni(p)) or k == "direzionale" and p.deriva_fissa:
                v = 0.0
            s.setRange(-150 if k == "flap" and v else 0 if k == "freni" else -round(10 * v), round(10 * v))
            s.setEnabled(v > 0)
            s.nome.setEnabled(v > 0)
            s.blockSignals(False)
        self.c["alettoni"].nome.setText(tr("Rollio") if p.senza_coda else tr("Alettoni"))
        self.c["equilibratore"].nome.setText(tr("Beccheggio") if p.senza_coda else tr("Equilibratore"))
        nomi = [m.nome for m in self.parti] + ([self.freno.nome] if self.freno else [])
        if nomi != [self.quale.itemText(i) for i in range(self.quale.count())]:
            self.quale.blockSignals(True)
            self.quale.clear()
            self.quale.addItems(nomi)
            self.quale.blockSignals(False)
        V = round(self.a.Vrif)
        if self.vecchio != (p.nome, p.categoria) or not self.v.value() > 3:
            self.vecchio = p.nome, p.categoria
            self.v.blockSignals(True)
            self.v.setValue(V)
            self.v.blockSignals(False)
        self._muovi()
        self._controlla()

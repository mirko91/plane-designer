"""Scheda Prove di volo: le stesse manovre automatiche con tre baricentri o tre carichi alari, in tabella e in grafici sovrapposti."""
import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QWidget

from ..lingua import tr
from ..calcolo.avanzamento import tratto
from ..calcolo.prove import VIRATA, esegui
from .lavoro import Calcoli, aereo_di
from .moduli import Numero, Scelta
from .pagine import Tabella, colonne, n, riquadro, zona
from .tema import GIUDIZIO, SERIE, Grafico

GRIGIO = "#8593a1"
NOTA = tr("Aria ferma, motore spento, nessun aiuto dell'elettronica. Flap di crociera. Ogni versione è ricompensata per la sua velocità di massima efficienza.")


def _oscilla(q):
    """Come finisce un colpo di comando, in poche parole."""
    if q.esito == "diverge":
        return tr("non torna")
    if q.esito == "cresce":
        return tr("oscilla sempre di più") if q.zeta < -0.01 else tr("oscilla senza calare")
    return tr("oscilla a lungo") if q.zeta is not None and q.zeta < 0.03 else tr("torna da solo")


def righe(vv):
    """Righe della tabella: (nome, testi per versione, valori da confrontare o None, verso: 1 meglio alto, -1 meglio basso)."""
    f = lambda x, d=1, u="": "–" if x is None or not np.isfinite(x) else n(x, d) + u
    R = []

    def riga(nome, testo, valore=None, verso=0):
        R.append((nome, [testo(v) for v in vv], [valore(v) for v in vv] if valore else None, verso))
    riga(tr("Margine statico"), lambda v: f(100 * v.ms, 1, "%"))
    riga(tr("Massa e carico alare"), lambda v: f"{f(1000 * v.massa, 0, ' g')}, {f(v.carico, 1, ' g/dm²')}")
    riga(tr("Efficienza massima"), lambda v: tr("{} a {}", f(v.planata.LD_max), f(v.planata.V_eff, 1, ' m/s')), lambda v: round(v.planata.LD_max, 1), 1)
    riga(tr("Caduta minima"), lambda v: tr("{} a {}", f(v.planata.caduta_min, 2), f(v.planata.V_min, 1, ' m/s')), lambda v: round(v.planata.caduta_min, 2), -1)
    riga(tr("Elevatore: reazione"), lambda v: f(v.equilibratore.g, 2, " g"))
    riga(tr("Dopo il colpo"), lambda v: _oscilla(v.equilibratore))
    riga(tr("Scarto dimezzato in"), lambda v: f(v.equilibratore.meta if v.equilibratore.esito == "torna" else None, 1, " s"),
         lambda v: round(v.equilibratore.meta, 1) if v.equilibratore.esito == "torna" and v.equilibratore.meta else None, -1)
    riga(tr("Periodo dell'onda"), lambda v: f(v.equilibratore.periodo, 1, " s"))
    riga(tr("Scodinzolio: smorzamento"), lambda v: f(v.direzionale.zeta, 2) if v.direzionale.zeta is not None else _oscilla(v.direzionale), lambda v: round(v.direzionale.zeta, 2) if v.direzionale.zeta is not None else None, 1)
    riga(tr("Scodinzolio: periodo"), lambda v: f(v.direzionale.periodo, 2, " s"))
    riga(tr("Virata lasciata libera"), lambda v: tr("{}° → {}° in {}", f(VIRATA, 0), f(v.virata.finale, 0), f(v.virata.t[-1], 0, ' s')))
    riga(tr("Velocità di stallo"), lambda v: f(v.stallo.V, 1, " m/s") if v.stallo.stalla else tr("non stalla"), lambda v: round(v.stallo.V, 1) if v.stallo.stalla else None, -1)
    riga(tr("Lo stallo comincia al"), lambda v: "–" if v.stallo.dove is None else f"{n(100 * v.stallo.dove, 0)}% ({zona(v.stallo.dove)})")
    riga(tr("Secondo il calcolo"), lambda v: "–" if v.stallo.calcolo.dove is None else f"{n(100 * v.stallo.calcolo.dove, 0)}%")
    riga(tr("Ala che cade allo stallo"), lambda v: f(v.stallo.ala, 0, "°"), lambda v: round(v.stallo.ala) if v.stallo.stalla else None, -1)
    riga(tr("Quota persa allo stallo"), lambda v: f(v.stallo.persa, 1, " m") if v.stallo.ripreso or not v.stallo.stalla else tr("non riprende"), lambda v: round(v.stallo.persa, 1) if v.stallo.stalla and v.stallo.ripreso else None, -1)
    riga(tr("Velocità di rollio (15-60°)"), lambda v: f(v.rollio.media, 0, "°/s"), lambda v: round(v.rollio.media), 1)
    riga(tr("Tempo per 45° di rollio"), lambda v: f(v.rollio.tempo, 2, " s"), lambda v: round(v.rollio.tempo, 2) if v.rollio.tempo else None, -1)
    return R


def riassunto(vv, cosa):
    """Che cosa si guadagna e che cosa si perde passando dalla prima all'ultima versione."""
    a, b = vv[0], vv[-1]
    su, giu = [], []

    def metti(x, y, meglio_alto, aumenta, cala, soglia=0.03):
        if x is None or y is None or not np.isfinite([x, y]).all() or abs(y - x) < soglia * abs(x):
            return
        (su if (y > x) == meglio_alto else giu).append(aumenta if y > x else cala)
    metti(a.planata.LD_max, b.planata.LD_max, True, tr("efficienza più alta"), tr("efficienza più bassa"), 0.01)
    metti(a.planata.caduta_min, b.planata.caduta_min, False, tr("scende più in fretta"), tr("scende più piano"), 0.01)
    metti(a.stallo.V, b.stallo.V, False, tr("stalla a velocità più alta"), tr("stalla a velocità più bassa"), 0.02)
    metti(a.stallo.persa, b.stallo.persa, False, tr("perde più quota nello stallo"), tr("perde meno quota nello stallo"), 0.15)
    if a.equilibratore.esito == b.equilibratore.esito == "torna":
        metti(a.equilibratore.meta, b.equilibratore.meta, False, tr("le onde si spengono più piano"), tr("le onde si spengono prima"), 0.1)
    metti(a.rollio.media, b.rollio.media, True, tr("rollio più svelto"), tr("rollio più lento"))
    da = tr("Portando indietro il baricentro") if cosa == "cg" else tr("Aumentando il carico alare")
    t = [f"{da}. " + " ".join(x + "." for x in ((tr("<b>Meglio:</b> ") + ", ".join(su)) if su else "", (tr("<b>Peggio:</b> ") + ", ".join(giu)) if giu else "") if x)] if su or giu else [tr("{} cambia poco.", da)]
    x, y = a.equilibratore.g, b.equilibratore.g
    if abs(y / x - 1) > 0.05:
        t.append(tr("All'elevatore il modello reagisce il {}% {}.", n(100 * abs(y / x - 1), 0), tr('di più') if y > x else tr('di meno')))
    male = [v.nome for v in vv if v.equilibratore.esito == "diverge"]
    if male:
        t.append(tr("<b>Attenzione:</b> con {} il muso non torna da solo: in volo va corretto di continuo.", ' e '.join(male)))
    p = next(v for v in vv if v.progetto).stallo
    if p.dove is not None:
        cade = tr("; l'ala cade di {}°", n(p.ala, 0))
        t.append(tr("Nel progetto lo stallo comincia {}, al {}% della semiala{}", zona(p.dove), n(100 * p.dove, 0), cade) + (tr(": prova più svergolo negativo o una punta più larga.") if p.dove > 0.65 else "."))
    return " ".join(t)


class Prove(QWidget):
    cambiato = Signal(dict)

    def __init__(self):
        super().__init__()
        self.r, self.vv, self.fatte = None, None, None
        self.calcoli = Calcoli(self)
        self.calcoli.fallito.connect(self._fallito)
        s, d = colonne(self, 300)
        w, q = riquadro(tr("Che cosa confronti"))
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        self.cosa, self.passo = Scelta(), Numero(1, 100, 1, 0)
        self.cosa.addItem(tr("Baricentro"), "cg")
        self.cosa.addItem(tr("Carico alare"), "massa")
        self.cosa.activated.connect(self._cosa)
        self.passo.setAccessibleName(tr("Passo tra le versioni"))
        self.passo.valueChanged.connect(self._stato)
        for i, (t, c) in enumerate(((tr("Confronta"), self.cosa), (tr("Passo delle prove"), self.passo))):
            g.addWidget(QLabel(tr(t)), i, 0)
            g.addWidget(c, i, 1)
        q.addLayout(g)
        self.t_vers = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.t_vers)
        self.vai = QPushButton(tr("Esegui le prove"), objectName="primario")
        self.vai.clicked.connect(self._vai)
        q.addWidget(self.vai)
        self.nota = QLabel(tr(NOTA), objectName="nota", wordWrap=True)
        q.addWidget(self.nota)
        s.addWidget(w)
        self.w_esito, q = riquadro(tr("Che cosa cambia"))
        self.esito = QLabel(wordWrap=True, textFormat=Qt.RichText)
        q.addWidget(self.esito)
        s.addWidget(self.w_esito)
        w, q = riquadro(tr("Le sei prove"))
        self.spiega = QLabel(wordWrap=True, textFormat=Qt.RichText)
        q.addWidget(self.spiega)
        s.addWidget(w)
        s.addStretch(1)
        self.w_t, q = riquadro(tr("Risultati a confronto"))
        self.t = Tabella([""])
        q.addWidget(self.t)
        q.addWidget(QLabel(tr("In verde il valore migliore della riga; le righe senza colore dipendono da cosa cerchi."), objectName="nota", wordWrap=True))
        d.addWidget(self.w_t, 0, 0, 1, 2)
        self.g_p = Grafico(tr("Planata"), "V [m/s]", tr("caduta [m/s]"), cifre=(1, 2))
        self.g_p.w.invertY(True)
        self.g_e = Grafico(tr("Colpo di elevatore: scarto del muso"), tr("tempo [s]"), tr("gradi"), cifre=(1, 1))
        self.g_d = Grafico(tr("Colpo di direzionale: derapata"), tr("tempo [s]"), tr("gradi"), cifre=(1, 1))
        self.g_v = Grafico(tr("Virata lasciata libera da {}°", n(VIRATA, 0)), tr("tempo [s]"), tr("inclinazione [°]"), cifre=(1, 1))
        self.g_s = Grafico(tr("Stallo: quota persa"), tr("tempo dallo stallo [s]"), tr("quota [m]"), cifre=(1, 1))
        self.g_r = Grafico(tr("Rollio a fondo corsa"), tr("tempo [s]"), tr("inclinazione [°]"), cifre=(2, 0))
        self.g_o = Grafico(tr("Dove comincia lo stallo: quanto lavora ogni tratto d'ala quando il primo arriva al limite"), tr("posizione [% semiala]"), tr("cl / clmax [%]"), cifre=(0, 0))
        self.grafici = (self.g_p, self.g_e, self.g_d, self.g_v, self.g_s, self.g_r, self.g_o)
        for i, c in enumerate(self.grafici):
            d.addWidget(c, 1 + i // 2, i % 2, 1, 2 if c is self.g_o else 1)
            c.setMinimumHeight(230)
        for i in (0, 1):
            d.setColumnStretch(i, 1)
        self.w_vuoto, q = riquadro(tr("Risultati"))
        q.addWidget(QLabel(tr("Premi «Esegui le prove»: il programma fa volare tre versioni del modello con gli stessi comandi e ne confronta prestazioni, stabilità e stallo. Dura una decina di secondi."),
                           objectName="nota", wordWrap=True))
        q.addStretch(1)
        d.addWidget(self.w_vuoto, 5, 0, 1, 2)
        self._mostra_risultati(False)
        self._spiega(None)

    # ------------------------------------------------------------ dati
    def mostra(self, r):
        nuovo = self.r is None or self.r.p0.categoria != r.p0.categoria or abs(self.r.p0.apertura - r.p0.apertura) > 1
        self.r = r
        if nuovo:
            self._passo_giusto()
        self._stato()

    def _cosa(self, *_):
        self._passo_giusto()
        self._stato()

    def _passo_giusto(self):
        """Passo di partenza adatto al modello: 5% della corda media, oppure un quinto del carico alare."""
        cg = self.cosa.currentData() == "cg"
        w = self.r.m.w
        carico = self.r.m.p.massa / (100 * w.S)
        self.passo.blockSignals(True)
        self.passo.setDecimals(0 if cg or carico > 25 else 1)
        self.passo.setSuffix(" mm" if cg else " g/dm²")
        self.passo.setRange(1, max(50 * w.cma * 4, 2) if cg else 0.6 * carico)
        self.passo.setValue(max(50 * w.cma, 1) if cg else 0.2 * carico)
        self.passo.blockSignals(False)

    def _scelta(self):
        return self.cosa.currentData(), self.passo.value()

    def _stato(self, *_):
        if self.r is None:
            return
        cosa, k = self._scelta()
        if cosa == "cg":
            c = 1000 * self.r.m.cg
            self.t_vers.setText(tr("Baricentro a {}, <b>{}</b> e {} mm, con margine statico {}.", n(c - k, 0), n(c, 0), n(c + k, 0), ', '.join(n(100 * (self.r.m.ms - j * k / 1000 / self.r.m.w.cma)) + '%' for j in (-1, 0, 1))))
        else:
            c, S = self.r.m.p.massa / (100 * self.r.m.w.S), 100 * self.r.m.w.S
            self.t_vers.setText(tr("Carico alare {}, <b>{}</b> e {} g/dm², cioè {} g.", n(c - k), n(c), n(c + k), ', '.join(n((c + j * k) * S, 0) for j in (-1, 0, 1))))
        if not self.calcoli.occupata:
            vecchie = self.vv is not None and self.fatte != (self.r, cosa, k)
            self.vai.setText(tr("Rifai le prove") if vecchie else tr("Esegui le prove"))
            self.nota.setText(tr("Il progetto o le versioni sono cambiati: i risultati qui accanto sono di prima.") if vecchie else tr(NOTA))

    def _vai(self):
        if self.calcoli.occupata:
            self.calcoli.lavoro.ferma = True                          # si ferma al prossimo passo dell'avanzamento
            return
        r, (cosa, k) = self.r, self._scelta()
        self.vai.setText(tr("Interrompi"))
        self.calcoli.chiedi(lambda av: ((r, cosa, k), esegui(aereo_di(r, tratto(av, 0, 0.05)), cosa, k, tratto(av, 0.05, 1))), self._pronto, True)
        self.calcoli.lavoro.finished.connect(self._stato, Qt.QueuedConnection)

    def _fallito(self, t):
        self.nota.setText(t or tr("Prove interrotte."))
        self.vai.setText(tr("Esegui le prove"))

    # ------------------------------------------------------------ risultati
    def _mostra_risultati(self, si):
        self.w_esito.setVisible(si)
        self.w_vuoto.setVisible(not si)
        for w in (self.w_t, *self.grafici):
            w.setVisible(si)

    def _spiega(self, q):
        eq = f"{n(q.equilibratore)}° " if q else ""
        di = tr("una raffica di lato di 5°") if q and not q.direzionale else tr("direzionale {}° per 0,3 s", n(q.direzionale)) if q else tr("direzionale per 0,3 s")
        self.spiega.setText(tr("<p><b>Planata:</b> equilibrio a undici velocità.</p><p><b>Elevatore:</b> {}a cabrare per 0,3 s, poi mani ferme.</p><p><b>Scodinzolio:</b> {}, poi "
                               "mani ferme.</p><p><b>Virata:</b> inclinato di {}° e lasciato libero per 20 s.</p><p><b>Stallo:</b> si tira piano, si aspetta mezzo secondo e si "
                               "lascia. Un disturbo di 10°/s mostra se cade d'ala.</p><p><b>Rollio:</b> comando a fondo corsa.</p>", eq, di, n(VIRATA, 0)))

    def _pronto(self, q):
        self.fatte, self.vv = q
        vv, cosa = self.vv, self.fatte[1]
        self._mostra_risultati(True)
        self._spiega(vv[0].gradi)
        self.esito.setText(riassunto(vv, cosa))
        self.t.setColumnCount(1 + len(vv))
        self.t.setHorizontalHeaderLabels(["", *(tr(v.nome) + (tr(" (progetto)") if v.progetto else "") for v in vv)])
        R = righe(vv)
        self.t.riempi([(nome, *testi) for nome, testi, _, _ in R])
        for i, (_, _, x, verso) in enumerate(R):
            if x is None or any(k is None for k in x) or max(x) == min(x):
                continue
            for j, k in enumerate(x):
                if k == (max(x) if verso > 0 else min(x)):
                    self.t.item(i, j + 1).setForeground(QColor(GIUDIZIO[2]))
        for g in self.grafici:
            g.pulisci()
        self.g_d.titolo.setText(tr("Colpo di direzionale: derapata") if vv[0].direzionale.timone else tr("Raffica di lato: derapata"))
        for v, c in zip(vv, SERIE):
            k = dict(tratto=not v.progetto)
            self.g_p.linea(v.planata.V, v.planata.caduta, c, v.nome, **k)
            for g, q, y in ((self.g_e, v.equilibratore, "y"), (self.g_d, v.direzionale, "y"), (self.g_v, v.virata, "y"), (self.g_s, v.stallo, "z"), (self.g_r, v.rollio, "y")):
                if g is self.g_s and not q.stalla:
                    continue
                o = q.t >= (-1.0 if g is self.g_s else 0.0)
                g.linea(q.t[o][::4], getattr(q, y)[o][::4], c, v.nome, **k)
        for v, c in zip(vv, SERIE):
            if v.stallo.lungo:
                self.g_o.linea(100 * v.stallo.lungo[0], 100 * v.stallo.lungo[1], c, tr("{}, in volo", v.nome), not v.progetto)
            if v.progetto and v.stallo.calcolo.lungo:
                self.g_o.linea(100 * v.stallo.calcolo.lungo[0], 100 * v.stallo.calcolo.lungo[1], GRIGIO, tr("calcolo senza volare"), True)
        if self.g_o.curve:
            self.g_o.linea([0, 100], [100, 100], GRIGIO, None, spessore=1)
        for g in (self.g_e, self.g_d):
            g.linea([0, max(x[-1] for _, x, _ in g.curve)], [0, 0], GRIGIO, None, spessore=1)
        for g in self.grafici:
            g.spazio()

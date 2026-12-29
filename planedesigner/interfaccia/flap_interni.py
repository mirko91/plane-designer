"""Scheda Flap interni: nei modelli senza coda, se un flap cabra o picchia secondo la lunghezza, e i settaggi da cui partire prima di costruire."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPolygonF
from PySide6.QtWidgets import QGraphicsPolygonItem, QLabel, QPushButton, QWidget

from ..lingua import tr
from ..calcolo import flap_interni as F
from ..calcolo.esporta import stazioni
from ..calcolo.mobili import corsa
from .pagine import Tabella, colonne, n, riquadro
from .tema import INCHIOSTRO, SERIE, STACCATO, Grafico
from .virata import cursore

COLORI = {"cabra": SERIE[0], "neutro": "#8593a1", "picchia": SERIE[1]}
DICE = {"cabra": tr("alza il muso"), "neutro": tr("non sposta il muso"), "picchia": tr("abbassa il muso")}
GRADI = "#a9b4bf", INCHIOSTRO, "#5d6b79"                          # lento, crociera, veloce


def segno(v, d=1):
    return ("+" if round(v, d) > 0 else "") + n(v, d)


def _prepara(r, avanza):
    if r.m.p.senza_coda and getattr(r, "flap_interni", None) is None:
        r.flap_interni = F.studia(r, avanza)


class FlapInterni(QWidget):
    cambiato = Signal(dict)
    prima = staticmethod(_prepara)

    def __init__(self):
        super().__init__()
        self.r = self.s = None
        s, d = colonne(self, 400)
        self.vuota = QLabel(tr("Questa scheda serve ai modelli senza coda. Con la coda il momento dei flap lo compensa l'elevatore: guarda le schede Radio e Parti mobili."),
                            objectName="nota", wordWrap=True)
        s.addWidget(self.vuota)
        self.w_l, q = riquadro(tr("Lunghezza del flap"))
        self.t_l, self.c_l = cursore(tr("Lunghezza del flap"), self._lunghezza, 10, 90, 40)
        self.c_l.setToolTip(tr("Prova qualunque lunghezza: il progetto non cambia"))
        self.v_l, self.n_l = QLabel(wordWrap=True), QLabel(objectName="nota", wordWrap=True)
        for c in (self.t_l, self.c_l, self.v_l, self.n_l):
            q.addWidget(c)
        s.addWidget(self.w_l)
        self.w_f, q = riquadro(tr("Settaggi proposti"))
        self.t_f = Tabella([tr("Fase"), tr("Flap"), tr("Elevoni"), tr("Resistenza")])
        self.v_b, self.n_f = QLabel(wordWrap=True), QLabel(objectName="nota", wordWrap=True)
        self.b_usa = QPushButton(objectName="primario")
        self.b_usa.setToolTip(tr("Scrive nel progetto flap, fasi di volo e butterfly: li trovi nel simulatore e nella scheda Radio"))
        self.b_usa.clicked.connect(lambda: self.cambiato.emit(F.campi(self.s)))
        for c in (self.t_f, self.v_b, self.n_f, self.b_usa):
            q.addWidget(c)
        s.addWidget(self.w_f)
        self.w_p, q = riquadro(tr("Butterfly con flap di altre lunghezze"))
        self.t_p = Tabella([tr("Flap fino a"), tr("Flap giù"), tr("Elevoni su"), tr("Planata")])
        self.n_p = QLabel(objectName="nota", wordWrap=True)
        self.b_lun = QPushButton()
        self.b_lun.clicked.connect(lambda: self.cambiato.emit(F.allunga(self.s, self.s.consiglio.fino)))
        for c in (self.t_p, self.n_p, self.b_lun):
            q.addWidget(c)
        s.addWidget(self.w_p)
        self.n_c = QLabel(tr("Fino a 20° le forze vengono da reticolo e polari al Reynolds di ogni striscia; oltre, il flusso è staccato e gli angoli sono una stima. La lunghezza neutra può "
                          "sbagliare di circa il 5% della semiala. Sono valori di partenza: il butterfly si prova in quota."), objectName="nota", wordWrap=True)
        s.addWidget(self.n_c)
        s.addStretch(1)
        self.g_a = Grafico(tr("Che cosa fa il flap, secondo dove finisce"), tr("apertura [mm]"), "mm", proporzioni=True, lettura=False)
        self.g_a.w.invertY(True)
        self.g_m = Grafico(tr("Momento di 10° di flap a portanza uguale"), tr("il flap finisce al [% semiala]"), tr("ΔCm (positivo = cabra)"), cifre=(0, 4))
        self.g_b = Grafico(tr("Butterfly: elevoni che lo equilibrano"), tr("flap in giù [°]"), tr("elevoni in su [°]"), cifre=(0, 1))
        d.addWidget(self.g_a, 0, 0, 1, 2)
        d.addWidget(self.g_m, 1, 0)
        d.addWidget(self.g_b, 1, 1)
        for i in (0, 1):
            d.setColumnStretch(i, 1)
            d.setRowStretch(i, 1)

    def mostra(self, r):
        self.r, self.s = r, getattr(r, "flap_interni", None)
        si = self.s is not None
        self.vuota.setVisible(not si)
        for w in (self.w_l, self.w_f, self.w_p, self.n_c, self.g_a, self.g_m, self.g_b):
            w.setVisible(si)
        if not si:
            return
        s, p = self.s, self.s.p
        b = QSignalBlocker(self.c_l)
        self.c_l.setRange(int(p.flap_da) + 3, int(p.alettone_a))
        self.c_l.setValue(round(100 * s.tratto[1]))
        del b
        self._settaggi()
        self._prove()
        self._momento()
        self._butterfly()
        self._lunghezza()

    # ------------------------------------------------------------ testi
    def _settaggi(self):
        s, q = self.s, self.s.butterfly.scelto
        nomi = {f.nome: f for f in s.fasi}
        righe = [(k, f"{segno(f.flap, 0)}°", f"{segno(f.elevoni)}°" if abs(f.elevoni) >= 0.05 else "0°", f"−{n(100 * f.guadagno, 0)}%" if f.guadagno > 0 else tr("uguale")) for k, f in nomi.items()]
        if q:
            righe.append((tr("butterfly"), f"{segno(q.flap, 0)}°", f"{segno(q.elevoni)}°", tr("planata {}", n(q.planata))))
        self.t_f.riempi(righe)
        o = s.butterfly
        if q:
            mm = 1000 * o.dCm * s.a.c / (s.a.massa * 9.80665 / (0.5 * s.a.rho * o.V**2 * s.a.S))
            t = (tr("<b>Butterfly a {} m/s:</b> flap {}° in giù, elevoni {}° in {} rispetto al volo normale. Un grado di elevoni vale come {} mm di baricentro.", n(o.V), n(q.flap, 0), n(abs(q.elevoni)), 'su' if q.elevoni <= 0 else 'giù', n(mm)))
            if np.isfinite(o.dV):
                t += tr(" Con soli 0,5° in più verso l'alto il modello rallenta di {} m/s: regola a passi di 0,2°.", n(abs(o.dV)))
            serve, c = -q.assoluto, corsa(s.p, "Elevone")
            if serve > c:
                t += (tr(" Contando l'assetto di volo, gli elevoni salgono a <b>{}°</b>, ma la corsa prevista è {}°: prepara leve, servi e gioco della cerniera per arrivarci, "
                         "con qualche grado in più per il rollio.", n(serve, 0), n(c, 0)))
        else:
            t = tr("<b>Butterfly: non si equilibra.</b> Con flap così lunghi gli elevoni finiscono la corsa prima di pareggiare il momento.")
        self.v_b.setText(tr(t))
        note = [tr("Positivo = in giù; gli elevoni sono la correzione rispetto al flap a zero. Un flap che rende meno dell'1% non viene proposto.")]
        if "termica" not in nomi:
            note.append(tr("Alla caduta minima l'ala è già vicina allo stallo: nessun flap per la termica."))
        self.n_f.setText(" ".join(note))
        self.b_usa.setText(tr("Usa questi settaggi") if s.acceso else tr("Metti i flap fino al {}% con questi settaggi", n(100 * s.tratto[1], 0)))

    def _prove(self):
        s, c = self.s, self.s.consiglio
        self.t_p.riempi([(f"{n(100 * q.fino, 0)}%" + (" ◂" if q is c else ""), *((f"{n(q.b.scelto.flap, 0)}°", f"{n(-q.b.scelto.elevoni)}°", n(q.b.scelto.planata)) if q.b.scelto else ("–", "–", tr("non si equilibra"))))
                         for q in s.prove])
        self.n_p.setText(tr("Gli elevoni cominciano dove finisce il flap. Planata più bassa = frena di più. ◂ frena quasi come la migliore e sposta meno l'assetto.") if c else
                         tr("Nessuna lunghezza dà un butterfly equilibrato: per frenare servono aerofreni."))
        diversa = c is not None and s.acceso and abs(c.fino - s.tratto[1]) > 0.02
        self.b_lun.setVisible(diversa)
        if diversa:
            self.b_lun.setText(tr("Porta i flap al {}% della semiala", n(100 * c.fino, 0)))

    def _lunghezza(self, *_):
        if self.s is None:
            return
        s, x = self.s, self.c_l.value() / 100
        m = F.momento(s, x)
        v, mm = F.verso(m), F.sposta_cg(s, x)
        self.t_l.setText(tr("Flap dal {}% al <b>{}%</b> della semiala", n(s.p.flap_da, 0), n(100 * x, 0)))
        self.v_l.setText(tr("In giù <b style='color:{}'>{}</b>: 10° equivalgono a spostare il baricentro di {} mm {}.", COLORI[v], DICE[v], n(abs(mm)), tr('indietro') if mm > 0 else tr('in avanti')))
        if s.banda:
            a, b = (100 * q for q in s.banda)
            t = tr("Lunghezza neutra: <b>{}%</b>", n(100 * (s.neutra or s.banda[0]), 0)) + (tr(" (dal {} al {}% secondo la velocità)", n(a, 0), n(b, 0)) if b - a >= 1 else tr(", quasi uguale a ogni velocità")) + tr(". Più corto cabra, più lungo picchia.")
        else:
            t = tr("Nessuna lunghezza neutra: su quest'ala il flap in giù ") + ("picchia" if s.curve[1].dCm[-1] < 0 else "cabra") + tr(" sempre. Con poca freccia manca il braccio che lo compensa.")
        self.n_l.setText(tr(t))
        self._pianta(x)

    # ------------------------------------------------------------ grafici
    def _pianta(self, x):
        s, g = self.s, self.g_a
        r, m = s.a.r, s.a.m
        g.pulisci()
        z = stazioni(r, 80)[0]
        y, c, a = np.array([(q.y, q.corda, q.x_ba) for q in z], float).T
        y0, da, fine = 1000 * m.w.y0, s.p.flap_da / 100, s.p.alettone_a / 100
        cur, L = s.curve[1], y[-1]
        cern = lambda v: 1000 * float(m.cerniere.x(v / 1000))
        dietro = lambda v: float(np.interp(v, y, a + c))
        for lato in (-1, 1):
            Y = lato * (y0 + y)
            g.linea([*Y, *Y[::-1], Y[0]], [*a, *(a + c)[::-1], a[0]], INCHIOSTRO, spessore=1.5)
            for i in range(1, len(cur.x)):
                v0, v1 = cur.x[i - 1] * L, cur.x[i] * L
                P = QPolygonF([QPointF(lato * (y0 + v), q) for v, q in ((v0, cern(v0)), (v1, cern(v1)), (v1, dietro(v1)), (v0, dietro(v0)))])
                f = QGraphicsPolygonItem(P)
                k = QColor(COLORI[F.verso(cur.dCm[i])])
                k.setAlpha(230 if cur.x[i] <= x + 1e-6 else 60)
                f.setBrush(k)
                f.setPen(pg.mkPen(None))
                f.setZValue(-5)
                g.w.addItem(f)
            for e in (da, x, fine):
                g.linea([lato * (y0 + e * L)] * 2, [cern(e * L), dietro(e * L)], INCHIOSTRO, spessore=1.5)
            if s.neutra:
                v = s.neutra * L
                g.linea([lato * (y0 + v)] * 2, [float(np.interp(v, y, a)), dietro(v)], STACCATO, tratto=True)
        g.punto(0, 1000 * s.cg, INCHIOSTRO, tr("baricentro"))
        g.legenda.setText(" &nbsp; ".join(f"<span style='color:{k}'>■</span>&nbsp;{t}" for k, t in ((COLORI["cabra"], tr("se finisce qui cabra")), (COLORI["neutro"], tr("neutro")), (COLORI["picchia"], tr("se finisce qui picchia"))))
                          + (tr(" &nbsp; <span style='color:{}'>╌╌</span>&nbsp;lunghezza neutra", STACCATO) if s.neutra else ""))
        g.spazio()

    def _momento(self):
        s, g = self.s, self.g_m
        g.pulisci()
        for c, k in zip(s.curve, GRADI):
            g.linea(100 * c.x, c.dCm, k, f"{n(c.V)} m/s (Re {n(c.Re / 1000, 0)}k)", tratto=c.nome != "crociera")
        c = s.curve[1]
        g.linea(100 * c.x[[0, -1]], [0, 0], COLORI["neutro"], spessore=1)
        if s.neutra:
            g.punto(100 * s.neutra, 0, STACCATO, "neutro")
        g.punto(100 * s.tratto[1], F.momento(s, s.tratto[1]), INCHIOSTRO, tr("nel progetto") if s.acceso else tr("proposto"))
        g.spazio()

    def _butterfly(self):
        s, g, o = self.s, self.g_b, self.s.butterfly
        g.pulisci()
        if o.righe:
            g.linea([q.flap for q in o.righe], [-q.elevoni for q in o.righe], SERIE[0], tr("in equilibrio a {} m/s", n(o.V)))
            limite = F.SU_MAX + o.base                                # la corsa che resta sopra l'assetto di volo
            g.linea([0, max(o.righe[-1].flap, 5)], [limite] * 2, STACCATO, tr("corsa disponibile"), tratto=True)
        if o.scelto:
            g.punto(o.scelto.flap, -o.scelto.elevoni, INCHIOSTRO, tr("proposto"), (1, 1))
        g.spazio()

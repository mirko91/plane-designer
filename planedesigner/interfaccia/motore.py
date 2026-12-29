"""Scheda Motore: motore, batteria ed elica (o ventola intubata) in equilibrio, con autonomia e salita."""
import numpy as np
from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QWidget

from ..lingua import tr
from ..calcolo.motore import CATALOGO, RISERVA, VENTOLE, analizza_motore, campi_ventola, gruppo, proponi, planata_spento
from ..calcolo.prestazioni import G0
from .moduli import Numero, Scelta
from .pagine import Tabella, colonne, n, riquadro
from .tema import INCHIOSTRO, SERIE, Grafico

ALTRO = tr("Dati inseriti a mano")
SOLO_ELICA = ("mot_kv", "mot_r", "mot_i0", "elica_d", "elica_passo")
SOLO_VENTOLA = ("ventola_d", "spinta", "ventola_a", "elica_giri")
CAMPI = (("Motore", (("mot_kv", tr("Kv"), 50, 6000, 10, 0, "", tr("Giri al minuto per ogni volt, senza carico")), ("mot_r", tr("Resistenza"), 1, 1000, 1, 0, "mΩ", tr("Resistenza interna, dai dati del costruttore")),
                     ("mot_i0", tr("Corrente a vuoto"), 0, 20, 0.1, 1, "A", ""), ("mot_imax", tr("Corrente massima"), 1, 300, 1, 0, "A", ""), ("mot_massa", tr("Massa"), 1, 3000, 1, 0, "g", ""),
                     ("ventola_d", tr("Diametro della ventola"), 20, 300, 1, 0, "mm", tr("Diametro della girante")), ("spinta", tr("Spinta da ferma"), 1, 100000, 50, 0, "g", tr("A tutto gas, dai dati del costruttore: da qui viene anche la velocità del getto")),
                     ("ventola_a", tr("Corrente a tutto gas"), 1, 300, 1, 0, "A", tr("Da ferma, con queste celle")), ("elica_giri", tr("Giri a tutto gas"), 500, 100000, 500, 0, "", tr("Servono a suono e giroscopio nel simulatore")))),
         (tr("Batteria ed elica"), (("bat_celle", tr("Celle in serie"), 1, 14, 1, 0, "S", tr("LiPo, calcolate a 3,7 V sotto carico")), ("bat_mah", tr("Capacità"), 50, 30000, 100, 0, "mAh", ""),
                                ("bat_r", tr("Resistenza di una cella"), 0, 50, 0.5, 1, "mΩ", ""), ("elica_d", tr("Diametro"), 2, 30, 0.5, 1, "in", tr("Diametro dell'elica in pollici")), ("elica_passo", tr("Passo"), 1, 24, 0.5, 1, "in", tr("Passo dell'elica in pollici")))))


class Motore(QWidget):
    cambiato = Signal(dict)

    def __init__(self):
        super().__init__()
        self.r = self.q = None
        s, d = colonne(self)
        self.w_si, q = riquadro(tr("Gruppo motore"))
        self.invito = QLabel(wordWrap=True)
        self.b_prop = QPushButton(tr("Proponi un gruppo"))
        self.b_prop.clicked.connect(self._proponi)
        q.addWidget(self.invito)
        q.addWidget(self.b_prop)
        s.addWidget(self.w_si)
        self.campi, self.nomi, self.parti = {}, {}, []
        for titolo, campi in CAMPI:
            w, q = riquadro(tr(titolo))
            self.titolo = w.findChild(QLabel)                         # resta quello di batteria ed elica
            g = QGridLayout()
            g.setColumnStretch(0, 1)
            if titolo == "Motore":
                self.taglia = Scelta()
                self.con_ventola = None
                self.taglia.setAccessibleName(tr("Taglia del motore"))
                self.taglia.activated.connect(self._catalogo)
                q.addWidget(self.taglia)
            for i, (k, nome, *lim, aiuto) in enumerate(campi):
                c = self.campi[k] = Numero(*lim)
                c.setToolTip(tr(aiuto))
                c.setAccessibleName(nome)
                c.setFixedWidth(110)
                c.valueChanged.connect(lambda v, k=k: self.cambiato.emit({k: int(v) if k == "bat_celle" else float(v)}))
                self.nomi[k] = QLabel(nome)
                g.addWidget(self.nomi[k], i, 0)
                g.addWidget(c, i, 1)
            q.addLayout(g)
            s.addWidget(w)
            self.parti.append(w)
        w, q = riquadro(tr("Risultato"))
        self.t = Tabella(["", tr("Calcolato"), tr("Nel progetto")])
        self.b_usa = QPushButton(tr("Usa spinta e giri nel progetto"))
        self.b_usa.clicked.connect(lambda: self.cambiato.emit({"spinta": float(round(1000 * self.q.T0 / G0, -1)), "elica_giri": float(round(self.q.giri, -1))}))
        self.avv = QLabel(wordWrap=True)
        for c in (self.t, self.b_usa, self.avv):
            q.addWidget(c)
        s.addWidget(w)
        self.parti.append(w)
        self.nota = QLabel(objectName="nota", wordWrap=True)
        s.addWidget(self.nota)
        self.nota_elica = (tr("Le taglie sono valori tipici, non di una marca: scrivi i dati del tuo motore. L'elica è stimata da passo e diametro, quindi controlla la corrente con "
                              "un wattmetro prima di volare. Autonomia con {}% della batteria.", n(100 * RISERVA, 0)))
        self.nota_ventola = (tr("Le taglie sono dati di venditori o valori tipici: scrivi quelli della tua ventola. Spinta e corrente dichiarate sono spesso ottimistiche, e in un "
                                "condotto lungo la spinta cala: prova al banco nel modello. Autonomia con {}% della batteria.", n(100 * RISERVA, 0)))
        s.addStretch(1)
        self.g_f = Grafico(tr("Spinta e resistenza"), "V [m/s]", tr("forza [N]"), cifre=(1, 1))
        self.g_a = Grafico(tr("Autonomia in volo livellato"), "V [m/s]", tr("minuti"), cifre=(1, 0))
        self.g_i = Grafico(tr("Corrente"), "V [m/s]", tr("corrente [A]"), cifre=(1, 1))
        self.g_s = Grafico(tr("Salita a tutto gas"), "V [m/s]", tr("salita [m/s]"), cifre=(1, 1))
        for i, c in enumerate((self.g_f, self.g_s, self.g_a, self.g_i)):
            d.addWidget(c, i // 2, i % 2)
            d.setColumnStretch(i % 2, 1)

    def _proponi(self):
        r = self.r
        v = proponi(r)
        if not r.m.p.motore:
            v["motore"] = True
        self.cambiato.emit(v)

    def _catalogo(self, i):
        if i and self.r.m.p.ventola:
            self.cambiato.emit(campi_ventola(VENTOLE[i - 1]))
        elif i:
            self.cambiato.emit({k: float(v) for k, v in zip(("mot_massa", "mot_kv", "mot_r", "mot_i0", "mot_imax"), CATALOGO[i - 1][1:])})

    def mostra(self, r):
        self.r, p = r, r.m.p
        ven = p.ventola
        scelto = ven or p.motore and p.mot_kv > 0 and p.elica_d > 0
        if self.con_ventola != ven:
            self.con_ventola = ven
            self.taglia.clear()
            self.taglia.addItems([ALTRO, *((v.nome for v in VENTOLE) if ven else (c[0] for c in CATALOGO))])
            for k in (*SOLO_ELICA, *SOLO_VENTOLA):
                for w in (self.campi[k], self.nomi[k]):
                    w.setVisible((k in SOLO_VENTOLA) == ven)
            self.titolo.setText(tr("Batteria") if ven else tr(CAMPI[1][0]))
            self.nota.setText(tr(self.nota_ventola) if ven else tr(self.nota_elica))
        self.b_prop.setText(tr("Proponi una ventola") if ven else tr("Proponi un gruppo") if p.motore else tr("Aggiungi un motore"))
        self.invito.setText(tr("Il progetto non ha motore. Aggiungendolo compaiono elica e ogiva; poi sistema le masse nella scheda Fusoliera.") if not p.motore else
                            tr("Cerca la ventola più leggera che dà la spinta del progetto, {} g, e la batteria per cinque minuti. Poi correggi le masse nella scheda Fusoliera.", n(p.spinta, 0)) if ven else
                            tr("Cerca la combinazione più leggera che dà la spinta del progetto, {} g, senza sovraccaricare il motore.", n(p.spinta, 0)))
        for w in self.parti:
            w.setVisible(bool(scelto))
        for g in (self.g_f, self.g_s, self.g_a, self.g_i):
            g.pulisci()
            g.setVisible(bool(scelto))
        if not scelto:
            return
        for k, c in self.campi.items():
            b = QSignalBlocker(c)
            c.setValue(getattr(p, k))
            del b
        dati = tuple(float(getattr(p, k)) for k in ("mot_massa", "mot_kv", "mot_r", "mot_i0", "mot_imax"))
        if ven:
            uguale = lambda v: all(getattr(p, k) == x for k, x in campi_ventola(v).items())
            self.taglia.setCurrentIndex(next((i + 1 for i, v in enumerate(VENTOLE) if uguale(v)), 0))
        else:
            self.taglia.setCurrentIndex(next((i + 1 for i, c in enumerate(CATALOGO) if tuple(map(float, c[1:])) == dati), 0))
        q = self.q = analizza_motore(r, gruppo(p))
        g0 = 1000 * q.T0 / G0
        rap = g0 / p.massa
        i = int(np.nanargmax(q.minuti)) if np.isfinite(q.minuti).any() else None
        piana = planata_spento(r) if ven else None
        self.t.riempi([*([(tr("Velocità del getto"), f"{n(p.v_spinta, 0)} m/s", ""), (tr("Resa da ferma"), f"{n(50 * q.T0 * p.v_spinta / q.P0, 0)}%", "")] if ven else []), (tr("Spinta da fermo"), f"{n(g0, 0)} g", f"{n(p.spinta, 0)} g"), (tr("Giri da fermo"), n(q.giri, 0), n(p.elica_giri, 0)), (tr("Spinta / peso"), n(rap, 2), n(p.spinta / p.massa, 2)),
                       (tr("Corrente da fermo"), f"{n(q.I0, 0)} A", ""), (tr("Potenza da fermo"), f"{n(q.P0, 0)} W", ""), (tr("Potenza per kg"), tr("{} W/kg", n(1000 * q.P0 / p.massa, 0)), ""),
                       (tr("Velocità massima"), f"{n(q.Vmax)} m/s" if q.Vmax else "–", ""), (tr("Salita"), f"{n(q.sale_max)} m/s", ""), (tr("Motore a tutto gas"), tr("{} min", n(q.motore_s / 60)), ""), (tr("Quota per carica"), f"{n(round(q.quota, -1), 0)} m", ""),
                       *([(tr("Planata a ventola ferma"), tr("{} a {} m/s", n(piana.LD), n(piana.V)), ""), (tr("Caduta minima a ventola ferma"), f"{n(piana.caduta, 2)} m/s", "")] if ven else []),
                       *([(tr("Planata con il carrello fuori"), tr("{}, caduta {} m/s", n(piana.aperto.LD), n(piana.aperto.caduta, 2)), "")] if ven and piana.aperto else []),
                       (tr("Autonomia massima"), tr("{} min", n(q.minuti[i], 0)) if i is not None else "–", "")])
        self.b_usa.setVisible(not ven)
        self.b_usa.setEnabled(abs(g0 - p.spinta) > 0.02 * p.spinta or abs(q.giri - p.elica_giri) > 0.02 * p.elica_giri)
        self.avv.setText("<br>".join("⚠ " + a for a in q.avvisi))
        self.avv.setVisible(bool(q.avvisi))
        g = self.g_f
        k = q.V <= 1.15 * (q.Vmax or q.V[-1])
        g.linea(q.x, np.maximum(q.T, 0), SERIE[0], "spinta")
        g.linea(q.V[k], q.D[k], SERIE[1], tr("resistenza"))
        if q.Vmax:
            g.punto(q.Vmax, float(np.interp(q.Vmax, q.V, q.D)), INCHIOSTRO, f"{n(q.Vmax)} m/s")
        g = self.g_s
        z = q.sale > -1
        g.linea(q.V[z], q.sale[z], SERIE[2], "salita")
        if z.any():
            g.punto(q.V_sale, q.sale_max, INCHIOSTRO, tr("{} m/s a {} m/s", n(q.sale_max), n(q.V_sale)))
        g = self.g_a
        g.linea(q.V, q.minuti, SERIE[0], tr("autonomia"))
        if i is not None:
            g.punto(q.V[i], q.minuti[i], INCHIOSTRO, tr("{} min a {} m/s", n(q.minuti[i], 0), n(q.V[i])))
        g = self.g_i
        g.linea(q.x, q.I, SERIE[1], tr("tutto gas"))
        g.linea(q.V, q.I_volo, SERIE[0], tr("volo livellato"))
        g.linea(q.x[[0, -1]], [p.mot_imax] * 2, "#8593a1", tr("massima del motore"), True, spessore=1)
        for g in (self.g_f, self.g_s, self.g_a, self.g_i):
            g.spazio()

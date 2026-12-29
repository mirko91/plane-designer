"""Scheda Confronto: versioni del progetto affiancate, con numeri, polari e piante."""
import hashlib
import json
from pathlib import Path

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from ..lingua import tr
from ..calcolo.avanzamento import tratto
from ..calcolo.confronto import VOCI, dati_versione, numeri
from ..calcolo.prestazioni import analizza
from ..calcolo.progetto import Progetto
from .lavoro import Calcoli
from .pagine import Tabella, colonne, n, riquadro
from .tema import GIUDIZIO, SERIE, Grafico

MASSIMO = 4                                                       # versioni salvate: con quella attuale fanno cinque colori


def _chiave(d):
    return hashlib.md5(json.dumps({**d, "nome": "", "note": "", "versioni": [], "misure": {}, "prezzi": {}, "stampa": {}}, sort_keys=True).encode()).hexdigest()


class Confronto(QWidget):
    cambiato = Signal(dict)
    riprendi = Signal(dict)

    def __init__(self):
        super().__init__()
        self.r, self.pronti = None, {}
        self.calcoli = Calcoli(self)
        self.calcoli.fallito.connect(lambda t: self.nota.setText(tr(t)))
        s, d = colonne(self, 300)
        w, q = riquadro(tr("Versioni"))
        q.addWidget(QLabel(tr("Salva com'è ora il progetto, poi modificalo: qui vedi cosa è migliorato e cosa no."), objectName="nota", wordWrap=True))
        self.b_salva, self.b_file = QPushButton(tr("Salva questa versione…")), QPushButton(tr("Aggiungi da un file…"))
        self.b_salva.clicked.connect(self._salva)
        self.b_file.clicked.connect(self._da_file)
        q.addWidget(self.b_salva)
        q.addWidget(self.b_file)
        s.addWidget(w)
        self.lista = QVBoxLayout()
        s.addLayout(self.lista)
        self.nota = QLabel(tr("Le versioni si salvano dentro il file del progetto."), objectName="nota", wordWrap=True)
        s.addWidget(self.nota)
        s.addStretch(1)
        self.w_t, q = riquadro(tr("Numeri a confronto"))
        self.t = Tabella([""])
        q.addWidget(self.t)
        q.addWidget(QLabel(tr("In verde il valore migliore della riga. Le righe senza colore dipendono da cosa cerchi."), objectName="nota", wordWrap=True))
        self.g_e = Grafico(tr("Efficienza"), "V [m/s]", "L/D", cifre=(1, 1))
        self.g_c = Grafico(tr("Velocità di caduta"), "V [m/s]", tr("caduta [m/s]"), cifre=(1, 2))
        self.g_c.w.invertY(True)
        self.g_p = Grafico(tr("Piante alari sovrapposte"), tr("semiala [mm]"), "mm", proporzioni=True, lettura=False)
        self.g_p.w.invertY(True)
        d.addWidget(self.w_t, 0, 0, 1, 2)
        d.addWidget(self.g_e, 1, 0)
        d.addWidget(self.g_c, 1, 1)
        d.addWidget(self.g_p, 2, 0, 1, 2)
        for i in (0, 1):
            d.setColumnStretch(i, 1)

    # ------------------------------------------------------------ versioni
    def _versioni(self):
        return [dict(v) for v in self.r.p0.versioni]

    def _aggiungi(self, nome, dati):
        self.cambiato.emit({"versioni": [*self._versioni(), dict(nome=nome, dati=dati)]})

    def _salva(self):
        nome, ok = QInputDialog.getText(self, tr("Salva questa versione"), tr("Nome:"), text=tr("Versione {}", len(self.r.p0.versioni) + 1))
        if ok and nome.strip():
            self._aggiungi(nome.strip(), dati_versione(self.r.p0))

    def _da_file(self):
        c, _ = QFileDialog.getOpenFileName(self, tr("Aggiungi un progetto al confronto"), "", tr("Progetto (*.json)"))
        if c:
            try:
                self._aggiungi(Path(c).stem, dati_versione(Progetto.apri(c)))
            except (OSError, ValueError, TypeError, KeyError) as e:
                QMessageBox.warning(self, tr("File non aperto"), tr("Non è un progetto di Plane Designer: {}", e))

    def _togli(self, i):
        v = self._versioni()
        v.pop(i)
        self.cambiato.emit({"versioni": v})

    def _rinomina(self, i):
        v = self._versioni()
        nome, ok = QInputDialog.getText(self, tr("Rinomina la versione"), tr("Nome:"), text=v[i]["nome"])
        if ok and nome.strip():
            v[i]["nome"] = nome.strip()
            self.cambiato.emit({"versioni": v})

    # ------------------------------------------------------------ dati
    def mostra(self, r):
        self.r = r
        while self.lista.count():
            w = self.lista.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        for i, v in enumerate(r.p0.versioni):
            w, q = riquadro("")
            t = q.itemAt(0).widget()
            t.setTextFormat(t.textFormat().RichText)
            t.setText(f"<span style='color:{SERIE[(i + 1) % len(SERIE)]}'>■</span> {v['nome'].replace('&', '&amp;').replace('<', '&lt;')}")
            k = QHBoxLayout()
            for testo, f in ((tr("Riprendi"), lambda _=0, d=v["dati"]: self.riprendi.emit(d)), (tr("Rinomina"), lambda _=0, i=i: self._rinomina(i)), (tr("Elimina"), lambda _=0, i=i: self._togli(i))):
                b = QPushButton(tr(testo))
                b.setAccessibleName(f"{testo} {v['nome']}")
                b.clicked.connect(f)
                k.addWidget(b)
            q.addLayout(k)
            self.lista.addWidget(w)
        pieno = len(r.p0.versioni) >= MASSIMO
        for b in (self.b_salva, self.b_file):
            b.setEnabled(not pieno)
            b.setToolTip(tr("Puoi tenere {} versioni: eliminane una", MASSIMO) if pieno else "")
        versioni = [(v["nome"], v["dati"]) for v in r.p0.versioni]
        noti = dict(self.pronti)

        def calcola(av):
            out = [(tr("Attuale"), r, numeri(r))]
            for i, (nome, d) in enumerate(versioni):
                k = _chiave(d)
                if k not in noti:
                    q = analizza(Progetto.da_dict(json.loads(json.dumps(d))), avanza=tratto(av, i / len(versioni), (i + 1) / len(versioni), tr("Calcolo «{}»", nome)))
                    noti[k] = (q, numeri(q))
                out.append((nome, *noti[k]))
            tenere = {_chiave(d) for _, d in versioni}
            return r, out, {k: v for k, v in noti.items() if k in tenere}
        if any(_chiave(d) not in noti for _, d in versioni):
            self.nota.setText(tr("Calcolo le versioni…"))
        self.calcoli.chiedi(calcola, self._pronto, True)

    def _pronto(self, q):
        r, out, self.pronti = q
        if r is not self.r:
            return
        self.nota.setText(tr("Le versioni si salvano dentro il file del progetto.") if len(out) > 1 else tr("Non hai ancora versioni salvate: per ora vedi solo quella attuale."))
        self.t.setColumnCount(1 + len(out))
        self.t.setHorizontalHeaderLabels(["", *(u[0] if len(u[0]) < 16 else u[0][:14] + "…" for u in out)])
        voci = [v for v in VOCI if any(np.isfinite(u[2][v[0]]) for u in out)]
        righe = []
        for k, nome, un, dec, _ in voci:
            riga = [nome + (f" [{un}]" if un else "")]
            base = out[0][2][k]
            for i, u in enumerate(out):
                v = u[2][k]
                riga.append(("–" if not np.isfinite(v) else tr("oltre 200") if k == "Vlim" and v > 200 else n(v, dec)))
                scarto = 100 * (v / base - 1) if base else 0
                if i and np.isfinite(v) and abs(scarto) >= 1 and k not in ("Cnb", "B", "ms") and not (k == "Vlim" and max(v, base) > 200):
                    riga[-1] += f"  ({'+' if scarto > 0 else ''}{n(scarto, 0)}%)"
            righe.append(riga)
        self.t.riempi(righe)
        for i, (k, _, _, dec, verso) in enumerate(voci):
            v = np.array([round(u[2][k], dec) for u in out], float) * verso
            if k == "Vlim":
                v = np.minimum(v, 200)
            if verso and len(out) > 1 and np.nanmax(v) > np.nanmin(v):
                for j in np.where(v == np.nanmax(v))[0]:
                    self.t.item(i, j + 1).setForeground(QColor(GIUDIZIO[2]))
        for g in (self.g_e, self.g_c, self.g_p):
            g.pulisci()
        for i, (nome, q, _) in enumerate(out):
            c, f = SERIE[i % len(SERIE)], q.inviluppo
            k = f.V < 3.2 * q.Vs
            self.g_e.linea(f.V[k], f.LD[k], c, nome, bool(i))
            self.g_c.linea(f.V[k], f.caduta[k], c, nome, bool(i))
            w = q.m.w
            x, y = 1000 * np.concatenate([w.x, (w.x + w.c)[::-1], w.x[:1]]), 1000 * (w.y0 + np.concatenate([w.y, w.y[::-1], w.y[:1]]))
            self.g_p.linea(y, x - x[0], c, nome, bool(i))
        for g in (self.g_e, self.g_c, self.g_p):
            g.spazio()

"""Scheda Radio: corse, miscelazioni e fasi di volo da mettere nella radio, con foglio da stampare."""
from html import escape

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
from PySide6.QtWidgets import QFileDialog, QLabel, QMessageBox, QPushButton, QWidget

from ..lingua import tr
from ..calcolo.prestazioni import tratto_flap
from ..calcolo.simulatore import MISCELE
from ..calcolo.radio import regolazioni
from .lavoro import Calcoli, aereo_di
from .pagine import Tabella, colonne, n, nome_fase, riquadro
from .tema import INCHIOSTRO, SERIE, Grafico


class Radio(QWidget):
    def __init__(self):
        super().__init__()
        self.r = self.q = None
        self.calcoli = Calcoli(self)
        self.calcoli.fallito.connect(lambda t: self.testo.setText(tr(t)))
        s, d = colonne(self)
        w, q = riquadro(tr("Regolazioni di partenza"))
        self.testo = QLabel(wordWrap=True)
        self.b = QPushButton(tr("Salva il foglio in PDF…"), objectName="primario")
        self.b.clicked.connect(self._pdf)
        q.addWidget(self.testo)
        q.addWidget(self.b)
        s.addWidget(w)
        w, q = riquadro(tr("Prima del primo volo"))
        self.lista = QLabel(wordWrap=True)
        q.addWidget(self.lista)
        s.addWidget(w)
        s.addWidget(QLabel(tr("Sono valori di partenza: la prima regolazione si fa in volo, un poco alla volta. Le corse massime di alettoni e direzionale e le leve dei servi si cambiano nella scheda Servi, "
                           "i flap delle fasi nelle dimensioni."), objectName="nota", wordWrap=True))
        s.addStretch(1)
        w, q = riquadro(tr("Corse"))
        self.tc = Tabella([tr("Comando"), tr("Su o destra"), tr("Giù o sinistra"), tr("Servo")])
        q.addWidget(self.tc)
        q.addWidget(QLabel(tr("I millimetri si misurano al bordo d'uscita, dove la parte mobile è più larga. Servo: rotazione del braccio con le leve scelte."), objectName="nota", wordWrap=True))
        q.addStretch(1)
        d.addWidget(w, 0, 0, 1, 2)
        w, q = riquadro(tr("Fasi di volo"))
        self.tf = Tabella([tr("Fase"), tr("Velocità di volo"), tr("Flap"), tr("Equilibratore")])
        self.nf = QLabel(objectName="nota", wordWrap=True)
        q.addWidget(self.tf)
        q.addWidget(self.nf)
        q.addStretch(1)
        d.addWidget(w, 1, 0)
        self.g = Grafico(tr("Differenziale degli alettoni"), tr("corsa in giù [% di quella in su]"), tr("imbardata contraria [%]"), cifre=(0, 0))
        d.addWidget(self.g, 1, 1)
        d.setRowStretch(1, 1)
        for i in (0, 1):
            d.setColumnStretch(i, 1)

    def mostra(self, r):
        self.r = r
        self.b.setEnabled(False)
        self.calcoli.chiedi(lambda av: (r, regolazioni(aereo_di(r, av))), self._pronto, True)

    def _righe(self):
        """Le due tabelle come testo, usate dalla scheda e dal PDF."""
        q, p = self.q, self.r.m.p
        c = lambda g, mm: tr("{}°  ({} mm)", n(g, 0), n(mm, 0))
        corse = [(x.nome + (f", {x.nota}" if x.nota else ""), c(x.su, x.mm_su), c(x.giu, x.mm_giu), f"{n(x.servo, 0)}°" if x.servo is not None else tr("leva corta")) for x in q.righe]
        segno = lambda v, d=1: ("+" if v > 0 else "") + n(v, d)
        fasi = [(nome_fase(p, x.nome), f"{n(x.V)} m/s", tr("{}°  ({} mm)", segno(x.flap), segno(x.mm)) if x.flap else "0°", f"{segno(x.eq)}°" if abs(x.eq) >= 0.05 else "0°") for x in q.fasi]
        return corse, fasi

    def _consigli(self):
        q, p = self.q, self.r.m.p
        D = q.diff
        out = []
        if p.senza_coda:
            out.append(tr("Miscela elevoni: rollio e beccheggio si sommano. Niente differenziale: farebbe anche picchiare."))
            k = {**MISCELE, **p.miscele}
            if tratto_flap(p):
                out.append(tr("Freno (butterfly): flap in giù {}°, elevoni in su {}°. Contano i decimi di grado sugli elevoni: provalo prima in quota.", n(k['farf_fl'], 0), n(k['farf_al'])) if k["farfalla"] else
                           tr("Freno (butterfly): gli angoli che si equilibrano li calcola la scheda Flap interni."))
        elif D is None:
            out.append(tr("Si vira con il <b>direzionale</b>: mettilo sullo stick che useresti per gli alettoni. Il diedro trasforma la scivolata in rollio, con un attimo di ritardo."))
        elif p.categoria == "Acrobatico":
            out.append(tr("Nessun differenziale: il modello deve comportarsi uguale anche in volo rovescio."))
        else:
            out.append(tr("Differenziale: in giù il {}% della corsa in su. Riduce l'imbardata contraria e costa {}% di velocità di rollio.", n(100 * D.rapporto, 0), n(100 * (1 - D.rollio[D.i] / D.rollio[0]), 0)))
        if D is not None and D.direzionale >= 1:
            out.append(tr("Miscela alettoni → direzionale: {}° di direzionale a tutto alettone, dalla stessa parte. Compensa l'imbardata che resta in volo lento.", n(D.direzionale, 0)))
        x = next(x for x in q.righe if x.cabra)
        out.append(tr("Elevatore: {}° bastano per arrivare allo stallo con un po' di margine", n(x.su, 0)) + ("." if x.su >= q.corsa_piena - 0.1 else tr("; i {}° disponibili sarebbero bruschi.", n(q.corsa_piena, 0))))
        out.append(tr("Esponenziale: {}% su tutti i comandi, valore tipico per cominciare.", q.esponenziale))
        if tratto_flap(p) and not p.senza_coda and any((p.flap_termica, p.flap_crociera, p.flap_veloce)):
            out.append(tr("Flap delle fasi: miscela flap → alettoni al 100%, si muovono insieme. In atterraggio scendono solo i flap.") if p.alettoni_flap else tr("Flap delle fasi: nessuna miscela flap → alettoni, si muovono solo i flap."))
        if p.freni_a > p.freni_da:
            out.append(tr("Aerofreni sullo stick del motore, tutto indietro = aperti. Aprendoli il muso si abbassa o si alza: la correzione sull'elevatore si trova in volo, in quota."))
        if D is not None and p.flap_corda > 0 and not p.senza_coda and not p.sportivo:
            out.append(tr("Freno (butterfly): alettoni in su 15–20°, flap in giù 50–60°, poi regola l'elevatore in volo. Sono valori tipici, non calcolati."))
        return out

    def _pronto(self, coppia):
        r, q = coppia
        if r is not self.r:
            return
        self.q, D = q, q.diff
        self.b.setEnabled(True)
        self.testo.setText("<br><br>".join(self._consigli()))
        corse, fasi = self._righe()
        self.tc.riempi(corse)
        self.tf.riempi(fasi)
        self.nf.setText(tr("Elevatore: correzione rispetto alla posizione senza flap; positivo = bordo d'uscita verso il basso.") if len(fasi) > 1 else tr("Senza flap interni non ci sono fasi di volo: la scheda Flap interni dice se conviene metterli.") if self.r.m.p.senza_coda else tr("Senza flap non ci sono fasi di volo."))
        self.lista.setText(tr("• Baricentro a ") + tr("<b>{} mm</b> dal bordo d'attacco alla radice.<br>• Verso di tutti i comandi, guardando il modello da dietro.<br>• Corse con un goniometro o in "
                                                    "millimetri, da tutti e due i lati.<br>• Prova di portata della radio e fail-safe con il motore spento.", n(1000 * r.m.cg, 0)))
        g = self.g
        g.pulisci()
        g.setVisible(D is not None)
        if D is None:
            return
        base = abs(D.imbardata[0]) or 1.0
        g.linea(100 * D.rapporti, -100 * D.imbardata / base, SERIE[1], tr("imbardata contraria"))
        g.linea(100 * D.rapporti, 100 * D.rollio / D.rollio[0], SERIE[0], tr("velocità di rollio"))
        g.punto(100 * D.rapporto, -100 * D.imbardata[D.i] / base, INCHIOSTRO, tr("scelto"))
        g.spazio()

    # ------------------------------------------------------------ foglio
    def html(self):
        corse, fasi = self._righe()
        tab = lambda titoli, righe: "<table width='100%' cellspacing='0' cellpadding='5' border='1' style='border-collapse:collapse'><tr>" + "".join(f"<th align='left'>{escape(t)}</th>" for t in titoli) + "</tr>" + "".join(
            "<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in x) + "</tr>" for x in righe) + "</table>"
        p = self.r.m.p
        return (tr("<h2>{}</h2><p>Regolazioni di partenza della radio. Baricentro a {} mm dal bordo d'attacco, massa {} g, stallo {} m/s.</p><h3>Corse</h3>{}<h3>Fasi di "
                   "volo</h3>{}<h3>Miscelazioni</h3><ul>{}</ul><h3>Note del primo volo</h3>", escape(p.nome), n(1000 * self.r.m.cg, 0), n(p.massa, 0), n(self.r.Vs), tab([tr('Comando'), tr('Su o destra'), tr('Giù o sinistra'), tr('Servo')], corse), tab([tr('Fase'), tr('Velocità di volo'), tr('Flap'), tr('Equilibratore')], fasi), ''.join(f'<li>{escape(t)}</li>' for t in self._consigli())) + "<p>_____________________________________________________________</p>" * 4)

    def salva_pdf(self, percorso):
        w = QPdfWriter(str(percorso))
        w.setPageSize(QPageSize(QPageSize.A4))
        w.setPageMargins(QMarginsF(16, 16, 16, 16), QPageLayout.Millimeter)
        w.setResolution(96)
        d = QTextDocument()
        d.setHtml(self.html())
        d.print_(w)

    def _pdf(self):
        c, _ = QFileDialog.getSaveFileName(self, tr("Salva il foglio della radio"), "radio.pdf", tr("PDF (*.pdf)"))
        if c:
            try:
                self.salva_pdf(c)
            except OSError as e:
                QMessageBox.warning(self, tr("Foglio non salvato"), str(e))

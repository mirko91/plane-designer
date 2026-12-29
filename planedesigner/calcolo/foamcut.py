"""Scrive un progetto per AI Foam Cut (https://github.com/aifoamcut/ai-foam-cut).

È il formato JSON dei suoi progetti, versione 5 (`projectData` / `loadProject` in filesys.js). I due programmi si
scambiano solo file: AI Foam Cut è GPL-3.0 e nel nostro codice non c'è nulla di suo.

Convenzioni di AI Foam Cut: mm e gradi; ogni segmento descrive la sua centina ESTERNA; `sweep` è lo scarto del bordo
d'attacco nel segmento; `washout` è assoluto rispetto alla radice, positivo = naso in su, attorno al 25% della corda;
`span` è la proiezione orizzontale e `dih` il dislivello, perché il diedro finisce nel taglio.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .avanzamento import nessuno
from .disegno import spigoli
from .esporta import anello, stazioni
from .pianta import posizioni_lisce
from .prestazioni import Risultati
from .profili import Profilo, ProfiloBordo, carica, con_bordo
from .progetto import COSTRUZIONI
from .segmenti import adatta

# Schede di AI Foam Cut da aprire per ogni metodo (nomi tedeschi, come nel programma)
SCHEDE = {
    COSTRUZIONI[0]: tr("Tragflächen Spezialmodule → Rippendesigner per le centine, poi CAD-Bearbeitung per il DXF del laser."),
    COSTRUZIONI[1]: tr("Tragflächen → Formenbau, obiettivo «Urmodell», per l'ala in STL. Rippendesigner per le centine in STL."),
    COSTRUZIONI[2]: tr("Tragflächen → Kerndesign per il nucleo e Negativschalendesign per i gusci, poi G-Code."),
    COSTRUZIONI[3]: tr("Tragflächen → Formenbau, obiettivo «Negativform», per le due metà dello stampo. Laminierplan per i tessuti."),
}


def _profilo(q: Profilo):
    """Punti da bordo d'uscita superiore a inferiore.

    Il bordo d'uscita è chiuso, come fa AI Foam Cut coi .dat, a meno che nel progetto se ne sia scelto lo spessore.
    """
    c = q.coordinate.copy()
    if isinstance(q, ProfiloBordo):
        return dict(name=q.nome, pts=[[round(float(x), 6), round(float(y), 6)] for x, y in c])
    i = int(np.argmin(c[:, 0]))
    medio = (c[0, 1] + c[-1, 1]) / 2
    c[0, 0] = c[-1, 0] = 1.0
    c[:i, 1] += c[:i, 0] * (medio - c[0, 1])
    c[i:, 1] += c[i:, 0] * (medio - c[-1, 1])
    return dict(name=q.nome, pts=[[round(float(x), 6), round(float(y), 6)] for x, y in c])


def _superficie(ident, nome, stazioni, cerniera, piatta, cfg):
    """stazioni: (y lungo il pannello, corda, x BA, diedro del pannello che parte da qui, svergolo, Profilo)."""
    y0, c0, x0, _, s0, q0 = stazioni[0]
    cerniera = np.broadcast_to(cerniera, len(stazioni))
    segmenti = []
    for a, b, h0, h1 in zip(stazioni, stazioni[1:], cerniera, cerniera[1:]):
        L, d = b[0] - a[0], 0.0 if piatta else np.radians(a[3])
        segmenti.append(dict(profile=_profilo(b[5]), chord=round(b[1], 3), span=round(float(L * np.cos(d)), 3),
                             sweep=round(b[2] - a[2], 3), sweepMode="mm", washout=round(b[4] - s0, 3), twistRef=0.25,
                             dihMode="mm", dih=round(float(L * np.sin(d)), 3), dihRoot=0,
                             hingeSide="top", hingePct=round(float(h0), 2), hingePctTip=round(float(h1), 2)))
    return dict(id=ident, name=nome, root=dict(chord=round(c0, 3), profile=_profilo(q0)), segments=segmenti, spars=[], cfg=cfg)


def _contorni(sezioni):
    """Contorni a corda unitaria e svergolati di (Profilo, svergolo)."""
    return np.array([anello(q, 1.0, 0, 0, 0, sv, n=24)[:, [0, 2]] for q, sv in sezioni])


def tagli(r: Risultati, scarto=None, minimo=None, avanza=nessuno) -> list:
    """Tratti rettilinei di ala e piani di coda: per ogni superficie nome, distanze, corda e bordo d'attacco dei giunti [mm] e scarto dalla forma vera.

    Le ali a sezioni sono già fatte di tratti dritti e restano come sono; quelle a curva e le code ellittiche le divide `segmenti.adatta`."""
    p, w, m = r.p0, r.m.w, r.m
    scarto, minimo = scarto or p.taglio_scarto, minimo or p.taglio_minimo
    dritta = lambda nome, y, c, x, vera=None: NS(nome=nome, y=np.asarray(y, float), corda=np.asarray(c, float), ba=np.asarray(x, float), scarto=0.0, punta=0.0, y_punta=None, vera=vera)

    def curva(nome, Y, c, x, U, fissi=()):
        e = adatta(Y, c, x, U, fissi, scarto, minimo)
        return NS(nome=nome, y=np.asarray(Y)[e.nodi], corda=e.corda, ba=e.ba, scarto=e.scarto, punta=e.punta, y_punta=e.y_punta, vera=(Y, c, x))
    avanza(0.0, tr("Divido l'ala in tratti"))
    if p.pianta == "Curva":
        s, q, _ = stazioni(r, posizioni_lisce(p, 400, spigoli(p)))
        pieghe = [b.y for a, b in zip(p.sezioni, p.sezioni[1:-1]) if a.diedro != b.diedro]
        out = [curva("Ala", *(np.array([getattr(a, k) for a in s]) for k in ("y", "corda", "x_ba")), _contorni((b, a.svergolo) for a, b in zip(s, q)), pieghe)]
    else:
        out = [dritta("Ala", *([getattr(a, k) for a in p.sezioni] for k in ("y", "corda", "x_ba")))]
    for k, f in enumerate(m.t.sup):
        avanza(0.6 + 0.4 * k / len(m.t.sup), tr("Divido i piani di coda in tratti"))
        q, L = f.q, 1000 * (f.q.b if f.ruolo == "v" else f.q.b / 2)
        u = q.stazioni(300)
        c, x = 1000 * q.corda(u), 1000 * (q.ba(u) - q.ba(0))
        out.append(dritta(f.nome, L * u, c, x) if len(u) < 3 else curva(f.nome, L * u, c, x, _contorni((m.profilo_coda(ci), 0.0) for ci in c)))
    return out


def progetto_foamcut(r: Risultati, piatta=False, scarto=None, minimo=None, tratti=None) -> dict:
    """Ala e piani di coda come progetto AI Foam Cut.

    piatta=True: pannelli tagliati in piano, alla loro lunghezza reale; il diedro si fa incollandoli ad angolo.
    scarto, minimo [mm]: precisione dei tratti dritti che approssimano le piante a curva e tratto più corto (None = del progetto).
    tratti: il risultato di `tagli`, se è già calcolato.
    """
    m, p, t = r.m, r.m.p, r.m.t
    tratti = tratti or tagli(r, scarto, minimo)
    mm = 1000.0
    centine = dict(mode="spacing", spacing=p.passo_centine, atJoints=True)
    # Lunghezza lungo il pannello: le y del progetto sono proiezioni orizzontali
    T, L, st = tratti[0], 0.0, []
    sez, _, _ = stazioni(r, T.y)
    prof = [con_bordo(carica(s.profilo, p.profili_personali), p.bordo_ala, c) for s, c in zip(sez, T.corda)]
    for i, s in enumerate(sez):
        if i:
            a = sez[i - 1]
            L += (s.y - a.y) / np.cos(np.radians(a.diedro))
        st.append((L, float(T.corda[i]), float(T.ba[i]), s.diedro, s.svergolo, prof[i]))
    # La cerniera resta la retta del progetto anche dove il giunto sta un po' fuori dalla curva
    cern = np.clip((mm * (m.cerniere.x(T.y / mm) - m.cerniere.ba[0]) + T.ba[0] - T.ba) / T.corda, 0.4, 0.96)
    ali = [_superficie("w1", "Ala", st, 100 * (1 - cern), piatta, dict(sheeting=p.rivestimento, rib=dict(centine)))]
    calett = r.calett - p.sezioni[0].svergolo
    posa = lambda ruolo, x, y, inc=0.0, specchio=True: dict(role=ruolo, x=round(x, 2), y=round(y, 2), inc=round(inc, 3), mirror=specchio, v=2, fromFus=False)
    parti = [posa("wing", p.x_ala, p.z_ala)]

    for k, f in enumerate(t.sup):
        q, vert = f.q, f.ruolo == "v"
        T = tratti[k + 1]
        u, cern = T.y / T.y[-1], 1 - (p.dir_corda if vert else p.eq_corda)
        mobile = 100 * (1 - (mm * (q.ba(u) - q.ba(0) + cern * q.corda(u)) - T.ba) / T.corda)
        st = [(yi, ci, xi, f.diedro, 0, m.profilo_coda(ci)) for yi, ci, xi in zip(T.y.tolist(), T.corda.tolist(), T.ba.tolist())]
        ali.append(_superficie(f"w{k + 2}", f.nome, st, mobile, piatta, dict(sheeting=0, rib=dict(centine))))
        parti.append(posa("vtail" if vert else "htail", (f.x_ca + float(q.ba(0))) * mm, f.z * mm, 0 if vert else calett, not vert))
        if vert and f.y:
            parti[-1]["role"] = "off"                                # AI Foam Cut mette le derive solo in mezzeria
    ala = ali[0]
    return dict(v=5, projectName=p.nome, cfg=dict(ala["cfg"], flz=dict(parts=parti)), root=ala["root"], segments=ala["segments"],
                spars=[], wings=ali, activeWing=0, notes={})


def esporta_foamcut(r: Risultati, percorso, piatta=False, scarto=None, minimo=None, tratti=None):
    Path(percorso).write_text(json.dumps(progetto_foamcut(r, piatta, scarto, minimo, tratti), ensure_ascii=False, indent=1), encoding="utf-8")

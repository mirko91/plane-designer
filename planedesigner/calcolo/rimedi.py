"""Correzioni automatiche degli avvisi su deriva, stallo in punta ed elevoni: provano a togliere l'avviso cambiando il meno possibile.

Un rimedio vale solo se, rifatto il calcolo completo, l'avviso non c'è più e non ne compare uno nuovo. Altrimenti il progetto resta com'era.
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .avanzamento import nessuno, tratto
from .disegno import ala_disegnata
from .masse import bilancio
from .consiglia import PROFILI, _prepara_tabelle
from .missione import CALMO, _nuovi_avvisi, _segui, onda, resistenza
from .ottimizza import ottimizza_profilo, punti_da_analisi
from .pianta import aggiorna, geometria
from .prestazioni import _it, allinea_coda, analizza, elevoni_crociera, elevoni_massimi, radice_coda
from .profili import carica
from .progetto import Progetto
from .serie import adatta, adatta_profili, gruppi_profili, riserva_punta

DERIVA_MASSIMA = 4.0                                                  # quante volte può crescere la superficie della deriva
CNB = 0.022                                                           # appena sopra la soglia dell'avviso, 0,02
RISERVA = 0.02                                                        # portanza che deve restare in punta quando il centro stalla
SVERGOLI = (0.5, 1.0, 1.5, 2.0, 2.5, 3.0)                             # [gradi] in più all'estremità
LARGHEZZE = (0.0, 0.15, 0.30, 0.45)                                   # quanto la punta si avvicina alla corda di radice


def ha(r, quale) -> bool:
    return any(getattr(a, "rimedio", "") == quale for a in r.avvisi)


def _maiuscola(t):
    return t[0].upper() + t[1:]


def _riuscito(r, r0, quale) -> bool:
    return not ha(r, quale) and not _nuovi_avvisi(r, r0)


# ------------------------------------------------------------------ deriva
def ingrandisci_deriva(p: Progetto, k) -> Progetto:
    """Deriva con superficie k volte più grande e stesse proporzioni; nella coda a V crescono e si alzano i pannelli."""
    q = p.copia()
    if q.coda_auto:
        q.vvt = round(q.vvt * k, 4)
    elif q.config == "Classica" and q.coda_tipo == "A V":             # misure a mano: la superficie resta, i pannelli si alzano
        from .prestazioni import geometria_ala, geometria_coda
        from .pianta import espandi
        d = geometria_coda(p, geometria_ala(espandi(p))).diedro_v
        q.diedro_vcoda = round(float(np.degrees(np.arctan(np.tan(np.radians(d)) * np.sqrt(k)))), 1)
        if q.diedro_vcoda > 60:
            raise ValueError(tr("I pannelli a V dovrebbero superare i 60 gradi: ingrandiscili dalla sezione Coda."))
    else:
        for a in ("bv", "crv", "ctv"):
            setattr(q, a, round(getattr(q, a) * np.sqrt(k), 1))
    return _segui(q, p)


def _deriva(p, r0, avanza):
    prova = lambda k: analizza(ingrandisci_deriva(p, k))
    basta = lambda r: r.m.Cn_beta >= CNB and _riuscito(r, r0, "deriva")
    a, b, buono, i = 1.0, None, None, 0
    while b is None:                                                  # prima si trova una misura che basta, poi la più piccola
        k = 1.25 ** (i + 1)
        if k > DERIVA_MASSIMA:
            raise ValueError(tr("Anche con una deriva quattro volte più grande la stabilità direzionale resta bassa: serve un braccio più lungo, cioè una fusoliera più lunga dietro l'ala."))
        avanza(min(0.1 * (i + 1), 0.6), tr("Cerco la misura della deriva"))
        r, i = prova(k), i + 1
        if basta(r):
            b, buono = k, r
        elif _nuovi_avvisi(r, r0):
            raise ValueError(tr("Una deriva più grande crea un altro problema: {}", _nuovi_avvisi(r, r0)[0]))
        else:
            a = k
    for j in range(3):
        avanza(0.7 + 0.1 * j, tr("Cerco la più piccola che basta"))
        k = (a + b) / 2
        r = prova(k)
        if basta(r):
            b, buono = k, r
        else:
            a = k
    area = lambda r: 100 * (r.m.t.pan_v or r.m.t.v).S * (1 if r.m.t.pan_v else r.m.t.n_derive)
    che = tr("Pannelli a V") if r0.m.t.pan_v else tr("Derive") if r0.m.t.n_derive == 2 else tr("Deriva")
    if abs(area(buono) - area(r0)) < 0.005:
        return buono, [tr("{} da {}° a {}°", che, _it(r0.m.t.diedro_v, 0), _it(buono.m.t.diedro_v, 0))], ("Cnβ", _it(r0.m.Cn_beta, 3), _it(buono.m.Cn_beta, 3))
    return buono, [tr("{} da {} a {} dm²", che, _it(area(r0), 2), _it(area(buono), 2))], ("Cnβ", _it(r0.m.Cn_beta, 3), _it(buono.m.Cn_beta, 3))


def _appoggio(p, r0, avanza):
    """La fusoliera si allunga fino al bordo d'uscita della deriva: ala, deriva e braccio in mm restano dove sono."""
    avanza(0.3, tr("Allungo la fusoliera"))
    q = p.copia()
    allinea_coda(q, max(sum(radice_coda(q)), q.fus_lunghezza))
    r = analizza(q)
    if not _riuscito(r, r0, "appoggio"):
        raise ValueError(tr("Allungare la fusoliera non basta: riduci il braccio della deriva."))
    return r, [tr("Fusoliera da {} a {} mm", _it(p.fus_lunghezza, 0), _it(q.fus_lunghezza, 0))], None


# ------------------------------------------------------------------ stallo in punta
def svergola(p: Progetto, gradi) -> Progetto:
    """Naso in giù verso la punta: comincia al 35% della semiala, dove lo stallo deve ancora poter partire."""
    q = p.copia()
    b2 = q.sezioni[-1].y
    for s in q.sezioni:
        s.svergolo = round(s.svergolo - gradi * max((s.y / b2 - 0.35) / 0.65, 0.0), 2)
    return q


def _area(p):
    y = np.linspace(0, p.sezioni[-1].y, 801)
    c = geometria(p, y)[0] if p.pianta == "Curva" else np.interp(y, [s.y for s in p.sezioni], [s.corda for s in p.sezioni])
    return float(np.trapezoid(c, y))


def allarga_punta(p: Progetto, k) -> Progetto:
    """Corda esterna più larga a pari superficie. Nelle ali a sezioni il 25% della corda resta dov'era. Un'ala disegnata non si tocca."""
    q = p.copia()
    if not k or ala_disegnata(p):
        return q
    S = _area(p)
    if q.pianta == "Curva":
        q.pianta_y = [y if x < 0.5 or y >= 1 else round(y + k * (1 - y), 4) for x, y in zip(q.pianta_x, q.pianta_y)]
        q.pianta_corda = round(q.pianta_corda * S / _area(q), 1)
        aggiorna(q)
        return q
    b2, c0 = q.sezioni[-1].y, q.sezioni[0].corda
    nuove = [s.corda + k * max(c0 - s.corda, 0) * max((s.y / b2 - 0.35) / 0.65, 0.0) for s in q.sezioni]
    prima = [s.corda for s in q.sezioni]
    for s, c in zip(q.sezioni, nuove):
        s.corda = c
    f = S / _area(q)
    for s, c in zip(q.sezioni, prima):
        s.corda = round(s.corda * f, 1)
        s.x_ba = round(s.x_ba - 0.25 * ((s.corda - c) - (q.sezioni[0].corda - c0)), 1) if s.y else 0.0
    return q


def costo(r, r0) -> float:
    """Prestazioni perse rispetto a prima, in media: efficienza, caduta, resistenza in velocità, stallo."""
    V = 2 * r0.V_eff
    return float(np.mean([r0.LD_max / r.LD_max, r.caduta_min / r0.caduta_min, resistenza(r, V) / resistenza(r0, V), r.Vs / r0.Vs])) - 1


def _stallo(p, r0, avanza):
    buoni = []

    def prova(q, testo, invasivo):
        r = analizza(_segui(q, p))
        ok = _riuscito(r, r0, "stallo") and riserva_punta(r) >= max(RISERVA, riserva_punta(r0) - 1e-3)
        if ok:
            buoni.append((costo(r, r0) + invasivo, r, testo))
        return ok
    larghe = [k for k in LARGHEZZE if not k or allarga_punta(p, k).a_dict() != p.a_dict()]
    fatti, totale = 0, len(larghe) * (len(SVERGOLI) + 1)
    quota = 0.4 if (serie := adatta(p) and len(gruppi_profili(p)) == 1) else 1.0
    for k in larghe:                                                  # per ogni larghezza basta lo svergolo più piccolo che risolve
        largo = allarga_punta(p, k)
        for g in (0.0, *SVERGOLI):
            avanza(quota * fatti / totale, tr("Provo svergolo e corda esterna"))
            fatti += 1
            if not k and not g:
                continue
            testo = [tr("svergolo in punta {}° in più, naso in giù", _it(g))] if g else []
            if k:
                testo.append(tr("corda in punta da {} a {} mm, a pari superficie", _it(p.sezioni[-1].corda, 0), _it(largo.sezioni[-1].corda, 0)))
            if prova(svergola(largo, g), testo, 0.002 * bool(k)):
                fatti += len(SVERGOLI) - (0.0, *SVERGOLI).index(g)
                break
    if serie:                                                         # solo se i profili non sono già stati scelti sezione per sezione
        try:
            o = adatta_profili(p, tratto(avanza, quota, 1.0))
            prova(o.progetto, [tr("profili adattati lungo l'ala")] + ([tr("svergolo in punta {}° in più", _it(o.svergolo))] if o.svergolo else []), 0.0)
        except ValueError:
            pass
    if not buoni:
        raise ValueError(tr("Né lo svergolo né una punta più larga spostano lo stallo verso il centro senza creare altri problemi. Prova un profilo più portante all'estremità."))
    c, r, testo = min(buoni, key=lambda q: q[0])
    testo[0] = _maiuscola(testo[0])
    return r, testo, (tr("riserva allo stallo in punta"), f"{_it(100 * riserva_punta(r0), 0)}%", f"{_it(100 * riserva_punta(r), 0)}%")


# ------------------------------------------------------------------ elevoni sempre alzati
AUTOSTABILI = ("e186", "pw75", "jwl065", "mh64")                      # oltre a quelli consigliati per la categoria
STALLO_PIU = 1.05                                                     # quanto può salire la velocità di stallo
SOTTILE = 0.85                                                        # spessore minimo rispetto al profilo di prima: ci stanno longherone e servi
RITOCCHI = (0.010, 0.020, 0.030)                                      # momento a cabrare in più chiesto al profilo su misura
ROLLIO_MAX, BECCHEGGIO_MAX = 110.0, 180.0                             # [gradi, gradi/s] tutta cabrata, oltre si rovescia
SU_MISURA = 0.005                                                     # a parità di resa si preferisce un profilo di libreria, già provato da altri


def si_rovescia(r) -> bool:
    """In volo, tutta cabrata per 10 secondi: cadere d'ala va bene, rovesciarsi o avvitarsi no. Con elevoni meno alzati ne resta di più per stallare."""
    from .simulatore import CORSE, DT, Aria, Volo
    from .volo import Aereo
    for corse in (CORSE[0], CORSE[-1]):
        v = Volo(Aereo(r), Aria("Pianura", 0, 0))
        v.pilotaggio, v.corse = "Diretto", corse
        v.lancia()
        v.pos[2] = 400
        for i in range(int(10 / DT)):
            v.comandi["beccheggio"] = 1.0 if i * DT > 1 else 0.0
            v.passo()
            if abs(np.degrees(v.assetto()[0])) > ROLLIO_MAX or abs(np.degrees(v.om[1])) > BECCHEGGIO_MAX:
                return True
    return False


def _elevoni(p, r0, avanza):
    """Un profilo che picchia meno, di libreria o ritoccato su misura; con la freccia anche più svergolo. Il margine statico non si tocca: smorza il beccheggio."""
    limite, freccia = elevoni_massimi(p) - 0.2, p.categoria != "Tuttala dritta"
    calmo = max(-0.005, onda(r0))                                  # l'oscillazione lenta si deve spegnere, o almeno non peggiorare
    carica_ = lambda q, n: carica(n, q.profili_personali)
    spessore = min(carica_(p, s.profilo).spessore for s in p.sezioni)
    usati, buoni, provati = {s.profilo for s in p.sezioni}, [], []

    def prova(q, testo, invasivo=0.0):
        r = analizza(q)
        c = costo(r, r0) + invasivo
        if r.Vs <= STALLO_PIU * r0.Vs and not _nuovi_avvisi(r, r0):
            provati.append((c, r))
            if abs(elevoni_crociera(r)) <= limite and _riuscito(r, r0, "elevoni") and riserva_punta(r) >= min(RISERVA, riserva_punta(r0)) and onda(r) <= calmo:
                buoni.append((c, r, testo))

    def con(nome, punti=None):
        q = p.copia()
        if punti is not None:
            q.profili_personali[nome] = punti
        for s in q.sezioni:
            s.profilo = nome
        return q
    nomi = [n for n in dict.fromkeys([*(t[0] for t in PROFILI.get(p.categoria, PROFILI["Tuttala"]).values()), *AUTOSTABILI]) if n not in usati]
    _prepara_tabelle(nomi, p.ncrit, lambda f, t: avanza(0.25 * f, tr("Provo {}", t)))
    prima = " e ".join(dict.fromkeys(s.profilo for s in p.sezioni))
    for i, n in enumerate(nomi):
        avanza(0.25 + 0.25 * i / len(nomi), tr("Provo {}", n))
        if carica(n).spessore >= SOTTILE * spessore:
            prova(con(n), tr("profilo da {} a {}", prima, n))
    if freccia:
        for g in SVERGOLI:
            prova(svergola(p, g), tr("svergolo in punta {}° in più, naso in giù", _it(g)))
    # Su misura: dal profilo di adesso, se è uno solo, e dal migliore di libreria
    basi = [r0] * (len(usati) == 1) + [min(provati, key=lambda q: q[0])[1]] * bool(provati)
    basi = list({r.p0.sezioni[0].profilo: r for r in basi}.values())
    for i, r in enumerate(basi):
        nome = r.p0.sezioni[0].profilo
        b, punti = carica_(r.p0, nome), punti_da_analisi(r)
        lento = max(punti, key=lambda q: q.cl)
        al = np.arange(-4, 10.01, 0.25)
        v = b.polare(al, lento.Re, p.ncrit)
        cm = float(np.interp(lento.cl, np.maximum.accumulate(v["cl"]) + 1e-9 * np.arange(len(al)), v["cm"]))
        radice, k = nome.split("-o")[0], 1
        while any(f"{radice}-o{k + j}" in p.profili_personali for j in range(len(RITOCCHI))):
            k += 1
        for j, d in enumerate(RITOCCHI):
            parte = tratto(avanza, 0.5 + 0.3 * (i + j / len(RITOCCHI)) / len(basi), 0.5 + 0.3 * (i + (j + 1) / len(RITOCCHI)) / len(basi))
            nuovo = f"{radice}-o{k + j}"
            o = ottimizza_profilo(b, punti, p.ncrit, spessore_min=max(0.95 * b.spessore, SOTTILE * spessore), spessore_max=1.05 * b.spessore, cm_min=cm + d, nome=nuovo,
                                  avanza=lambda f, t, a=parte: a(f, tr("Ritocco {}", radice)))
            if o.fattibile:
                prova(con(nuovo, o.profilo.coordinate.tolist()), tr("profilo da {} a {}, ritoccato su misura per picchiare meno", prima, nuovo), SU_MISURA)
    peggio = si_rovescia(r0) if buoni else False                      # se si rovesciava già, non è colpa del profilo nuovo
    buoni.sort(key=lambda q: q[0])
    for i, (_, r, testo) in enumerate(buoni):
        avanza(0.8 + 0.2 * i / len(buoni), tr("Provo lo stallo in volo"))
        if peggio or not si_rovescia(r):
            break
    else:
        raise ValueError(tr("Nessun profilo più autostabile abbassa abbastanza gli elevoni senza alzare lo stallo, rovesciare il modello tutto cabrato o creare altri problemi. "
                         "Un margine statico molto alto si può ridurre, controllando nella scheda Stabilità che il beccheggio lento si smorzi ancora."))
    return r, [_maiuscola(testo)], (tr("elevoni alla massima efficienza"), f"{_it(elevoni_crociera(r0))}°", f"{_it(elevoni_crociera(r))}°")


RIMEDI = {"deriva": _deriva, "appoggio": _appoggio, "stallo": _stallo, "elevoni": _elevoni}


def rimedia(p: Progetto, quale, avanza=nessuno) -> NS:
    """Prova a togliere un avviso. `ValueError` con il motivo se non ci riesce; `testo` dice cosa è cambiato e con quali effetti."""
    avanza(0.0, tr("Preparo"))
    r0 = analizza(p)
    if not ha(r0, quale):
        raise ValueError(tr("Con le misure attuali questo avviso non c'è più."))
    r, cambi, voce = RIMEDI[quale](p, r0, avanza)
    effetti = [voce] if voce else []
    for nome, a, b, d, u in ((tr("baricentro dal bordo d'attacco alla radice"), 1000 * r0.m.cg, 1000 * r.m.cg, 0, " mm"), (tr("efficienza"), r0.LD_max, r.LD_max, 1, ""), (tr("stallo"), r0.Vs, r.Vs, 1, " m/s"), (tr("zavorra"), bilancio(r0).zavorra, bilancio(r).zavorra, 0, " g")):
        if _it(a, d) != _it(b, d) and (nome != tr("zavorra") or abs(a - b) >= 3):
            effetti.append((nome, _it(a, d), _it(b, d) + u))
    return NS(progetto=r.p0, prima=r0, dopo=r, cambi=cambi, testo=", ".join(cambi) + "." + (" " + _maiuscola("; ".join(f"{n} {a} → {b}" for n, a, b in effetti)) + "." if effetti else ""))

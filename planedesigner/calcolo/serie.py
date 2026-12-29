"""Serie di profili lungo l'apertura: ognuno disegnato per il Reynolds della sua sezione, con lo stallo che parte dal centro."""
from __future__ import annotations

import re
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .ottimizza import _nessuno, ottimizza_profilo, punti_da_analisi
from .pianta import aggiorna
from .prestazioni import analizza
from .profili import carica, con_bordo
from .progetto import Progetto, Sezione

STAZIONI = (0.0, 0.35, 0.60, 0.80, 0.93)                            # posizioni dei profili sulle ali a curva, in frazione di semiala
INTERNA, ESTERNA = 0.55, 0.95                                       # fin qui deve partire lo stallo; oltre, la punta arrotondata non conta
RISERVA = 0.08                                                      # portanza ancora disponibile in punta quando il centro stalla
SOTTILE = 0.18                                                      # di quanto può assottigliarsi il profilo in punta rispetto alla radice
SVERGOLO_MAX = 2.0                                                  # [gradi] quanto se ne può aggiungere se i profili non bastano


def adatta(p: Progetto) -> bool:
    """Ha senso sugli alianti con coda: nelle tuttala profilo e svergolo servono all'equilibrio, negli altri l'ala è quasi rettangolare."""
    return p.config == "Classica" and not p.sportivo


def carico_allo_stallo(r):
    """(posizioni, carico cl/clmax) sulla semiala alla velocità di stallo, il peggiore tra crociera e termica, riferito al massimo del centro."""
    m = r.m
    d = np.where((m.eta > 0) & (m.eta < ESTERNA))[0]
    eta, peggio = m.eta[d], 0.0
    for fase in ("crociera", "termica"):
        f = r.fasi[fase]
        i = int(np.argmax(f.margine > 0))
        c = f.cl[d, i] / f.clmax[d, i]
        peggio = np.maximum(peggio, c / c[eta <= INTERNA].max())
    return eta, peggio


def ammesso(eta):
    """Carico ammesso rispetto al centro: cala in modo graduale verso la punta."""
    return 1 - RISERVA * np.clip((np.asarray(eta, float) - INTERNA) / (0.90 - INTERNA), 0, 1)


def inizio_stallo(r) -> float:
    """Posizione (0-1) della striscia che arriva per prima al suo clmax."""
    eta, c = carico_allo_stallo(r)
    return float(eta[np.argmax(c)])


def riserva_punta(r) -> float:
    """Portanza che resta nella zona esterna (dal 75% della semiala) quando il centro arriva allo stallo; negativa se la punta stalla prima."""
    eta, c = carico_allo_stallo(r)
    return float(1 - c[eta > 0.75].max())


def _stazioni(p):
    """Aggiunge le sezioni che servono senza cambiare la pianta; restituisce gli indici di quelle con un profilo proprio."""
    b2 = p.sezioni[-1].y
    if p.pianta == "Curva":
        nuove = [e for e in STAZIONI if min(abs(s.y / b2 - e) for s in p.sezioni[:-1]) > 0.10]
    else:
        nuove = [(a.y + b.y) / 2 / b2 for a, b in zip(p.sezioni, p.sezioni[1:]) if (b.y - a.y) / b2 > 0.45]
    for e in nuove:
        y = round(e * b2, 1)
        i = next(k for k, s in enumerate(p.sezioni) if s.y > y)
        a, b = p.sezioni[i - 1], p.sezioni[i]
        f = (y - a.y) / (b.y - a.y)
        v = lambda k: getattr(a, k) + f * (getattr(b, k) - getattr(a, k))
        p.sezioni.insert(i, Sezione(y, v("corda"), v("x_ba"), a.diedro, v("svergolo"), a.profilo))
    aggiorna(p)
    n = len(p.sezioni)
    return list(range(n - 1 if p.pianta == "Curva" else n))         # la punta di un'ala a curva è un raccordo: tiene il profilo accanto


def adatta_profili(p: Progetto, avanza=_nessuno, svergolo=True):
    """Crea da quello di radice un profilo per ogni sezione, con meno resistenza al suo Reynolds e abbastanza clmax da non stallare in punta.

    Il profilo di radice non cambia. Dove la portanza massima non basta (Reynolds troppo basso) si aggiunge il minimo svergolo negativo.
    """
    if not adatta(p):
        raise ValueError(tr("I profili si adattano lungo l'apertura solo sugli alianti con piano di coda."))
    prima = analizza(p)
    q = p.copia()
    base = carica(q.sezioni[0].profilo, q.profili_personali)
    basi = [con_bordo(base, q.bordo_ala, q.sezioni[i].corda) for i in _stazioni(q)]      # con il bordo d'uscita scelto nel progetto
    famiglia = re.sub(r"-re\d+[a-z]?$", "", base.nome)
    ids = _stazioni(q)
    b2 = q.sezioni[-1].y
    eta = np.array([min(q.sezioni[i].y / b2, 0.95) for i in ids])
    for s in q.sezioni:                                              # si parte dallo stesso profilo ovunque: le modifiche sono tutte della serie
        s.profilo = base.nome
    r = analizza(q)
    punti = []
    for e in eta:
        P = punti_da_analisi(r, e)
        if q.categoria == "Aliante veloce / pendio":                 # in F3F contano soprattutto le velocità alte: un punto in più, oltre il veloce
            f, V = r.fasi["veloce"], 2.6 * r.V_eff
            k = int(np.argmin(abs(r.m.eta - e)))
            P.append(NS(nome="velocissimo", V=V, cl=float(np.interp(V, f.V, f.cl[k])), Re=float(np.interp(V, f.V, f.Re[k])), peso=2.0))
            P[2].peso = 1.5
        punti.append(P)
    al = np.arange(-2, 15, 0.5)
    cm = min(float(np.min(base.polare(al[:16], 1.5e5, q.ncrit)["cm"])) - 0.012, 0.0)
    limite = lambda prof, P: float(prof.polare(np.arange(6.0, 15.01, 1.0), min(x.Re for x in P), q.ncrit)["cl"].max())
    chiesto = [limite(b, P) - 0.02 for b, P in zip(basi, punti)]                # clmax minimo di ogni sezione: all'inizio può anche calare un po'
    tetto = [9.0] * len(ids)                                          # clmax che si è già visto irraggiungibile
    fatti, nomi = {}, [base.nome] * len(ids)
    for k in range(1, len(ids)):
        nomi[k] = f"{famiglia}-re{punti[k][1].Re / 1000:.0f}"
        if nomi[k] in nomi[:k] or nomi[k] == base.nome:
            nomi[k] += "abcdefgh"[k]
    GIRI, migliore = 4, None
    for giro in range(GIRI):
        for k in range(1, len(ids)):
            avanza((giro + k / len(ids)) / (GIRI + 0.5), tr("Profilo al {}% della semiala", format(100 * eta[k], ".0f")))
            if k in fatti and fatti[k].chiesto >= chiesto[k] - 0.004:
                continue
            for _ in range(5):
                o = ottimizza_profilo(basi[k], punti[k], q.ncrit, spessore_min=basi[k].spessore * (1 - SOTTILE * eta[k]), spessore_max=basi[k].spessore * (1 - 0.08 * eta[k]),
                                       cm_min=cm, clmax_min=chiesto[k], nome=nomi[k])
                if o.fattibile and o.guadagno >= 0:                  # più portanza sì, ma non pagata con più resistenza
                    o.chiesto = chiesto[k]
                    fatti[k] = o
                    break
                tetto[k] = chiesto[k] = chiesto[k] - 0.03                                   # a questo Reynolds non si può avere tanto
        for k, o in fatti.items():
            q.profili_personali[nomi[k]] = o.profilo.coordinate.tolist()
            q.sezioni[ids[k]].profilo = nomi[k]
        q.sezioni[-1].profilo = q.sezioni[ids[-1]].profilo
        r = analizza(q)
        e, c = carico_allo_stallo(r)
        troppo = c / ammesso(e)
        if migliore is None or troppo[e > INTERNA].max() < migliore[0] - 1e-3:
            migliore = troppo[e > INTERNA].max(), q.copia()
        if troppo[e > INTERNA].max() <= 1.005:
            break
        for k in range(1, len(ids)):
            chiesto[k] = min((fatti[k].clmax_dopo if k in fatti else chiesto[k]) * max(float(np.interp(eta[k], e, troppo)), 1.0), tetto[k])
    q = migliore[1]
    aggiunto = 0.0
    if svergolo and migliore[0] > 1.005:
        for aggiunto in np.arange(0.25, SVERGOLO_MAX + 0.01, 0.25):
            t = q.copia()
            for s in t.sezioni:
                s.svergolo = round(s.svergolo - float(aggiunto) * max((s.y / b2 - 0.35) / 0.65, 0.0), 2)
            e, c = carico_allo_stallo(analizza(t))
            if (c / ammesso(e))[e > INTERNA].max() <= 1.005:
                break
        q = t
    usati = {s.profilo for s in q.sezioni} | {q.profilo_coda}
    for nome in [k for k in q.profili_personali if re.search(r"-re\d+[a-z]?$", k) and k not in usati]:
        del q.profili_personali[nome]                                # serie precedenti che non servono più
    dopo = analizza(q)
    righe = [NS(eta=float(eta[k]), y=q.sezioni[ids[k]].y, nome=q.sezioni[ids[k]].profilo, punti=punti[k], risultato=fatti.get(k)) for k in range(len(ids))]
    return NS(progetto=q, prima=prima, dopo=dopo, righe=righe, svergolo=float(aggiunto), stallo=(inizio_stallo(prima), inizio_stallo(dopo)))


def gruppi_profili(p: Progetto) -> dict:
    """Profili diversi dell'ala dalla radice alla punta: nome -> indici delle sezioni che lo usano."""
    out = {}
    for i, s in enumerate(p.sezioni):
        out.setdefault(s.profilo, []).append(i)
    return out


def _spessore_a(prof, x):
    c = prof.coordinate
    k = int(c[:, 0].argmin())
    return float(np.interp(x, c[:k + 1][::-1, 0], c[:k + 1][::-1, 1]) - np.interp(x, c[k:, 0], c[k:, 1]))


def ottimizza_profili(p: Progetto, pesi=None, avanza=_nessuno):
    """Ottimizza in una volta tutti i profili dell'ala, ognuno a partire da se stesso e nei punti di lavoro delle sue sezioni.

    A differenza di `adatta_profili` ogni profilo tiene il suo carattere (spessore, momento, simmetria) e va bene per ogni modello.
    Lo stesso profilo su più sezioni resta uno solo. Dove non c'è guadagno resta quello di partenza. Alla fine si controlla l'ala intera:
    stallo e riserva in punta non devono peggiorare, altrimenti si chiede più portanza massima ai profili esterni e si ripete.
    pesi: importanza delle fasi {termica, crociera, veloce}.
    """
    from .missione import _nuovi_avvisi
    pesi = {"termica": 1.0, "crociera": 1.0, "veloce": 1.0, **(pesi or {})}
    if not any(v > 0 for v in pesi.values()):
        raise ValueError(tr("Dai un peso maggiore di zero ad almeno un punto."))
    prima = analizza(p)
    b2, S = p.sezioni[-1].y, p.sezioni
    lavori, presi = [], set(p.profili_personali)
    for nome, ids in gruppi_profili(p).items():
        base = carica(nome, p.profili_personali)
        # Punti medi delle sezioni che usano il profilo, pesati con l'ala che ognuna rappresenta
        eta = [min(S[i].y / b2, 0.95) for i in ids]
        area = np.array([S[i].corda * (S[min(i + 1, len(S) - 1)].y - S[max(i - 1, 0)].y) for i in ids])
        base = con_bordo(base, p.bordo_ala, float(np.average([S[i].corda for i in ids], weights=area)))
        P = [punti_da_analisi(prima, e) for e in eta]
        punti = [NS(nome=q[0].nome, V=q[0].V, cl=float(np.average([x.cl for x in q], weights=area)), Re=float(np.average([x.Re for x in q], weights=area)), peso=pesi[q[0].nome])
                 for q in zip(*P)]
        punti = [q for q in punti if q.peso > 0]
        al, cm = np.arange(-8, 14.01, 0.25), []
        for q in punti:
            v = base.polare(al, q.Re, p.ncrit)
            k = int(np.argmax(v["cl"])) + 1
            cm.append(np.interp(q.cl, np.maximum.accumulate(v["cl"][:k]) + 1e-9 * np.arange(k), v["cm"][:k]))
        clmax = float(base.polare(np.arange(6.0, 15.01, 1.0), min(q.Re for q in punti), p.ncrit)["cl"].max())
        radice, k = nome.split("-o")[0], 1
        while f"{radice}-o{k}" in presi:
            k += 1
        presi.add(f"{radice}-o{k}")
        # Senza coda il momento del profilo equilibra l'ala: non può calare
        lavori.append(NS(base=base, ids=ids, eta=float(np.average(eta, weights=area)), punti=punti, cm=float(min(cm)) - (0.0 if p.senza_coda else 0.003),
                         clmax=clmax, chiesto=clmax - (0.02 if max(eta) <= INTERNA else 0.0), nuovo=f"{radice}-o{k}", risultato=None))
    GIRI, scelto = 4, None
    for giro in range(GIRI):
        for j, w in enumerate(lavori):
            if giro and not w.rifai:
                continue
            a, b = (giro + j / len(lavori)) / GIRI, 1 / len(lavori) / GIRI
            passo = lambda f, t, a=a, b=b, w=w: avanza(a + b * f, tr("{}, sezione {}" if len(w.ids) == 1 else "{}, sezioni {}", w.base.nome, ', '.join(str(i + 1) for i in w.ids)))
            passo(0, "")
            o = ottimizza_profilo(w.base, w.punti, p.ncrit, spessore_min=w.base.spessore, spessore_max=1.05 * w.base.spessore, cm_min=w.cm, clmax_min=w.chiesto,
                                  spessore_90=min(0.012, _spessore_a(w.base, 0.9)), simmetrico=abs(w.base.curvatura) < 1e-3, nome=w.nuovo, avanza=passo)
            w.risultato = o if o.fattibile and o.guadagno > 0.001 else None
        q = p.copia()
        for w in lavori:
            if w.risultato:
                q.profili_personali[w.nuovo] = w.risultato.profilo.coordinate.tolist()
                for i in w.ids:
                    q.sezioni[i].profilo = w.nuovo
        dopo = analizza(q)
        persa = max(riserva_punta(prima) - riserva_punta(dopo) - 0.005, 0.0)
        lento = max(dopo.Vs / prima.Vs - 1.01, 0.0)
        voto = persa + 2 * lento
        if scelto is None or voto < scelto[0] - 1e-3:
            scelto = voto, q, dopo, [w.risultato for w in lavori]
        if voto == 0:
            break
        for w in lavori:                                             # la punta deve reggere di più, o tutta l'ala se lo stallo arriva prima
            su = (persa + 0.01) * w.clmax if persa and w.eta > INTERNA else 0.0
            su += 2 * lento * w.clmax
            w.rifai, w.chiesto = su > 0, w.chiesto + su
    _, q, dopo, R = scelto
    righe = [NS(nome=w.base.nome, nuovo=w.nuovo if o else w.base.nome, sezioni=w.ids, punti=w.punti, risultato=o) for w, o in zip(lavori, R)]
    return NS(progetto=q, prima=prima, dopo=dopo, righe=righe, avvisi=_nuovi_avvisi(dopo, prima))

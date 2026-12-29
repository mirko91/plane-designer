"""Dall'idea al modello già ottimizzato: pianta, profili, svergolo, flap, coda e baricentro scelti insieme per una missione."""
from __future__ import annotations

import re
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from . import stabilita
from .fusoliera import ci_sta
from .masse import bilancio, tondo
from .ottimizza import _nessuno, ottimizza_ala
from .prestazioni import G0, allinea_coda, analizza, libera_elica, radice_coda, tratto_flap
from .serie import adatta, adatta_profili, riserva_punta
from .volo import Aereo

# Pesi dei criteri (la somma è 1). Velocità in multipli di quella di massima efficienza: `veloce` anche per la potenza di crociera.
# ms: margine statico minimo [% CMA] a cui si può scendere; riserva: portanza che deve restare in punta quando il centro stalla;
# coda: quanto può ridursi il volume di coda; rapporto: corda di punta minima rispetto alla radice
MISSIONI = {
    "Termica": NS(pesi=dict(caduta=0.60, efficienza=0.15, veloce=0.25), veloce=1.5, virata=1.0, n=1.0, ms=8.0, riserva=0.05, coda=0.8, rapporto=0.35,
                  testo=tr("Salire con poco: conta soprattutto la caduta minima, poi il rientro controvento.")),
    "Tuttofare": NS(pesi=dict(caduta=0.30, efficienza=0.35, veloce=0.35), veloce=1.7, virata=1.0, n=1.0, ms=8.0, riserva=0.05, coda=0.8, rapporto=0.35,
                    testo=tr("Un po' di tutto: termica, pendio e trasferimenti.")),
    "F3F e pendio veloce": NS(pesi=dict(caduta=0.10, efficienza=0.05, veloce=0.50, virata=0.35), veloce=2.3, virata=2.0, n=6.0, ms=5.0, riserva=0.05, coda=0.8, rapporto=0.35,
                              testo=tr("Andare forte tra le basi: contano la resistenza in velocità e quella nelle virate a 6 g.")),
}
MISSIONI_SPORT = {
    "Volo tranquillo": NS(pesi=dict(stallo=0.40, potenza=0.40, salita=0.20), veloce=1.1, virata=1.0, n=1.0, ms=10.0, riserva=0.26, coda=0.9, rapporto=0.80,
                          testo=tr("Decolli, giri larghi e atterraggi: conta volare piano, consumare poco e non cadere d'ala allo stallo.")),
    "Acrobazia": NS(pesi=dict(stallo=0.25, virata=0.30, rollio=0.25, salita=0.20), veloce=1.5, virata=1.6, n=4.0, ms=5.0, riserva=0.05, coda=1.0, rapporto=0.45,
                    testo=tr("Figure: contano la resistenza a 4 g, il rollio, la salita e una velocità di stallo bassa. La coda resta grande, per i comandi.")),
    "Veloce": NS(pesi=dict(veloce=0.65, virata=0.25, rollio=0.10), veloce=1.8, virata=1.6, n=4.0, ms=5.0, riserva=0.05, coda=0.8, rapporto=0.40,
                 testo=tr("Passaggi veloci: conta la resistenza in velocità, poi quella in virata a 4 g.")),
}
# Solo per i jet con ventola. Il carico alare è alto: contano i passaggi veloci ma anche lo stallo, da cui dipendono decollo e atterraggio
MISSIONI_JET = {
    "Jet sportivo": NS(pesi=dict(veloce=0.40, stallo=0.30, virata=0.20, rollio=0.10), veloce=2.4, virata=1.8, n=4.0, ms=6.0, riserva=0.12, coda=0.85, rapporto=0.60,
                       testo=tr("Passaggi veloci e giri larghi, ma con decollo e atterraggio tranquilli: resistenza in velocità e in virata a 4 g, stallo con i flap, rollio.")),
}
# Riproduzioni di caccia: passaggi veloci, ma il carico alare è alto e in atterraggio la punta non deve cedere
MISSIONI_WARBIRD = {
    "Volo da caccia": NS(pesi=dict(stallo=0.35, veloce=0.30, virata=0.20, rollio=0.15), veloce=2.0, virata=1.7, n=4.0, ms=7.0, riserva=0.15, coda=0.9, rapporto=0.50,
                         testo=tr("Passaggi, virate strette e atterraggi senza sorprese: stallo con i flap, resistenza in velocità e a 4 g, rollio.")),
}
MINIMO = 0.995                                                      # sopra questo costo il modello resta com'era
CONSUETE = {"Aliante da termica": "Termica", "Aliante RES": "Termica", "Aliante veloce / pendio": "F3F e pendio veloce", "Motoaliante": "Tuttofare", "Tuttala": "Tuttofare", "Tuttala dritta": "Tuttofare",
            "Acrobatico": "Acrobazia", "Trainer / divertimento": "Volo tranquillo", "Jet EDF": "Jet sportivo", "Warbird": "Volo da caccia", "Delta": "Veloce", "Canard": "Volo tranquillo"}


def missioni(p):
    """Missioni adatte al modello: quelle da aliante oppure quelle dei modelli a motore da divertimento."""
    return {**MISSIONI_JET, **MISSIONI_SPORT} if p.categoria == "Jet EDF" else {**MISSIONI_WARBIRD, **MISSIONI_SPORT} if p.categoria == "Warbird" else MISSIONI_SPORT if p.sportivo else MISSIONI


def consueta(p):
    """Missione proposta per la categoria."""
    return CONSUETE.get(p.categoria, next(iter(missioni(p))))


def resistenza(r, V, n=1.0):
    """Resistenza [N] alla velocità V con fattore di carico n: stesso CL di un volo livellato a V / radice di n, quindi con un Reynolds prudente."""
    i = r.inviluppo
    cd = np.where(np.isfinite(i.CD), i.CD, 1.0)
    return float(np.interp(V / np.sqrt(n), i.V, cd)) * 0.5 * r.m.rho * V**2 * r.m.w.S


def salita(r):
    """Velocità di salita massima [m/s], come nella scheda delle prestazioni; None senza motore."""
    p, i = r.m.p, r.inviluppo
    if not p.motore:
        return None
    Vp = p.v_spinta
    T = np.maximum(p.spinta / 1000 * G0 * (1 - i.V / Vp), 0)
    return float(np.nanmax((T - np.where(np.isfinite(i.CD), i.CD * 0.5 * r.m.rho * i.V**2 * r.m.w.S, np.nan)) * i.V / r.m.W))


def rollio(r):
    """Prontezza di rollio [gradi/s per ogni m/s di velocità] con gli alettoni a fondo corsa."""
    clp = r.m.R.Cl[5]
    return float(abs(np.degrees(0.75 * r.m.R.Cl[6] * np.radians(r.m.p.alettone_gradi) / clp))) if clp else 0.0


def criterio(missione, r0, senza=()):
    """Funzione da rendere minima; vale 1 per il modello r0, a cui restano legate le velocità di confronto. senza: voci da non contare."""
    m = {**MISSIONI, **MISSIONI_SPORT, **MISSIONI_JET, **MISSIONI_WARBIRD}[missione]
    pesi = {k: w for k, w in m.pesi.items() if k not in senza}
    pesi = {k: w / sum(pesi.values()) for k, w in pesi.items()} if senza else pesi
    V, Vt = m.veloce * r0.V_eff, max(m.virata * r0.V_eff, 1.15 * np.sqrt(m.n) * r0.Vs)     # in virata deve restare lontano dallo stallo
    if "Vmax" in r0.extra:                                           # oltre la velocità massima non si vola
        V = min(V, 0.95 * r0.extra["Vmax"])
    voci = dict(caduta=lambda r: r.caduta_min, efficienza=lambda r: 1 / r.LD_max, veloce=lambda r: resistenza(r, V), potenza=lambda r: resistenza(r, V),
                virata=lambda r: resistenza(r, Vt, m.n), stallo=lambda r: r.Vs, rollio=lambda r: 1 / max(rollio(r), 1e-3),
                salita=lambda r: 1 / max(salita(r), 0.1) if r.m.p.motore else r.caduta_min)
    base = {k: voci[k](r0) for k in pesi}

    def costo(r):
        return float(sum(w * voci[k](r) / base[k] for k, w in pesi.items()))
    costo.V, costo.Vt, costo.n, costo.pesi = V, Vt, m.n, pesi
    return costo


def _segui(p, ex):
    """La fusoliera finisce sempre alla stessa distanza dal bordo d'uscita della coda e non finisce nel giro dell'elica spingente."""
    a, b = radice_coda(ex), radice_coda(p)
    if a and b and abs(sum(b) - sum(a)) > 0.05:
        allinea_coda(p, p.fus_lunghezza + sum(b) - sum(a))
    libera_elica(p)
    return p


def _alla_velocita(f, serie, V):
    return float(np.interp(V, f.V, serie))


def _comportamento(r):
    """Quello che una coda più piccola peggiora: smorzamenti, stabilità direzionale e riserva della coda quando l'ala stalla.

    Senza coda conta quanto elevone serve allo stallo, in frazione di corsa; nel canard di quanto stalla prima dell'ala.
    """
    a, p = Aereo(r), r.m.p
    s = stabilita.analizza(a, r.V_eff, scansione=False)
    z = {m.nome: m.zeta for m in s.modi if m.zeta is not None}
    coda, prima = 0.0, 1.0
    if p.config == "Classica":
        st = a.equilibrio(1.03 * r.Vs, a.stallo_equilibratore()[0] - 0.5, 0.0)[0]
        coda = float(st.carico[a.m.s_orizz].max())
    elif p.senza_coda:
        coda = abs(_alla_velocita(r.fasi["crociera"], r.fasi["crociera"].eq, r.Vs)) / float(np.degrees(a.corse()[1]))
    else:
        prima = _canard_prima(r)
    return NS(corto=z.get("Corto periodo", 0.0), olandese=z.get("Rollio olandese", 0.0), cn=r.m.Cn_beta, coda=coda, prima=prima)


def _canard_prima(r):
    """Differenza di margine allo stallo tra ala e canard alla velocità minima: positiva se il canard cede per primo."""
    f = r.fasi["crociera"]
    i = int(np.argmin(abs(f.V - r.Vs)))
    return float(f.marg_ala[i] - f.marg_can[i])


def _va_bene(c, c0):
    """Coda ammessa: buona in assoluto, oppure non peggiore di quella tipica della categoria."""
    return (c.corto >= min(stabilita.CORTO[0], 0.98 * c0.corto) and c.olandese >= min(1.2 * stabilita.OLANDESE, 0.98 * c0.olandese)
            and c.cn >= min(0.025, 0.98 * c0.cn) and c.coda <= max(0.8, 1.02 * c0.coda) and c.prima >= min(0.06, 0.98 * c0.prima))


def _nuovi_avvisi(r, r0):
    """Avvisi che il modello di partenza non aveva (si confronta l'inizio della frase senza i numeri, che cambiano)."""
    chiave = lambda a: re.sub(r"[\d,−-]", "", a)[:20]
    noti = {chiave(a) for a in r0.avvisi}
    return [a for a in r.avvisi if chiave(a) not in noti]


def equilibra(p):
    """Avvicina il baricentro reale a quello voluto: sposta la batteria dove c'è posto e, nei senza coda con le derive in punta, l'ala sulla fusoliera.

    La zavorra che resta la dice `bilancio`.
    """
    scarto = lambda t: (lambda b: abs(b.x - b.voluto))(bilancio(analizza(t, veloce=True)))
    migliore = _sposta_batteria(p)
    if p.senza_coda and radice_coda(p) is None and (e := scarto(migliore)) > 0.5:
        fine = max(p.fus_lunghezza, p.x_ala + p.sezioni[0].corda)      # la radice non deve uscire dalla fusoliera
        for d in np.arange(-40.0, 40.1, 4.0):
            t = p.copia()
            t.x_ala = round(t.x_ala + float(d), 1)
            if t.x_ala < 0.1 * p.fus_lunghezza or t.x_ala + t.sezioni[0].corda > fine:
                continue
            t = _sposta_batteria(t)
            if (x := scarto(t)) < e - 0.2:
                e, migliore = x, t
    return migliore


def _sposta_batteria(p):
    b = bilancio(analizza(p, veloce=True))
    k = next((i for i, c in enumerate(p.componenti) if "batteria" in c[0].lower()), None)
    if k is None or b.x_batteria is None:
        return p
    c = p.componenti[k]
    altri = [(q[2] - q[3] / 2, q[2] + q[3] / 2) for i, q in enumerate(p.componenti) if i != k and q[3] > 0]
    sopra = lambda x: sum(max(min(x + c[3] / 2, v) - max(x - c[3] / 2, u), 0) for u, v in altri)
    for f in np.linspace(1, 0, 41)[:-1]:
        x = c[2] + f * (b.x_batteria - c[2])
        if x - c[3] / 2 > 0 and ci_sta(p, x, *c[3:7], tondo(c[0])) and sopra(x) <= sopra(c[2]) + 0.5:
            q = p.copia()
            q.componenti[k][2] = round(float(x), 1)
            return q
    return p


def _pianta(q, costo, r0, passi, c, m, superficie, valutazioni, avanza, ammessa, profili=None):
    """Prova una nuova pianta; restituisce il progetto migliore e il suo costo."""
    w = r0.m.w
    c95 = 1000 * float(np.interp(0.95 * w.semi, w.y, w.c))
    c_re = 41000 * r0.m.nu / r0.V_min * 1000                          # sotto 40k le polari calcolate non sono affidabili
    try:
        o = ottimizza_ala(q, costo, corda_min=min(c95, max(min(80.0, 0.8 * c95), c_re)), Vs_max=1.02 * r0.Vs, superficie_max=superficie, rapporto_min=m.rapporto, valutazioni=valutazioni, avanza=avanza,
                          rapporto_max=0.8 if q.senza_coda else 1.0, alleggerisce=False)
    except ValueError:                                               # nessuna pianta ammessa: resta quella tipica
        return q, c
    t = _segui(o.progetto, q)
    if profili:
        t = profili(t)
    r = analizza(t)
    nuovo = costo(r)
    tenuto = nuovo < c - 1e-3 and ammessa(r)
    passi.append(NS(nome="Pianta", costo=nuovo, tenuto=tenuto))
    return (t, nuovo) if tenuto else (q, c)


def ottimizza_missione(p, missione, avanza=_nessuno, superficie=0.15, valutazioni=120):
    """Ottimizza il modello per una missione. Apertura e profilo di radice restano quelli scelti. La massa cresce se cresce l'ala,
    ma non cala: il guadagno non deve venire da un peso stimato.

    Un passo alla volta, tutti con lo stesso criterio, e ognuno resta solo se migliora. La velocità di stallo cresce al massimo del 3%, lo
    stallo non parte dalla punta e non devono comparire avvisi nuovi. Alla fine la batteria si sposta dove serve al baricentro.
    """
    if missione not in missioni(p):
        raise ValueError(tr("La missione «{}» non è adatta a questo modello.", missione))
    r0 = analizza(p)
    costo = criterio(missione, r0)
    q, c, passi = (_aliante if adatta(p) else _altri)(p, missione, r0, costo, avanza, superficie, valutazioni)
    if c > MINIMO:                                                    # guadagno che in volo non si sente: meglio non toccare niente
        q = p.copia()
    q = calma(equilibra(q), costo, lambda k, t="": avanza(0.97 + 0.03 * k, t))
    dopo = analizza(q)
    return NS(progetto=q, prima=r0, dopo=dopo, missione=missione, costo=costo(dopo), passi=passi, criterio=costo)


CALMO, V_CALMO = -0.032, 1.4                                         # un colpo si dimezza in una ventina di secondi: con -0,010 il modello faceva il delfino a lungo. Crescita voluta dell'oscillazione lenta [1/s], negativa = si spegne; velocità di prova rispetto allo stallo


def onda(r, a=None) -> float:
    """Crescita [1/s] dell'oscillazione lenta (cabra e rallenta, picchia e accelera) a comandi fermi, in volo lento."""
    a = a or Aereo(r)
    e = np.linalg.eigvals(stabilita.linearizza(a, stabilita.assetto(a, V_CALMO * r.Vs)).lon)
    return float(e[np.argsort(abs(e))[:2]].real.max())


def calma(p, costo=None, avanza=_nessuno, passi=18):
    """Senza coda: a comandi fermi il modello non deve cabrare e picchiare sempre di più fino allo stallo.

    Il beccheggio di una tuttala si smorza poco. Aiutano più margine statico, masse raccolte (ala più avanti sulla fusoliera) e, se non è dritta,
    più freccia e più svergolo, che lascia gli elevoni meno alzati. A ogni passo si sceglie la mossa che smorza di più per quanto costa in prestazioni e zavorra.
    """
    if not p.senza_coda:
        return p
    r0 = analizza(p)
    costo = costo or criterio(consueta(p), r0)
    freccia = p.categoria != "Tuttala dritta"
    sv = lambda t: t.sezioni[-1].svergolo - t.sezioni[0].svergolo

    def svergola(t):
        for s in t.sezioni:
            s.svergolo = round(s.svergolo - 0.5 * s.y / t.sezioni[-1].y, 2)

    def piu_freccia(t):
        x = t.x_ala + 1000 * analizza(t, veloce=True).m.cg
        for s in t.sezioni:
            s.x_ba = round(s.x_ba * 1.04, 1)
        t.x_ala = round(t.x_ala + x - (t.x_ala + 1000 * analizza(t, veloce=True).m.cg), 1)      # il baricentro resta fermo nella fusoliera

    def avanti(t):
        t.x_ala = round(t.x_ala - 0.015 * t.fus_lunghezza, 1)

    def margine(t):
        t.ms += 0.5
        if not freccia:                                              # la corsa degli elevoni cresce con il margine, altrimenti non si arriva più allo stallo
            from .ottimizza_mobili import _corsa_ala, requisiti
            _corsa_ala(t, max(t.alettone_gradi, requisiti(t)["corsa"]))
    mosse = [(margine, lambda t: t.ms < 12), (svergola, lambda t: freccia and sv(t) > min(-6.0, sv(p))),
             (piu_freccia, lambda t: freccia and p.pianta != "Curva" and t.sezioni[-1].x_ba < 1.25 * p.sezioni[-1].x_ba),
             (avanti, lambda t: t.x_ala > p.x_ala - 0.08 * p.fus_lunghezza)]

    def voto(t, r):
        return costo(r) + bilancio(r).zavorra / t.massa
    q, r = p, r0
    piombo = bilancio(r0).zavorra + 0.04 * p.massa                # portare avanti l'ala smorza ma chiede piombo nel muso: oltre così il modello non si costruisce
    base = _comportamento(r0)                                        # col baricentro troppo avanti gli elevoni non arrivano più a stallare l'ala, e in atterraggio mancano
    w, c = onda(r), voto(q, r)
    for i in range(passi):
        if w <= CALMO:
            break
        avanza(i / passi, tr("Smorzo il beccheggio"))
        prove = []
        for fai, si in mosse:
            if not si(q):
                continue
            t = q.copia()
            fai(t)
            t = _sposta_batteria(t)                                   # la fusoliera resta lunga com'è: può averla scelta l'utente
            rt = analizza(t)
            wt = onda(rt)
            if wt < w - 2e-4 and bilancio(rt).zavorra <= piombo and riserva_punta(rt) >= min(riserva_punta(r), 0.0) - 0.01 and not _nuovi_avvisi(rt, r0) and _va_bene(_comportamento(rt), base):
                ct = voto(t, rt)
                prove.append((max(ct - c, 1e-4) / (w - wt), len(prove), t, rt, wt, ct))
        if not prove:
            break
        _, _, q, r, w, c = min(prove)
    return q


def _svergolo_di(t, p):
    """Riporta lo svergolo a quello di p: la serie di profili aggiunge da capo quello che serve."""
    for s in t.sezioni:
        s.svergolo = round(float(np.interp(s.y, [k.y for k in p.sezioni], [k.svergolo for k in p.sezioni])), 2)
    return t


def _parte(avanza, a, b, nome):
    return lambda q, t="": avanza(a + (b - a) * q, nome)


def _altri(p, missione, r0, costo, avanza, superficie, valutazioni):
    """Tuttala, delta, canard, acrobatici e trainer: pianta, poi svergolo, freccia, coda e margine statico una variabile alla volta."""
    m = missioni(p)[missione]
    base = _comportamento(r0)
    riserva = min(m.riserva, riserva_punta(r0) - 0.005)
    rollio0 = rollio(r0)
    prima0 = min(0.06, 0.98 * base.prima)
    classica, senza = p.config == "Classica", p.senza_coda

    def fuori(r):
        """Di quanto si superano i limiti che si calcolano in fretta."""
        f = max(riserva - riserva_punta(r), 0) + max(0.93 - rollio(r) / max(rollio0, 1e-6), 0) + max(r.Vs / r0.Vs - 1.03, 0)
        return f + (max(prima0 - _canard_prima(r), 0) if p.config == "Canard" else 0)

    ammessa = lambda r: fuori(r) < 2e-3 and not _nuovi_avvisi(r, r0) and _va_bene(_comportamento(r), base)
    passi = []
    q, c = _pianta(p.copia(), lambda r: costo(r) + 3 * fuori(r), r0, passi, 1.0, m, superficie, valutazioni, _parte(avanza, 0.0, 0.5, tr("Pianta dell'ala")), ammessa)

    def svergola(t, d):
        b2 = t.sezioni[-1].y
        for s in t.sezioni:
            s.svergolo = round(s.svergolo + d * s.y / b2, 2)

    def freccia(t, k):
        cg = p.x_ala + 1000 * r0.m.cg
        for s in t.sezioni:
            s.x_ba = round(s.x_ba * k, 1)
        t.x_ala = round(t.x_ala + cg - (t.x_ala + 1000 * analizza(t, veloce=True).m.cg), 1)      # il baricentro resta fermo nella fusoliera

    def scala(campo, cifre):
        return lambda t, k: setattr(t, campo, round(getattr(t, campo) * k, cifre))

    sv0 = p.sezioni[-1].svergolo - p.sezioni[0].svergolo
    # In prova di volo un trainer con meno svergolo cade d'ala di più: nel volo tranquillo non si toglie
    a_freccia = senza and p.categoria != "Tuttala dritta"               # senza freccia lo svergolo non equilibra: vale il limite degli altri modelli
    simmetrico = missione == "Acrobazia" and classica                  # deve volare uguale anche rovescio
    mosse = []
    if not simmetrico:
        mosse.append((tr("Svergolo"), svergola, lambda t: [d for d in (-1.0, -0.5, *(() if missione == "Volo tranquillo" else (0.5, 1.0))) if (-4.0 if a_freccia else -2.0) <= t.sezioni[-1].svergolo - t.sezioni[0].svergolo + d - (sv0 if senza else 0) <= (3.0 if senza else -0.0)]))
    if a_freccia and not p.sportivo and p.pianta != "Curva":
        x0 = max(p.sezioni[-1].x_ba, 1e-6)
        mosse.append((tr("Freccia"), freccia, lambda t: [k for k in (0.93, 1.07) if 0.8 <= t.sezioni[-1].x_ba * k / x0 <= 1.15]))
    if not senza and m.coda < 1:
        mosse.append((tr("Coda"), scala("vht", 3), lambda t: [k for k in (0.95, 1.05) if m.coda - 1e-3 <= t.vht * k / p.vht <= 1.15]))
    if m.coda < 1 and not p.flap_atterraggio:                        # con la fusoliera grossa la deriva è già al minimo: più piccola, un colpo di direzionale mette il modello di traverso
        mosse.append(("Deriva", scala("vvt", 4), lambda t: [0.95] if t.vvt * 0.95 / p.vvt >= m.coda - 1e-3 else []))
    if p.config != "Canard":                                         # nel canard il margine statico è ciò che lo fa stallare per primo
        mosse.append((tr("Baricentro"), lambda t, d: setattr(t, "ms", t.ms + d), lambda t: [-1.0] if t.ms - 1 >= m.ms else []))
    if p.flap_atterraggio and tratto_flap(p):                                   # flap di decollo e atterraggio: oltre i 16° in giù rendono poco e picchiano
        mosse.append(("Flap", lambda t, d: setattr(t, "flap_termica", t.flap_termica + d), lambda t: [d for d in (-2.0, 2.0) if 0 <= t.flap_termica + d <= 16]))
    GIRI = 6
    for giro in range(GIRI):
        fermo = True
        for k, (nome, fai, valori) in enumerate(mosse):
            avanza(0.5 + 0.5 * (giro + k / len(mosse)) / GIRI, nome)
            scelta = None
            for v in valori(q):
                t = q.copia()
                fai(t, v)
                r = analizza(_segui(t, q))
                if costo(r) < (scelta[0] if scelta else c) - 4e-4 and ammessa(r):
                    scelta = costo(r), t
            if scelta:
                c, q = scelta
                fermo = False
                passi.append(NS(nome=nome, costo=c, tenuto=True))
        if fermo:
            break
    return q, c, passi


def _aliante(p, missione, r0, costo, avanza, superficie, valutazioni):
    """Alianti con coda: profili, pianta, ancora profili (i Reynolds sono cambiati), flap delle fasi di volo, coda e margine statico."""
    m = MISSIONI[missione]
    passi = []
    # 1. Profili: contro lo stallo di punta, quindi restano anche se il criterio non migliora
    q = adatta_profili(p, _parte(avanza, 0.0, 0.15, tr("Profili lungo l'ala"))).progetto
    c = costo(analizza(q))
    passi.append(NS(nome=tr("Profili"), costo=c, tenuto=True))
    # 2. Pianta, e di nuovo i profili ai nuovi Reynolds
    q, c = _pianta(q, costo, r0, passi, c, m, superficie, valutazioni, _parte(avanza, 0.15, 0.60, tr("Pianta dell'ala")), lambda r: r.Vs <= 1.03 * r0.Vs and riserva_punta(r) > 0.03 and not _nuovi_avvisi(r, r0),
                   lambda t: adatta_profili(_svergolo_di(t, p), _parte(avanza, 0.60, 0.75, tr("Profili sulla nuova pianta"))).progetto)
    # 3. Flap di termica e di velocità
    for k, (campo, prove) in enumerate((("flap_termica", range(0, 7)), ("flap_veloce", range(0, -6, -1))) if not p.senza_alettoni else ()):
        avanza(0.75 + 0.05 * k, tr("Flap"))
        migliore = (c, getattr(q, campo))
        for g in prove:
            t = q.copia()
            setattr(t, campo, float(g))
            r = analizza(t, veloce=True)
            if costo(r) < migliore[0] - 5e-4 and riserva_punta(r) > 0.02:
                migliore = costo(r), float(g)
        if migliore[1] != getattr(q, campo):
            q = q.copia()
            setattr(q, campo, migliore[1])
            c = migliore[0]
            passi.append(NS(nome="Flap", costo=c, tenuto=True))
    # 4. Coda e margine statico: la più piccola che lascia il modello smorzato e governabile
    minimo = m.ms
    base = _comportamento(analizza(q))
    prove = [(kh, kv, ms) for ms in sorted({v for v in (5.0, 6.5, 8.0) if minimo <= v < q.ms} | {q.ms}) for kh, kv in ((1.0, 1.0), (0.9, 1.0), (0.9, 0.9), (0.8, 0.9), (0.8, 0.8))]
    scelta = (c, None)
    for i, (kh, kv, ms) in enumerate(prove):
        avanza(0.85 + 0.15 * i / len(prove), tr("Coda e baricentro"))
        t = q.copia()
        t.vht, t.vvt, t.ms = round(q.vht * kh, 3), round(q.vvt * kv, 4), ms
        r = analizza(_segui(t, q))
        if costo(r) < scelta[0] - 5e-4 and r.Vs <= 1.03 * r0.Vs and not _nuovi_avvisi(r, r0) and _va_bene(_comportamento(r), base):
            scelta = costo(r), t
    if scelta[1] is not None:
        c, q = scelta
        passi.append(NS(nome=tr("Coda"), costo=c, tenuto=True))
    return q, c, passi

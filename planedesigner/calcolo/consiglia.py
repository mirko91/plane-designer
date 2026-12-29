"""Consigli sui profili e creazione guidata di un modello.

I candidati vengono dall'uso corrente tra gli aeromodellisti (tabelle di M. Drela per la serie AG, M. Selig per SD/S/RG, M. Hepperle per
MH, H. Quabeck per HQ). La classifica invece è calcolata: NeuralFoil ai Reynolds del modello, con la resistenza del resto dell'aereo.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .avanzamento import nessuno, tratto
from .fusoliera import lunghezza_consigliata, tuttala
from .disegno import ala_disegnata
from .pianta import CURVE, ELLITTICHE, TONDA, aggiorna, da_sezioni, forma_coda, forme_coda
from .prestazioni import G0, atmosfera, braccio_deriva, libera_elica, monta_deriva
from .profili import carica, nomi_libreria
from .progetto import Progetto, Sezione, esempio

# radice: (profilo intermedio, profilo d'estremità, nota)
PROFILI = {
    "Aliante da termica": {
        "ag35": ("ag36", "ag37", tr("Drela, alianti leggeri da 2-3 m a centine")), "ag34": ("ag35", "ag36", tr("Drela, 3 m a centine più pesanti")),
        "ag24": ("ag25", "ag26", tr("Drela, 3 m in composito")), "ag25": ("ag26", "ag27", tr("Drela, 2 m in composito più carichi")),
        "ag16": ("ag17", "ag18", tr("Drela, lancio a mano e 2 m molto leggeri")), "ag12": ("ag13", "ag14", tr("Drela, lancio a mano, equilibrio tra planata e corsa")),
        "ag40d-02r": ("ag41d-02r", "ag42d-02r", tr("Drela, 3 m in composito con alettoni")), "ag455ct-02r": ("ag46ct-02r", "ag47ct-02r", tr("Drela, DLG da 1,5 m con alettoni")),
        "sd7037": ("sd7037", "sd7037", tr("Selig-Donovan, tuttofare classico")), "s3021": ("s3021", "s3021", tr("Selig, termica con ventre quasi piatto, facile da costruire")),
        "mh32": ("mh32", "mh32", tr("Hepperle, veleggiatori veloci e versatili")), "e387": ("e387", "e387", tr("Eppler, termica classica")),
        "s4083": ("s4083", "s4083", tr("Selig, lancio a mano")), "clarky": ("clarky", "clarky", tr("Ventre piatto, il più semplice da costruire")),
        "ag23": ("ag24", "ag26", tr("Drela, 3 m in composito, più spesso")), "ag26": ("ag27", "ag27", tr("Drela, 2-3 m in composito, sottile e veloce")),
        "sa7035": ("sa7035", "sa7035", tr("Selig, più veloce della SD7037")), "sa7036": ("sa7036", "sa7036", tr("Selig, vicino alla SD7037")),
        "sd7080": ("sd7080", "sd7080", tr("Selig-Donovan, copre un ampio campo di velocità")), "s7012": ("s7012", "s7012", tr("Selig, veloce, da usare con i flap")),
        "s4110": ("s4110", "s4110", tr("Selig, volo lento")), "nm41-2f3j": ("nm41-2f3j", "nm41-2f3j", tr("Nato per F3J, secondo il nome")),
        "mid32_F3J_F5J": ("mid33_F3J_F5J", "mid34_F3J_F5J", tr("Famiglia per F3J e F5J, secondo il nome")), "hn419": ("hn419", "hn419", tr("Habe, poca resistenza")),
    },
    "Aliante veloce / pendio": {
        "mh32": ("mh32", "mh30", tr("Hepperle, F3B e pendio")), "mh30": ("mh30", "mh30", tr("Hepperle, più sottile e veloce")), "rg15": ("rg15", "rg15", tr("Girsberger, F3B e pendio, molto collaudato")),
        "hq159": ("hq159", "hq158", tr("Quabeck, curvatura bassa da usare con i flap")), "hq258": ("hq258", "hq158", tr("Quabeck, più portante")), "sd7003": ("sd7003", "sd7003", tr("Selig-Donovan, poca resistenza ai Reynolds bassi")),
        "sd7080": ("sd7080", "sd7080", tr("Selig-Donovan, veloce con buona salita")), "ag40d-02r": ("ag41d-02r", "ag43d-02r", tr("Drela, con alettoni e flap")), "sd7037": ("sd7037", "sd7037", tr("Selig-Donovan, più lento e tollerante")),
        "s6062": ("s6062", "s6062", tr("Selig, per volo veloce")), "hn354sm": ("hn354sm", "hn354sm", tr("Habe, alianti veloci")),
        "ag44ct-02r": ("ag45ct-02r", "ag46ct-02r", tr("Drela, con alettoni")), "s7012": ("s7012", "s7012", tr("Selig, veloce, da usare con i flap")),
        "nm02f3f": ("nm02f3f", "nm02f3f", tr("Nato per F3F, secondo il nome")), "nm12f3f": ("nm12f3f", "nm12f3f", tr("Nato per F3F, secondo il nome")),
        "mid304": ("mid304", "mid304", tr("Sottile, buono in velocità")), "mid44a": ("mid44b", "mid44c", tr("Famiglia dal più spesso al più sottile")),
        "hn417": ("hn419", "hn419", tr("Habe, poca resistenza")), "ag35": ("ag36", "ag37", tr("Drela, per pendio leggero")),
    },
    "Motoaliante": {
        "sd7037": ("sd7037", "sd7037", tr("Selig-Donovan, tuttofare")), "ag35": ("ag36", "ag37", tr("Drela, leggero a centine")), "ag40d-02r": ("ag41d-02r", "ag42d-02r", tr("Drela, con alettoni")),
        "mh32": ("mh32", "mh32", tr("Hepperle, più veloce")), "rg15": ("rg15", "rg15", tr("Girsberger, veloce")), "s3021": ("s3021", "s3021", tr("Selig, facile da costruire")),
        "clarky": ("clarky", "clarky", tr("Ventre piatto, semplice da costruire")), "sd7003": ("sd7003", "sd7003", tr("Selig-Donovan, poca resistenza")),
        "ag34": ("ag35", "ag36", tr("Drela, più spesso e robusto")), "s9000": ("s9000", "s9000", tr("Selig, veloce con buona portanza")),
        "sa7035": ("sa7035", "sa7035", tr("Selig, più veloce della SD7037")), "sa7036": ("sa7036", "sa7036", tr("Selig, vicino alla SD7037")),
        "sd7080": ("sd7080", "sd7080", tr("Selig-Donovan, copre un ampio campo di velocità")), "sd8040": ("sd8040", "sd8040", tr("Selig-Donovan, spesso: più posto per il longherone")),
        "s7012": ("s7012", "s7012", tr("Selig, veloce, da usare con i flap")), "s3010": ("s3010", "s3010", tr("Selig, spesso e portante")),
        "sd5060": ("sd5060", "sd5060", tr("Selig-Donovan, equilibrato")),
    },
    "Acrobatico": {
        "naca0012": ("naca0012", "naca0012", tr("Simmetrico, veloce e neutro")), "naca0014": ("naca0014", "naca0013", tr("Simmetrico, buon compromesso")), "naca0015": ("naca0015", "naca0015", tr("Simmetrico, stallo dolce e longherone alto")),
        "e168": ("e168", "e168", tr("Eppler simmetrico")), "s8035": ("s8035", "s8035", tr("Selig simmetrico per acrobazia")), "sd8020": ("sd8020", "sd8020", tr("Simmetrico sottile per Reynolds bassi")), "naca0010": ("naca0010", "naca0010", tr("Simmetrico sottile, per volo a coltello e 3D leggero")),
        "naca0013": ("naca0013", "naca0012", tr("Simmetrico, un po' più veloce del 14%")), "naca0011": ("naca0011", "naca0011", tr("Simmetrico sottile")),
        "e169": ("e169", "e169", tr("Eppler simmetrico spesso")), "e472": ("e472", "e472", tr("Eppler simmetrico per acrobazia")),
        "e474": ("e474", "e474", tr("Eppler simmetrico spesso, per acrobazia")), "e478": ("e478", "e478", tr("Eppler simmetrico molto spesso")),
        "s1048": ("s1048", "s1048", tr("Selig simmetrico")), "jhsym10": ("jhsym10", "jhsym10", tr("Simmetrico sottile per Reynolds bassi")),
    },
    "Trainer / divertimento": {
        "clarky": ("clarky", "clarky", tr("Il classico: lento, tollerante, ventre piatto")), "naca2412": ("naca2412", "naca2412", tr("Semisimmetrico, più neutro")), "naca2415": ("naca2415", "naca2415", tr("Semisimmetrico spesso, stallo dolce")),
        "naca4412": ("naca4412", "naca4412", tr("Molto portante, per volo lento")), "sd7062": ("sd7062", "sd7062", tr("Selig-Donovan spesso, portante e robusto")), "e205": ("e205", "e205", tr("Eppler, più efficiente")), "s3021": ("s3021", "s3021", tr("Selig, efficiente e facile")),
        "sd7034": ("sd7034", "sd7034", tr("Selig-Donovan, portante")), "sd8040": ("sd8040", "sd8040", tr("Selig-Donovan, più efficiente")),
        "s2091": ("s2091", "s2091", tr("Selig, portante")), "s4310": ("s4310", "s4310", tr("Selig, portante")),
        "s3010": ("s3010", "s3010", tr("Selig, efficiente")), "mh84": ("mh84", "mh84", tr("Hepperle, spesso e portante")),
        "clarkz": ("clarkz", "clarkz", tr("Variante più portante del Clark Y")), "usa35b": ("usa35b", "usa35b", tr("Classico degli aerei leggeri d'epoca")),
        "hq3513": ("hq3513", "hq3513", tr("Quabeck, curvo e spesso")), "goe398": ("goe398", "goe398", tr("Gottinga, spesso e portante")),
        "naca23012": ("naca23012", "naca23012", tr("Momento picchiante molto basso")),
    },
    "Jet EDF": {
        "rg15": ("rg15", "rg15", tr("Girsberger, veloce e collaudato, buono con i flap")), "mh30": ("mh30", "mh30", tr("Hepperle, sottile: per andare forte")), "mh32": ("mh32", "mh32", tr("Hepperle, più portante")),
        "mh43": ("mh43", "mh43", tr("Hepperle, nato per modelli veloci")), "naca1410": ("naca1410", "naca1410", tr("Poco curvo, quasi neutro in rovescio")), "naca2410": ("naca2410", "naca2410", tr("Semisimmetrico, stallo prevedibile")),
        "naca2412": ("naca2412", "naca2412", tr("Semisimmetrico più spesso: posto per il carrello")), "naca0010": ("naca0010", "naca0010", tr("Simmetrico, per acrobazia")), "naca64a210": ("naca64a210", "naca64a210", tr("Serie 6 della NACA, da jet")),
        "e374": ("e374", "e374", tr("Eppler, veloce e abbastanza spesso")), "e222": ("e222", "e222", tr("Eppler, spesso il 10%")), "sd6060": ("sd6060", "sd6060", tr("Selig-Donovan, poca resistenza")), "s6062": ("s6062", "s6062", tr("Selig, per volo veloce")),
        "hq159": ("hq159", "hq159", tr("Quabeck, curvatura bassa da usare con i flap")), "sd7003": ("sd7003", "sd7003", tr("Selig-Donovan, poca resistenza ai Reynolds bassi")), "sd8020": ("sd8020", "sd8020", tr("Simmetrico per Reynolds bassi")),
    },
    "Tuttala": {
        "mh60": ("mh60", "mh60", tr("Hepperle, tuttala a freccia")), "mh61": ("mh61", "mh61", tr("Hepperle, tuttala veloce")), "mh45": ("mh45", "mh45", tr("Hepperle, autostabile e veloce")), "mh62": ("mh62", "mh62", tr("Hepperle, tuttala, più sottile")),
        "hs522": ("hs522", "hs522", tr("Siegmann, tuttala da pendio")), "hs520": ("hs520", "hs520", tr("Siegmann, tuttala veloce")), "e184": ("e184", "e184", tr("Eppler, momento quasi nullo")), "emx07": ("emx07", "emx07", tr("Autostabile, per ali volanti senza freccia")),
        "PW106": ("PW106", "PW106", tr("Wick, tuttala, portante")), "PW51i": ("PW51i", "PW51i", tr("Wick, tuttala, veloce")),
        "hs510": ("hs510", "hs510", tr("Siegmann, tuttala")), "hs2080": ("hs2080", "hs2080", tr("Siegmann, più sottile e veloce")),
        "s5010": ("s5010", "s5010", tr("Selig, autostabile, spesso")), "s5020": ("s5020", "s5020", tr("Selig, autostabile, più sottile")),
        "mid371": ("mid371", "mid371", tr("Momento quasi nullo, portante")),
    },
    "Delta": {
        "naca0008": ("naca0008", "naca0008", tr("Simmetrico sottile")), "naca0010": ("naca0010", "naca0010", tr("Simmetrico, più spazio per longherone e servi")), "mh45": ("mh45", "mh45", tr("Autostabile, più portante")),
        "sd8020": ("sd8020", "sd8020", tr("Simmetrico per Reynolds bassi")), "e184": ("e184", "e184", tr("Momento quasi nullo")),
        "PW106": ("PW106", "PW106", tr("Wick, autostabile, portante")), "PW51i": ("PW51i", "PW51i", tr("Wick, autostabile, veloce")),
        "s5010": ("s5010", "s5010", tr("Selig, autostabile, spesso")), "s5020": ("s5020", "s5020", tr("Selig, autostabile, più sottile")),
        "hs510": ("hs510", "hs510", tr("Siegmann, autostabile")), "hs520": ("hs520", "hs520", tr("Siegmann, autostabile")),
        "mh60": ("mh60", "mh60", tr("Hepperle, momento quasi nullo")), "jhsym10": ("jhsym10", "jhsym10", tr("Simmetrico per Reynolds bassi")),
    },
    "Canard": {
        "sd7037": ("sd7037", "sd7037", "Tuttofare"), "clarky": ("clarky", "clarky", tr("Semplice da costruire")), "rg15": ("rg15", "rg15", "Veloce"), "s3021": ("s3021", "s3021", tr("Facile ed efficiente")), "sd7062": ("sd7062", "sd7062", tr("Spesso e robusto")),
        "sa7036": ("sa7036", "sa7036", tr("Selig, vicino alla SD7037")), "sd8040": ("sd8040", "sd8040", tr("Selig-Donovan, spesso ed efficiente")),
        "s3010": ("s3010", "s3010", tr("Selig, spesso e portante")), "sd7032": ("sd7032", "sd7032", tr("Selig-Donovan, molto portante")),
        "sd7034": ("sd7034", "sd7034", tr("Selig-Donovan, portante")), "sd7080": ("sd7080", "sd7080", tr("Selig-Donovan, ampio campo di velocità")),
        "s2091": ("s2091", "s2091", tr("Selig, portante")), "ag34": ("ag35", "ag36", tr("Drela, efficiente")),
    },
}
PROFILI["Warbird"] = {
    "naca2414": ("naca2414", "naca2412", tr("Semisimmetrico spesso: stallo dolce, posto per il carrello")), "naca2412": ("naca2412", "naca2412", tr("Semisimmetrico, prevedibile")), "naca2415": ("naca2415", "naca2413", tr("Semisimmetrico spesso, longherone alto")),
    "naca1412": ("naca1412", "naca1412", tr("Poco curvo, meglio in rovescio")), "naca23012": ("naca23012", "naca23012", tr("Di molti caccia veri; in scala stalla più secco")), "naca23015": ("naca23015", "naca23012", tr("Come sul vero, più spesso alla radice")),
    "e205": ("e205", "e205", tr("Eppler, più efficiente")), "s3021": ("s3021", "s3021", tr("Selig, efficiente e facile")), "sd8040": ("sd8040", "sd8040", tr("Selig-Donovan, poca resistenza")), "sd7062": ("sd7062", "sd7062", tr("Selig-Donovan spesso e portante")),
    "rg15": ("rg15", "rg15", tr("Girsberger, veloce, sottile")), "naca0014": ("naca0014", "naca0013", tr("Simmetrico, per acrobazia")),
}
PROFILI["Tuttala dritta"] = PROFILI["Tuttala"]
# RES: ala a centine senza parti mobili, quindi niente profili nati per alettoni o flap
PROFILI["Aliante RES"] = {k: PROFILI["Aliante da termica"][k] for k in ("ag35", "ag34", "ag24", "ag25", "ag16", "ag12", "s3021", "e387", "s4083", "clarky", "ag23", "ag26", "s4110", "sd7037")}
PROFILI["Aliante RES"]["ag36"] = ("ag36", "ag37", tr("Drela, usato con piccole modifiche in RES da gara"))
# Pesi: caduta minima, efficienza, resistenza in velocità, portanza massima, spessore utile al longherone
PESI = {
    "Aliante da termica": (.40, .25, .15, .15, .05), "Aliante RES": (.40, .25, .15, .15, .05), "Aliante veloce / pendio": (.10, .25, .45, .15, .05), "Motoaliante": (.25, .30, .20, .15, .10), "Acrobatico": (0, .10, .30, .45, .15),
    "Trainer / divertimento": (.15, .15, .05, .45, .20), "Warbird": (0, .10, .30, .40, .20), "Jet EDF": (0, .10, .40, .35, .15), "Tuttala": (.20, .30, .25, .20, .05), "Tuttala dritta": (.20, .30, .25, .20, .05), "Delta": (.05, .20, .35, .30, .10), "Canard": (.15, .30, .20, .25, .10),
}
# Carico alare [g/dm²] tipico per ogni metro e mezzo d'apertura, allungamento tipico: servono a proporre misure sensate
TIPICI = {
    "Aliante da termica": (22, 11, (12, 40)), "Aliante RES": (12.7, 11.3, (9, 22)), "Aliante veloce / pendio": (40, 11.5, (30, 75)), "Motoaliante": (32, 11, (18, 60)), "Acrobatico": (52, 5, (30, 90)),
    "Trainer / divertimento": (45, 6, (25, 75)), "Warbird": (71, 5.8, (45, 110)), "Jet EDF": (91, 5.1, (60, 130)), "Tuttala": (28, 8.5, (15, 55)), "Tuttala dritta": (29, 7.7, (14, 50)), "Delta": (32, 2.6, (18, 60)), "Canard": (42, 6.5, (25, 70)),
}


def _prepara_tabelle(nomi, ncrit, avanza):
    """Calcola in parallelo le polari di molti profili: NeuralFoil passa quasi tutto il tempo in prodotti di matrici, che non bloccano Python."""
    def una(nome):
        try:
            carica(nome).tabella(ncrit=ncrit)
        except Exception:
            pass                                                      # chi non si carica viene scartato dopo, in `consiglia`
    una(nomi[0])                                                      # la rete neurale si legge dal disco una volta sola
    e = ThreadPoolExecutor(4)
    try:
        for i, _ in enumerate(e.map(una, nomi[1:])):
            if avanza:
                avanza(0.9 * i / len(nomi), nomi[i + 1])
    finally:
        e.shutdown(cancel_futures=True)                               # anche se l'utente interrompe


def consiglia(cat, corda, allungamento, carico, quota=200.0, ncrit=9.0, extra=(), avanza=None, personali=None) -> list:
    """Classifica dei profili; `extra` può nominare anche quelli del progetto, che stanno in `personali`. corda = CMA [mm], carico alare [g/dm²]. Voto 0-100 rispetto al migliore di ogni voce."""
    rho, nu = atmosfera(quota)
    WS, c = carico * G0 / 10, corda / 1000                          # N/m²
    prova = dict(PROFILI[cat])
    for e in extra:
        prova.setdefault(e, (e, e, "Dalla libreria, scelto solo in base al calcolo"))
    cd0 = 0.012 if cat in ("Acrobatico", "Trainer / divertimento", "Warbird", "Jet EDF", "Delta", "Canard") else 0.006
    out, molti = [], len(prova) > 40
    if molti:
        _prepara_tabelle(list(prova), ncrit, avanza)
    for i, (nome, (m, t, nota)) in enumerate(prova.items()):
        if avanza:
            avanza(0.9 + 0.1 * i / len(prova) if molti else i / len(prova), nome)
        try:
            q = carica(nome, personali)
        except Exception:
            continue
        # clmax alla velocità di stallo, che dipende a sua volta dal clmax
        cm = 1.1
        for _ in range(4):
            Re = np.sqrt(2 * WS / (rho * cm)) * c / nu
            cm = float(np.ravel(q.cl_limiti(np.array([Re]), ncrit=ncrit)[1])[0])
        cl = np.linspace(0.08, 0.92 * cm, 60)
        V = np.sqrt(2 * WS / (rho * cl))
        cd = np.asarray(q.cd_da_cl(cl, V * c / nu, ncrit=ncrit))
        CD = cd + cd0 + cl**2 / (np.pi * allungamento * 0.95)
        E, cad = cl / CD, V * CD / cl
        j = int(np.argmax(E))
        V2 = 2.0 * np.sqrt(2 * WS / (rho * cm)) * 1.3                 # stessa velocità per tutti a parità di clmax: si usa quella media qui sotto
        out.append(NS(nome=nome, medio=m, punta=t, nota=nota, clmax=cm, Vs=float(np.sqrt(2 * WS / (rho * cm))), E=float(E[j]), V_E=float(V[j]), caduta=float(cad.min()), sp=q.spessore, curv=q.curvatura, V=V, CD=CD, cl=cl, V2=V2,
                      Re=float(V[j] * c / nu), profilo=q))
    if not out:
        raise ValueError(tr("Nessun profilo utilizzabile per queste misure."))
    V2 = float(np.median([o.V2 for o in out]))
    for o in out:
        o.cd_v = float(np.interp(V2, o.V[::-1], o.CD[::-1]))
        o.V_v = V2
    voci = (("caduta", min, -1), ("E", max, 1), ("cd_v", min, -1), ("clmax", max, 1), ("sp", max, 1))
    pesi = PESI[cat]
    ref = {k: f(getattr(o, k) for o in out) for k, f, _ in voci}
    for o in out:
        o.parti = [100 * ((getattr(o, k) / ref[k]) if s > 0 else ref[k] / getattr(o, k)) for k, _, s in voci]
        o.parti[4] = min(100.0, 100 * o.sp / 0.09)                    # oltre il 9% lo spessore non porta altri vantaggi
        # Differenze di pochi punti percentuali contano: si amplifica lo scarto dal migliore
        o.voto = max(0.0, 100 - 2.5 * sum(w * (100 - v) for w, v in zip(pesi, o.parti)))
    out.sort(key=lambda o: -o.voto)
    nomi = (tr("minor caduta"), tr("miglior efficienza"), tr("meno resistenza in velocità"), tr("più portanza massima"), "")
    for o in out:
        o.pregi = [t for t, k, (_, f, _) in zip(nomi, ("caduta", "E", "cd_v", "clmax", "sp"), voci) if t and abs(getattr(o, k) / ref[k] - 1) < 0.005]
    return out


# Per la ricerca in libreria: spessore minimo e massimo, curvatura massima, |Cm| massimo
LIMITI = {
    "Aliante da termica": (.060, .100, .05, .12), "Aliante RES": (.060, .100, .05, .12), "Aliante veloce / pendio": (.070, .100, .04, .10), "Motoaliante": (.070, .105, .05, .12), "Acrobatico": (.090, .160, .002, .01),
    "Trainer / divertimento": (.100, .160, .05, .12), "Warbird": (.100, .160, .03, .08), "Jet EDF": (.078, .125, .026, .08), "Tuttala": (.075, .120, .03, .012), "Tuttala dritta": (.075, .120, .03, .012), "Delta": (.070, .120, .03, .012), "Canard": (.085, .140, .05, .12),
}


def cerca_libreria(cat, corda, allungamento, carico, quota=200.0, avanza=None, quanti=40) -> list:
    """Come `consiglia`, ma su tutta la libreria: i migliori `quanti`, più i consigliati della categoria."""
    smin, smax, cmax, cm = LIMITI[cat]
    scelti, visti = [], {carica(q).coordinate.round(4).tobytes() for q in PROFILI[cat]}
    nomi = nomi_libreria()
    for i, nome in enumerate(nomi):
        if avanza and i % 25 == 0:
            avanza(0.4 * i / len(nomi), tr("Scelgo i profili adatti"))
        try:
            q = carica(nome)
            firma = q.coordinate.round(4).tobytes()
            if not smin <= q.spessore <= smax or not -0.002 <= q.curvatura <= cmax or firma in visti:
                continue
            r = q.polare(np.array([2.0, 4.0]), 2e5)
        except Exception:
            continue
        # Con poca confidenza (contorni ruvidi, bordi d'uscita spessi) la classifica non sarebbe affidabile
        if r["confidenza"].min() > 0.85 and abs(r["cm"].mean()) <= cm:
            visti.add(firma)
            scelti.append(nome)
    L = consiglia(cat, corda, allungamento, carico, quota, extra=scelti, avanza=avanza and (lambda q, t: avanza(0.4 + 0.6 * q, tr("Calcolo la classifica"))))
    return [o for i, o in enumerate(L) if i < quanti or o.nome in PROFILI[cat]]


def stima_misure(cat, apertura):
    """Corda media e massa tipiche per un'apertura: il carico alare cresce circa con la radice della scala."""
    p = esempio(cat)
    k, AR, _ = TIPICI[cat]
    S = apertura**2 / AR / 1e4                                       # dm²
    carico = k * (apertura / p.apertura) ** 0.7
    return round(apertura / AR), round(S * carico / 10) * 10


def lunghezza_tipica(chi, apertura, radice, deriva):
    """(minima, tipica, massima) della fusoliera [mm] per categoria e apertura."""
    return lunghezza_consigliata(tuttala(deriva) if chi == "Tuttala" else chi, apertura, radice)


def crea(cat, apertura, corda, massa, nome="", pianta=None, coda=None, angolo_v=0.0, profilo=None, costruzione=None, n_max=None, dimensiona_tutto=True, quota=200.0, lunghezza=0.0,
         pianta_h=None, pianta_v=None, deriva=None, serie=False, avanza=None, missione=None, esito=None, mobili=False, ventola=0.0, assesta=True, carrello=None, alettoni_flap=None) -> Progetto:
    """Progetto completo a partire da poche scelte: scala l'esempio della categoria e lo ridimensiona sui carichi.

    pianta: None = come l'esempio, "Sezioni" oppure il nome di una curva di CURVE.
    profilo: (radice, medio, estremità).
    serie: dal profilo di radice ne ricava uno per ogni sezione, adatto al suo Reynolds e senza stallo d'estremità (`adatta_profili`).
    missione: una voce di MISSIONI; ottimizza insieme pianta, profili, svergolo, flap, coda e baricentro, purché sia tra quelle del modello (`missioni`). In `esito["ottimo"]` il confronto.
    pianta_h, pianta_v: forma di piano orizzontale (o canard, o pannelli a V) e deriva, da PIANTE_CODA; None = come l'ala.
    deriva: per senza coda e canard, da DERIVE; None = come l'esempio.
    mobili: sceglie misure e corse delle parti mobili (`ottimizza_mobili`); in `esito["mobili"]` il confronto.
    ventola: diametro [mm] tra quelli di `motore.VENTOLE`; 0 = la più leggera che spinge abbastanza. Solo per i jet.
    assesta: senza coda e senza missione smorza il beccheggio (`calma`) e sistema la batteria; il ricalco non lo vuole, la forma è quella vera.
    carrello: una voce di CARRELLI; None = come l'esempio.
    alettoni_flap: nelle fasi di volo gli alettoni si muovono con i flap; None = come l'esempio.
    lunghezza: della fusoliera [mm]; 0 = quella consigliata per categoria e apertura.
    """
    p = esempio(cat)
    if deriva and p.config != "Classica" and deriva != p.deriva_tipo:
        monta_deriva(p, deriva)                                       # sull'esempio: dopo si scala tutto insieme
    p.carrello_tipo = carrello or p.carrello_tipo
    p.alettoni_flap = p.alettoni_flap if alettoni_flap is None else alettoni_flap
    b0, S0 = p.apertura, _superficie(p)
    S = apertura * corda / 1e4
    k, kc = apertura / b0, (S / S0) / (apertura / b0)
    if p.pianta == "Curva" and pianta == "Sezioni":
        p.pianta = "Sezioni"
        p.sezioni = [Sezione(0, 215, 0, 1.5, 0, "mh32"), Sezione(500 * b0 / 2100, 200, 6, 1.5, 0, "mh32"), Sezione(900 * b0 / 2100, 160, 26, 1.5, 0, "mh30"), Sezione(b0 / 2, 105, 52, 0, 0, "mh30")]
        kc = (S / _superficie(p)) / k
    freccia = cat in ("Tuttala", "Delta", "Canard", "Jet EDF")
    km = (massa / p.massa) ** (1 / 3)                                 # gli ingombri dei componenti vanno con la radice cubica della massa
    ex_dens, ex_massa = p.densita_ala, p.massa
    for s in p.sezioni:
        s.y, s.corda, s.x_ba = s.y * k, s.corda * kc, s.x_ba * (k if freccia else kc)
    p.pianta_corda *= kc
    # Fusoliera: lunga in base all'apertura, larga quanto basta ai componenti
    L = max(lunghezza, 50) if lunghezza else lunghezza_tipica(cat, apertura, p.sezioni[0].corda, p.deriva_tipo)[1]
    kl = L / p.fus_lunghezza
    p.fus_lunghezza = float(L)
    for a in ("fus_larghezza", "fus_larg_ala", "fus_larg_deriva", "fus_altezza", "fus_trave"):
        setattr(p, a, round(getattr(p, a) * max(km, 0.6), 1))
    p.fus_parete = round(float(np.clip(p.fus_parete * km, 0.6, 3)), 1)
    p.x_ala, p.z_ala = round(p.x_ala * kl, 1), round(p.z_ala * km, 1)
    for c in p.componenti:
        c[1] = round(c[1] * massa / ex_massa, 1)
        c[2] = round(c[2] * kl, 1)
        for j in (3, 4, 5, 6):
            c[j] = round(c[j] * km * (0.97 if j < 6 else 1), 1)
        if c[3] > 0:                                                  # non deve sporgere dal naso
            c[2] = round(max(c[2], c[3] / 2 + 0.5), 1)
    p.massa, p.spinta = float(massa), round(p.spinta * massa / ex_massa)
    p.densita_ala = round(ex_dens * (massa / S) / (ex_massa / S0), 1)
    p.quota = quota
    if p.ventola:
        monta_ventola(p, ventola)
    p.zavorra_x = round(p.zavorra_x * kl, 1)
    if pianta in CURVE:
        p.pianta = "Curva"
        p.pianta_x, p.pianta_y = (list(map(float, v)) for v in CURVE[pianta])
        if cat == "Tuttala dritta" and pianta in ELLITTICHE:
            p.pianta_x[1], p.pianta_y[-2] = TONDA
        da_sezioni(p) if esempio(cat).pianta != "Curva" else None
        p.pianta_corda *= S / _superficie(p)
    aggiorna(p)
    f = S / _superficie(p)                                            # ultimo ritocco: superficie esatta
    if p.pianta == "Curva":
        p.pianta_corda = round(p.pianta_corda * f, 1)
        aggiorna(p)
    for s in p.sezioni:
        s.y, s.corda, s.x_ba = round(s.y, 1), round(s.corda, 1), round(s.x_ba, 1)
    if coda and p.config == "Classica":
        p.coda_tipo, p.diedro_vcoda = coda, float(angolo_v)
    come_ala = forme_coda(forma_coda(p) or "Trapezia", p.coda_tipo) if p.config == "Classica" else (p.pianta_h, p.pianta_v)
    if cat == "Tuttala dritta" and pianta in ELLITTICHE:
        come_ala = p.pianta_h, "Ellittica"
    p.pianta_h, p.pianta_v = pianta_h or come_ala[0], pianta_v or come_ala[1]
    if p.pianta == "Curva" and not ala_disegnata(p):                  # una coda a spline parte dalla curva dell'ala
        p.curva_h, p.curva_v = ([list(p.pianta_x), list(p.pianta_y)] for _ in range(2))
    p.flap_tipici()
    if cat == "Tuttala" and p.deriva_tipo == "Centrale":
        p.braccio_v = braccio_deriva(p)
    if profilo:
        n = len(p.sezioni)
        for i, s in enumerate(p.sezioni):
            s.profilo = profilo[0] if i == 0 or (i < n - 1 and s.y < 0.45 * apertura / 2) else profilo[2] if i == n - 1 else profilo[1]
    if not lunghezza:
        libera_elica(p)
    if nome:
        p.nome = nome
    p.n_max = float(n_max or p.n_max)
    if costruzione:
        applica_costruzione(p, costruzione)
    if p.senza_coda and not missione and assesta:                                 # con una missione lo fa `ottimizza_missione`
        from .missione import calma, equilibra
        p = calma(equilibra(p) if cat == "Tuttala dritta" else p)
    fine = nessuno
    if mobili and avanza:
        avanza, fine = tratto(avanza, 0.0, 0.8), tratto(avanza, 0.8, 1.0)
    if missione:                                                      # prima del longherone: cambiano corde e spessori
        from .missione import missioni, ottimizza_missione
        if missione in missioni(p):
            o = ottimizza_missione(p, missione, *([avanza] if avanza else []))
            p = o.progetto
            if esito is not None:
                esito["ottimo"] = o
    elif serie:                                                       # prima del longherone: gli spessori cambiano
        from .serie import adatta, adatta_profili
        if adatta(p):
            p = adatta_profili(p, *([avanza] if avanza else [])).progetto
    if mobili:                                                        # dopo la pianta: rollio e comandi dipendono da ala e coda definitive
        from .ottimizza_mobili import ottimizza_mobili
        o = ottimizza_mobili(p, avanza=fine, missione=missione if missione else None)
        p = o.progetto
        if esito is not None:
            esito["mobili"] = o
    if dimensiona_tutto:
        p = ridimensiona(p, nessuno if missione or serie or not avanza else avanza)
    return p


TIRO = 1.10                                                          # spinta / peso da fermo sotto cui un jet non si propone


def monta_ventola(p, diametro=0.0):
    """Sceglie la ventola dal catalogo e le fa posto: fusoliera, ugello, componenti. La massa totale resta quella chiesta: la differenza va nella batteria."""
    from .motore import campi_ventola, ventola_per
    v = ventola_per(TIRO * p.massa, diametro)
    for k, x in campi_ventola(v).items():
        setattr(p, k, x)
    d = p.ventola_d
    # Stesse proporzioni del modello di partenza attorno alla ventola, ma mai meno del condotto
    p.fus_larghezza, p.fus_altezza = (round(max(x, k * d), 1) for x, k in ((p.fus_larghezza, 1.45), (p.fus_altezza, 1.60)))
    p.fus_trave = round(0.89 * d, 1)
    c = {q[0]: q for q in p.componenti}
    ven, bat = c.get("Ventola e motore"), c.get("Batteria motore")
    if ven and bat:
        ex = bat[1]
        bat[1] = round(max(ex + ven[1] - v.massa, 0.5 * ex), 1)
        for j in (3, 4, 5):
            bat[j] = round(bat[j] * (bat[1] / ex) ** (1 / 3), 1)
        ven[1], ven[3:6] = v.massa, [round(0.93 * d, 1), round(1.10 * d, 1), round(1.10 * d, 1)]
        p.bat_mah = float(max(round(bat[1] * DENSITA_LIPO / (3.7 * p.bat_celle), -2), 500))


DENSITA_LIPO = 150.0                                                 # [Wh/kg], batterie LiPo da modello


def _superficie(p):
    """Superficie alare [dm²]."""
    from .pianta import espandi
    s = espandi(p, 40).sezioni
    return 2 * sum((b.y - a.y) * (a.corda + b.corda) / 2 for a, b in zip(s, s[1:])) / 1e4


def applica_costruzione(p, nome):
    """Materiali di partenza per ogni metodo costruttivo."""
    from .progetto import COSTRUZIONI
    p.costruzione = nome
    grande = p.apertura > 1600
    legno = dict(riv_mat="Balsa", rivestimento=1.5 if grande else 1.0, nucleo="Vuoto o centine", long_mat="Carbonio pultruso")
    scelte = {
        COSTRUZIONI[0]: legno,
        COSTRUZIONI[1]: dict(legno, riv_mat="PLA / PETG", rivestimento=0.8, long_tipo="Tubo"),
        COSTRUZIONI[2]: dict(legno, riv_mat="Balsa" if p.sportivo else "Vetro ±45°", rivestimento=1.5 if p.sportivo else 0.15, nucleo="XPS"),
        COSTRUZIONI[3]: dict(legno, riv_mat="Carbonio ±45°", rivestimento=0.2, nucleo="Rohacell / Airex", long_mat="Carbonio unidirezionale laminato"),
    }
    for k, v in scelte.get(nome, legno).items():
        setattr(p, k, v)
    p.long_larg = max(3.0, round(p.apertura / 350))
    p.bai_l = max(40.0, float(5 * round(0.06 * p.apertura / 5)))


def ridimensiona(p, avanza=nessuno):
    """Longherone e baionetta sui carichi del modello."""
    from .prestazioni import analizza
    from .struttura import dimensiona
    for giro in range(4):
        r = analizza(p, avanza=nessuno if giro else avanza)
        try:
            d = dimensiona(r)
        except ValueError:                                            # solette troppo strette: si allargano
            p.long_larg = round(p.long_larg * 1.5, 1)
            continue
        for k, v in d.items():
            setattr(p, k, v)
        if p.long_tipo == "Tubo":
            break
        if p.long_sp_r <= 3 or giro == 3:
            break
        p.long_larg = round(p.long_larg * 1.4, 1)
    return p

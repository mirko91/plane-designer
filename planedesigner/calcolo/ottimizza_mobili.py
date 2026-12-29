"""Misure e corse delle parti mobili per ogni tipo di modello: la parte più piccola che fa il suo lavoro con una corsa ragionevole.

Il lavoro si misura in volo lento, a 1,3 volte lo stallo, dove i comandi rendono meno:
- alettoni o elevoni: una velocità di rollio adatta alla categoria (o quella chiesta);
- elevatore: portare l'ala allo stallo anche con il baricentro del 5% della corda più avanti;
- direzionale: togliere l'imbardata degli alettoni e tenere una scivolata;
- aerofreni: una planata ripida, spostando poco l'assetto.
Sull'ala decide anche la resistenza, con lo stesso criterio di `missione.py`: la profondità del flap cambia le polari e, senza coda, quella degli elevoni l'equilibrio.
Una parte più corta in corda pesa meno sul servo (la coppia va con il quadrato della corda) ma chiede più corsa: per questo c'è un limite di corsa e uno di profondità.
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .avanzamento import nessuno, tratto
from .mobili import controllo, effetto
from .missione import _nuovi_avvisi, consueta, criterio
from .prestazioni import G0, analizza, tratto_alettoni, tratto_flap, tratto_freni
from .radio import differenziale
from .serie import riserva_punta
from .servi import PREDEFINITI, calcola_servi
from .stabilita import con_baricentro
from .volo import Aereo

# rollio: pb/2V a comando pieno; corsa: massima di alettoni o elevoni [gradi]; beta: scivolata da tenere col direzionale [gradi]; eq e dir: profondità minime;
# cabra: quante volte la corsa che basta per lo stallo; corsa_dir: la minima del direzionale [gradi]; da: dove possono cominciare gli elevoni [% semiala]
TIPICI = dict(rollio=0.085, corsa=20.0, beta=10.0, eq=0.28, dir=0.30, cabra=1.25, corsa_dir=15.0, da=5.0)
CATEGORIE = {
    "Aliante RES": dict(beta=16.0, dir=0.40, corsa_dir=25.0),                         # si vira di direzionale
    "Aliante veloce / pendio": dict(rollio=0.095),
    "Acrobatico": dict(rollio=0.15, corsa=22.0, beta=20.0, eq=0.42, dir=0.42, cabra=1.8, corsa_dir=25.0),      # vite, frullini e volo a coltello: il calcolo non li vede
    "Trainer / divertimento": dict(rollio=0.090, eq=0.32),
    "Warbird": dict(rollio=0.080, corsa=18.0, eq=0.34, dir=0.34, cabra=1.2, corsa_dir=18.0),
    # In velocità gli stessi gradi rendono la metà in più, e un jet vola a tre volte lo stallo: chi chiede di più qui, là fa due tonneaux al secondo
    "Jet EDF": dict(rollio=0.075, corsa=18.0, corsa_dir=12.0, eq=0.32, dir=0.30, cabra=1.1),        # tutta cabrata in velocità non deve stallare di scatto
    "Tuttala": dict(rollio=0.080),
    "Tuttala dritta": dict(rollio=0.090, corsa=12.0, da=25.0),                        # con elevoni più lunghi o più corsa, tutta cabrata si avvita invece di cadere d'ala e riprendersi
    "Delta": dict(rollio=0.12),
}
EQ_MAX, DIR_MAX = 0.50, 0.55                                        # profondità oltre cui non si va
CORSA_CODA, CORSA_DIR = 16.0, 25.0                                # corsa [gradi] oltre cui conviene una parte più profonda
FONDO_CODA, FONDO_DIR = 25.0, 32.0                                # e quella che non si supera mai
PLANATA_FRENI = 6.0
LEVA_MIN = 6.0                                                      # foro più interno di una squadretta normale [mm]
ANGOLO_SERVO = 45.0


def requisiti(p) -> dict:
    k = {**TIPICI, **CATEGORIE.get(p.categoria, {})}
    if p.categoria == "Tuttala dritta":                              # con più margine serve più corsa per arrivare allo stallo, e tutta cabrata non si avvita (provato in volo)
        k["corsa"] = float(np.clip(round(2 * (12.0 + 1.35 * (p.ms - 5.0))) / 2, 12.0, 17.0))
    return k


def rollio_tipico(r) -> float:
    """Velocità di rollio [gradi/s] a 1,3 volte lo stallo da cui partire per la categoria."""
    return float(np.degrees(requisiti(r.p0)["rollio"] * 2 * 1.3 * r.Vs / r.m.w.b))


def rollio(a) -> float:
    """Velocità di rollio [gradi/s] a comando pieno e 1,3 volte lo stallo, con la resa vera della parte mobile: la stessa della scheda Parti mobili."""
    return abs(effetto(a, 1.3 * a.r.Vs, alettoni=a.p.alettone_gradi).rollio) if tratto_alettoni(a.p) else 0.0


def _per_grado(r):
    """Rollio per grado [1/s] dal solo reticolo, senza attrito: serve a confrontare tante misure in fretta."""
    R = r.m.R
    return float(abs(0.75 * R.Cl[6] / R.Cl[5]) * 1.3 * r.Vs) if R.Cl[5] else 0.0


def _leve(p, nome, gradi):
    """Corsa nuova e leva del servo che gli fa fare circa 45°: più il servo gira, meno coppia serve e meno conta il gioco."""
    _, _, lq, ns = p.servi_leve.get(nome, PREDEFINITI[nome])
    leva = max(LEVA_MIN, round(2 * lq * np.sin(np.radians(gradi)) / np.sin(np.radians(ANGOLO_SERVO))) / 2)
    p.servi_leve = {**p.servi_leve, nome: [float(gradi), float(leva), lq, ns]}


def _corsa_ala(p, gradi):
    p.alettone_gradi = float(gradi)
    _leve(p, "Elevone" if p.senza_coda else "Alettone", gradi)


def _nome_eq(p, r):
    return "Pannello coda a V" if r.m.t.tipo == "A V" else "Stabilizzatore mobile" if p.tutto_mobile else "Equilibratore"


def _tutta(p):
    """Lo stesso progetto con corse lunghissime: i conti di quanto serve non devono fermarsi alla corsa di oggi."""
    q = p.copia()
    q.servi_leve = {**q.servi_leve, **{k: [60.0, *q.servi_leve.get(k, PREDEFINITI[k])[1:]] for k in ("Direzionale", "Pannello coda a V", "Equilibratore", "Stabilizzatore mobile")}}
    return q


def serve_cabrare(a) -> float:
    """Elevatore o elevoni [gradi, dallo zero] che portano l'ala allo stallo con il baricentro avanti del 5% della corda."""
    b = con_baricentro(a, -0.05 * a.c)
    e0 = float(a.assetto_base()[1])
    if a.p.config == "Canard":                                        # stalla prima il canard, ed è giusto: basta poter volare piano
        e = float(b.planata(1.1 * a.r.Vs)[1])
        return max(abs(e), abs(e - e0))
    alfa, _ = a.stallo_equilibratore()
    e = float(b.equilibrio(1.05 * a.r.Vs, alfa, limite=60.0, vicino=e0)[1])
    return max(abs(e), abs(e - e0))


def serve_direzionale(a, beta) -> NS:
    """Direzionale [gradi]: per l'imbardata degli alettoni (con un terzo di riserva) e per tenere una scivolata di `beta` gradi."""
    V = 1.3 * a.r.Vs
    alfa, eq, _ = a.planata(V)
    f = lambda d: a.statico(V, alfa, beta, 0.0, eq, d).Cn
    n0 = f(0.0)
    s = -np.sign(n0) * (1 if a.statico(V, alfa, 0.0, 0.0, eq, 5.0).Cn > a.statico(V, alfa, 0.0, 0.0, eq, -5.0).Cn else -1)
    x = np.arange(0, 46, 5.0)
    y = np.array([n0, *(f(s * d) for d in x[1:])]) * np.sign(n0)
    i = np.where(y <= 0)[0]
    tiene = float(np.interp(0, [y[i[0]], y[i[0] - 1]], [x[i[0]], x[i[0] - 1]])) if len(i) else 60.0
    a.reset()
    alettoni = 1.33 * differenziale(a).direzionale if tratto_alettoni(a.p) else 0.0
    return NS(alettoni=alettoni, scivolata=tiene, serve=max(alettoni, tiene))


def pieghe(p) -> list:
    """Dove cambia il diedro [% semiala]: una lama o una cerniera dritta non può attraversare quel punto."""
    s = p.sezioni
    return [100 * b.y / s[-1].y for a, b in zip(s, s[1:-1]) if abs(b.diedro - a.diedro) >= 1.0]


def _attraversa(p, da, fino) -> int:
    return sum(da + 0.5 < v < fino - 0.5 for v in pieghe(p))


# ------------------------------------------------------------------ ala
def _flap_fasi(q, costo, r0):
    """Angoli di termica e di velocità migliori per queste parti mobili; cambiano solo se il guadagno si vede."""
    c = costo(analizza(q, veloce=True))
    for campo, prove in (("flap_termica", range(0, 17, 2) if q.flap_atterraggio else range(0, 7)), ("flap_veloce", range(0, -6, -1))):
        for g in prove:
            t = q.copia()
            setattr(t, campo, float(g))
            r = analizza(t, veloce=True)
            if costo(r) < c - 1e-3 and riserva_punta(r) > min(0.02, riserva_punta(r0)):
                q, c = t, costo(r)
    return q, c


def _ala(p, r0, voluto, k, costo, avanza, serve0=0.0, resa=1.0):
    """(progetto, basta?) con profondità, inizio e corsa di alettoni o elevoni. serve0: corsa in beccheggio che serve oggi agli elevoni; resa: rollio vero rispetto a quello del reticolo."""
    flap = tratto_flap(p) is not None and (p.senza_coda or any((p.flap_termica, p.flap_crociera, p.flap_veloce)))
    momenti = lambda r: {s.nome: s.momento for s in calcola_servi(r) if s.nome in ("Alettone", "Elevone") or s.nome == "Flap" and flap}
    M0, cm0 = momenti(r0), r0.m.R.Cm[3]
    coppia = lambda r: float(np.mean([v / M0.get(k, v) for k, v in momenti(r).items()]))
    lontano = p.alettone_a - 20
    if p.flap_interni and p.senza_coda:                               # la lunghezza dei flap interni la propone la loro scheda
        inizi = [p.alettone_da]
    elif flap:
        inizi = [v for v in (45, 50, 55, 60, 65, 70) if v <= lontano]
    else:
        inizi = sorted({float(np.clip(p.alettone_da + d, max(p.flap_da, k["da"]), lontano)) for d in (-15, -10, -5, 0, 5, 10, 15)})
    if len(inizi) > 1:                                                # il confine tra le parti sta bene dove l'ala si piega
        inizi = sorted({*inizi, *(round(v, 1) for v in pieghe(p) if inizi[0] <= v <= lontano)})
    corde = sorted({*(range(12, 27, 2) if p.categoria == "Delta" else range(18, 33, 2)), p.flap_corda})
    prove, mai = [], None
    for i, E in enumerate(corde):
        for j, da in enumerate(inizi):
            avanza((i + j / len(inizi)) / len(corde), tr("Provo le parti mobili dell'ala"))
            q = p.copia()
            q.flap_corda, q.alettone_da = float(E), float(da)
            if p.flap_a >= p.alettone_da or q.flap_a > da:            # attaccati restano attaccati
                q.flap_a = float(da)
            r = analizza(q, veloce=True)
            cabra = serve0 * cm0 / r.m.R.Cm[3] if serve0 else 0.0
            if serve0 >= k["corsa"]:                                  # già al limite della categoria: una parte più piccola non va scartata per questo
                cabra = min(cabra, k["corsa"])
            g = max(voluto / max(resa * _per_grado(r), 1e-6), cabra)
            forza = _per_grado(r)
            if mai is None or forza > mai[0]:
                mai = forza, q
            if g > k["corsa"]:
                continue
            g = float(max(np.ceil(g), 10))
            _corsa_ala(q, g)
            c = costo(r) + 0.01 * coppia(NS(m=NS(**{**vars(r.m), "p": q}), fasi=r.fasi, Vs=r.Vs, inviluppo=r.inviluppo, V_eff=r.V_eff, extra=r0.extra)) + 0.01 * (g / k["corsa"]) ** 2
            c += 0.02 * (_attraversa(p, da, p.alettone_a) + (_attraversa(p, q.flap_da, q.flap_a) if flap else 0))
            if flap and not p.senza_coda:
                c -= 0.03 * (da - p.flap_da) / 100                    # flap più lungo: butterfly più efficace
            prove.append((c, abs(E - p.flap_corda), abs(da - p.alettone_da), len(prove), q))
    if not prove:                                                     # nemmeno la più grande basta: tutta la corsa
        q = mai[1]
        _corsa_ala(q, k["corsa"])
        return q, False
    return min(prove)[-1], True


# ------------------------------------------------------------------ coda
def _coda(p, k, voluto, avanza):
    """Profondità e corse di elevatore e direzionale: la parte meno profonda che lavora entro la corsa comoda."""
    q, note = p.copia(), {}
    r = analizza(q, veloce=True)
    a, V = Aereo(analizza(_tutta(q), veloce=True)), r.m.t.tipo == "A V"
    cab = k["cabra"] * serve_cabrare(a) + 1.5 if not p.senza_coda else 0.0
    dire = serve_direzionale(a, k["beta"]) if V or not p.deriva_fissa else NS(serve=0.0, alettoni=0.0, scivolata=0.0)
    if dire.alettoni and p.senza_coda:                                # gli elevoni hanno corsa anche per cabrare: tutta in rollio non serve
        dire.alettoni *= min(1.0, voluto / max(rollio(a), 1e-6))
        dire.serve = max(dire.alettoni, dire.scivolata)
    note.update(cabra=cab, direzionale=dire)
    cm0, cn0 = abs(r.m.R.Cm[3]), abs(r.m.R.Cn[7])
    eq_c = [p.eq_corda] if p.senza_coda or p.tutto_mobile else list(np.arange(k["eq"], EQ_MAX + 0.001, 0.02))
    dir_c = [p.dir_corda] if V or p.deriva_fissa else list(np.arange(k["dir"], DIR_MAX + 0.001, 0.05))

    def cerca(corde, campo, serve, i, base, comoda, fondo):
        """Le derivate del reticolo dicono quanto cambia la corsa con la profondità."""
        for E in corde:
            t = q.copia()
            setattr(t, campo, round(float(E), 2))
            R = analizza(t, veloce=True).m.R
            g = serve * base / abs((R.Cm if i == 3 else R.Cn)[i])
            if g <= comoda:
                break
        setattr(q, campo, round(float(E), 2))
        return float(min(g, fondo)), bool(g <= fondo + 0.5)

    basta = {}
    avanza(0.4, tr("Provo le parti mobili della coda"))
    if V:                                                             # un pannello fa tutti e due i lavori, con il 60% della corsa ciascuno
        serve = max(cab, dire.serve)
        i, base = (3, cm0) if cab >= dire.serve else (7, cn0)
        g, basta["coda"] = cerca(eq_c, "eq_corda", serve, i, base, 0.6 * 25.0, 0.6 * 35.0)
        _leve(q, "Pannello coda a V", np.ceil(max(g / 0.6, 10)))
        note["guida"] = tr("cabrare fino allo stallo") if cab >= dire.serve else tr("tenere la direzione")
    else:
        if not p.senza_coda:
            nome = _nome_eq(p, r)
            if p.tutto_mobile:
                g, basta["cabra"] = min(cab, 15.0), bool(cab <= 15.5)
                _leve(q, nome, np.ceil(max(g, 5)))
            else:
                g, basta["cabra"] = cerca(eq_c, "eq_corda", cab, 3, cm0, CORSA_CODA, FONDO_CODA)
                _leve(q, nome, np.ceil(max(g, 8)))
        avanza(0.7, tr("Provo le parti mobili della coda"))
        if not p.deriva_fissa:
            g, basta["direzione"] = cerca(dir_c, "dir_corda", dire.serve, 7, cn0, CORSA_DIR, FONDO_DIR)
            _leve(q, "Direzionale", np.ceil(max(g, k["corsa_dir"])))
    return q, note, basta


# ------------------------------------------------------------------ aerofreni
def _con_freni(a, V):
    """(planata, scarto di elevatore, incidenza) in volo equilibrato a V con gli aerofreni tutti aperti."""
    W = a.massa * G0
    alfa, e, base = a.planata(V)
    alfa, e = float(alfa), float(e)
    e0 = e
    for _ in range(14):
        s = a.statico(V, alfa, equilibratore=e, freni=1.0)
        if abs(s.L / W - 1) < 2e-3 and abs(s.Cm) < 1e-3:
            break
        alfa += float(np.clip((W - s.L) / (0.085 * W / base.CL), -2, 2))
        s1 = a.statico(V, alfa, equilibratore=e + 1, freni=1.0)
        s = a.statico(V, alfa, equilibratore=e, freni=1.0)
        e -= float(np.clip(s.Cm / min(s1.Cm - s.Cm, -1e-3), -6, 6))
    a.reset()
    return s.L / s.R, e - e0, alfa


def _freni(p, a, r0, avanza):
    """Le lame più corte che danno la planata voluta, dove spostano meno l'assetto. Se quelle di oggi vanno già bene restano."""
    V, prove = 1.3 * a.r.Vs, []
    lunghe = range(15, 46, 5)
    for i, L in enumerate(lunghe):
        for da in range(max(5, int(np.ceil(p.flap_da))), 31, 5):
            avanza(i / len(lunghe), tr("Provo gli aerofreni"))
            if _attraversa(p, da, da + L):
                continue
            a.lame(da / 100, (da + L) / 100)
            pl, de, _ = _con_freni(a, V)
            prove.append((pl, abs(de), da, L))
    a.lame(*tratto_freni(p))
    prima = _con_freni(a, V)
    buone = sorted((q for q in prove if q[0] <= PLANATA_FRENI), key=lambda q: (q[3], q[1]))
    ora = prima[0], abs(prima[1])
    for s in buone:
        if ora[0] <= PLANATA_FRENI and not _attraversa(p, p.freni_da, p.freni_a) and s[3] >= p.freni_a - p.freni_da - 2:
            break
        q = p.copia()
        q.freni_da, q.freni_a = float(s[2]), float(s[2] + s[3])
        if not _nuovi_avvisi(analizza(q), r0):                        # per esempio la distanza dal bordo d'uscita dei RES
            return q, NS(prima=ora, dopo=(s[0], s[1]), basta=True)
    return p.copia(), NS(prima=ora, dopo=ora, basta=ora[0] <= PLANATA_FRENI)


# ------------------------------------------------------------------ tutto insieme
def ottimizza_mobili(p, voluto=None, avanza=nessuno, missione=None) -> NS:
    """Progetto con le parti mobili ottimizzate; quello dato non cambia. voluto: velocità di rollio [gradi/s] a 1,3 volte lo stallo, None = tipica della categoria."""
    k, r0 = requisiti(p), analizza(p)
    costo = criterio(missione or consueta(p), r0, ("rollio",))
    voluto = voluto or rollio_tipico(r0)
    q, basta, note, freni, scartati = p.copia(), {}, {}, None, []
    a0 = Aereo(r0, tratto(avanza, 0, 0.1))
    prima = NS(rollio=rollio(a0))
    if tratto_alettoni(p):
        serve, resa = 0.0, prima.rollio / (_per_grado(r0) * p.alettone_gradi)
        if p.senza_coda:
            serve = min(1.1 * serve_cabrare(a0) + 1.0, k["corsa"])
            if p.flap_interni and p.miscele.get("farfalla"):          # il butterfly chiede altra corsa in su
                serve = max(serve, abs(p.miscele.get("farf_al", 0)) + 6)
            note["cabra"] = serve
        for i in range(2):                                            # la seconda volta con la resa misurata sulla parte mobile scelta
            q, basta["rollio"] = _ala(p, r0, voluto, k, costo, tratto(avanza, 0.1 + 0.22 * i, 0.32 + 0.22 * i), serve, resa)
            r = analizza(q, veloce=True)
            resa = rollio(Aereo(r)) / (_per_grado(r) * q.alettone_gradi)
        g = max(voluto / (resa * _per_grado(r)), serve * r0.m.R.Cm[3] / r.m.R.Cm[3] if serve else 0.0, 10.0)
        basta["rollio"] = bool(voluto <= 1.03 * resa * _per_grado(r) * k["corsa"])
        _corsa_ala(q, min(np.ceil(g - 0.2), k["corsa"]))
        if not p.senza_coda and tratto_flap(p) and any((p.flap_termica, p.flap_crociera, p.flap_veloce)):
            avanza(0.55, tr("Regolo i flap delle fasi"))
            q, _ = _flap_fasi(q, costo, r0)
        if p.senza_coda and p.flap_interni and p.miscele.get("farfalla"):
            from .flap_interni import butterfly
            if (b := butterfly(Aereo(analizza(q))).scelto) and b.elevoni <= 0:
                q.miscele = {**q.miscele, "farf_fl": b.flap, "farf_al": round(-b.elevoni, 1)}
        if _nuovi_avvisi(analizza(q), r0):                            # meglio l'ala di prima che un problema nuovo
            q = p.copia()
            basta["rollio"] = prima.rollio >= 0.97 * voluto
            scartati.append("ala")
    ala = q
    q, n, b = _coda(q, k, voluto, tratto(avanza, 0.65, 0.85))
    if _nuovi_avvisi(analizza(q), r0):
        q, b = ala, {}
        scartati.append("coda")
    note.update({c: v for c, v in n.items() if c != "cabra" or not p.senza_coda})
    basta.update(b)
    if tratto_freni(p):
        q, freni = _freni(q, a0, r0, tratto(avanza, 0.85, 0.95))
        if next(s.angolo or 90 for s in calcola_servi(r0) if s.nome == "Aerofreno") > 55:
            _leve(q, "Aerofreno", q.freni_gradi)                      # a 80° con leve uguali il servo dovrebbe girare quanto la lama
    avanza(0.96, tr("Controllo il risultato"))
    r = analizza(q)
    a = Aereo(r)
    tocca = [c.parte.nome for c in controllo(r) if c.libera < c.serve - 0.5]
    return NS(progetto=q, prima=r0, dopo=r, rollio=(prima.rollio, rollio(a)), cabra=serve_cabrare(Aereo(analizza(_tutta(q), veloce=True))) if tratto_alettoni(p) or not p.senza_coda else 0.0, aereo=a, costo=costo(r), voluto=voluto, basta=basta, note=note, freni=freni, scartati=scartati, tocca=tocca, servi=(calcola_servi(r0), calcola_servi(r)))


def cambiati(o) -> dict:
    """Solo i campi del progetto che l'ottimizzazione cambia."""
    a, b = o.prima.p0.a_dict(), o.progetto.a_dict()
    return {k: getattr(o.progetto, k) for k in b if b[k] != a.get(k)}

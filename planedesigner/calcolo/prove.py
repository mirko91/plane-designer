"""Prove di volo automatiche: le stesse manovre, ad aria ferma e senza aiuti, ripetute con baricentri o carichi alari diversi.

Usa la fisica del simulatore (`Volo`) in «Diretto» e a motore spento. Ogni versione è compensata per la sua velocità di massima efficienza; i colpi
di comando sono gli stessi in gradi per tutte, quindi le differenze vengono dal modello e non dal pilota."""
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import decimali, minuscola, tr
from .avanzamento import nessuno, tratto
from .prestazioni import G0
from .simulatore import CORSE, MISCELE, PILOTAGGI, Aria, Volo, _ruota
from .stabilita import con_baricentro, con_massa
from .volo import dove_stalla

DT = 1 / 100                                                      # passo delle prove [s]: qui i comandi sono fissati prima, e con 1/200 i risultati sono gli stessi
COLPO = 0.3                                                       # durata dei colpi di comando [s]
VIRATA = 15.0                                                     # inclinazione da cui si lascia libera la virata [gradi]
INIZIO = 0.10                                                     # quota d'ala staccata con cui si dice che lo stallo è cominciato
SPINTA = 10.0                                                     # disturbo di rollio allo stallo [gradi/s]: un modello perfettamente simmetrico non cadrebbe mai d'ala


def versioni(a, cosa, passo):
    """Tre versioni di `a`, meno, progetto e più: `cosa` è "cg" (passo in mm) o "massa" (passo in g/dm² di carico alare)."""
    out, S = [], a.r.m.w.S
    for k in (-1, 0, 1):
        dx = k * passo / 1000 if cosa == "cg" else 0.0
        b, massa = con_baricentro(a, dx), a.massa
        if cosa == "massa" and k:
            massa = a.massa + k * passo * S / 10                      # g/dm² = kg/m² · 10
            if massa < 0.3 * a.massa:
                raise ValueError(tr("Il passo del carico alare è troppo grande per questo modello: riducilo"))
            b = con_massa(b, massa)
        carico = 10 * massa / S
        nome = tr("CG {} mm", _it(1000 * (a.r.m.cg + dx), 0)) if cosa == "cg" else tr("{} g/dm²", _it(carico))
        out.append(NS(a=b, nome=nome, progetto=k == 0, cg=a.r.m.cg + dx, ms=a.r.m.ms - dx / a.r.m.w.cma, massa=massa, carico=carico))
    return out


def _it(v, d=1):
    return decimali(f"{v:.{d}f}")


def _pronto(a):
    """Il modello in volo, compensato, lontano da terra."""
    v = Volo(a, Aria("Pianura", 0.0, 0.0))
    v.pilotaggio, v.corse, v.lineare = PILOTAGGI[2], CORSE[-1], True      # comando 1 = tutta la corsa meccanica, in proporzione
    v.comandi.update(rollio=0.0, beccheggio=0.0, imbardata=0.0, gas=0.0)
    v.crociera = False                                            # a motore spento: regolato in planata
    v.storto = 0.0                                                # versioni a confronto: stessa ala perfetta, il disturbo è quello della prova
    v.miscele = dict(MISCELE)                                         # nessuna miscela: le versioni si confrontano a parità di comandi
    v.lancia()
    v.pos[2] += 1000
    return v


def _vola(v, secondi, comando=None, basta=None, avanza=nessuno):
    """Registra il volo: una riga per passo con t, assetto, inclinazione, velocità, quota, derapata, fattore di carico, rollio e ala in stallo."""
    righe, t0 = [], v.t
    for i in range(int(round(secondi / DT))):
        t = i * DT
        if i % 100 == 0:
            avanza(t / secondi, "")
        if comando:
            comando(v, t)
        v.passo(DT)
        s = v.strumenti()
        incl, muso, _ = np.degrees(v.assetto())
        righe.append((v.t - t0, muso, incl, s["V"], v.pos[2], s["beta"], s["n"], s["rollio"], s["stallo_ala"]))
        if v.esito or basta and basta(righe):
            break
    return NS(**dict(zip(("t", "muso", "incl", "V", "z", "beta", "n", "rollio", "stallo"), np.array(righe).T)))


def onda(t, y):
    """Che cosa fa uno scarto dopo un colpo: periodo, smorzamento e tempo in cui si dimezza (o raddoppia, se cresce), dai massimi e minimi successivi.

    `esito`: "torna", "cresce" (oscilla sempre di più), "diverge" (se ne va senza oscillare)."""
    y = np.asarray(y, float)
    d = np.sign(np.diff(y))
    k = np.where(d[1:] * d[:-1] < 0)[0] + 1
    ampio = np.ptp(y)
    # Oscillazioni minuscole in coda non contano; dalla prima ampia si va avanti finché si leggono
    tieni = [k[0]] if len(k) else []
    for i in k[1:]:
        if abs(y[i] - y[tieni[-1]]) < 0.02 * ampio:
            break
        tieni.append(i)
    if len(tieni) == 2 and y[tieni[0]] * y[tieni[1]] < 0:              # si spegne quasi subito: lo scarto finisce a zero, quindi bastano due punte opposte
        giu = float(np.log(abs(y[tieni[0]] / y[tieni[1]])))
        if giu > 0:
            T = 2 * float(t[tieni[1]] - t[tieni[0]])
            return NS(esito="torna", periodo=T, zeta=float(giu / np.hypot(np.pi, giu)), meta=float(np.log(2) * T / (2 * giu)))
    if len(tieni) < 3:
        fine, meta = abs(y[-1]), abs(y).max()
        cresce = fine > 0.95 * meta and fine > 1.5 * abs(y[len(y) // 2])
        sotto = np.where(abs(y) > 0.5 * meta)[0]
        return NS(esito="diverge" if cresce else "torna", periodo=None, zeta=None, meta=None if cresce else float(t[min(sotto[-1] + 1, len(t) - 1)] - t[int(abs(y).argmax())]))
    salti = abs(np.diff(y[tieni]))
    giu = -np.polyfit(np.arange(len(salti)), np.log(salti), 1)[0]     # quanto cala ogni mezza oscillazione
    T = 2 * float(t[tieni[-1]] - t[tieni[0]]) / (len(tieni) - 1)
    z = float(giu / np.hypot(np.pi, giu))
    return NS(esito="torna" if giu > 0 else "cresce", periodo=T, zeta=z, meta=float(np.log(2) * T / (2 * max(abs(giu), 1e-6))))


# ------------------------------------------------------------------ le sei prove
def planata(a, avanza=nessuno):
    """Efficienza e caduta in equilibrio a varie velocità, con le stesse forze del simulatore."""
    V = np.linspace(1.08, 2.6, 11) * a.r.Vs * (a.massa / a.r.m.p.massa * 1000) ** 0.5
    LD = np.full(len(V), np.nan)
    for i, x in enumerate(V):
        avanza(i / len(V), "")
        st = a.planata(float(x))[2]
        if abs(st.L / (a.massa * G0) - 1) < 0.02 and st.carico[a.ala].max() < 1.25:
            LD[i] = st.L / st.R
    if np.isfinite(LD).sum() < 3:
        raise ValueError(tr("Con questa versione il modello non sta in equilibrio: riduci il passo"))
    caduta = V / np.hypot(1, LD)
    i, j = int(np.nanargmax(LD)), int(np.nanargmin(caduta))
    return NS(V=V, LD=LD, caduta=caduta, LD_max=_vertice(V, LD, i)[1], V_eff=_vertice(V, LD, i)[0], caduta_min=_vertice(V, caduta, j)[1], V_min=_vertice(V, caduta, j)[0])


def _vertice(x, y, i):
    """Massimo o minimo tra i punti calcolati, con una parabola sui tre più vicini."""
    if not 0 < i < len(x) - 1 or not np.isfinite(y[i - 1:i + 2]).all():
        return float(x[i]), float(y[i])
    c = np.polyfit(x[i - 1:i + 2] - x[i], y[i - 1:i + 2], 2)
    d = float(np.clip(-c[1] / (2 * c[0]), x[i - 1] - x[i], x[i + 1] - x[i])) if c[0] else 0.0
    return float(x[i] + d), float(np.polyval(c, d))


def equilibratore(a, gradi, avanza=nessuno):
    """Colpo a cabrare e poi mani ferme. Si guarda lo scarto dallo stesso volo senza colpo, così resta solo l'effetto del comando."""
    T = float(np.clip(4.2 * np.sqrt(2) * np.pi * a.Vrif / G0, 12, 32))
    fermo = _vola(_pronto(a), T, avanza=tratto(avanza, 0, 0.5))
    E = np.degrees(a.corse()[1])

    def colpo(v, t):
        v.comandi["beccheggio"] = gradi / E if t < COLPO else 0.0
    q = _vola(_pronto(a), T, colpo, avanza=tratto(avanza, 0.5, 1))
    n = min(len(q.t), len(fermo.t))
    y = q.muso[:n] - fermo.muso[:n]
    fuori = np.where(abs(y) > 60)[0]                                  # oltre non è più uno scarto: è un'altra manovra
    n = int(fuori[0]) + 1 if len(fuori) else n
    dopo = q.t[:n] > COLPO + 1.0                                      # il primo secondo è il corto periodo
    lento = onda(q.t[:n][dopo], y[:n][dopo]) if dopo.sum() > 50 else NS(esito="diverge", periodo=None, zeta=None, meta=None)
    if len(fuori) and lento.esito == "torna":
        lento = NS(esito="diverge", periodo=None, zeta=None, meta=None)
    k = q.t[:n] < COLPO + 1.0
    return NS(t=q.t[:n], y=y[:n], V=q.V[:n], g=float(abs(q.n[:n][k] - fermo.n[:n][k]).max()), **vars(lento))


def direzionale(a, gradi, avanza=nessuno):
    """Colpo di direzionale; se la deriva è fissa, una raffica che investe il modello di lato con 5 gradi."""
    v, D = _pronto(a), np.degrees(a.corse()[2])
    timone = gradi > 0 and D > 0
    if not timone:
        v.vel = _ruota(np.array([0, 0, np.radians(5.0)])) @ v.vel
        v.derivate = None

    def colpo(v, t):
        v.comandi["imbardata"] = gradi / D if timone and t < COLPO else 0.0
    q = _vola(v, 8.0, colpo, avanza=avanza)
    k = q.t > (COLPO + 0.05 if timone else 0.0)
    return NS(t=q.t, y=q.beta, timone=timone, **vars(onda(q.t[k], q.beta[k])))


def virata(a, avanza=nessuno):
    """Lasciato inclinato di 15 gradi a comandi fermi: si raddrizza o stringe?"""
    v = _pronto(a)
    V = float(np.linalg.norm(v.vel))
    v.R = _ruota(v.vel / V * np.radians(VIRATA)) @ v.R
    v.om = v.R.T @ np.array([0, 0, -G0 / V * np.tan(np.radians(VIRATA))])      # già in virata, non solo inclinato
    v.derivate = None
    q = _vola(v, 20.0, basta=lambda r: abs(r[-1][2]) < VIRATA / 3 or abs(r[-1][2]) > 3 * VIRATA, avanza=avanza)
    i = abs(q.incl)
    esito = tr("si raddrizza") if i[-1] < VIRATA / 3 else tr("si stringe") if i[-1] > 3 * VIRATA else tr("quasi neutra")
    return NS(t=q.t, y=i, esito=esito, tempo=None if VIRATA / 3 <= i[-1] <= 3 * VIRATA else float(q.t[-1]), finale=float(i[-1]))


def _lungo_ala(a, st):
    """(posizione, cl / clmax) lungo la semiala destra: 0 radice, 1 punta; dove arriva a 1 l'ala stalla."""
    k = a.ala & (a.pos[:, 1] > 0)
    y = (a.pos[k, 1] - a.m.w.y0) / a.m.w.semi
    o = np.argsort(y)
    return y[o], st.carico[k][o]


def _al_limite(a, st):
    """Almeno il 5% dell'ala è arrivato alla portanza massima: la sola punta estrema non conta."""
    return a.area[a.ala & (st.carico >= 1)].sum() >= 0.05 * a.area[a.ala].sum()


def stallo_calcolato(a):
    """Lo stesso inizio di stallo senza volare: ala in equilibrio a incidenza crescente, finché ne è staccato un decimo. None se non ci arriva."""
    e, lungo = a.assetto_base(0.0)[1], None
    for al in np.arange(np.floor(a.assetto_base(0.0)[0]) + 1, 25.0, 0.5):
        st, e = a.equilibrio(a.Vrif, float(al), vicino=e)
        if lungo is None and _al_limite(a, st):
            lungo = _lungo_ala(a, st)
        if (a.area * st.distacco)[a.ala].sum() > INIZIO * a.area[a.ala].sum():
            return NS(dove=dove_stalla(a, st), lungo=lungo)
    return NS(dove=None, lungo=lungo)


def stallo(a, avanza=nessuno):
    """Si tira piano fino allo stallo, si aspetta mezzo secondo e si lascia; un piccolo disturbo di rollio fa vedere se cade d'ala."""
    v, E = _pronto(a), np.degrees(a.corse()[1])
    svelto = max(a.stallo_equilibratore()[1], 1.0) / 5                # [gradi/s]: allo stallo in circa cinque secondi
    st = NS(t=None, V=None, picchia=False, dove=None, lungo=None)

    def tira(v, t):
        g = svelto * t
        if st.lungo is None and v.st is not None and _al_limite(a, v.st):
            st.lungo = _lungo_ala(a, v.st)
        if st.t is None and v.st is not None:
            s = v.strumenti()
            if s["stallo_ala"] > INIZIO:
                st.dove = s["dove"]
                st.t, st.V = t, s["V"] / max(s["n"], 0.25) ** 0.5     # riportata a 1 g
                v.om = v.om - [np.radians(SPINTA), 0, 0]
                v.derivate = None
        v.comandi["beccheggio"] = min(g / E, 1.0) if st.t is None or t < st.t + 0.5 else 0.0

    def basta(r):
        if st.t is None:
            return r[-1][0] > 9 and svelto * r[-1][0] > 1.3 * E
        if r[-1][0] < st.t + 1.0 or abs(r[-1][2]) > 120:
            return abs(r[-1][2]) > 120                                # rovesciato: la quota persa non direbbe più nulla
        if r[-1][8] < 0.02 and r[-1][3] > 1.1 * st.V and r[-1][4] < r[-2][4]:
            st.picchia = True                                         # ha ripreso velocità e scende: ora si aspetta il fondo
        return st.picchia and r[-1][4] >= r[-2][4]
    q = _vola(v, 30.0, tira, basta, avanza)
    if st.t is None:
        return NS(t=q.t, z=q.z - q.z[0], stalla=False, ripreso=False, V=None, ala=None, persa=None, dove=None, lungo=None, calcolo=NS(dove=None, lungo=None))
    k = q.t >= st.t
    z = q.z[k]
    return NS(t=q.t - st.t, z=q.z - z[0], stalla=True, ripreso=bool(st.picchia and abs(q.incl[k]).max() < 120 and q.z[-1] >= q.z[-2]), V=float(st.V), ala=float(abs(q.incl[k]).max()), persa=float(z.max() - z.min()), dove=st.dove, lungo=st.lungo, calcolo=stallo_calcolato(a))


def rollio(a, avanza=nessuno):
    """Alettoni a fondo corsa (il direzionale, se mancano): velocità di rollio e tempo per arrivare a 45 gradi."""
    v = _pronto(a)

    def tutto(v, t):
        v.comandi["rollio"] = 1.0
    q = _vola(v, 4.0, tutto, lambda r: abs(r[-1][2]) > 90, avanza)
    su = np.maximum.accumulate(q.incl)

    def quando(g):
        return float(np.interp(g, su, q.t)) if su[-1] >= g else None
    # Velocità media tra 15 e 60 gradi: il massimo istantaneo dipende dagli scossoni di un attimo
    media = 45 / (quando(60) - quando(15)) if su[-1] >= 60 else float(q.rollio.max())
    return NS(t=q.t, y=q.incl, media=media, tempo=quando(45), timone=v.di_timone)


PARTI = (("planata", tr("Planata"), 0.12), ("equilibratore", tr("Colpo di elevatore"), 0.45), ("direzionale", tr("Colpo di direzionale"), 0.09),
         ("virata", tr("Virata libera"), 0.17), ("stallo", tr("Stallo"), 0.13), ("rollio", tr("Rollio"), 0.04))


def _colpo_giusto(a):
    """Gradi di elevatore che fanno alzare il muso di circa 5 gradi: si vede bene, l'ala resta lontana dallo stallo e i piccoli e grandi modelli si leggono allo stesso modo."""
    d, E = a.stallo_equilibratore()[1], float(np.degrees(a.corse()[1]))
    g = float(np.clip(0.4 * d, 0.3, 0.5 * E))

    def colpo(v, t):
        v.comandi["beccheggio"] = g / E if t < COLPO else 0.0
    fermo, q = _vola(_pronto(a), 2.5), _vola(_pronto(a), 2.5, colpo)
    n = min(len(q.t), len(fermo.t))
    return float(np.clip(g * 5.0 / max(abs(q.muso[:n] - fermo.muso[:n]).max(), 0.1), 0.2, 0.7 * E))


def esegui(a, cosa="cg", passo=5.0, avanza=nessuno):
    """Tutte le prove su tre versioni. Restituisce le versioni, ognuna con i risultati delle prove."""
    vv = versioni(a, cosa, passo)
    # Stessi colpi per tutte le versioni, tarati su quella del progetto
    ge, gd = _colpo_giusto(vv[1].a), 0.3 * float(np.degrees(a.corse()[2])) if not a.p.deriva_fissa else 0.0
    for i, v in enumerate(vv):
        q0 = i / len(vv)
        for nome, titolo, peso in PARTI:
            q1 = q0 + peso / len(vv)
            av = tratto(avanza, q0, q1, f"{tr(v.nome)}: {minuscola(titolo)}")
            f = globals()[nome]
            setattr(v, nome, f(v.a, *({"equilibratore": (ge,), "direzionale": (gd,)}.get(nome, ())), avanza=av))
            q0 = q1
        v.gradi = NS(equilibratore=ge, direzionale=gd)
    return vv

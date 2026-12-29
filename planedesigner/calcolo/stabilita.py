"""Stabilità statica e dinamica: come il modello risponde da solo, a comandi fermi, a un piccolo disturbo.

Attorno a un assetto equilibrato forze e momenti di `volo.Aereo` si linearizzano per differenze finite. Gli autovalori del
sistema sono i modi naturali: corto periodo e fugoide in beccheggio, rollio, spirale e rollio olandese di lato.

Assi corpo e unità come in `volo.py`: x verso la coda, y a destra, z in alto, SI e radianti.
"""
from __future__ import annotations

import copy
from types import SimpleNamespace as NS

import numpy as np

from ..lingua import decimali, tr
from .prestazioni import G0
from .volo import Aereo

# Smorzamenti minimi della MIL-F-8785C (livello 1, volo tranquillo). Nate per aerei veri: per un modello sono un'indicazione
CORTO, FUGOIDE, OLANDESE = (0.30, 2.0), 0.04, 0.08
SPIRALE = (12.0, 4.0)                                            # raddoppio [s]: oltre il primo si corregge senza pensarci, sotto il secondo impegna
# Margine statico [frazione di CMA]: fasce del disegno
FASCE = ((-1.0, 0.0, "instabile"), (0.0, 0.02, "nervoso"), (0.02, 0.10, "consigliato"), (0.10, 0.20, tr("molto stabile")), (0.20, 1.0, tr("pesante di muso")))


def fascia(ms) -> int:
    """Numero della fascia di FASCE in cui cade il margine statico."""
    ms = round(float(ms), 3)
    return next((i for i, (a, b, _) in enumerate(FASCE) if a < ms <= b), len(FASCE) - 1)


def a_motore(a: Aereo) -> bool:
    """Volo livellato con motore; alianti e motoalianti si studiano in planata a motore spento."""
    return bool(a.p.motore and a.p.categoria != "Motoaliante")


def con_baricentro(aereo: Aereo, dx=0.0) -> Aereo:
    """Copia del modello con il baricentro spostato di dx metri verso la coda."""
    a = copy.copy(aereo)
    a.cg = aereo.cg + [dx, 0, 0]
    for k in ("_basi", "_stallo_eq", "_veloci", "_stalli"):                             # valgono solo per il baricentro di partenza
        if dx and hasattr(a, k):
            delattr(a, k)
    a.reset()
    return a


def con_massa(aereo: Aereo, massa) -> Aereo:
    """Copia del modello che pesa `massa` kg. In più è zavorra sul baricentro, che non cambia le inerzie; in meno è una struttura più leggera, che le riduce."""
    a, k = copy.copy(aereo), massa / aereo.massa
    a.massa, a.Vrif = float(massa), aereo.Vrif * k**0.5
    a.I, a.leggero = aereo.I * min(k, 1.0), aereo.leggero * min(k, 1.0)
    a.I_inv = np.linalg.inv(a.I)
    for n in ("_basi", "_stallo_eq", "_veloci", "_stalli"):
        if k != 1 and hasattr(a, n):
            delattr(a, n)
    a.reset()
    return a


def _forze(a, v, om, defl, gas=0.0, d_alfa=0.0):
    a.reset()
    st = a.passo(-np.asarray(v, float), np.asarray(om, float), defl, giri=400, d_alfa=d_alfa)
    F, M, _ = a.forze(st, om, gas)
    return np.concatenate([F, M]), st


def _velocita(V, alfa):
    return -V * np.array([np.cos(alfa), 0.0, np.sin(alfa)])


def _gravita(th):
    return G0 * np.array([np.sin(th), 0.0, -np.cos(th)])


def assetto(a: Aereo, V, flap=0.0, partenza=None) -> NS:
    """Volo rettilineo alla velocità V: incidenza, elevatore e pendenza (o gas) che annullano forze e momento."""
    motore = a_motore(a)
    fl = np.radians(flap)

    def resto(u):
        gamma, gas = (0.0, u[2]) if motore else (u[2], 0.0)
        f, st = _forze(a, _velocita(V, u[0]), np.zeros(3), a.deflessioni(equilibratore=u[1], flap=fl), gas)
        f = f[:3] + a.massa * _gravita(u[0] + gamma), f[3:]
        return np.array([f[0][0], f[0][2], f[1][1] / a.c]) / (a.massa * G0), st

    passo = a.p.v_spinta if motore else np.inf          # velocità a cui il motore non spinge più
    # Sotto un certo gas l'elica frena soltanto e il calcolo non saprebbe da che parte andare: si parte da sopra
    u = np.array(partenza if partenza is not None else (np.radians(2.0), 0.0, max(0.4, 1.2 * (V / passo) ** 2) if motore else -0.06), float)
    h, lim = np.array([2e-3, 2e-3, 2e-3]), np.array([0.06, 0.12, 0.3])
    r, st = resto(u)
    for _ in range(25):
        if abs(r).max() < 2e-5:
            break
        J = np.stack([(resto(u + np.eye(3)[k] * h[k])[0] - r) / h[k] for k in range(3)], 1)
        try:
            d = np.linalg.solve(J, -r)
        except np.linalg.LinAlgError:
            break
        d *= min(1.0, 1 / max((abs(d) / lim).max(), 1e-9))
        for _ in range(5):                                        # se l'errore cresce si accorcia il passo
            q, sq = resto(u + d)
            if abs(q).max() < abs(r).max():
                break
            d = d / 2
        u, r, st = u + d, q, sq
    corsa = a.corse()[1]
    gamma, gas = (0.0, u[2]) if motore else (u[2], 0.0)
    nota = ""
    if motore and (gas > 1 or V > 0.98 * passo) and (V > 1.5 * a.r.Vs or st.carico[a.ala].max() < 1):
        nota = tr("la spinta non basta per il volo livellato a questa velocità")
    elif abs(r).max() > 2e-3 or st.carico[a.ala].max() > 1.3:
        nota = tr("a questa velocità il modello non sta in equilibrio") + (tr(": è troppo lento o l'ala è in stallo") if V < 1.5 * a.r.Vs else "")
    elif abs(u[1]) > corsa * 1.001:
        nota = tr("l'elevatore non ha abbastanza corsa per tenere questa velocità")
    return NS(V=float(V), alfa=float(u[0]), eq=float(u[1]), gamma=float(gamma), gas=float(gas), flap=float(flap), st=st, u=u, nota=nota, ok=not nota)


def linearizza(a: Aereo, t: NS) -> NS:
    """Matrici dei piccoli moti attorno all'assetto t.

    Beccheggio: [v_x, v_z, velocità di beccheggio, assetto]. Lato: [v_y, velocità di rollio, di imbardata, gravità lungo y].
    """
    v0, g0 = _velocita(t.V, t.alfa), _gravita(t.alfa + t.gamma)
    d = a.deflessioni(equilibratore=t.eq, flap=np.radians(t.flap))
    f = lambda dv=np.zeros(3), om=np.zeros(3), da=0.0: _forze(a, v0 + dv, om, d, t.gas, da)[0]
    hv, ho = 0.015 * t.V, 0.03 * t.V / a.b
    D = np.zeros((6, 6))                                          # derivate di forza e momento per velocità e rotazione
    for k in range(3):
        e = np.eye(3)[k]
        D[:, k] = (f(dv=e * hv) - f(dv=-e * hv)) / (2 * hv)
        D[:, 3 + k] = (f(om=e * ho) - f(om=-e * ho)) / (2 * ho)
    ritardo = (f(da=0.2) - f(da=-0.2)) / 0.4                       # la deflessione dell'ala arriva tardi sulla coda
    dm, I = a.trascinata()
    massa, Ii = a.massa + dm, np.linalg.inv(I)
    B = np.zeros((6, 6))
    B[:3] = D[:3] / massa[:, None]
    B[3:] = Ii @ D[3:]
    # Nel riferimento che ruota: dv/dt = F/m - om x v0
    for k in range(3):
        B[:3, 3 + k] -= np.cross(np.eye(3)[k], v0) * a.massa / massa      # l'aria trascinata non pesa quando la traiettoria curva
    R = np.concatenate([ritardo[:3] / massa, Ii @ ritardo[3:]])
    gy = -np.cross([0, 1.0, 0], g0) * a.massa / massa              # effetto dell'assetto sul peso in assi corpo
    lu = [0, 2, 4]
    A = np.zeros((4, 4))
    A[:3, :3] = B[np.ix_(lu, lu)]
    A[:3, 3] = [gy[0], gy[2], 0]
    A[3, 2] = 1
    E = np.eye(4)
    da = np.array([np.sin(t.alfa), -np.cos(t.alfa)]) / t.V         # variazione dell'incidenza con v_x e v_z
    E[:3, :2] -= np.outer(R[lu], da)
    lon = np.linalg.solve(E, A)
    la = [1, 3, 5]
    lat = np.zeros((4, 4))
    lat[:3, :3] = B[np.ix_(la, la)]
    lat[0, 3] = a.massa / massa[1]
    lat[3, 1], lat[3, 2] = g0[2], -g0[0]
    qS = 0.5 * a.rho * t.V**2 * a.S
    ca, sa = np.cos(t.alfa), np.sin(t.alfa)
    # Derivate adimensionali per radiante, nei versi usati nel resto del programma (cabrare, rollio e imbardata a destra positivi)
    Fa, Fb = (D[:, 0] * sa - D[:, 2] * ca) * t.V, D[:, 1] * t.V
    smorza = 2 * t.V / (qS * np.array([a.b, a.c, a.b]) ** 2)
    der = NS(CLa=float(Fa[2] * ca - Fa[0] * sa) / qS, Cma=float(Fa[4]) / (qS * a.c), Cmq=float(D[4, 4] * smorza[1]), Clb=float(-Fb[3]) / (qS * a.b),
             Cnb=float(-Fb[5]) / (qS * a.b), Clp=float(D[3, 3] * smorza[0]), Cnr=float(D[5, 5] * smorza[2]))
    der.margine = -der.Cma / der.CLa
    return NS(lon=lon, lat=lat, der=der, gz=abs(g0[2]))


# ------------------------------------------------------------------ modi
def _coppia(nome, l1, l2):
    """Modo descritto da due autovalori, oscillante o no."""
    w = float(np.sqrt(abs(l1 * l2)))
    z = float(-(l1 + l2).real / (2 * w))
    lento = float(max(l1.real, l2.real))
    return NS(nome=nome, w=w, zeta=z, periodo=float(2 * np.pi / abs(l1.imag)) if abs(l1.imag) > 1e-6 else None, lam=lento)


def _semplice(nome, l):
    return NS(nome=nome, w=float(abs(l)), zeta=None, periodo=None, lam=float(l.real))


def _separa(A):
    e = np.linalg.eigvals(A)
    coppie = sorted((l for l in e if l.imag > 1e-6), key=abs, reverse=True)
    reali = sorted((l for l in e if abs(l.imag) <= 1e-6), key=abs, reverse=True)
    return coppie, reali


def modi_beccheggio(A) -> list:
    coppie, reali = _separa(A)
    c = np.conj
    su = [l for l in reali if l.real > 0]
    if su:                                                        # senza stabilità statica un modo se ne va senza oscillare
        giu = [l for l in reali if l.real <= 0]
        return [_semplice("Divergenza", max(su, key=lambda l: l.real)), *(_coppia("Oscillazione", l, c(l)) for l in coppie), *(_semplice("Ritorno smorzato", l) for l in giu[:1])]
    q = [_coppia("", l, c(l)) for l in coppie] + [_coppia("", *reali[i:i + 2]) for i in range(0, len(reali), 2)]
    q.sort(key=lambda m: -m.w)
    q[0].nome, q[1].nome = "Corto periodo", "Fugoide"
    return q


def modi_lato(A) -> list:
    coppie, reali = _separa(A)
    if len(coppie) == 1:
        l = coppie[0]
        return [_semplice("Rollio", reali[0]), _coppia("Rollio olandese", l, np.conj(l)), _semplice("Spirale", reali[1])]
    if len(coppie) == 2:
        return [_coppia(n, l, np.conj(l)) for n, l in zip(("Rollio olandese", "Rollio-spirale"), coppie)]
    reali.sort(key=lambda l: l.real)                              # deriva troppo piccola: l'imbardata non oscilla più
    return [_semplice("Rollio", reali[0]), _semplice("Imbardata", reali[1]), _semplice("Imbardata 2", reali[2]), _semplice("Spirale", reali[3])]


def valuta(m: NS) -> tuple:
    """(voto, parole): 2 bene, 1 da tenere d'occhio, 0 instabile o faticoso."""
    raddoppio = np.log(2) / m.lam if m.lam > 1e-4 else np.inf
    if m.nome == "Spirale":
        if m.lam < -1e-3:
            return 2, tr("si raddrizza")
        return (2, "quasi neutra") if raddoppio > 30 else (1, tr("si stringe piano")) if raddoppio > SPIRALE[0] else (1 if raddoppio > SPIRALE[1] else 0, tr("si stringe"))
    if m.lam > 1e-4:
        return (1, tr("cresce piano")) if raddoppio > SPIRALE[0] else (0, "instabile")
    if m.nome == "Corto periodo":
        return (1, "scarso") if m.zeta < CORTO[0] else (2, "smorzato")
    if m.nome == "Fugoide":
        return (1, "scarsa") if m.zeta < FUGOIDE else (2, tr("si spegne"))
    if m.nome == "Rollio olandese":
        return (1, "scodinzola") if m.zeta < OLANDESE else (2, "smorzato")
    return 2, tr("si smorza")


def risposta(L: NS, t: NS, quale, tempi):
    """Moto libero dopo il disturbo: muso alzato di 5° (beccheggio), oppure ala destra giù di 10° e vento di lato di 5°.

    Beccheggio: (assetto, incidenza) in gradi. Lato: (inclinazione, derapata) in gradi, positive a destra.
    """
    if quale == "beccheggio":
        k = np.radians(5.0)
        x0 = np.array([t.V * np.sin(t.alfa) * k, -t.V * np.cos(t.alfa) * k, 0, k])
        A = L.lon
    else:
        x0 = np.array([t.V * np.radians(5.0), 0, 0, L.gz * np.radians(10.0)])
        A = L.lat
    e, U = np.linalg.eig(A)
    X = (U @ (np.linalg.solve(U, x0.astype(complex))[:, None] * np.exp(np.minimum(np.outer(e, tempi).real, 50) + 1j * np.outer(e, tempi).imag))).real
    if quale == "beccheggio":
        return np.degrees(X[3]), np.degrees((X[0] * np.sin(t.alfa) - X[1] * np.cos(t.alfa)) / t.V)
    return np.degrees(X[3] / L.gz), np.degrees(X[0] / t.V)


# ------------------------------------------------------------------ analisi completa
def analizza(aereo: Aereo, V, flap=0.0, dx=0.0, scansione=True) -> NS:
    """Tutto quello che mostra la scheda. V in m/s, dx spostamento del baricentro in metri."""
    a = con_baricentro(aereo, dx)
    t = assetto(a, V, flap)
    m = a.m
    out = NS(a=a, t=t, dx=dx, h=m.h + dx / m.w.cma, hn=m.hn, ms=m.ms - dx / m.w.cma, L=None, modi=[], voti=[])
    # Momento a comandi fermi, con l'elevatore trovato alla velocità scelta
    out.alfe = np.arange(-4.0, 17.1, 1.0)
    out.Cm = np.array([a.statico(V, al, equilibratore=np.degrees(t.eq), flap=flap).Cm for al in out.alfe])
    if t.ok:
        out.L = linearizza(a, t)
        out.modi = modi_beccheggio(out.L.lon) + modi_lato(out.L.lat)
        out.voti = [valuta(q) for q in out.modi]
    out.V = out.zeta = None
    if scansione:
        vv = np.linspace(1.1, 3.0, 11) * a.r.Vs
        z = {k: np.full(len(vv), np.nan) for k in ("Corto periodo", "Fugoide", "Rollio olandese")}
        u = None
        for i in range(len(vv) - 1, -1, -1):                      # dal veloce al lento, ogni assetto parte dal precedente
            q = assetto(a, vv[i], flap, u)
            if not q.ok:
                u = None
                continue
            u = q.u
            L = linearizza(a, q)
            for k in modi_beccheggio(L.lon) + modi_lato(L.lat):
                if k.nome in z:
                    z[k.nome][i] = k.zeta
        out.V, out.zeta = vv, z
    a.reset()
    return out


def consigli(q: NS) -> list:
    """Frasi sul comportamento e su cosa cambiare."""
    a, out = q.a, []
    if not q.t.ok:
        return [tr("Assetto non possibile: {}.", q.t.nota)]
    voti = {m.nome: (m, v) for m, v in zip(q.modi, q.voti)}
    senza = a.p.senza_coda
    if "Divergenza" in voti:
        T = np.log(2) / voti["Divergenza"][0].lam
        out.append(tr("<b>Beccheggio instabile</b>: a comandi fermi un disturbo raddoppia in {} s. Avanza il baricentro.", _it(T)))
    elif q.ms < 0.02:
        out.append(tr("<b>Baricentro molto arretrato</b>: il modello non torna da solo all'assetto o lo fa appena. Avanzalo prima dei primi voli."))
    elif q.ms > 0.20:
        out.append(tr("<b>Baricentro molto avanzato</b>: stabile ma pigro in beccheggio, e ") + (tr("gli elevoni restano") if senza else tr("l'elevatore resta")) + tr(" più deflesso. Puoi arretrarlo."))
    m, v = voti.get("Corto periodo", (None, (2, "")))
    if v[0] < 2:
        out.append(tr("<b>Beccheggio poco smorzato</b>: dopo un comando il muso oscilla. ") + (tr("È tipico dei modelli senza coda: aiutano freccia e masse raccolte.") if senza else tr("Aiutano una coda più lontana o più grande.")))
    m, v = voti.get("Fugoide", (None, (2, "")))
    if m is not None and m.lam > 1e-4:
        t = tr("<b>Fugoide instabile</b>: a comandi fermi le onde di quota e velocità raddoppiano in {} s. Il periodo è {} s: si tiene con piccole correzioni.", _it(np.log(2) / m.lam), _it(m.periodo or 0)) + (
            tr(" Senza coda il modello cabra e picchia sempre di più: «Ottimizza tutto» (Ala > Ottimizza) sceglie margine statico, svergolo e posizione dell'ala che lo smorzano.") if senza else "")
        su = q.V[(q.V > q.t.V) & (q.zeta["Fugoide"] > 0)] if q.zeta else []
        out.append(t + (tr(" Sparisce sopra i {} m/s.", _it(su[0])) if len(su) else ""))
    elif v[0] < 2:
        out.append(tr("<b>Fugoide poco smorzata</b>: quota e velocità ondeggiano a lungo. È normale nei modelli efficienti e, avendo un periodo lungo, si corregge con poco."))
    m, v = voti.get("Rollio olandese", (None, (2, "")))
    if v[0] < 2:
        out.append(tr("<b>Rollio olandese poco smorzato</b>: la coda scodinzola. Serve più deriva o meno diedro (o meno freccia)."))
    if "Imbardata" in voti:
        out.append(tr("<b>Deriva troppo piccola</b>: il muso non torna nel vento. Ingrandiscila o allontanala."))
    m, v = voti.get("Spirale", (None, (2, "")))
    if m is not None and v[0] < 2:
        out.append(tr("<b>Spirale instabile</b>: lasciato inclinato, l'inclinazione raddoppia in {} s. ", _it(np.log(2) / m.lam)) +
                   (tr("Normale in un acrobatico: si pilota sempre con gli alettoni.") if a.p.categoria == "Acrobatico" else tr("Più diedro o meno deriva la rallentano.")))
    if not out:
        out.append(tr("<b>Stabile</b>: a comandi fermi torna da solo all'assetto dopo un piccolo disturbo.") if m is None or m.lam < 1e-3 else
                   tr("<b>Stabile in beccheggio e in imbardata</b>. La spirale è quasi neutra: lasciato inclinato non si raddrizza, ma stringe così piano che basta un tocco di stick."))
    return out


def _it(v, d=1):
    return decimali(f"{v:.{d}f}")

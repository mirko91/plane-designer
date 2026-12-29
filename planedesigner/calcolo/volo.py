"""Aerodinamica oltre lo stallo: dal reticolo lineare a un modello a strisce valido a ogni assetto.

Il reticolo dà la circolazione di ogni striscia in funzione dell'incidenza di tutte le altre. Quando una striscia supera il
suo clmax, la sua incidenza efficace viene ridotta finché la portanza torna quella che il profilo può dare davvero
(metodo del «decambering»). Le strisce vicine sentono la riduzione attraverso il reticolo: così lo stallo si propaga.

Assi corpo: x verso la coda, y a destra, z in alto (terna destra). Unità SI, angoli in radianti.
Serve a scheda Stallo, galleria del vento e simulatore.
"""
from __future__ import annotations

import copy
from types import SimpleNamespace as NS

import numpy as np
from scipy.linalg import lu_solve

from ..lingua import tr
from . import servi
from .avanzamento import nessuno, tratto
from .fusoliera import sezione
from .masse import bilancio
from .prestazioni import G0, Risultati, cd_carrello, cd_fusoliera, tratti_fasi, tratti_mobili, tratto_alettoni, tratto_flap, tratto_freni
from .profili import CL, RE, ProfiloMisto

MOBILI = np.array([-20.0, -10.0, 0.0, 10.0, 20.0])               # deflessioni tabulate [gradi]
ANGOLI = np.array([-30.0, -20.0, -10.0, 0.0, 10.0, 20.0, 30.0])   # deflessioni a cui si misura quanta portanza rende la parte mobile [gradi]
OLTRE = 0.15                                                     # oltre 30° ogni grado in più rende circa un settimo: il flusso sulla parte mobile è staccato
# In quanti gradi cala la portanza oltre lo stallo, secondo lo spessore del profilo. Ai Reynolds dei modelli i profili dall'8 al 10% stallano di colpo: la bolla laminare
# scoppia al bordo d'attacco. Quelli spessi si staccano piano dal bordo d'uscita, le lastre da una bolla che si allunga un po' alla volta
CADUTA = np.array([0.03, 0.07, 0.10, 0.14, 0.18]), np.radians([6.0, 3.0, 3.0, 4.5, 6.0])
# Di quanti gradi, sotto quello di stallo, deve scendere l'incidenza perché il flusso staccato si riattacchi (isteresi). Senza, l'ala restava mezza staccata sulla soglia
# e il modello galleggiava con il muso alto; con l'isteresi chi comincia a staccarsi si stacca tutto
ISTERESI = CADUTA[0], np.radians([0.5, 2.0, 2.0, 1.5, 1.0])
RIATTACCO = 6.0                                                  # corde di volo perché il flusso si riattacchi; per staccarsi ne bastano 3
MISCELA = 0.20                                                   # scambio tra strisce vicine nel flusso separato, per giro di calcolo
SCAMBIO = 44.6                                                   # lo stesso nel tempo [1/s]: 0,20 in 5 ms
# Ritardo della portanza (R. T. Jones): 1/allungamento, parte che arriva dopo, quanta ne recupera ogni corda di volo.
# Una deriva corta risponde quasi subito, un'ala infinita (Wagner) no: usare per tutte il ritardo dell'ala infinita toglie smorzamento all'imbardata
RITARDO_AR = np.array([0.0, 1 / 6, 1 / 3]), np.array([0.5, 0.361, 0.283]), np.array([0.27, 0.76, 1.08])
_ALFA = np.arange(0.0, 20.01, 0.5)


def _angoli(prof, ncrit, d, cern):
    """Incidenza di clmax e clmin [rad] lungo RE, per una deflessione della parte mobile."""
    if isinstance(prof, ProfiloMisto):
        a, b = _angoli(prof.a, ncrit, d, cern), _angoli(prof.b, ncrit, d, cern)
        return tuple((1 - prof.w) * x + prof.w * y for x, y in zip(a, b))
    chiave = ("stallo", round(ncrit, 2), d, round(cern, 3) if d else 0)
    if chiave not in prof._tab:
        out = []
        for segno in (1, -1):
            A, R = np.meshgrid(segno * _ALFA, RE)
            cl = segno * prof.polare(A, R, ncrit, d, cern)["cl"]
            cala = np.diff(cl, axis=1) <= 0
            cala[:, :6] = False                                  # sotto i 3° non è stallo ma una bolla a basso Reynolds
            out.append(np.radians(segno * _ALFA[np.where(cala.any(1), cala.argmax(1), len(_ALFA) - 1)]))
        prof._tab[chiave] = tuple(out)
    return prof._tab[chiave]


def _resa(prof, ncrit, cern, elevoni=False):
    """Quanta della portanza teorica rende davvero la parte mobile, per ANGOLI e RE: il reticolo non ha attrito, l'aria vera sulla cerniera rallenta e si stacca.

    Dalle polari del profilo deflesso, media tra -4° e 6° d'incidenza: 0,6-0,9 ai Reynolds dei modelli, meno se la deflessione è grande.
    elevoni: media tra 2° e 6°, dove lavora l'ala di una tuttala in volo lento, l'unico in cui il Reynolds conta. Con le incidenze negative la resa crescerebbe molto di più con la velocità, e gli elevoni alzati farebbero cabrare da sé una tuttala che accelera.
    Sotto 0,5 non si scende: lì il Reynolds è troppo basso per fidarsi delle polari."""
    if isinstance(prof, ProfiloMisto):
        return (1 - prof.w) * _resa(prof.a, ncrit, cern, elevoni) + prof.w * _resa(prof.b, ncrit, cern, elevoni)
    chiave = ("resa", round(ncrit, 2), round(cern, 3), elevoni)
    if chiave not in prof._tab:
        A, Re = np.meshgrid(np.arange(2.0, 6.1, 1.0) if elevoni else np.arange(-4.0, 6.1, 2.0), RE)
        cl = lambda g: prof.polare(A, Re, ncrit, g, cern)["cl"].mean(1)
        th = np.arccos(1 - 2 * cern)
        teorica = 2 * np.pi * (1 - (th - np.sin(th)) / np.pi)          # cl per radiante di un profilo sottile
        base, out = cl(0.0), np.ones((len(ANGOLI), len(RE)))
        for i, g in enumerate(ANGOLI):
            out[i] = (cl(g) - base) / (teorica * np.radians(g)) if g else (cl(5.0) - cl(-5.0)) / (teorica * np.radians(10.0))
        prof._tab[chiave] = np.clip(out, 0.5, 1.0)
    return prof._tab[chiave]


class Aereo:
    """Forze e momenti di un progetto a qualunque velocità, assetto e posizione dei comandi."""

    def __init__(self, r: Risultati, avanza=nessuno):
        self.r = r
        m, p, R = r.m, r.m.p, r.m.R
        self.m, self.p, self.S, self.c, self.b = m, p, m.w.S, m.w.cma, m.w.b
        self.rho, self.massa = m.rho, p.massa / 1000
        s, P = R.strisce, R._P
        ns = self.ns = len(s["corda"])
        N, sid = len(P["C"]), P["striscia"]
        self.corda, self.ds, self.sup = s["corda"], s["ds"], s["sup"]
        self.area = self.corda * self.ds
        t = s["B"] - s["A"]
        self.freccia = t[:, 0] / s["ds"]                          # la riga del bordo d'attacco basta: conta solo l'asimmetria in derapata
        self.tang = np.stack([0 * s["ds"], t[:, 1], t[:, 2]], 1) / s["ds"][:, None]
        self.norm = np.stack([0 * s["ds"], -t[:, 2], t[:, 1]], 1) / s["ds"][:, None]
        self.pos = np.stack([s["xc4"], s["ym"], s["zm"]], 1)
        self.ala = np.zeros(ns, bool)
        self.ala[m.s_ala] = True
        self.i_coda = [np.asarray(i) for i in m.sup_coda]
        # Difetti di costruzione tra le due semiali: gli svergoli si sommano verso l'esterno e le corde piccole li sentono di più. Zero alla radice, in media 1.
        # Più concentrati in punta (col quadrato) facevano rollare di colpo anche in una richiamata senza stallo
        self.sbieco = np.where(self.ala, 2 * np.sign(self.pos[:, 1]) * np.minimum(abs(self.pos[:, 1]) / (self.b / 2), 1), 0.0)
        # Cerniere: ogni striscia ha la sua, zero = tutta la striscia ruota
        self.cern = np.ones(ns)
        self.cern[m.s_ala] = m.cern
        da_a = tratto_alettoni(p) or (0.0, 0.0)
        self.quota = np.zeros(ns)                                 # parte di striscia che si muove
        e0, e1 = self._bordi()
        for a, b in {da_a, *tratti_mobili(p)}:
            self.quota[m.s_ala] += np.clip(np.minimum(e1, b) - np.maximum(e0, a), 0, None) / (e1 - e0)
        self.k_al, self.k_eq, self.k_di, self.k_fl = (np.zeros(ns) for _ in range(4))
        al = np.clip(np.minimum(e1, da_a[1]) - np.maximum(e0, da_a[0]), 0, None) / (e1 - e0)
        piena = np.where(self.quota[m.s_ala] > 0, self.quota[m.s_ala], 1)
        self.k_al[m.s_ala] = -np.sign(m.eta) * al / piena          # deflessione della parte mobile, positiva giù
        self.k_fl[m.s_ala] = 1.0
        for f, ids in zip(m.t.sup, self.i_coda):
            v = f.ruolo == "v"
            self.cern[ids] = 1 - p.dir_corda if v else 0.0 if p.tutto_mobile and f.ruolo == "h" else 1 - p.eq_corda
            self.quota[ids] = 1.0
            if v:
                self.k_di[ids] = 0.0 if p.deriva_fissa else 1.0
            else:
                self.k_eq[ids] = 1.0
                if f.ruolo == "vv":
                    self.k_di[ids] = np.sign(self.pos[ids, 1])
        if p.senza_coda:
            self.k_eq[m.s_ala] = al / piena
        # Aerofreni: quanta parte di ogni striscia coprono e altezza della lama tutta aperta rispetto alla corda
        self.lame(*(tratto_freni(p) or (0.0, 0.0)))
        # Matrici di influenza: circolazione dei pannelli per incidenza e per deflessione unitaria di ogni striscia
        rhs = np.zeros((N, 2 * ns + 2))
        rhs[np.arange(N), sid] = -1.0
        d = np.clip((P["xb"] - self.cern[sid]) / (P["xb"] - P["xa"]), 0, 1)
        rhs[np.arange(N), ns + sid] = -d * self.quota[sid]
        rhs[:, 2 * ns] = P["pend"]
        for ids in ([m.s_orizz] if m.s_orizz is not None else []):
            k = np.isin(sid, ids)
            rhs[k, 2 * ns + 1] = -np.radians(r.calett)
        G = lu_solve(R._lu, rhs)
        self.GJ, self.GD, self.G0 = G[:, :ns], G[:, ns:2 * ns], G[:, 2 * ns] + G[:, 2 * ns + 1]
        somma = np.zeros((ns, N))
        somma[sid, np.arange(N)] = 1
        self.J = 2 / self.corda[:, None] * (somma @ self.GJ)       # cl per radiante
        self.D = 2 / self.corda[:, None] * (somma @ self.GD)
        self.J_ala = self.J * self.ala                             # effetto dell'ala sulle altre superfici
        self.braccio = abs(float(np.mean([np.average(self.pos[i, 0], weights=self.area[i]) for i in self.i_coda])) - m.w.xca - p.x_ala / 1000) if self.i_coda else 0.3
        self.cl0 = 2 / self.corda * (somma @ self.G0)
        # Momento di ogni striscia rispetto al suo 25%: è quello che rende picchiante un profilo curvo o un flap abbassato
        braccio = -((P["A"] + P["B"])[:, 0] / 2 - self.pos[sid, 0]) * 2 / self.corda[sid] ** 2
        self.mJ, self.mD, self.m0 = somma @ (braccio[:, None] * self.GJ), somma @ (braccio[:, None] * self.GD), somma @ (braccio * self.G0)
        # Stesse grandezze per un profilo isolato: danno l'incidenza di portanza nulla
        self.e_tw, self.zero, self.zero_d = np.zeros(ns), np.zeros(ns), np.zeros(ns)
        for i in range(ns):
            k = np.where(sid == i)[0]
            xa, xb = P["xa"][k], P["xb"][k]
            xv, xc = xa + (xb - xa) / 4, xa + 3 * (xb - xa) / 4
            inv = np.linalg.solve(1 / (2 * np.pi * (xc[:, None] - xv[None])), np.stack([-P["pend"][k], d[k] * self.quota[i]], 1))
            tw = self._svergolo(i)
            self.e_tw[i] = tw + (np.radians(r.calett) if m.s_orizz is not None and i in m.s_orizz else 0)
            self.zero[i] = -(2 * inv[:, 0].sum() / (2 * np.pi) - tw)
            self.zero_d[i] = -2 * inv[:, 1].sum() / (2 * np.pi)
        self.vicini = np.zeros((ns, ns))
        for i in range(ns):
            k = [j for j in (i - 1, i + 1) if 0 <= j < ns and self.sup[j] == self.sup[i]]
            self.vicini[i, k] = 1 / len(k)
        self.manca, self.recupera, self.cd90, self.dietro = (np.zeros(ns) for _ in range(4))
        for i in (np.asarray(m.s_ala), *self.i_coda):
            x = self.area[i].sum() / self.ds[i].sum() ** 2             # 1/allungamento
            self.manca[i], self.recupera[i] = (np.interp(x, RITARDO_AR[0], k) for k in RITARDO_AR[1:])
            self.cd90[i] = 1.11 + 0.018 * min(1 / x, 50)              # resistenza di piatto (Viterna): l'aria gira attorno alle estremità, 2 vale solo per una lastra infinita
            self.dietro[i] = 2 * np.pi / (1 + 2 * x)                  # pendenza della portanza con l'aria da dietro
        self.caduta, self.isteresi = np.zeros(ns), np.zeros(ns)
        self._tabelle(tratto(avanza, 0.05, 1.0))
        self._masse()
        self.Vrif = r.V_eff
        self.leggero = 1.0                                        # quanto pesa la struttura rispetto al progetto (`con_massa`)
        self.reset()

    # ------------------------------------------------------------ preparazione
    def _bordi(self):
        return self.m.bordi

    def _svergolo(self, i):
        if not self.ala[i]:
            return 0.0
        s = self.p.sezioni
        return float(np.radians(np.interp(max(abs(self.pos[i, 1]) - self.m.w.y0, 0) * 1000, [q.y for q in s], [q.svergolo for q in s])))

    def _tabelle(self, avanza):
        """cd, clmax, clmin e angoli di stallo per striscia, Reynolds e deflessione."""
        m, p, ns = self.m, self.p, self.ns
        self.T_cd = np.zeros((ns, len(MOBILI), len(RE), len(CL)), np.float32)
        self.T_resa = np.zeros((ns, len(ANGOLI), len(RE)))
        self.T_lim = np.zeros((ns, len(MOBILI), len(RE), 4))        # clmax, clmin, alfa clmax, alfa clmin

        fatti, quanti = 0, len(m.profili) + len(self.i_coda)

        def metti(prof, ids, peso, ncrit, cern):
            resa = _resa(prof, ncrit, cern, bool(p.senza_coda and self.ala[ids].all())) if 0 < cern < 1 else 1.0
            for i, k in zip(ids, peso):
                self.T_resa[i] += k * resa
            for d, g in enumerate(MOBILI):
                avanza((fatti + d / len(MOBILI)) / quanti, tr("Preparo le forze del modello"))
                if cern == 0:
                    g = 0.0
                cd = _tab(prof, ncrit, g, cern)
                mn, mx = prof.cl_limiti(RE, ncrit=ncrit, flap=g, cerniera=cern)
                a1, a0 = _angoli(prof, ncrit, g, cern)
                lim = np.stack([mx, mn, a1, a0], 1)
                if not d:
                    self.caduta[ids] += peso * np.interp(prof.spessore, *CADUTA)
                    self.isteresi[ids] += peso * np.interp(prof.spessore, *ISTERESI)
                for i, k in zip(ids, peso):
                    self.T_cd[i, d] += k * cd
                    self.T_lim[i, d] += k * lim
        for j, prof in enumerate(m.profili):
            pj = np.where(m.i_sez == j, 1 - m.peso, 0) + np.where(m.i_sez + 1 == j, m.peso, 0)
            k = pj > 1e-9
            if k.any():
                for c, passo in m.passi_cern:
                    q = k & (passo > 0)
                    if q.any():
                        metti(prof, m.s_ala[q], pj[q] * passo[q], p.ncrit, round(c, 3))
            fatti += 1
        for ids, prof in zip(self.i_coda, m.prof_sup):
            metti(prof, ids, np.ones(len(ids)), min(p.ncrit, 7), round(float(self.cern[ids[0]]), 3))
            fatti += 1

    def _masse(self):
        """Baricentro e tensore d'inerzia da masse puntiformi: struttura distribuita e componenti."""
        m, p = self.m, self.p
        i = m.s_ala
        q = self.pos.copy()
        q[:, 0] += (p.cg_sez / 100 - 0.25) * self.corda
        L = p.fus_lunghezza / 1000
        punti = [(p.densita_ala * 0.1 * self.area[i] * m.fuori, q[i])]
        for k in self.i_coda:
            punti.append((p.densita_coda * 0.1 * self.area[k], q[k]))
        # Il guscio pesa dove c'è superficie: un trave di coda sottile pesa meno del muso, e il modello beccheggia più svelto
        t = (np.arange(24) + 0.5) / 24
        giro = sum(sezione(p, t)[:2])
        giro = giro / giro.sum()
        x = t * L
        x += m.x_guscio - giro @ x
        punti.append((p.densita_fus * m.S_bagn * 0.1 * giro, np.stack([x, 0 * x, 0 * x], 1)))
        for c in p.componenti:
            punti.append((np.array([c[1] / 1000]), np.array([[c[2], 0.0, c[6]]]) / 1000))
        b = bilancio(self.r)
        if np.isfinite(b.zavorra) and b.zavorra > 0:
            punti.append((np.array([b.zavorra / 1000]), np.array([[b.x_zavorra / 1000, 0, 0]])))
        M, X = np.concatenate([a for a, _ in punti]), np.concatenate([a for _, a in punti])
        z = float((M * X[:, 2]).sum() / M.sum())
        self.cg = np.array([p.x_ala / 1000 + m.cg, 0.0, z])        # in x vale il baricentro del progetto
        self.cg0 = self.cg                                         # resta quello del progetto anche in `con_baricentro`: il carrello non si sposta
        M = M * self.massa / M.sum()
        d = X - self.cg
        self.I = np.einsum("i,ijk->jk", M, (d**2).sum(1)[:, None, None] * np.eye(3) - d[:, :, None] * d[:, None, :])
        self.I[0, 1] = self.I[1, 0] = self.I[1, 2] = self.I[2, 1] = 0.0
        self.I_inv = np.linalg.inv(self.I)

    @property
    def pendenza_ala(self):
        """Portanza dell'ala per radiante d'incidenza."""
        return float((self.J @ self.ala.astype(float) * self.area)[self.ala].sum() / self.S)

    def trascinata(self):
        """Aria trascinata dalle superfici: massa in più lungo i tre assi e tensore d'inerzia totale. Pesa sugli alianti leggeri."""
        m = np.pi / 4 * self.rho * self.corda**2 * self.ds
        braccio = np.cross(self.pos - self.cg, self.norm)
        return (m[:, None] * self.norm**2).sum(0), self.I + np.einsum("i,ij,ik->jk", m, braccio, braccio) * np.eye(3)

    # ------------------------------------------------------------ comandi
    def lame(self, da, fino):
        """Aerofreni tra due frazioni di semiala, larghi come nel progetto."""
        e0, e1 = self._bordi()
        self.k_fr = np.zeros(self.ns)
        self.k_fr[self.m.s_ala] = np.clip(np.minimum(e1, fino) - np.maximum(e0, da), 0, None) / (e1 - e0) * self.p.freni_corda / 1000 / self.corda[self.m.s_ala]

    def corse(self):
        """Deflessioni massime [rad] di alettoni, elevatore e direzionale, come nella scheda Servi."""
        g = lambda n: self.p.servi_leve.get(n, servi.PREDEFINITI[n])[0]
        p = self.p
        if p.senza_coda:
            return np.radians([p.alettone_gradi, p.alettone_gradi, g("Direzionale")])
        if self.m.t.tipo == "A V":
            return np.radians([p.alettone_gradi, 0.6 * g("Pannello coda a V"), 0.6 * g("Pannello coda a V")])
        return np.radians([p.alettone_gradi, g("Stabilizzatore mobile" if p.tutto_mobile else "Equilibratore"), g("Direzionale")])

    def deflessioni(self, alettoni=0.0, equilibratore=0.0, direzionale=0.0, flap=0.0, diff=0.0, snap=0.0):
        """Angolo della parte mobile di ogni striscia [rad]. Alettoni positivi = rollio a destra, elevatore positivo = giù.

        Gli alettoni seguono i flap solo fin dove servono alle fasi di volo: in atterraggio i flap scendono da soli.
        Con `alettoni_flap` falso non li seguono mai.
        diff: quota di corsa in meno per l'alettone che scende (0-1). snap: flap (e alettoni, se li seguono) che scendono mentre si cabra [rad]. Senza coda non valgono:
        gli elevoni farebbero anche beccheggiare."""
        fasi = np.radians([0.0, *self.fasi().values()])
        # Senza coda i flap interni si muovono da soli: gli elevoni restano all'assetto
        fl = (self.ala & (self.quota > 0)) * (1 - np.minimum(abs(self.k_eq), 1)) * flap if self.p.senza_coda else np.where(self.k_al != 0, np.clip(flap, fasi.min(), fasi.max()), flap)
        al = self.k_al * alettoni
        if not self.p.senza_coda:
            al, fl = np.where(al > 0, al * (1 - diff), al) if diff else al, fl + snap
            if not self.p.alettoni_flap:                              # si muovono solo i flap; nella striscia a cavallo conta la loro parte
                fl = (flap + snap) * (1 - np.minimum(abs(self.k_al), 1))
        return al + self.k_eq * equilibratore + self.k_di * direzionale + self.k_fl * fl

    def farfalla(self, defl, x, su, giu):
        """Butterfly aperto di x (0-1): alettoni su di `su`, flap giù di `giu` [rad]. Restituisce (deflessioni, resistenza in più, angoli da disegnare).

        Oltre 20° sulla cerniera il flusso si stacca: la portanza la riduce `efficace`, la resistenza segue la formula di Young per i flap semplici, 1,7 (cf/c)^1,38 sin²δ.
        È una stima, buona per la planata d'atterraggio; il calcolo non segue la scia dei flap sulla coda."""
        w = np.minimum(abs(self.k_al), 1.0)
        vera = defl + np.where(self.ala & (self.quota > 0), x * ((1 - w) * giu - w * su), 0.0)
        lim, m = np.radians(20.0), abs(vera)
        oltre = self.ala & (m > lim)
        cd = np.where(oltre, 1.7 * np.maximum(1 - self.cern, 0) ** 1.38 * (np.sin(m) ** 2 - np.sin(lim) ** 2) * self.quota, 0.0)
        return vera, cd, vera

    def strisce_di(self, S, nome):
        """Tra le strisce S dell'ala, quelle da cui leggere l'angolo di una parte mobile. La striscia a cavallo tra flap e alettone ha un angolo
        medio, che serve alle forze ma non è quello di nessuna delle due: si scarta."""
        S = np.asarray(S)[self.quota[S] > 0]
        al = abs(self.k_eq[S] if self.p.senza_coda else self.k_al[S])
        return S[al <= al.min() + 1e-6] if nome.lower() == "flap" else S[al >= al.max() - 1e-6]

    def freni(self, x):
        """Aerofreni aperti di x (0-1): incidenza tolta a ogni striscia [rad] e resistenza in più. Una lama alta h toglie circa 4 h/c di cl e aggiunge 1,2 h/c di cd:
        è una stima da lastra piana, non un calcolo del flusso separato dietro la lama."""
        h = self.k_fr * np.sin(np.radians(self.p.freni_gradi) * float(np.clip(x, 0, 1)))
        return 4 * h / (2 * np.pi), 1.2 * h

    # ------------------------------------------------------------ soluzione
    def reset(self):
        self.memoria = None
        self.stacco = np.zeros(self.ns)                           # quanto era staccato il flusso poco prima: abbassa l'incidenza a cui si riattacca
        self.rid = np.zeros(self.ns)                              # riduzione d'incidenza per lo stallo, striscia per striscia

    def efficace(self, defl, Re):
        """Deflessione [rad] che nel reticolo, senza attrito, dà la portanza della parte mobile vera."""
        n = np.arange(self.ns)
        u = np.clip((np.log(np.maximum(Re, 1)) - np.log(RE[0])) / np.log(RE[1] / RE[0]), 0, len(RE) - 1.001)
        g = np.clip(np.degrees(defl), -30, 30)
        v = np.clip((g - ANGOLI[0]) / 10, 0, len(ANGOLI) - 1.001)
        i, j = u.astype(int), v.astype(int)
        a, b, T = u - i, v - j, self.T_resa
        resa = (1 - b) * ((1 - a) * T[n, j, i] + a * T[n, j, i + 1]) + b * ((1 - a) * T[n, j + 1, i] + a * T[n, j + 1, i + 1])
        d = np.radians(g)
        return np.where((self.cern > 0) & (self.cern < 1), resa * d + OLTRE * (defl - d), defl)

    def _limiti(self, Re, defl):
        """Interpolazione delle tabelle in Reynolds e deflessione: indici, pesi e limiti di portanza."""
        n = np.arange(self.ns)
        u = np.clip(np.log(np.maximum(Re, 1)) - np.log(RE[0]), 0, None) / np.log(RE[1] / RE[0])
        u = np.minimum(u, len(RE) - 1.001)
        v = np.clip((np.degrees(defl) - MOBILI[0]) / 10, 0, len(MOBILI) - 1.001)
        i, j = u.astype(int), v.astype(int)
        a, b = u - i, v - j
        T = self.T_lim
        lim = ((1 - b) * (1 - a))[:, None] * T[n, j, i] + ((1 - b) * a)[:, None] * T[n, j, i + 1] + (b * (1 - a))[:, None] * T[n, j + 1, i] + (b * a)[:, None] * T[n, j + 1, i + 1]
        return (i, j, a, b), lim

    @staticmethod
    def _limiti_portanza(zero, lim):
        """Portanza massima e angolo di stallo dai due lati, visti sempre come incidenza positiva: non cambiano mentre si cerca la soluzione."""
        # Il reticolo sale con 2π: arriva a clmax un po' prima del profilo vero. Tra i due angoli la portanza resta al massimo
        angolo = lambda am, z, mx: np.maximum(am, z + mx / (2 * np.pi) + np.radians(0.5))
        su, giu = lim[:, 0], -lim[:, 1]
        return su, giu, angolo(lim[:, 2], zero, su), angolo(-lim[:, 3], -zero, giu)

    aperto = None                                                 # (x, su, giu) di `farfalla` da tenere in `statico`: serve a cercare l'equilibrio con il butterfly

    def _separata(self, alfa):
        """Forza perpendicolare alla corda col flusso tutto staccato: senza risucchio al bordo d'attacco non ne resta altra.

        Lastra di allungamento finito (Lindenburg), uguale a `cd90` di piatto. Con l'aria da dietro, vicino a 180°, il flusso resta attaccato per una decina di gradi
        come nelle misure sui profili in galleria: è quello che fa ribaltare subito un modello che scivola di coda."""
        s = np.sin(alfa)
        m = abs(s)
        cn = (1.98 * (1 / (0.56 + 0.44 * m) - 1) + self.cd90) * m
        k = np.where(np.cos(alfa) < 0, np.exp(-np.minimum((m / 0.2) ** 2, 30)), 0.0)
        return np.sign(s) * (cn + k * (self.dietro * m - cn))

    def _portanza(self, alfa, zero, limiti, prima=0.0):
        """cl del profilo a ogni incidenza e grado di distacco (0 = attaccato, 1 = tutto separato). prima: di quanto lo stallo già in corso abbassa la soglia [rad]."""
        x = 2 * np.pi * (alfa - zero)
        su = x > 0
        mx = np.where(su, limiti[0], limiti[1])
        am = np.where(su, limiti[2], limiti[3])
        a = np.where(su, alfa, -alfa)
        x = abs(x)
        oltre = np.maximum(a - am + prima, 0)
        cl = np.minimum(x, mx)
        if oltre.any():
            k = np.exp(-np.minimum(oltre / self.caduta, 30))
            cl, dist = cl * k + abs(self._separata(a)) * np.cos(a) * (1 - k), 1 - k
        else:
            dist = oltre
        return np.where(su, cl, -cl), dist, x / np.maximum(mx, 0.05)

    def _cd(self, cl, alfa, dist, tab):
        i, j, a, b = tab
        n = np.arange(self.ns)
        v = np.clip((cl - CL[0]) / (CL[1] - CL[0]), 0, len(CL) - 1.001)
        k = v.astype(int)
        f = v - k
        T = self.T_cd
        q = lambda jj, ii: (1 - f) * T[n, jj, ii, k] + f * T[n, jj, ii, k + 1]
        cd = (1 - b) * ((1 - a) * q(j, i) + a * q(j, i + 1)) + b * ((1 - a) * q(j + 1, i) + a * q(j + 1, i + 1))
        return cd * (1 - dist) + (0.02 + self._separata(alfa) * np.sin(alfa)) * dist

    def flusso(self, V, om=np.zeros(3), locale=None):
        """Vento relativo su ogni striscia: V = velocità dell'aria rispetto al baricentro (assi corpo), om = rotazione [rad/s].

        locale (strisce, 3): aria in più su ogni striscia, come il soffio dell'elica o una raffica che prende una sola semiala.
        """
        W = V - np.cross(om, self.pos - self.cg)
        if locale is not None:
            W = W + locale
        wn = (W * self.norm).sum(1)
        wt = (W * self.tang).sum(1)
        return W, wn, W[:, 0] - wt * self.freccia

    def passo(self, V, om, defl, giri=1, lento=0.35, dt=None, locale=None, suolo=0.0, d_alfa=0.0, torto=0.0, freni=0.0, scia=0.0, cd_piu=0.0, storto=0.0):
        """Aggiorna la riduzione d'incidenza e restituisce lo stato delle strisce. giri alto = soluzione stazionaria.

        dt [s]: il flusso ha memoria. La portanza segue l'incidenza in ritardo (`RITARDO_AR`), la deflessione dell'ala arriva alla coda
        dopo il tempo di percorrerne il braccio e lo stallo si sviluppa in alcune corde di volo.
        suolo: incidenza che l'ala guadagna vicino a terra [rad].
        d_alfa: velocità con cui cresce l'incidenza [rad/s], senza dt: la coda sente ancora la deflessione di poco prima.
        torto: rotazione elastica di ogni striscia [rad].
        freni: apertura degli aerofreni, 0-1.
        scia: deflessione dell'ala sulle altre superfici che il suolo toglie [rad, come incidenza dell'ala].
        cd_piu: resistenza in più di ogni striscia, come quella dei flap del butterfly.
        storto: di quanto la semiala destra stalla prima della sinistra [quota di clmax]: nessuna ala è perfettamente simmetrica.
        """
        cd_freni = 0.0
        if freni > 0:
            meno, cd_freni = self.freni(freni)
            torto = torto - meno
        W, wn, u = self.flusso(np.asarray(V, float), np.asarray(om, float), locale)
        vloc = np.hypot(wn, u)
        # Se il modello ruota l'aria arriva con angoli diversi lungo la corda: per la portanza conta il 75%, e il profilo lavora come se fosse più curvo
        gira = (om[1] * self.norm[:, 2] - om[2] * self.norm[:, 1]) * self.corda / np.maximum(vloc, 1.0)
        curva = np.clip(gira / 2, -0.3, 0.3)
        vera = inc = np.arctan2(wn, u) + curva + torto
        if suolo:
            inc = vera = inc + suolo * self.ala
        coda, miscela, sale = 0.0, MISCELA, d_alfa * vloc            # sale: accelerazione dell'aria attraverso ogni striscia [m/s²]
        if dt is not None:
            corde = vloc * dt / self.corda                            # strada fatta in questo passo
            if self.memoria is None:
                self.memoria = [self.manca * inc, inc - self.rid, wn]
            m = self.memoria
            sale, m[2] = (wn - m[2]) / dt, wn
            giro = np.where(abs(inc - m[1]) > np.pi, 2 * np.pi * np.sign(inc - m[1]), 0.0)
            if giro.any():                                            # da +180° a -180° è la stessa aria: la memoria fa il giro con lei
                m[0], m[1], self.rid = m[0] + self.manca * giro, m[1] + giro, self.rid + giro
            m[0] = m[0] + (1 - np.exp(-self.recupera * corde)) * (self.manca * inc - m[0])
            inc = (1 - self.manca) * inc + m[0]
            # La scia che arriva alla coda è quella della portanza che l'ala faceva davvero: oltre lo stallo conta l'incidenza ridotta, non quella geometrica
            porta = inc - self.rid
            m[1] = m[1] + (1 - np.exp(-vloc * dt / max(self.braccio, 0.05))) * (porta - m[1])
            coda = np.where(self.ala, 0.0, self.J_ala @ (m[1] - porta))
            miscela = 1 - np.exp(-SCAMBIO * dt)                      # in volo conta il tempo, non quanti passi si fanno
            lento, torna = 1 - np.exp(-corde / 3.0), 1 - np.exp(-corde / RIATTACCO)
        elif d_alfa:
            coda = np.where(self.ala, 0.0, -d_alfa * self.J_ala @ (self.braccio / np.maximum(vloc, 1e-3)))
        if scia:
            coda = coda - np.where(self.ala, 0.0, self.J_ala.sum(1)) * scia
        Re = vloc * self.corda / self.m.nu
        reso = self.efficace(defl, Re)                               # la parte mobile vera rende meno di quella senza attrito
        x0 = self.J @ inc + self.cl0 + self.D @ reso + coda
        zero = self.zero + self.zero_d * reso
        tab, lim = self._limiti(Re, defl * np.where(self.cern > 0, self.quota, 0.0))
        if storto:
            lim = lim * (1 - storto * self.sbieco)[:, None]
        dg = np.diag(self.J)
        geo = np.abs(vera + self.e_tw + np.where(self.cern == 0, defl, 0) - zero) + 0.1     # l'incidenza efficace non supera quella geometrica
        rid, J, vicini, dg1, meno, limiti = self.rid, self.J, self.vicini, dg + 1.0, -geo, self._limiti_portanza(zero, lim)
        for k in range(giri):
            x = x0 - J @ rid
            alfa = zero + x / (2 * np.pi) + rid
            cl, dist, carico = self._portanza(alfa, zero, limiti, self.isteresi * self.stacco)
            self.stacco = self.stacco + lento * (dist - self.stacco)
            rigido = np.where(carico < 1, 2 * np.pi, dg1)            # derivata locale: diversa tra flusso attaccato e separato
            if dt is not None:
                lento = np.where((x - cl) * rid < 0, torna, lento)       # il flusso si riattacca più lentamente di quanto si stacchi
            passo = lento / (1 + k / 60) * (x - cl) / rigido             # passi sempre più corti: niente oscillazioni
            # Il flusso separato si mescola lungo l'apertura: senza, oltre lo stallo le strisce si alternano a dente di sega
            rid = np.minimum(np.maximum(rid + passo + miscela / (1 + k / 60) * (vicini @ rid - rid), meno), geo)
            if giri > 1 and max(passo.max(), -passo.min()) < 1e-5:
                break
        self.rid = rid
        cd = self._cd(cl, alfa, dist, tab) + cd_freni + cd_piu
        # Anche col flusso staccato la parte mobile devia l'aria: conta per la sua fetta di corda, con l'incidenza che ha lei
        fetta = np.where(self.cern > 0, 1 - self.cern, 0.0) * self.quota * dist
        mobile = fetta * (self._separata(alfa + defl) - self._separata(alfa))
        cl, cd = cl + mobile * np.cos(alfa), cd + mobile * np.sin(alfa)
        # Flusso separato: la forza sulla corda si sposta verso la metà (0,5 di piatto, oltre se l'aria arriva da dietro) e abbassa il muso anche dove la portanza è zero.
        # Se la striscia gira, metà corda va incontro all'aria e metà la fugge: è lo smorzamento di una lastra
        normale = cl * np.cos(alfa) + cd * np.sin(alfa) - mobile
        dietro = 0.25 - 0.175 * (1 - 2 * np.minimum(abs(alfa), np.pi) / np.pi)
        cm = (self.mJ @ (inc - self.rid) + self.m0 + self.mD @ reso - np.pi / 8 * np.clip(gira, -0.6, 0.6)) * (1 - dist) - (dietro * normale + self.cd90 * np.clip(gira, -2.0, 2.0) / 6) * dist - mobile * (0.25 + self.cern / 2)
        # L'aria trascinata si oppone a metà corda, non al 25%: smorza il beccheggio di chi cambia incidenza in fretta. Per una tuttala è metà dello smorzamento
        cm = cm - np.pi / 8 * self.corda * np.clip(sale / np.maximum(vloc, 1.0) ** 2, -5, 5)
        return NS(rid=self.rid, cm=cm, alfa=alfa, zero=zero, inc=inc, cl=cl, cd=cd, clmax=np.where(alfa >= zero, lim[:, 0], lim[:, 1]), distacco=dist, carico=carico,
                  vloc=vloc, defl=defl, cl_reticolo=x, ruota=curva + torto, V=np.asarray(V, float))

    def forze(self, st, om=np.zeros(3), gas=0.0, indotta=1.0):
        """indotta: quota della resistenza indotta che resta, meno di 1 vicino al suolo. Forza e momento sul baricentro in assi corpo [N, N m]; anche il dettaglio per striscia."""
        q = 0.5 * self.rho * st.vloc**2 * self.area
        phi = st.alfa - st.ruota - self.e_tw - np.where(self.cern == 0, st.defl, 0)   # direzione vera del flusso, con la deflessione indotta
        L, D = q * st.cl, q * st.cd
        fx, fn = -L * np.sin(phi) + D * np.cos(phi), L * np.cos(phi) + D * np.sin(phi)
        F = fx[:, None] * np.array([1.0, 0, 0]) + fn[:, None] * self.norm
        M = np.cross(self.pos - self.cg, F)
        M += (q * self.corda * st.cm)[:, None] * np.cross(self.norm, [1.0, 0, 0])
        V = st.V
        v = float(np.linalg.norm(V)) + 1e-9
        qS = 0.5 * self.rho * v * v * self.S
        m = self.m
        # Fusoliera: attrito, resistenza di traverso e i momenti instabili usati nel resto del programma
        cdf = cd_fusoliera(m, max(v, 2.0))
        profilo = float(D.sum()) / qS
        # Resistenza indotta: la somma delle strisce dà la distribuzione, il totale è quello del piano di Trefftz usato nel resto del programma
        e = V / v
        vicina = float((-L * np.sin(phi)) @ np.full(self.ns, e[0]) + (L * np.cos(phi)) @ (self.norm @ e))
        g = st.cl * self.corda / 2 * st.vloc / v
        attaccato = 1 - float((st.distacco * self.area).sum() / self.area.sum())
        Fi = (qS * indotta * float(g @ m.R.D @ g) - vicina) * attaccato * e if e[0] > 0.5 else 0 * e
        attrito = cdf * (1 + self.p.resistenza_extra / 100) + profilo * self.p.resistenza_extra / 100 + cd_carrello(m)
        # Di traverso l'aria investe la fusoliera tratto per tratto: davanti e dietro in modo diverso se il modello ruota
        r, lato = self.tronchi
        w = V - np.cross(om, r)
        Ft = 0.5 * self.rho * 0.8 * lato * np.hypot(w[:, 1], w[:, 2])[:, None] * w      # la pressione è quella di tutta l'aria di traverso, non di una componente per volta
        Ff = qS * attrito * V / v + Ft.sum(0)
        # Momento instabile di un corpo snello: cresce con il prodotto tra aria lungo il corpo e aria di traverso. Con la pressione di tutta l'aria, a 80° d'incidenza teneva viva una vite piatta
        Mf = 0.5 * self.rho * V[0] * np.array([0.0, self.S * self.c * m.cm_fus * V[2], -0.9 * 2 * m.vol_fus * V[1]])
        Mf += np.cross(r, Ft).sum(0)
        T = self.spinta(v, gas)
        Fp = np.array([-T, 0, 0])
        Mp = np.cross(np.array([0.0, 0, 0]) - self.cg * [1, 0, 1], Fp)
        return F.sum(0) + Fi + Ff + Fp, M.sum(0) + Mf + Mp, NS(F=F, L=L, D=D, spinta=T, fus=Ff)

    @property
    def tronchi(self):
        """Dieci tratti di fusoliera: posto rispetto al baricentro [m] e area vista da davanti (zero), di fianco e dall'alto [m²]."""
        if getattr(self, "_tronchi", None) is None or self._tronchi[0] is not self.cg:
            t = (np.arange(10) + 0.5) / 10
            a, b, z, _ = sezione(self.p, t)
            L = self.p.fus_lunghezza / 1000
            self._tronchi = self.cg, np.stack([t * L, 0 * t, z], 1) - self.cg, np.stack([0 * t, 2 * b, 2 * a], 1) * L / 10
        return self._tronchi[1:]

    def spinta(self, v, gas):
        p = self.p
        if not p.motore or gas <= 0:
            return 0.0
        Vp = p.v_spinta * np.sqrt(gas)
        return max(p.spinta / 1000 * G0 * gas * (1 - v / Vp), -0.1 * p.spinta / 1000 * G0)

    # ------------------------------------------------------------ assetti stazionari
    def statico(self, V, alfa, beta=0.0, alettoni=0.0, equilibratore=0.0, direzionale=0.0, flap=0.0, giri=400, freni=0.0):
        """Modello fermo nella galleria: velocità [m/s], angoli e deflessioni [gradi]. Assi vento per portanza e resistenza."""
        a, b = np.radians(alfa), np.radians(beta)
        W = V * np.array([np.cos(a) * np.cos(b), -np.sin(b), np.sin(a) * np.cos(b)])
        d = self.deflessioni(*np.radians([alettoni, equilibratore, direzionale, flap]))
        cd = 0.0
        if self.aperto:
            d, cd, _ = self.farfalla(d, *self.aperto)
        self.reset()                                               # si parte sempre dal flusso attaccato: lo stesso assetto dà lo stesso risultato
        st = self.passo(W, np.zeros(3), d, giri, freni=freni, cd_piu=cd)
        F, M, det = self.forze(st)
        e = W / V
        su = np.array([-np.sin(a), 0, np.cos(a)])
        qS = 0.5 * self.rho * V * V * self.S
        st.F, st.M, st.det = F, M, det
        st.L, st.R, st.Y = float(F @ su), float(F @ e), float(F @ np.cross(su, e))
        st.CL, st.CD, st.CY = st.L / qS, st.R / qS, st.Y / qS
        st.Cl, st.Cm, st.Cn = -M[0] / (qS * self.b), M[1] / (qS * self.c), -M[2] / (qS * self.b)
        st.V_ms, st.alfa_g, st.beta_g = V, alfa, beta
        return st

    def equilibrio(self, V, alfa, flap=0.0, limite=None, vicino=None):
        """Elevatore [gradi] che annulla il momento; si ferma alla corsa massima. Restituisce (stato, angolo).

        vicino: angolo da cui partire, se si conosce l'equilibrio di un assetto simile. Bastano due o tre prove invece di cinque o più."""
        lim = np.degrees(self.corse()[1]) if limite is None else limite
        f = lambda e: self.statico(V, alfa, equilibratore=e, flap=flap)
        if vicino is not None and abs(vicino) < lim:
            e0, s0 = vicino, f(vicino)
            if abs(s0.Cm) < 3e-4:
                return s0, e0
            k = getattr(self, "_dCm", None) or -0.02                  # [1/grado]; il valore vero si impara dalla prima prova
            for _ in range(4):
                e1 = e0 - s0.Cm / k
                if not abs(e1) < lim:
                    break                                             # vicino al fondo corsa si cerca su tutto l'intervallo
                s1 = f(e1)
                if abs(s1.Cm) < 3e-4:
                    return s1, e1
                if s1.Cm == s0.Cm or (s1.Cm - s0.Cm) / (e1 - e0) * k < 0:
                    if k != getattr(self, "_dCm", None):              # il segno di partenza era solo un'ipotesi
                        self._dCm = k = (s1.Cm - s0.Cm) / (e1 - e0)
                        e0, s0 = e1, s1
                        continue
                    break                                             # superficie in stallo: la pendenza cambia segno
                self._dCm = k = (s1.Cm - s0.Cm) / (e1 - e0)
                e0, s0 = e1, s1
        a, b = -lim, lim
        sa, sb = f(a), f(b)
        if sa.Cm * sb.Cm > 0:
            return (sa, a) if abs(sa.Cm) < abs(sb.Cm) else (sb, b)
        for _ in range(12):
            c = a - sa.Cm * (b - a) / (sb.Cm - sa.Cm)
            c = min(max(c, a + 0.05 * (b - a)), b - 0.05 * (b - a))
            sc = f(c)
            if abs(sc.Cm) < 1e-3:
                break
            if sc.Cm * sa.Cm > 0:
                a, sa = c, sc
            else:
                b, sb = c, sc
        return sc, c

    def assetto_base(self, flap=0.0):
        """(alfa, elevatore) di planata alla massima efficienza con i flap a `flap` gradi; ricorda i valori già calcolati."""
        if not hasattr(self, "_basi"):
            self._basi = {}
            for g in {0.0, *self.fasi().values()}:
                self._basi[g] = self.planata(None, g)[:2]
        g = min(self._basi, key=lambda k: abs(k - flap))
        return self._basi[g]

    def stallo_equilibratore(self):
        """(incidenza, scarto di elevatore dalla planata) in gradi con cui un decimo dell'ala arriva allo stallo; ricorda il valore."""
        if not hasattr(self, "_stallo_eq"):
            self._stallo_eq = self._cerca_stallo(*self.assetto_base(0.0))
        return self._stallo_eq

    def _cerca_stallo(self, al, base, flap=0.0):
        n, e, prima = max(1, int(0.1 * self.ala.sum())), base, None
        for k in np.arange(np.ceil(al) + 1, 25.0):
            st, e = self.equilibrio(self.Vrif, float(k), flap, vicino=e)
            c = float(np.sort(st.carico[self.ala])[-n])
            if c >= 1:
                if prima and c > prima[1]:                            # tra un grado e l'altro
                    f = (1 - prima[1]) / (c - prima[1])
                    k, e = prima[0] + f * (k - prima[0]), prima[2] + f * (e - prima[2])
                break
            prima = k, c, e
        return float(k), abs(e - base)

    def incidenza_stallo(self, flap):
        """Incidenza di stallo [gradi] con i flap a `flap` gradi: si calcola a pochi angoli su una copia, che ha un suo stato, e si interpola."""
        if not hasattr(self, "_stalli"):
            b, x = copy.copy(self), np.array([-10.0, 0.0, 10.0, 20.0])
            self._stalli = x, np.array([self.stallo_equilibratore()[0] if not g else b._cerca_stallo(*b.planata(None, g)[:2], g)[0] for g in x])
        return float(np.interp(flap, *self._stalli))

    def fasi(self):
        """Flap [gradi] delle fasi di volo; senza coda servono i flap interni."""
        p = self.p
        if not (p.senza_coda or p.senza_alettoni or tratti_fasi(p)):  # niente che si muova: le fasi restano, ma sono uguali
            return dict(termica=0.0, crociera=0.0, veloce=0.0)
        return dict(crociera=0.0) if tratto_flap(p) is None and (p.senza_coda or p.senza_alettoni) else dict(termica=float(p.flap_termica), crociera=float(p.flap_crociera), veloce=float(p.flap_veloce))

    def planata(self, V=None, flap=0.0):
        """Assetto di volo livellato o in planata alla velocità V: (alfa, elevatore) in gradi."""
        V = V or self.Vrif
        W = self.massa * G0
        # Fino allo stallo la portanza è quasi una retta: con la secante bastano poche prove. L'intervallo resta come rete di sicurezza
        a, b, c, e, prima = -6.0, 16.0, 3.0, 0.0, None
        for _ in range(18):
            st, e = self.equilibrio(V, c, flap, vicino=e)
            m = st.L - W
            if abs(m) < 1e-4 * W or b - a < 1e-4:
                break
            a, b = (c, b) if m < 0 else (a, c)
            k = (m - prima[1]) / (c - prima[0]) if prima and c != prima[0] else 0.09 * 0.5 * self.rho * V * V * self.S
            prima = c, m
            c = c - m / k if k > 0 else (a + b) / 2
            if not a < c < b:
                c = (a + b) / 2
        return c, e, st


def _tab(prof, ncrit, g, cern):
    if isinstance(prof, ProfiloMisto):
        return (1 - prof.w) * _tab(prof.a, ncrit, g, cern) + prof.w * _tab(prof.b, ncrit, g, cern)
    return prof.tabella(ncrit=ncrit, flap=g, cerniera=cern)[0]


def dove_stalla(a, st):
    """Dove si trova l'aria staccata sull'ala, come quota della semiala: 0 radice, 1 punta. None se il flusso è attaccato."""
    peso = a.area[a.ala] * st.distacco[a.ala]
    y = abs(a.pos[a.ala, 1])
    y = (y - a.m.w.y0) / a.m.w.semi
    return float(np.clip((peso * y).sum() / peso.sum(), 0, 1)) if peso.sum() > 1e-9 else None


def apertura_distacco(st):
    """Punto della corda dove il flusso si stacca (1 = bordo d'uscita, 0 = bordo d'attacco), secondo Kirchhoff."""
    lin = 2 * np.pi * np.abs(st.alfa - st.zero)
    k = np.clip(np.abs(st.cl) / np.maximum(lin, 1e-6), 0.25, 1)
    return np.where(lin > 0.05, (2 * np.sqrt(k) - 1) ** 2, 1.0)

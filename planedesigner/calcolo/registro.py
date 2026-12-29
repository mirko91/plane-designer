"""Registrazione dei voli del simulatore, polare misurata in volo e percorso F3F cronometrato."""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from ..lingua import tr
from .prestazioni import G0

CAMPI = ("t", "V", "quota", "salita", "energia", "aria", "n", "incl", "flap", "freni", "gas", "traino", "terra", "fase")
DURATA, PASSO = 20 * 60, 0.05                                         # oltre venti minuti si smette di registrare; una riga ogni 50 ms
FINESTRA = 3.0                                                        # tratto di planata che dà un punto della polare [s]
FASI = ("termica", "crociera", "veloce")


class Registro:
    """Un volo, dal lancio alla fine. `nome` dice con quale versione si è volato."""

    def __init__(self, nome=""):
        self.nome, self.righe, self.tempo, self.tratti = nome, [], None, []      # tempo e tratti del percorso F3F, se finito

    def aggiungi(self, v):
        if v.t > DURATA:
            return
        V = float(np.linalg.norm(v.st.V))
        self.righe.append((v.t, V, float(v.pos[2] - v.aria.quota(v.pos[0], v.pos[1])), float(v.vel[2]), float(v.pos[2]) + V * V / (2 * G0), v.w_aria, float(v.acc[2]) / G0,
                           float(np.degrees(v.assetto()[0])), v.flap + float(np.degrees(v.snap)), v.freni, v.comandi["gas"], v.cavo is not None, v.a_terra, FASI.index(v.fase)))

    @property
    def durata(self):
        return self.righe[-1][0] if self.righe else 0.0

    def dati(self) -> NS:
        return NS(**dict(zip(CAMPI, np.array(self.righe, float).reshape(-1, len(CAMPI)).T)))


def _pendenza(t, y):
    t = t - t.mean()
    return float((t * (y - y.mean())).sum() / (t * t).sum())


def _tratti(d, finestra):
    """Finestre una dopo l'altra: (indici)."""
    t = d.t[0] if len(d.t) else 0.0
    while len(d.t) and t + finestra <= d.t[-1]:
        k = (d.t >= t) & (d.t < t + finestra)
        if k.sum() > 0.7 * finestra / PASSO:
            yield k
        t += finestra


def efficienza(d, finestra=FINESTRA) -> tuple:
    """(tempi, efficienza) rispetto all'aria, tratto per tratto: conta l'energia persa, tolta la salita dell'aria. NaN dove il modello non perde energia (motore, traino)."""
    T, E = [], []
    for k in _tratti(d, finestra):
        w = d.aria[k].mean() - _pendenza(d.t[k], d.energia[k])
        fermo = d.terra[k].any() or d.traino[k].any() or d.gas[k].max() > 0
        T.append(d.t[k].mean())
        E.append(min(d.V[k].mean() / w, 99.0) if w > 0.05 and not fermo else np.nan)
    return np.array(T), np.array(E)


def polare(d) -> list:
    """Punti [(velocità, caduta, fase)] dalle planate stabili: ali quasi livellate, velocità quasi costante, motore spento, freni chiusi, niente cavo.

    La caduta è rispetto all'aria: a differenza di un volo vero, qui si sa quanto saliva."""
    out = []
    for k in _tratti(d, FINESTRA):
        V = d.V[k]
        calmo = abs(d.incl[k]).max() < 15 and np.ptp(V) < 0.15 * V.mean() and abs(d.n[k].mean() - 1) < 0.12 and np.ptp(d.fase[k]) == 0
        pulito = d.gas[k].max() == 0 and d.freni[k].max() < 0.02 and not d.traino[k].any() and not d.terra[k].any() and d.t[k][0] > 1.0
        if calmo and pulito:
            w = d.aria[k].mean() - _pendenza(d.t[k], d.energia[k])
            if w > 0.05:
                out.append((float(V.mean()), float(w), FASI[int(d.fase[k][0])]))
    return out


def calcolata(r, massa) -> dict:
    """{fase: (velocità, caduta)} della scheda Prestazioni, riportate alla massa in volo [g]. Le fasi con gli stessi flap danno una curva sola."""
    k, out, visti = (massa / r.m.p.massa) ** 0.5, {}, set()
    for nome, f in r.fasi.items():
        if id(f) not in visti:
            visti.add(id(f))
            ok = f.margine > 0
            out[nome] = f.V[ok] * k, f.caduta[ok] * k
    return out


class Percorso:
    """F3F: dieci tratti di 100 m tra due basi lungo il ciglio, poste a y = ±50 m dal pilota.

    Il tempo parte entrando nel percorso da una delle due basi, o comunque 30 s dopo il lancio. Ogni tratto finisce quando si supera la base di fronte."""
    BASE, TRATTI, LANCIO, LIBERO = 50.0, 10, 30.0, 4.0                # [m], numero, [s] per entrare, [s] dopo il lancio in cui l'ingresso non conta

    def __init__(self):
        self.stato, self.inizio, self.verso, self.passaggi, self.t = "pronto", None, 0, [], 0.0

    @property
    def fatti(self):
        return len(self.passaggi)

    @property
    def tempo(self):
        """Secondi di gara, fermi al decimo passaggio."""
        if self.inizio is None:
            return 0.0
        return (self.passaggi[-1] if self.stato == "finito" else self.t) - self.inizio

    @property
    def tratti(self):
        return list(np.diff([self.inizio, *self.passaggi])) if self.passaggi else []

    def aggiorna(self, t, dt, y0, y1) -> bool:
        """Da y0 a y1 nel passo che finisce in t. True quando si supera una base che conta."""
        self.t = t
        if self.stato == "finito":
            return False
        if self.inizio is None and t >= self.LANCIO:
            self.inizio, self.stato = self.LANCIO, tr("in gara")
        quando = lambda b: t - dt + dt * (b - y0) / (y1 - y0)
        if not self.verso:                                            # non ancora entrato
            s = 1 if y0 < -self.BASE <= y1 else -1 if y0 > self.BASE >= y1 else 0
            if not s or t < self.LIBERO:
                return False
            self.verso = s
            if self.inizio is None:
                self.inizio, self.stato = quando(-s * self.BASE), tr("in gara")
            return True
        b = self.verso * self.BASE
        if (y0 - b) * self.verso < 0 <= (y1 - b) * self.verso:
            self.passaggi.append(quando(b))
            self.verso = -self.verso
            if self.fatti == self.TRATTI:
                self.stato = "finito"
            return True
        return False

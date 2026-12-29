"""Numeri di una versione del progetto, da mettere accanto a quelli delle altre."""
from __future__ import annotations

from ..lingua import tr
from .mobili import rollio_pieno
from .progetto import Progetto
from .prestazioni import Risultati
from .struttura import analizza_struttura

# chiave, nome, unità, decimali, verso migliore (1 più alto, -1 più basso, 0 dipende)
VOCI = [("LD", tr("Efficienza massima"), "", 1, 1), ("V_eff", tr("Velocità di massima efficienza"), "m/s", 1, 0), ("caduta", tr("Caduta minima"), "m/s", 2, -1), ("LD_veloce", tr("Efficienza al doppio dello stallo"), "", 1, 1),
        ("Vs", tr("Velocità di stallo"), "m/s", 1, -1), ("rollio", "Rollio", "°/s", 0, 1), ("massa", tr("Massa in volo"), "g", 0, 0), ("carico", tr("Carico alare"), "g/dm²", 1, 0), ("S", tr("Superficie alare"), "dm²", 1, 0),
        ("apertura", tr("Apertura"), "mm", 0, 0), ("AR", tr("Allungamento"), "", 1, 0), ("ms", tr("Margine statico"), "%", 1, 0), ("Cnb", tr("Stabilità direzionale Cnβ"), "/rad", 3, 1), ("B", tr("Spirale, parametro B"), "", 1, 1),
        ("n", tr("Carico retto dall'ala"), "g", 1, 1), ("Vlim", tr("Velocità massima sicura"), "m/s", 0, 1)]


def dati_versione(p: Progetto) -> dict:
    """Il progetto senza le altre versioni al suo interno."""
    d = p.a_dict()
    d["versioni"] = []
    return d


def numeri(r: Risultati) -> dict:
    import numpy as np
    m, p, w, e = r.m, r.m.p, r.m.w, r.extra
    a = analizza_struttura(r)
    f = r.inviluppo
    return dict(LD=r.LD_max, V_eff=r.V_eff, caduta=r.caduta_min, LD_veloce=float(np.interp(2 * r.Vs, f.V, np.nan_to_num(f.LD))), Vs=r.Vs, rollio=rollio_pieno(r), massa=p.massa, carico=e["carico"], S=100 * w.S,
                apertura=1000 * w.b, AR=w.AR, ms=100 * m.ms, Cnb=m.Cn_beta, B=e["B"], n=p.n_max * min(float(a.long.margine[a.long.k].min()), a.bai.margine), Vlim=min(a.Vlim, 999.0))

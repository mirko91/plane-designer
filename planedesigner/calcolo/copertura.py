"""Quanto rivestimento c'è sull'ala: tutta, oppure solo dal naso al longherone; altrove resta la pellicola."""
from types import SimpleNamespace as NS

import numpy as np

from .progetto import ZONE


def soletta(p):
    """Quanto stanno sotto la pelle le due solette (sopra, sotto) [mm]: il rivestimento le copre sempre."""
    return p.rivestimento, p.rivestimento


def copertura(p, y, fl):
    """Alle distanze y [mm]: parte della superficie rivestita (0-1) e `stato` della scatola chiusa che resiste a torsione: 2 tutta l'ala, 1 dal naso
    al longherone, che sta alla frazione di corda `fl`."""
    fl = np.broadcast_to(np.asarray(fl, float), np.shape(y))
    tutta = p.riv_zona == ZONE[0]
    return NS(quota=np.ones(len(fl)) if tutta else fl.copy(), stato=np.full(len(fl), 2 if tutta else 1))

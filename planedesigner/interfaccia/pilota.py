"""Il pilota accanto alla pista: un corpo modellato con volumi smussati, visto da ogni lato e illuminato dal sole della scena.

Le viste (normali, materiali e ombre nelle pieghe) sono già calcolate in `pilota.npz`; qui si colorano soltanto. Dopo una modifica al corpo si rifanno con
`python -m planedesigner.interfaccia.pilota`: meno di un minuto."""
from pathlib import Path

import numpy as np

ARCHIVIO = Path(__file__).with_name("pilota.npz")
LATI, SGUARDI = 24, (5.0, 25.0, 45.0)                                 # viste attorno al corpo; quanto guarda in alto [gradi]
ALTO, MEZZO, PASSO = 1.84, 0.50, 0.005                                # riquadro: altezza, mezza larghezza e lato di un punto [m]
PELLE, BERRETTO, GIACCA, CALZONI, SCARPE, RADIO, CINGHIA, OCCHIALI, CAPELLI, ZIP = range(1, 11)
COLORI = np.array([[0, 0, 0], [205, 156, 126], [176, 52, 42], [58, 84, 112], [122, 110, 90], [62, 54, 48], [46, 49, 54], [34, 36, 40], [22, 24, 28], [72, 52, 38], [36, 50, 66]], np.float32)


# ---------------------------------------------------------------- il corpo: distanza dalla superficie, in metri; x a destra, y avanti, z in alto
def _osso(P, a, b, ra, rb):
    a, b = np.array(a, np.float32), np.array(b, np.float32)
    d = b - a
    t = np.clip((P - a) @ d / (d @ d), 0, 1)
    return np.linalg.norm(P - a - t[:, None] * d, axis=1) - (ra + (rb - ra) * t)


def _uovo(P, c, r):
    Q, r = P - np.array(c, np.float32), np.array(r, np.float32)
    k = np.linalg.norm(Q / r, axis=1)
    return k * (k - 1) / np.maximum(np.linalg.norm(Q / (r * r), axis=1), 1e-6)


def _scatola(P, r, tondo):
    q = abs(P) - (np.array(r, np.float32) - tondo)
    return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - tondo


def _fondi(k, *D):
    """Unione con il raccordo largo k."""
    d = D[0]
    for e in D[1:]:
        h = np.clip(0.5 + 0.5 * (e - d) / k, 0, 1)
        d = e + (d - e) * h - k * h * (1 - h)
    return d


def _gira(P, perno, gradi):
    """P nel riferimento di una parte girata verso l'alto attorno all'asse x."""
    c, s = np.cos(np.radians(gradi)), np.sin(np.radians(gradi))
    Q = P - np.array(perno, np.float32)
    return np.stack([Q[:, 0], c * Q[:, 1] + s * Q[:, 2], c * Q[:, 2] - s * Q[:, 1]], 1).astype(np.float32) + np.array(perno, np.float32)


def corpo(P, sguardo):
    """(distanza, materiale) dei punti P (n, 3)."""
    x, y, z = P.T
    D = {}
    # Testa: gira con lo sguardo attorno alla nuca
    T = _gira(P, (0, 0.0, 1.53), sguardo - 5) + np.array([0, 0, 0.035], np.float32)
    tx, ty, tz = T.T
    D[PELLE] = _fondi(0.03, _uovo(T, (0, 0.012, 1.668), (0.073, 0.092, 0.100)), _uovo(T, (0, 0.045, 1.612), (0.054, 0.060, 0.050)), _osso(P, (0, -0.015, 1.42), (0, 0.004, 1.57), 0.060, 0.054))
    D[PELLE] = _fondi(0.012, D[PELLE], _osso(T, (0, 0.100, 1.668), (0, 0.116, 1.640), 0.009, 0.013), *(_uovo(T, (s * 0.076, 0.0, 1.652), (0.012, 0.020, 0.031)) for s in (-1, 1)))
    D[CAPELLI] = np.maximum(_uovo(T, (0, -0.004, 1.672), (0.079, 0.093, 0.098)), np.maximum(ty - 0.012 + 0.5 * (1.66 - tz), 1.605 - tz))
    calotta = np.maximum(_uovo(T, (0, 0.006, 1.690), (0.085, 0.103, 0.092)), 1.690 - tz)
    visiera = _uovo(T - np.array([0, 0, 1], np.float32)[None] * (-2.2 * tx * tx)[:, None], (0, 0.112, 1.694), (0.068, 0.085, 0.009))
    D[BERRETTO] = _fondi(0.008, calotta, visiera)
    D[OCCHIALI] = np.minimum(np.minimum(*(_uovo(T, (s * 0.033, 0.094, 1.667), (0.028, 0.014, 0.019)) for s in (-1, 1))), np.minimum(*(_osso(T, (s * 0.060, 0.088, 1.671), (s * 0.079, 0.0, 1.668), 0.004, 0.003) for s in (-1, 1))))
    # Mani sulla radio, inclinata verso chi pilota
    R = _gira(P, (0, 0.30, 1.085), 32)
    r = R - np.array([0, 0.30, 1.085], np.float32)
    leve = [_osso(r, (s * 0.045, 0.012, 0.02), (s * 0.045, 0.012, 0.05), 0.004, 0.005) for s in (-1, 1)]
    D[RADIO] = np.minimum(np.minimum(_scatola(r, (0.092, 0.078, 0.022), 0.014), _osso(r, (0, 0.075, 0.01), (0.0, 0.17, 0.045), 0.006, 0.005)), np.minimum(*leve))
    for s in (-1, 1):
        mano = _fondi(0.015, _uovo(r, (s * 0.098, -0.012, -0.004), (0.022, 0.044, 0.034)), _osso(r, (s * 0.096, -0.030, 0.014), (s * 0.052, 0.004, 0.050), 0.013, 0.009), _osso(r, (s * 0.100, 0.02, -0.012), (s * 0.06, 0.035, -0.032), 0.013, 0.010))
        D[PELLE] = np.minimum(D[PELLE], mano)
    D[CINGHIA] = np.minimum(*(_fondi(0.01, _osso(P, (s * 0.03, 0.29, 1.12), (s * 0.075, 0.150, 1.36), 0.006, 0.006), _osso(P, (s * 0.075, 0.150, 1.36), (s * 0.068, 0.03, 1.497), 0.007, 0.008)) for s in (-1, 1)))
    # Giacca: busto, spalle e maniche, con qualche piega
    pieghe = 0.0035 * np.sin(38 * z + 9 * x + 5 * np.sin(11 * y)) * np.clip((1.32 - z) * 5, 0, 1) + 0.002 * np.sin(61 * z - 24 * x + 17 * y)
    busto = _fondi(0.07, _uovo(P, (0, -0.012, 1.285), (0.176, 0.118, 0.215)), _uovo(P, (0, 0.0, 1.08), (0.162, 0.118, 0.19)), *(_osso(P, (0, -0.012, 1.445), (s * 0.150, -0.015, 1.392), 0.062, 0.058) for s in (-1, 1)))
    orlo = np.maximum(_uovo(P, (0, -0.002, 0.985), (0.166, 0.124, 0.22)), abs(z - 0.965) - 0.065)
    collo = np.maximum(abs(np.hypot(x, (y + 0.004)) - 0.066) - 0.008, abs(z - 1.485 + 0.25 * y) - 0.03)
    braccia = [_fondi(0.012, _osso(P, (s * 0.176, -0.015, 1.385), (s * 0.243, -0.05 - 0.01 * s, 1.130), 0.055, 0.044), _osso(P, (s * 0.243, -0.05 - 0.01 * s, 1.130), (s * 0.130, 0.225, 1.068), 0.043, 0.034)) for s in (-1, 1)]
    D[GIACCA] = _fondi(0.012, _fondi(0.045, _fondi(0.03, busto, orlo), *braccia), collo) + pieghe
    # Gambe: il peso è sulla sinistra, la destra è un po' avanti e di lato
    def gamba(anca, ginocchio, caviglia):
        return _fondi(0.006, _osso(P, anca, ginocchio, 0.086, 0.063), _osso(P, ginocchio, caviglia, 0.063, 0.053))
    grinze = 0.0035 * np.sin(46 * z + 13 * y) * np.clip(1 - abs(z - 0.48) * 6, 0, 1) + 0.005 * np.sin(70 * z + 9 * x) * np.clip(1 - abs(z - 0.13) * 9, 0, 1)
    D[CALZONI] = _fondi(0.05, _uovo(P, (0, -0.012, 0.93), (0.158, 0.115, 0.13)), gamba((-0.080, -0.005, 0.90), (-0.095, 0.012, 0.50), (-0.100, -0.022, 0.095)), gamba((0.082, -0.005, 0.90), (0.128, 0.060, 0.50), (0.162, 0.045, 0.095))) + grinze
    scarpa = lambda a, b: np.maximum(_fondi(0.03, _osso(P, (*a, 0.052), (*b, 0.036), 0.047, 0.040), _osso(P, (*a, 0.06), (*a, 0.12), 0.043, 0.040)), -z)
    D[SCARPE] = np.minimum(scarpa((-0.102, -0.045), (-0.125, 0.125)), scarpa((0.165, 0.022), (0.225, 0.185)))
    chi = np.array(list(D))
    tutte = np.stack(list(D.values()))
    k = tutte.argmin(0)
    m = chi[k]
    m[(m == GIACCA) & (abs(x) < 0.006) & (y > 0.05) & (z < 1.47)] = ZIP
    return tutte.min(0), m.astype(np.uint8)


def _vista(lato, sguardo):
    """(normale a destra, normale in alto, luce nelle pieghe, materiale) di ogni punto, guardando dall'angolo `lato` in senso antiorario dal davanti."""
    a = 2 * np.pi * lato / LATI
    d = np.array([-np.sin(a), np.cos(a), 0], np.float32)              # verso chi guarda
    dx = np.array([-d[1], d[0], 0], np.float32)
    nx, nz = round(2 * MEZZO / PASSO), round(ALTO / PASSO)
    X, Z = np.meshgrid((np.arange(nx) + 0.5) * PASSO - MEZZO, ALTO - (np.arange(nz) + 0.5) * PASSO)
    P = (X.reshape(-1, 1) * dx + Z.reshape(-1, 1) * np.array([0, 0, 1]) + 0.6 * d).astype(np.float32)
    vivi, preso = np.arange(len(P)), np.zeros(len(P), bool)
    for _ in range(110):
        s, _m = corpo(P[vivi], sguardo)
        P[vivi] -= 0.75 * s[:, None] * d
        fatto = s < 0.0006
        preso[vivi[fatto]] = True
        vivi = vivi[~fatto & (P[vivi] @ d > -0.6)]
        if not len(vivi):
            break
    out = np.zeros((len(P), 4), np.uint8)
    Q = P[preso]
    e = 0.0012
    N = np.stack([corpo(Q + e * v, sguardo)[0] - corpo(Q - e * v, sguardo)[0] for v in np.eye(3, dtype=np.float32)], 1)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    luce = np.ones(len(Q))
    for h, peso in ((0.012, 0.35), (0.035, 0.35), (0.09, 0.3)):       # quanto spazio libero c'è davanti alla superficie
        luce -= peso * np.clip(1 - corpo(Q + h * N, sguardo)[0] / h, 0, 1)
    q8 = lambda v: np.round(np.round(np.clip(v, 0, 1) * 63) / 63 * 255).astype(np.uint8)              # 64 livelli: occupano molto meno
    out[preso] = np.stack([q8((N @ dx + 1) / 2), q8((N[:, 2] + 1) / 2), q8(luce), corpo(Q, sguardo)[1]], 1)
    return out.reshape(nz, nx, 4)


def costruisci(dove=ARCHIVIO):
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(4) as s:
        V = list(s.map(_vista, *zip(*[(i, g) for g in SGUARDI for i in range(LATI)])))
    V = np.array(V).reshape(len(SGUARDI), LATI, *V[0].shape)
    np.savez_compressed(dove, viste=np.moveaxis(V, -1, 0))            # un canale per volta: si comprime meglio


# ---------------------------------------------------------------- uso
_viste = None


def viste():
    """(sguardo, lato, z, x, canale), lette una volta sola."""
    global _viste
    if _viste is None:
        with np.load(ARCHIVIO) as f:
            _viste = np.moveaxis(f["viste"], 0, -1)
    return _viste


def scegli(guarda, verso):
    """Vista da usare: `guarda` = (direzione, altezza) dello sguardo e `verso` = direzione da cui lo si osserva, in radianti."""
    lato = round((verso - guarda[0]) / (2 * np.pi) * LATI) % LATI
    return int(abs(np.array(SGUARDI) - np.degrees(guarda[1])).argmin()), lato


def colora(sguardo, lato, sole, luce_sole, luce_cielo, luce_prato):
    """Immagine RGBA (non premoltiplicata) con il sole in assi di chi guarda: destra, alto, verso di lui."""
    V = viste()[sguardo, lato]
    q = V[..., 3] > 0
    v = V[q].astype(np.float32)
    nx, nz, piega = v[:, 0] / 127.5 - 1, v[:, 1] / 127.5 - 1, v[:, 2] / 255
    ny = np.sqrt(np.clip(1 - nx * nx - nz * nz, 0, 1))
    diretta = np.clip(nx * sole[0] + nz * sole[1] + ny * sole[2], 0, 1) * np.clip(1.5 * piega - 0.3, 0, 1)
    su = (0.5 + 0.5 * nz)[:, None]
    luce = 0.78 * diretta[:, None] * luce_sole + 0.60 * piega[:, None] * (su * luce_cielo + (1 - su) * 0.55 * luce_prato)
    m = V[q][:, 3]
    C = COLORI[m] * luce
    lucido = np.isin(m, (OCCHIALI, RADIO)) * np.clip(nx * sole[0] + nz * (sole[1] + 0.2) + ny * (sole[2] + 0.6), 0, 1.25) ** 24
    out = np.zeros((*q.shape, 4), np.uint8)
    out[q] = np.column_stack([np.clip(C + 0.6 * lucido[:, None], 0, 255), np.full(len(C), 255)])
    return out


if __name__ == "__main__":
    costruisci()

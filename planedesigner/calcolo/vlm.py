"""Reticolo di vortici (VLM) lineare a ferro di cavallo, stesso approccio di XFLR5.

Assi: x verso la coda, y verso l'ala destra, z in alto. Velocità e densità unitarie.
La soluzione è una combinazione di casi base (calettamenti, incidenza, comandi, rotazioni):
si risolve il sistema una volta sola e ogni assetto diventa una somma.
"""
from __future__ import annotations

import numpy as np
from scipy.linalg import lu_factor, lu_solve

CASI = ["forma", "alfa", "coda", "equilibratore", "beta", "rollio", "alettoni", "direzionale"]


class Reticolo:
    def __init__(self):
        self.p = {k: [] for k in ("A", "B", "C", "n", "pend", "sup", "striscia", "xa", "xb")}
        self.s = {k: [] for k in ("A", "B", "corda", "sup", "ds", "eta", "xc4", "ym", "zm")}
        self.comandi = {}
        self.n_sup = 0

    def aggiungi(self, x_ba, y, z, corda, pend_fn, nc=5):
        """Superficie definita ai bordi delle strisce (ordinati da sinistra a destra / dal basso in alto).

        pend_fn(k, x0, x1) -> pendenza media dz/dx della linea media nella striscia k.
        Restituisce gli indici delle strisce create.
        """
        sup, ids = self.n_sup, []
        self.n_sup += 1
        xf = np.linspace(0, 1, nc + 1)
        for k in range(len(y) - 1):
            L, R = np.array([x_ba[k], y[k], z[k]]), np.array([x_ba[k + 1], y[k + 1], z[k + 1]])
            cl, cr = corda[k], corda[k + 1]
            t = (R - L) * [0, 1, 1]
            ds = np.hypot(*t[1:])
            normale = np.array([0, -t[2], t[1]]) / ds
            ns = len(self.s["corda"])
            ids.append(ns)
            m = (L + R) / 2
            c = (cl + cr) / 2
            for key, v in dict(A=L, B=R, corda=c, sup=sup, ds=ds, xc4=m[0] + c / 4, ym=m[1], zm=m[2], eta=0).items():
                self.s[key].append(v)
            for a, b in zip(xf, xf[1:]):
                xv, xk = a + (b - a) / 4, a + 3 * (b - a) / 4
                self.p["A"].append(L + [cl * xv, 0, 0])
                self.p["B"].append(R + [cr * xv, 0, 0])
                self.p["C"].append(m + [c * xk, 0, 0])
                self.p["n"].append(normale)
                self.p["pend"].append(pend_fn(k, a, b))
                self.p["sup"].append(sup)
                self.p["striscia"].append(ns)
                self.p["xa"].append(a)
                self.p["xb"].append(b)
        return np.array(ids)

    def comando(self, nome, strisce, cerniera, segno=1.0):
        """Deflessione unitaria (1 rad, bordo d'uscita verso -normale) dietro la cerniera (frazione di corda, una per tutte o una per striscia)."""
        self.comandi.setdefault(nome, []).append((np.asarray(strisce), np.broadcast_to(cerniera, len(strisce)), np.broadcast_to(segno, len(strisce))))

    def risolvi(self, S, c, b, x_rif, z_rif=0.0):
        P = {k: np.array(v) for k, v in self.p.items()}
        self.S, self.c, self.b = S, c, b
        A, B, C, n = P["A"], P["B"], P["C"], P["n"]
        N = len(C)
        larg = np.array(self.s["ds"])[P["striscia"]]
        # Raggio del nucleo solo tra superfici diverse: evita picchi quando la scia dell'ala sfiora la coda
        rc2 = np.where(P["sup"][:, None] != P["sup"][None, :], (0.6 * larg[None, :]) ** 2, 1e-12)
        ra, rb = C[:, None] - A[None], C[:, None] - B[None]
        na, nb = np.linalg.norm(ra, axis=2), np.linalg.norm(rb, axis=2)
        cr = np.cross(ra, rb)
        dl = np.linalg.norm(B - A, axis=1)[None]
        cr2 = (cr**2).sum(2)
        f = ((ra - rb) * (ra / na[..., None] - rb / nb[..., None])).sum(2) / (cr2 + rc2 * dl**2)
        v = cr * f[..., None]
        for r, nr, sg in ((ra, na, -1.0), (rb, nb, 1.0)):
            h2 = r[..., 1] ** 2 + r[..., 2] ** 2 + rc2
            g = sg * (1 + r[..., 0] / nr) / h2
            v[..., 1] -= g * r[..., 2]
            v[..., 2] += g * r[..., 1]
        aic = np.einsum("ijk,ik->ij", v, n) / (4 * np.pi)

        rhs = np.zeros((N, len(CASI)))
        rhs[:, 0] = P["pend"]
        rhs[:, 1] = -n[:, 2]
        rhs[:, 4] = n[:, 1]
        rhs[:, 5] = -(-C[:, 2] * n[:, 1] + C[:, 1] * n[:, 2])          # p = 1 rad/s con V = 1
        for nome, voci in self.comandi.items():
            j = CASI.index(nome)
            for strisce, cern, segno in voci:
                sg, dove = np.zeros(len(self.s["corda"])), np.ones(len(self.s["corda"]))
                sg[strisce], dove[strisce] = segno, cern
                quota = np.clip((P["xb"] - dove[P["striscia"]]) / (P["xb"] - P["xa"]), 0, 1)
                rhs[:, j] -= quota * sg[P["striscia"]]
        self._lu = lu_factor(aic)
        G = lu_solve(self._lu, rhs)
        self.G = G
        # Forze (Kutta-Joukowski con V = x): F = G * (x × dl)
        d = B - A
        m = (A + B) / 2 - [x_rif, 0, z_rif]
        k = 2.0 / S
        Fy, Fz = -d[:, 2:3] * G * k, d[:, 1:2] * G * k
        self.CL = Fz.sum(0)
        self.CY = Fy.sum(0)
        self.Cm = -(m[:, :1] * Fz).sum(0) / c
        self.Cl = -(m[:, 1:2] * Fz - m[:, 2:3] * Fy).sum(0) / b
        self.Cn = -(m[:, :1] * Fy).sum(0) / b
        ns = len(self.s["corda"])
        self.gs = np.zeros((ns, len(CASI)))
        np.add.at(self.gs, P["striscia"], G)
        self.CLs = np.zeros((self.n_sup, len(CASI)))
        np.add.at(self.CLs, P["sup"], Fz)
        self.CmS = np.zeros((self.n_sup, len(CASI)))
        np.add.at(self.CmS, P["sup"], -m[:, :1] * Fz / c)
        self._P, self._kz, self._mx = P, d[:, 1] * k, m[:, 0]
        # Piano di Trefftz: CDi = g' D g
        s = {k: np.array(v) for k, v in self.s.items()}
        self.strisce = s
        t = (s["B"] - s["A"])[:, 1:]
        ds = np.hypot(t[:, 0], t[:, 1])
        nt = np.stack([-t[:, 1], t[:, 0]], 1) / ds[:, None]
        pm = (s["A"] + s["B"])[:, 1:] / 2
        rc = np.where(s["sup"][:, None] != s["sup"][None], (0.6 * ds[None]) ** 2, 1e-12)
        w = np.zeros((ns, ns))
        for E, sg in ((s["A"][:, 1:], -1.0), (s["B"][:, 1:], 1.0)):
            r = pm[:, None] - E[None]
            h2 = (r**2).sum(2) + rc
            w += sg * (-r[..., 1] * nt[:, None, 0] + r[..., 0] * nt[:, None, 1]) / h2
        w /= 2 * np.pi
        D = -(ds[:, None] * w) / S
        self.D = (D + D.T) / 2
        self.Dq = self.gs.T @ self.D @ self.gs       # forma quadratica sui casi base
        self.cl_str = 2 * self.gs / s["corda"][:, None]
        return self

    def caso_extra(self, strisce, cerniera, parte=1.0):
        """Deflessione simmetrica unitaria (1 rad) dietro la cerniera: circolazione per striscia, CL, Cm.

        parte: quanta larghezza di ogni striscia si muove, da 0 a 1.
        """
        P = self._P
        mobile = np.zeros(len(self.strisce["corda"]))
        mobile[strisce] = parte
        dove = np.ones(len(mobile))
        dove[strisce] = cerniera
        quota = np.clip((P["xb"] - dove[P["striscia"]]) / (P["xb"] - P["xa"]), 0, 1) * mobile[P["striscia"]]
        g = lu_solve(self._lu, -quota)
        gs = np.zeros(len(self.strisce["corda"]))
        np.add.at(gs, P["striscia"], g)
        Fz = self._kz * g
        return gs, Fz.sum(), -(self._mx * Fz).sum() / self.c

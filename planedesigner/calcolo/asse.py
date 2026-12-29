"""Linea del longherone: una sola da un'estremità all'altra, perpendicolare alla mezzeria, con la baionetta sullo stesso asse.

Se alla posizione scelta uscirebbe dal profilo, si sposta alla più vicina che la contiene; nelle punte molto curve può finire un po' prima. Solo con ali a
freccia vera, dove uscirebbe dall'ala molto prima della punta, è inclinata in ogni semiala, il meno possibile.
"""
import numpy as np

MINIMA, MASSIMA = 0.15, 0.55                                          # frazioni di corda tra cui il longherone ha altezza sufficiente
COPERTA = 0.85                                                        # parte di semiala che deve percorrere: oltre, il momento flettente è quasi nullo


class Asse:
    """`x0` alla radice e `pendenza`: x [mm dal bordo d'attacco di radice] = x0 + pendenza * y. `fine` = dove finisce [mm dalla radice della semiala].

    `pos`: posizione alla radice, in frazione di corda; `spostato` se non è quella scelta. `dritto`: una linea sola per tutta l'ala.
    """

    def __init__(self, r):
        p = r.m.p
        Y, C, B = (np.array([getattr(s, k) for s in p.sezioni], float) for k in ("y", "corda", "x_ba"))
        scelta = p.long_pos / 100
        y = np.unique(np.concatenate([Y, np.linspace(0, Y[-1], 241)]))
        c, b = np.interp(y, Y, C), np.interp(y, Y, B)
        # Oltre questa corda l'ala a curva si chiude con un terminale pieno
        k = c >= max(45.0, 0.25 * c[0]) if r.p0.pianta == "Curva" else c > 0
        k[0] = True
        y, c, b = y[k], c[k], b[k]
        hi = np.minimum(MASSIMA, r.m.cerniere.frazione(y / 1000) - 0.08)

        def arriva(q, lo, hi):
            """Fin dove [mm] una perpendicolare che parte da q resta nella parte alta del profilo."""
            f = (b[0] + q * c[0] - b) / c
            male = np.where((f < lo - 1e-9) | (f > hi + 1e-9))[0]
            return float(y[-1] if not len(male) else y[max(male[0] - 1, 0)])
        self.pos, self.fine, self.pendenza = scelta, arriva(scelta, min(MINIMA, scelta), np.maximum(hi, scelta)), 0.0
        self.dritto = self.fine >= y[-1] - 1e-6
        if not self.dritto:
            prove = [(q / 100, arriva(q / 100, MINIMA, hi)) for q in range(int(np.ceil(100 * MINIMA)), int(100 * hi.max()) + 1)]
            for basta in (y[-1] - 1e-6, COPERTA * Y[-1]):
                buone = [(abs(q - scelta), q, f) for q, f in prove if f >= basta]
                if buone:
                    _, self.pos, self.fine = min(buone)
                    self.dritto = True
                    break
        self.spostato = abs(self.pos - scelta) > 1e-6
        self.x0, self.intero = float(b[0] + self.pos * c[0]), self.fine >= y[-1] - 1e-6
        if self.dritto:
            return
        self.pos, self.spostato, self.fine, self.intero = scelta, False, float(y[-1]), True
        self.x0 = float(b[0] + scelta * c[0])
        lo, hi = min(MINIMA, scelta), np.maximum(hi, scelta)[1:]
        y, c, b = y[1:], c[1:], b[1:]
        t = float(np.sum(c**2 * y * (b + scelta * c - self.x0)) / np.sum(c**2 * y**2))
        t0, t1 = float(((b + lo * c - self.x0) / y).max()), float(((b + hi * c - self.x0) / y).min())
        self.pendenza = float(np.clip(t, t0, t1)) if t0 <= t1 else (t0 + t1) / 2

    @property
    def freccia(self):
        """Angolo in pianta di ogni semiala [gradi]: 0 = una linea sola da un'estremità all'altra."""
        return float(np.degrees(np.arctan(self.pendenza)))

    def x(self, y):
        return self.x0 + self.pendenza * np.asarray(y, float)

    def frazione(self, y, corda, x_ba):
        """Posizione nella sezione, in frazione della corda. Oltre `fine` resta dentro il profilo, ma lì il longherone non c'è più."""
        f = (self.x(y) - x_ba) / corda
        return np.where(np.asarray(y) > self.fine + 1e-6, np.clip(f, 0.05, 0.6), f)[()]

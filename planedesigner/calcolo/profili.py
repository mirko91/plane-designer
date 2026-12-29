"""Profili alari: libreria, importazione, flap e polari 2D con NeuralFoil."""
from __future__ import annotations

import importlib
import importlib.util
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..lingua import tr


class _Pigra:
    """Libreria caricata al primo uso: AeroSandbox si porta dietro pandas e matplotlib, e la finestra può comparire prima."""

    def __init__(self, nome):
        self._nome = nome

    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return getattr(importlib.import_module(self._nome), k)


asb, nf = _Pigra("aerosandbox"), _Pigra("neuralfoil")
CARTELLA_DB = Path(importlib.util.find_spec("aerosandbox").origin).parent / "geometry" / "airfoil" / "airfoil_database"
MODELLO = "large"

# Griglie della tabella polare usata dal calcolo 3D
ALFA = np.arange(-12.0, 17.01, 0.5)
RE = np.geomspace(1.5e4, 3.0e6, 16)
CL = np.arange(-1.6, 2.401, 0.02)


def _pulito(af):
    """Riporta x in [0, 1]: la ripannellizzazione può uscire di qualche milionesimo."""
    c = np.array(af.coordinates)
    c[:, 0] = np.clip(c[:, 0], 0, 1)
    return asb.Airfoil(af.name, c)


class Profilo:
    """Profilo normalizzato (corda 1, bordo d'attacco in 0,0) + parametri di Kulfan."""

    def __init__(self, nome: str, coordinate):
        c = np.asarray(coordinate, float)
        if c.ndim != 2 or c.shape[1] != 2 or len(c) < 10 or not np.isfinite(c).all():
            raise ValueError(tr("Coordinate del profilo non valide (servono almeno 10 punti x y)."))
        af = _pulito(asb.Airfoil(nome, c).normalize().repanel(90))
        self.nome = nome
        self.coordinate = np.asarray(af.coordinates)
        k = af.to_kulfan_airfoil(n_weights_per_side=8, normalize_coordinates=False)
        self.kulfan = k.kulfan_parameters
        x = np.linspace(0, 1, 201)
        self.spessore = float(np.max(af.local_thickness(x)))
        self.x_spessore = float(x[np.argmax(af.local_thickness(x))])
        self._xc = x
        self._zc = np.asarray(af.local_camber(x), float)
        self._zc = self._zc - self._zc[0] * (1 - x) - self._zc[-1] * x
        self.curvatura = float(self._zc[np.argmax(np.abs(self._zc))])
        self._tab: dict = {}

    def linea_media(self, x, flap_gradi=0.0, cerniera=0.75):
        """Ordinata della linea media, con eventuale flap abbassato (gradi positivi = giù)."""
        z = np.interp(x, self._xc, self._zc)
        return z - np.tan(np.radians(flap_gradi)) * np.maximum(np.asarray(x) - cerniera, 0)

    def coordinate_flap(self, gradi, cerniera):
        """Contorno con flap mosso; la piega è raccordata su +-4% di corda."""
        c = self.coordinate.copy()
        if gradi:
            w, x = 0.04, c[:, 0]
            s = np.clip((x - (cerniera - w)) / (2 * w), 0, 1)
            braccio = np.where(x > cerniera + w, x - cerniera, s**2 * w)
            c[:, 1] -= np.tan(np.radians(gradi)) * braccio
        return c

    def polare(self, alfa, Re, ncrit=9.0, flap=0.0, cerniera=0.75):
        """cl, cd, cm (al 25%), transizioni e confidenza. alfa e Re compatibili tra loro."""
        alfa, Re = np.broadcast_arrays(np.atleast_1d(np.asarray(alfa, float)), np.asarray(Re, float))
        k, rot, cs = self.kulfan, 0.0, 1.0
        if flap:
            n = asb.Airfoil("f", self.coordinate_flap(flap, cerniera)).normalize(return_dict=True)
            k = _pulito(n["airfoil"]).to_kulfan_airfoil(n_weights_per_side=8, normalize_coordinates=False).kulfan_parameters
            rot, cs = float(n["rotation_angle"]), float(n["scale_factor"])
        r = nf.get_aero_from_kulfan_parameters(
            k, alpha=alfa.ravel() + rot, Re=Re.ravel() / cs, n_crit=ncrit, model_size=MODELLO)
        g = lambda n: np.asarray(r[n]).reshape(alfa.shape)
        return dict(alfa=alfa, cl=g("CL"), cd=g("CD"), cm=g("CM"), xtr_sup=g("Top_Xtr"),
                    xtr_inf=g("Bot_Xtr"), confidenza=g("analysis_confidence"))

    def polare_estesa(self, alfa, Re, ncrit=9.0):
        """Polare fino a +-180 gradi (modello post-stallo di AeroSandbox)."""
        r = asb.Airfoil(self.nome, self.coordinate).get_aero_from_neuralfoil(
            alpha=np.asarray(alfa, float), Re=Re, n_crit=ncrit, model_size=MODELLO)
        return dict(alfa=np.asarray(alfa), cl=np.asarray(r["CL"]), cd=np.asarray(r["CD"]), cm=np.asarray(r["CM"]))

    def tabella(self, ncrit=9.0, flap=0.0, cerniera=0.75):
        """Tabella cd(Re, cl) + clmax(Re), clmin(Re): serve al calcolo dell'ala."""
        chiave = (round(ncrit, 2), round(flap, 2), round(cerniera, 3) if flap else 0)
        if chiave not in self._tab:
            A, R = np.meshgrid(ALFA, RE)
            p = self.polare(A, R, ncrit, flap, cerniera)
            cd_t, clmax, clmin = np.empty((len(RE), len(CL))), np.empty(len(RE)), np.empty(len(RE))
            i0 = int(np.argmin(abs(ALFA)))
            for i in range(len(RE)):
                cl, cd = p["cl"][i], p["cd"][i]
                hi = i0 + 4
                while hi + 1 < len(cl) and cl[hi + 1] > cl[hi]:
                    hi += 1
                lo = i0 - 4
                while lo > 0 and cl[lo - 1] < cl[lo]:
                    lo -= 1
                clr = np.maximum.accumulate(cl[lo:hi + 1]) + np.arange(hi - lo + 1) * 1e-9
                clmax[i], clmin[i] = clr[-1], clr[0]
                base = np.interp(CL, clr, cd[lo:hi + 1])
                fuori = np.maximum(CL - clr[-1], 0) + np.maximum(clr[0] - CL, 0)
                cd_t[i] = base + 0.15 * fuori + 0.6 * fuori**2  # oltre lo stallo: penalità ripida
            self._tab[chiave] = (cd_t, clmax, clmin)
        return self._tab[chiave]

    def cd_da_cl(self, cl, Re, **kw):
        """cd per interpolazione bilineare in (log Re, cl)."""
        t, _, _ = self.tabella(**kw)
        u = np.clip(np.log(np.asarray(Re) / RE[0]) / np.log(RE[1] / RE[0]), 0, len(RE) - 1.001)
        v = np.clip((np.asarray(cl) - CL[0]) / (CL[1] - CL[0]), 0, len(CL) - 1.001)
        i, j = u.astype(int), v.astype(int)
        a, b = u - i, v - j
        return ((1 - a) * ((1 - b) * t[i, j] + b * t[i, j + 1]) + a * ((1 - b) * t[i + 1, j] + b * t[i + 1, j + 1]))

    def cl_limiti(self, Re, **kw):
        _, mx, mn = self.tabella(**kw)
        l = np.log(np.asarray(Re))
        return np.interp(l, np.log(RE), mn), np.interp(l, np.log(RE), mx)


class ProfiloMisto:
    """Miscela di due profili per le sezioni intermedie: (1 - w) A + w B.

    Resistenze e limiti di portanza sono interpolati dalle tabelle dei due profili d'origine; il resto viene dal
    contorno miscelato, calcolato solo se serve.
    """

    def __init__(self, a: Profilo, b: Profilo, w: float):
        self.a, self.b, self.w = a, b, w
        self.nome = f"{a.nome}-{b.nome} {100 * w:.0f}"
        self._profilo = None

    @property
    def vero(self) -> Profilo:
        if self._profilo is None:
            t = (1 - np.cos(np.linspace(0, np.pi, 91))) / 2
            lati = []
            for q in (self.a, self.b):
                c = q.coordinate
                i = int(np.argmin(c[:, 0]))
                lati.append((np.interp(t, c[:i + 1][::-1, 0], c[:i + 1][::-1, 1]), np.interp(t, c[i:, 0], c[i:, 1])))
            su, giu = ((1 - self.w) * lati[0][k] + self.w * lati[1][k] for k in (0, 1))
            self._profilo = Profilo(self.nome, np.concatenate([np.stack([t, su], 1)[::-1], np.stack([t, giu], 1)[1:]]))
        return self._profilo

    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return getattr(self.vero, k)

    def linea_media(self, x, flap_gradi=0.0, cerniera=0.75):
        return (1 - self.w) * self.a.linea_media(x, flap_gradi, cerniera) + self.w * self.b.linea_media(x, flap_gradi, cerniera)

    def cd_da_cl(self, cl, Re, **k):
        return (1 - self.w) * self.a.cd_da_cl(cl, Re, **k) + self.w * self.b.cd_da_cl(cl, Re, **k)

    def cl_limiti(self, Re, **k):
        A, B = self.a.cl_limiti(Re, **k), self.b.cl_limiti(Re, **k)
        return tuple((1 - self.w) * x + self.w * y for x, y in zip(A, B))


_misti: dict = {}
_bordati: dict = {}
BORDI = (0.001, 0.0025, 0.005, 0.01, 0.02, 0.04, 0.08)              # spessori del bordo d'uscita [corda] con polari calcolate


def _contorno_bordo(c, te):
    """Contorno con il bordo d'uscita spesso te [corda], raccordato in dietro come in XFOIL: il naso non cambia, la linea media resta."""
    c = np.array(c)
    i = int(np.argmin(c[:, 0]))
    manca = te - (c[0, 1] - c[-1, 1])
    for lato, segno, x1 in ((slice(0, i + 1), 0.5, c[0, 0]), (slice(i + 1, None), -0.5, c[-1, 0])):
        x = c[lato, 0] / x1
        c[lato, 1] += segno * manca * x * np.exp(x - 1)
    return c


class ProfiloBordo(ProfiloMisto):
    """Profilo con un altro spessore del bordo d'uscita (`con_bordo`).

    Contorno esatto; resistenze e limiti di portanza sono interpolati tra gli spessori di `BORDI`, così un'ala a corda
    variabile, che ha uno spessore relativo diverso in ogni sezione, non richiede una tabella per sezione.
    """

    def __init__(self, base, te, a, b, w):
        super().__init__(a, b, w)
        self.base, self.te, self.nome = base, te, base.nome

    @property
    def vero(self) -> Profilo:
        if self._profilo is None:
            c = _contorno_bordo(self.base.coordinate, self.te)
            self._profilo = Profilo(self.nome, c)
            self._profilo.coordinate = c                             # senza ripannellare: lo spessore resta quello chiesto
        return self._profilo

    def linea_media(self, x, flap_gradi=0.0, cerniera=0.75):
        return self.base.linea_media(x, flap_gradi, cerniera)         # si ispessisce in parti uguali sopra e sotto


def _con_nodo(q: Profilo, te) -> Profilo:
    k = ("bordo", te)
    if k not in q._tab:
        q._tab[k] = Profilo(q.nome, _contorno_bordo(q.coordinate, te))
    return q._tab[k]


def bordo_relativo(q, bordo, corda) -> float:
    """Spessore del bordo d'uscita in frazione di corda, da mm. Dove la corda è minuscola non supera il 90% dello spessore del profilo."""
    return min(bordo / corda, 0.9 * q.spessore)


def con_bordo(q, bordo, corda):
    """Profilo con il bordo d'uscita spesso `bordo` su una corda `corda` (stessa unità). bordo = 0: il profilo com'è."""
    if bordo <= 0:
        return q
    te = bordo_relativo(q, bordo, corda)
    if (k := (id(q), te)) in _bordati:
        return _bordati[k]

    def nodi(v):
        if isinstance(v, ProfiloMisto):
            return ProfiloMisto(nodi(v.a), nodi(v.b), v.w)
        i = int(np.clip(np.searchsorted(BORDI, te) - 1, 0, len(BORDI) - 2))
        w = float(np.clip((te - BORDI[i]) / (BORDI[i + 1] - BORDI[i]), 0, 1))
        return ProfiloMisto(_con_nodo(v, BORDI[i]), _con_nodo(v, BORDI[i + 1]), w)
    n = nodi(q)
    if len(_bordati) > 600:
        _bordati.clear()
    _bordati[k] = ProfiloBordo(q, te, n.a, n.b, n.w)                 # tiene in vita q: il suo id resta suo
    return _bordati[k]


# ---------------------------------------------------------------- libreria
# Profili calcolati, non presenti come file: NACA a 5 cifre (con terza cifra 1 = autostabili) e lastre piane per piani di coda
GENERATI = [f"naca{a}{s:02d}" for a in ("230", "231", "240", "241", "250", "251") for s in (8, 9, 10, 12, 15)] + [f"naca{a}{s:02d}" for a in ("00", "14", "24", "34", "44") for s in (6, 8, 9, 10, 12, 15, 18)] + [f"lastra{s}" for s in (2, 3, 4, 5, 6, 8)]


@lru_cache(1)
def _file_libreria() -> dict:
    return {p.stem.lower(): p.stem for p in CARTELLA_DB.glob("*.dat")}


@lru_cache(1)
def nomi_libreria() -> list[str]:
    return sorted({*_file_libreria().values(), *GENERATI})


def _contorno(x, z, h, dz=None):
    """Punti dal bordo d'uscita dorso al bordo d'uscita ventre; h = semispessore, perpendicolare alla linea media se dz è dato."""
    f = np.arctan(dz) if dz is not None else 0 * x
    su = np.stack([x - h * np.sin(f), z + h * np.cos(f)], 1)
    giu = np.stack([x + h * np.sin(f), z - h * np.cos(f)], 1)
    return np.concatenate([su[::-1], giu[1:]])


def naca5(cifre: str):
    """NACA a 5 cifre: LPQTT. L = portanza di progetto (x 0,15), P = posizione della curvatura (x 5%), Q = 1 autostabile, TT = spessore.

    Costanti di Jacobs e Pinkerton, NACA report 537. Restituisce None se la sigla non è di questa famiglia.
    """
    L, P, Q, t = int(cifre[0]), int(cifre[1]), int(cifre[2]), int(cifre[3:]) / 100
    # Con L oltre 4 la sigla sarebbe di solito una serie 6 (es. 64012)
    if not 1 <= L <= 4 or not (2 if Q else 1) <= P <= 5 or Q > 1 or t <= 0:
        return None
    if Q:
        r, k, q = {2: (.1300, 51.990, .000764), 3: (.2170, 15.793, .00677), 4: (.3180, 6.520, .0303), 5: (.4410, 3.191, .1355)}[P]
    else:
        r, k, q = {1: (.0580, 361.400, 0), 2: (.1260, 51.640, 0), 3: (.2025, 15.957, 0), 4: (.2900, 6.643, 0), 5: (.3910, 3.230, 0)}[P]
    k *= L / 2
    x = (1 - np.cos(np.linspace(0, np.pi, 100))) / 2
    a = np.where(x < r, 1.0, q)
    z = k / 6 * (a * (x - r) ** 3 - q * (1 - r) ** 3 * x - r**3 * x + r**3)
    dz = k / 6 * (3 * a * (x - r) ** 2 - q * (1 - r) ** 3 - r**3)
    h = 5 * t * (.2969 * np.sqrt(x) - .1260 * x - .3516 * x**2 + .2843 * x**3 - .1036 * x**4)
    return _contorno(x, z, h, dz)


def lastra(t):
    """Tavoletta piana: bordo d'attacco ellittico lungo due spessori, ultimo 20% rastremato."""
    x = (1 - np.cos(np.linspace(0, np.pi, 100))) / 2
    h = t / 2 * np.sqrt(np.clip(1 - np.clip(1 - x / (2 * t), 0, 1) ** 2, 0, 1)) * np.clip(.15 + .85 * (1 - x) / .2, 0, 1)
    return _contorno(x, 0 * x, h)


@lru_cache(None)
def _da_libreria(nome: str) -> Profilo:
    sigla = nome.lower().replace(" ", "")
    if sigla not in _file_libreria():
        m = re.fullmatch(r"lastra(\d{1,2})", sigla)
        if m and 1 <= int(m[1]) <= 20:
            return Profilo(nome, lastra(int(m[1]) / 100))
        m = re.fullmatch(r"naca(\d{5})", sigla)
        c = naca5(m[1]) if m else None
        if c is not None:
            return Profilo(nome, c)
    m = re.fullmatch(r"naca(\d{4})", sigla)
    af = asb.Airfoil("naca" + m[1]) if m else asb.Airfoil(_file_libreria().get(sigla, nome))
    if af.coordinates is None:
        raise ValueError(tr("Il profilo «{}» non è in libreria.", nome))
    return Profilo(nome, af.coordinates)


_personali: dict[str, tuple[bytes, Profilo]] = {}


def carica(nome: str, personali: dict | None = None) -> Profilo:
    """Cerca prima tra i profili del progetto, poi in libreria (UIUC, NACA a 4 e 5 cifre, lastre piane).

    «a|b|0.4» è la miscela tra due profili usata dalle ali a curva.
    """
    if nome.count("|") == 2:
        a, b, w = nome.split("|")
        A, B = carica(a, personali), carica(b, personali)
        k = (id(A), id(B), w)
        if k not in _misti:
            if len(_misti) > 400:
                _misti.clear()
            _misti[k] = ProfiloMisto(A, B, float(w))
        return _misti[k]
    if personali and nome in personali:
        c = np.asarray(personali[nome], float)
        firma = c.tobytes()
        if nome not in _personali or _personali[nome][0] != firma:
            _personali[nome] = (firma, Profilo(nome, c))
        return _personali[nome][1]
    return _da_libreria(nome)


def leggi_dat(percorso) -> tuple[str, np.ndarray]:
    """Legge file .dat in formato Selig o Lednicer."""
    righe = Path(percorso).read_text(encoding="utf-8", errors="replace").splitlines()
    punti, nome = [], ""
    for r in righe:
        campi = r.replace(",", " ").split()
        try:
            v = [float(q) for q in campi[:2]]
            if len(v) == 2:
                punti.append(v)
                continue
        except ValueError:
            pass
        if not nome and r.strip() and not punti:
            nome = r.strip()
    c = np.array(punti)
    if len(c) < 10:
        raise ValueError(tr("Il file non contiene abbastanza coordinate."))
    if c[0].min() > 1.5:  # Lednicer: prima riga = numero di punti per lato
        n = int(c[0, 0])
        c = np.vstack([c[1:1 + n][::-1], c[2 + n:]])
    if c[:, 0].max() > 10:
        c = c / 100.0
    return nome or Path(percorso).stem, c


def _liscia(x, y, grado):
    """Curva liscia vicina a y: forma di classe per polinomio di Bernstein (Kulfan), con il bordo d'uscita fisso."""
    from math import comb
    B = np.stack([comb(grado, i) * x**i * (1 - x)**(grado - i) for i in range(grado + 1)], 1) * (np.sqrt(x) * (1 - x))[:, None]
    q = x * y[-1]
    return q + B @ np.linalg.lstsq(B, y - q, rcond=None)[0]


def combina(a, b, curvatura=100.0, spessore=None, freccia=None, nome=None, spess_b=0.0, dietro=None, dorso_ventre=False, naso=100.0, liscia=0) -> Profilo:
    """Profilo nuovo dallo spessore e dalla linea media di due profili. Di norma lo spessore è quello di `a` e la linea media in parte di `b`.

    `curvatura` e `spess_b` = quanta linea media e quanto spessore vengono da b [%]; con `dietro` la quota di entrambi cambia lungo la corda, da quelle date
    al bordo d'attacco a `dietro` a quello d'uscita. `dorso_ventre`: dorso di a, ventre di b. `spessore` e `freccia` [% corda] riportano i massimi al valore
    voluto; None li lascia come vengono. `naso` = raggio del bordo d'attacco in % di quello che verrebbe. `liscia` = da 0 (niente) a 3 (molto).
    """
    x = (1 - np.cos(np.linspace(0, np.pi, 91))) / 2

    def lati(q):
        c = q.coordinate
        i = int(np.argmin(c[:, 0]))
        return np.interp(x, c[:i + 1][::-1, 0], c[:i + 1][::-1, 1]), np.interp(x, c[i:, 0], c[i:, 1])
    (su, giu), (sb, gb) = lati(a), lati(b)
    if dorso_ventre:
        t, m = su - gb, (su + gb) / 2
        if t[3:-3].min() <= 0:
            raise ValueError(tr("Il dorso del primo profilo passa sotto il ventre del secondo: non si possono unire."))
    else:
        sfuma = lambda k: k / 100 if dietro is None else (k + (dietro - k) * x * x * (3 - 2 * x)) / 100
        kc, ks = sfuma(curvatura), sfuma(spess_b)
        t, m = (1 - ks) * (su - giu) + ks * (sb - gb), (1 - kc) * (su + giu) / 2 + kc * (sb + gb) / 2
    if spessore:
        t = t * spessore / 100 / max(t.max(), 1e-9)
    if freccia is not None and abs(m).max() > 1e-4:
        m = m * freccia / 100 / abs(m).max()
    if naso != 100:                                                   # vicino al naso lo spessore va come la radice del raggio
        t = t * (1 + (np.sqrt(naso / 100) - 1) * np.exp(-x / 0.10))
    su, giu = m + t / 2, m - t / 2
    if liscia:
        g = {1: 12, 2: 8, 3: 6}[int(liscia)]
        su, giu = _liscia(x, su, g), _liscia(x, giu, g)
    return Profilo(nome or f"{a.nome}+{b.nome}", np.concatenate([np.stack([x, su], 1)[::-1], np.stack([x, giu], 1)[1:]]))


def scrivi_dat(percorso, nome, coordinate):
    Path(percorso).write_text(nome + "\n" + "\n".join(f"{x:9.6f} {y:9.6f}" for x, y in coordinate) + "\n", encoding="utf-8")

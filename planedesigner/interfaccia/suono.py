"""Suono del simulatore: fruscio dell'aria e gruppo motore, generati dal volo in corso. Esce da AudioToolbox di macOS, senza librerie in più.

`Sintesi` calcola i campioni e non sa nulla di audio; `Altoparlante` li manda al sistema da un suo thread."""
from __future__ import annotations

import ctypes as C
import ctypes.util
import sys

import numpy as np

HZ, BLOCCO, CODA = 44100, 1024, 4                                     # campioni al secondo, per blocco (23 ms) e blocchi in attesa
SUONO_MS = 343.0
ORECCHIO = 1.7                                                         # altezza di chi ascolta da terra [m]
ECO = 1024                                                            # ritardo massimo dell'eco del terreno [campioni]
ARMONICHE = np.array([1.0, 0.62, 0.40, 0.27, 0.18, 0.12])            # del passaggio delle pale
# Variometro, come in VarioS3.ino dell'utente: frequenze [Hz] da -5 a +10 m/s a passi di 1, silenzio tra la discesa forte e la salita debole
VARIO_HZ = np.array([640, 664, 691, 727, 759, 789, 842, 920, 998, 1060, 1097, 1121, 1144, 1161, 1170, 1175.0])
VARIO_GIU, VARIO_SU = -2.0, 0.2                                       # sotto: tono continuo; sopra: bip [m/s]
VARIO_PERIODO, VARIO_MINIMO, VARIO_CALO = 1.0, 0.15, 0.18             # durata di bip e pausa [s], la più breve e quanto cala per ogni m/s
PALE_VENTOLA = 12                                                     # pale tipiche di una ventola intubata
POLI = 7                                                              # coppie polari tipiche: danno il sibilo del motore elettrico


BANDE = ((60, 300), (300, 1600), (1600, 9000))                        # del fruscio [Hz]: rombo, soffio, sibilio d'aria
ASSORBE = np.array([0.001, 0.008, 0.045])                             # quanto l'aria smorza ogni banda [dB/m]: da lontano restano i bassi


def _fruscio(basso, alto, seme, secondi=4):
    """Rumore tra due frequenze che si ripete senza giunture, con i bordi sfumati."""
    n = HZ * secondi
    f = np.maximum(np.fft.rfftfreq(n, 1 / HZ), 1e-3)
    forma = f**-0.5 / (1 + (basso / f) ** 6) ** 0.5 / (1 + (f / alto) ** 6) ** 0.5
    x = np.fft.irfft(forma * np.exp(2j * np.pi * np.random.default_rng(seme).uniform(size=len(f))), n)
    return (x / x.std()).astype(np.float32)


PARZIALI = ((1.0, 1.0), (1.33, 0.45), (2.0, 0.22))                     # del sibilo: rapporto di frequenza e forza


def _ondeggio(taglio, seme, secondi=4):
    """Oscillazione lenta e irregolare che si ripete senza giunture, fino a circa `taglio` Hz."""
    n = HZ * secondi
    f = np.fft.rfftfreq(n, 1 / HZ)
    x = np.fft.irfft(np.exp(-(f / taglio) ** 2) * (f > 0) * np.exp(2j * np.pi * np.random.default_rng(seme).uniform(size=len(f))), n)
    return (x / x.std()).astype(np.float32)


def nota_sibilo(V, corda):
    """Frequenza [Hz] del sibilo di un'ala laminare: le onde dello strato limite si agganciano al bordo d'uscita. Legge sperimentale di Paterson, 0,011 V^1,5 / √(corda ν)."""
    return 0.011 * max(V, 0.0) ** 1.5 / np.sqrt(corda * 1.5e-5)


def nota_vario(v):
    """Frequenza [Hz] del variometro a v m/s."""
    return float(np.interp(v, np.arange(-5, 11), VARIO_HZ))


class Sintesi:
    """`regola` arriva dal volo a ogni quadro; `blocco` dà i campioni passando con gradualità dai valori di prima a quelli nuovi."""

    # Grandezze che cambiano con gradualità: forza e altezza del fruscio, le sue tre bande, quanto trema in stallo, giri al secondo, forza e sforzo del motore,
    # nota e forza del sibilo, ritardo [campioni] e forza dell'eco del terreno, vento nelle orecchie di chi sta a terra, quanto è largo il suono
    NOMI = ("vento", "alto", "basse", "medie", "acute", "scuote", "giri", "motore", "sforzo", "nota", "sibilo", "eco", "rimbalzo", "brezza", "largo")
    FORZE = ("vento", "motore", "sibilo", "brezza")                   # a zero = silenzio

    def __init__(self):
        self.bande = np.stack([_fruscio(*b, i + 1) for i, b in enumerate(BANDE)])
        self.meta = dict.fromkeys(self.NOMI, 0.0)
        self.ora = dict(self.meta)
        self.trema, self.respira, self.s_fase = _ondeggio(35, 2), _ondeggio(5, 3), 0.0
        self.batte = _ondeggio(14, 4)                                 # scuotimento dell'ala in stallo
        self.s_posto = 0
        self.volume, self.fase, self.ventola = 0.5, 0.0, False
        self.posti = np.array([0.0, 61000.0])                         # un punto di lettura per orecchio: il fruscio arriva da tutt'attorno
        self.prima = np.zeros((2, ECO))                               # ultimi campioni, per l'eco del terreno
        self.b_resta, self.b_fase = 0, 0.0                            # avviso della base F3F: campioni che mancano
        self.vario = None                                             # velocità verticale [m/s]; None = spento
        self.v_modo, self.v_acceso, self.v_passati, self.v_nota, self.v_fase, self.v_forza = "muto", False, 0, 800.0, 0.0, 0.0

    def regola(self, V=0.0, giri=0.0, giri_max=1.0, distanza=0.0, avvicina=0.0, stacco=0.0, corda=0.2, carico=1.0, freni=0.0, gas=1.0, quota=None, brezza=0.0, ventola=False):
        """V = velocità all'aria [m/s], avvicina = velocità verso chi ascolta [m/s], stacco = quota d'ala in stallo (l'aria brontola più in basso), corda = corda media dell'ala [m],
        carico = fattore di carico (tirando, i vortici d'estremità soffiano di più), freni = aerofreni aperti 0-1, quota = altezza del modello sul terreno [m] per chi ascolta da terra,
        brezza = vento nelle orecchie [m/s], ventola = jet con ventola intubata invece dell'elica."""
        self.ventola = ventola
        doppler = 1 / (1 - np.clip(avvicina / SUONO_MS, -0.4, 0.4))
        lontano = 1 / (1 + distanza / 25)
        tira = 0.75 + 0.25 * min(abs(carico), 5.0)
        # Il rumore vero cresce molto più in fretta con la velocità, ma così un aliante lento non si sentirebbe affatto
        vento = min((V / 32) ** 1.5, 1.4) * 0.15 * (1 + 0.8 * stacco) * tira * (1 + 1.2 * freni) * lontano
        # Più si va veloci più il fruscio è acuto; stallo e aerofreni lo rendono cupo
        cupo = min(1.5 * stacco + 0.8 * freni, 1.5)
        x = min(V / 30, 1.8)
        b = np.array([0.6 + 1.1 * cupo, 0.55 + 0.30 * x, 0.08 + 0.32 * x * x / (1 + cupo)])
        b = b / np.sqrt((b * b).sum()) * 10 ** (-ASSORBE * distanza / 20)
        k = min(giri / max(giri_max, 1e-6), 1.3)
        eco = rimbalzo = 0.0
        if quota is not None and distanza > 1:
            # Il suono arriva anche rimbalzando sul prato, un attimo dopo: i due si sommano e si cancellano, ed è il «sciuuu» di un passaggio
            h, piano = max(quota, 0.0), max(distanza**2 - (quota - ORECCHIO) ** 2, 0.0)
            eco = min((np.sqrt(piano + (h + ORECCHIO) ** 2) - distanza) / SUONO_MS * HZ, ECO - 2.0)
            rimbalzo = 0.45
        self.meta = dict(vento=vento, alto=float(np.clip(0.6 + V / 45, 0.5, 1.7) * doppler), basse=b[0], medie=b[1], acute=b[2], scuote=min(2 * stacco, 0.8), giri=giri * doppler,
                         motore=0.42 * k**2.2 * lontano if giri > 4 else 0.0, sforzo=float(np.clip(gas, 0, 1)), nota=min(nota_sibilo(V, corda), 5000) * doppler,
                         sibilo=0.055 * min((V / 30) ** 2.2, 1.6) * (1 - 0.9 * min(stacco * 2, 1)) * lontano * 10 ** (-0.02 * distanza / 20), eco=eco, rimbalzo=rimbalzo,
                         brezza=0.035 * min((brezza / 10) ** 2, 1.5), largo=1 / (1 + distanza / 12))

    def base(self, lungo=False):
        """Avviso di quando si supera una base del percorso F3F."""
        self.b_resta = int((0.7 if lungo else 0.25) * HZ)

    def _avviso(self, n):
        k = np.arange(n)
        forza = np.clip((self.b_resta - k) / (0.004 * HZ), 0, 1)
        fase = self.b_fase + 1500.0 * (k + 1) / HZ
        self.b_resta, self.b_fase = max(self.b_resta - n, 0), float(fase[-1] % 1.0)
        return 0.25 * forza * np.sin(2 * np.pi * fase)

    def tace(self):
        self.meta = {**self.meta, **dict.fromkeys(self.FORZE, 0.0)}
        self.vario = None

    def _variometro(self, n):
        """Campioni del variometro: bip sempre più fitti e acuti in salita, tono continuo in discesa forte."""
        v = self.vario
        modo = "muto" if v is None else "giu" if v < VARIO_GIU else "su" if v > VARIO_SU else "muto"
        prima, cambio = self.v_nota, n                                # campione in cui si passa da bip a pausa o viceversa
        if modo == "su":
            mezzo = int(HZ * max(VARIO_PERIODO - VARIO_CALO * (v - VARIO_SU), VARIO_MINIMO) / 2)
            if self.v_modo != "su":                                   # il primo bip parte subito
                self.v_acceso, self.v_passati = False, mezzo
            cambio = max(mezzo - self.v_passati, 0)
        era = self.v_acceso
        if modo != "su":
            era = self.v_acceso = modo == "giu"
            self.v_nota = nota_vario(v) if modo == "giu" else prima
            if self.v_modo != "giu":
                prima = self.v_nota
        elif cambio < n:
            self.v_acceso, self.v_passati = not era, n - cambio
            if self.v_acceso:                                         # la nota si sceglie all'inizio di ogni bip
                prima = self.v_nota = nota_vario(v)
        else:
            self.v_passati += n
        self.v_modo = modo
        if not (era or self.v_acceso or self.v_forza):
            return 0.0
        k, sale = np.arange(1, n + 1), 1 / (0.004 * HZ)               # 4 ms per accendersi e spegnersi: niente schiocchi
        forza = np.clip(self.v_forza + (sale if era else -sale) * k, 0, 1)
        if cambio < n:
            da = forza[cambio - 1] if cambio else self.v_forza
            forza[cambio:] = np.clip(da + (sale if self.v_acceso else -sale) * k[:n - cambio], 0, 1)
        fase = self.v_fase + np.cumsum(prima + (self.v_nota - prima) * k / n) / HZ
        self.v_fase, self.v_forza = float(fase[-1] % 1.0), float(forza[-1])
        return 0.22 * forza * np.sin(2 * np.pi * fase)

    def _leggi(self, i, w, pesi):
        """Somma delle bande nei punti i + w, ognuna con il suo peso."""
        N = self.bande.shape[1]
        i = i % N
        return pesi @ (self.bande[:, i] * (1 - w) + self.bande[:, (i + 1) % N] * w)

    def _aria(self, q, i, out):
        """Fruscio, diverso nelle due orecchie, che respira e in stallo scuote."""
        N = self.bande.shape[1]
        passi, pesi, j = np.cumsum(q["alto"]), np.array([self.ora[k] for k in ("basse", "medie", "acute")]), i % N
        x = []
        for p in self.posti:
            p = p + passi
            c = p.astype(np.int64)
            x.append(self._leggi(c, (p - c).astype(np.float32), pesi))
        self.posti = (self.posti + passi[-1]) % N
        forza = 0.35 * q["vento"] * np.clip(1 + 0.12 * self.respira[j] + q["scuote"] * self.batte[j], 0.1, 3)
        largo = 0.5 * q["largo"]                                      # da vicino avvolge, da lontano arriva da un punto solo
        a, b = np.sqrt(1 - largo), np.sqrt(largo)
        out[0] += forza * (a * x[0] + b * x[1])
        out[1] += forza * (a * x[0] - b * x[1])

    def _elica(self, q, i, out):
        """Passaggio delle pale, più ricco di armoniche quando gira forte e tira, e sibilo elettrico del motore."""
        f = self.fase + np.cumsum(q["giri"]) / HZ
        self.fase = float(f[-1] % 1.0)
        n, forte = np.arange(1, len(ARMONICHE) + 1), self.ora["motore"] / max(self.ora["motore"] + 0.12, 1e-6)
        sforzo = self.ora["sforzo"]
        pale = 2 * np.pi * 2 * f + 0.06 * self.respira[i % len(self.respira)]                # elica bipala: due passaggi per giro, mai perfettamente regolari
        pesi = ARMONICHE * ((0.35 + 0.65 * forte) * (0.6 + 0.4 * sforzo)) ** (0.6 * (n - 1))
        pesi = pesi * (2 * n * q["giri"].max() < 0.45 * HZ)
        x = pesi @ np.sin(np.outer(n, pale) + n[:, None] ** 2 * 0.7)
        taglia = (0.5 + 0.5 * np.sin(pale)) ** 2                      # l'aria tagliata da ogni pala
        soffio = self._leggi(i + 20000, 0.0, np.array([0.2, 0.7, 0.6 * forte])) * (0.3 + 1.1 * taglia)
        acuto = 2 * np.pi * POLI * f
        elettrico = np.sin(acuto) + 0.4 * np.sin(2 * acuto) if 2 * POLI * q["giri"].max() < 0.45 * HZ else 0.0
        out += q["motore"] * (0.38 * x + 0.06 * np.sin(2 * np.pi * f) + (0.08 + 0.12 * sforzo) * soffio + (0.03 + 0.05 * sforzo) * elettrico)

    def _ventola(self, q, i, out):
        """Jet: soprattutto il soffio del getto, più acuto a tutto gas, con sotto il fischio delle dodici pale."""
        f = self.fase + np.cumsum(q["giri"]) / HZ
        self.fase = float(f[-1] % 1.0)
        forte = min(self.ora["motore"] / 0.42, 1.0)
        soffio = self._leggi(i + 20000, 0.0, np.array([0.55, 0.75, 0.15 + 0.45 * forte])) * (1 + 0.08 * self.respira[i % len(self.respira)])
        fischio = np.sin(2 * np.pi * PALE_VENTOLA * f + 0.3 * self.respira[i % len(self.respira)]) if PALE_VENTOLA * q["giri"].max() < 0.45 * HZ else 0.0
        out += q["motore"] * (0.42 * soffio + 0.05 * fischio + 0.05 * np.sin(2 * np.pi * f))

    def _rimbalzo(self, q, n, out):
        """Aggiunge l'eco del terreno: lo stesso suono qualche millesimo dopo."""
        tutto = np.concatenate([self.prima, out], 1)
        if q["rimbalzo"].max() > 1e-4:
            p = np.arange(n) + ECO - np.clip(q["eco"], 0, ECO - 2)
            c = p.astype(np.int64)
            w = p - c
            out += q["rimbalzo"] * ((1 - w) * tutto[:, c] + w * tutto[:, np.minimum(c + 1, ECO + n - 1)])
        self.prima = tutto[:, -ECO:]

    def blocco(self, n=BLOCCO):
        """n campioni per le due orecchie, (n, 2)."""
        a, t = self.ora, np.arange(1, n + 1) / n
        self.ora = b = {k: a[k] + (x - a[k]) * 0.5 for k, x in self.meta.items()}                # circa 50 ms per arrivare: niente scatti
        q = {k: a[k] + (b[k] - a[k]) * t for k in self.NOMI}
        out, i = np.zeros((2, n)), np.arange(n) + self.s_posto
        self.s_posto = int(i[-1] + 1) % len(self.trema)
        if q["vento"].max() > 1e-5:
            self._aria(q, i, out)
        if q["motore"].max() > 1e-5:
            (self._ventola if self.ventola else self._elica)(q, i, out)
        if q["sibilo"].max() > 1e-5:
            f = self.s_fase + np.cumsum(q["nota"]) / HZ
            self.s_fase = float(f[-1] % 300.0)                        # 300 giri: anche le parziali tornano in fase (1,33 × 300 = 399)
            N = len(self.trema)
            for j, (k, forza) in enumerate(PARZIALI):                 # tremolio di tono e di forza: fischia l'aria, non un oscillatore
                c = (i + j * N // 3) % N
                out += q["sibilo"] * forza * np.clip(0.75 + 0.35 * self.respira[c], 0, 2) * np.sin(2 * np.pi * k * f + 1.2 * self.trema[c])
        self._rimbalzo(q, n, out)
        if q["brezza"].max() > 1e-5:                                  # nelle orecchie, non dal modello: niente eco
            for c, da in enumerate((40000, 95000)):
                out[c] += 0.5 * q["brezza"] * np.clip(1 + 0.4 * self.respira[(i // 4 + da) % len(self.respira)], 0, 3) * self._leggi(i + da, 0.0, np.array([1.0, 0.25, 0.0]))
        out += self._variometro(n)
        if self.b_resta:
            out += self._avviso(n)
        return np.tanh(out * self.volume * 1.6).T.astype(np.float32, order="C")


class _Formato(C.Structure):
    _fields_ = [("hz", C.c_double), ("tipo", C.c_uint32), ("segni", C.c_uint32), ("byte_pacco", C.c_uint32), ("quadri_pacco", C.c_uint32),
                ("byte_quadro", C.c_uint32), ("canali", C.c_uint32), ("bit", C.c_uint32), ("riserva", C.c_uint32)]


class _Buffer(C.Structure):
    _fields_ = [("capienza", C.c_uint32), ("dati", C.c_void_p), ("byte", C.c_uint32), ("utente", C.c_void_p), ("pacchi_max", C.c_uint32), ("pacchi", C.c_void_p), ("quanti", C.c_uint32)]


_CHIAMA = C.CFUNCTYPE(None, C.c_void_p, C.c_void_p, C.POINTER(_Buffer))


class Altoparlante:
    """Coda audio del sistema. `accendi` restituisce False dove non si può: il simulatore resta muto e basta."""

    def __init__(self, sintesi):
        self.sintesi, self.q, self.acceso = sintesi, None, False

    def accendi(self):
        if self.acceso:
            return True
        if sys.platform != "darwin":
            return False
        try:
            at = self.at = C.CDLL(ctypes.util.find_library("AudioToolbox"))
            v, B = C.c_void_p, C.POINTER(_Buffer)
            for nome, arg in (("AudioQueueNewOutput", [v, _CHIAMA, v, v, v, C.c_uint32, C.POINTER(v)]), ("AudioQueueAllocateBuffer", [v, C.c_uint32, C.POINTER(B)]),
                              ("AudioQueueEnqueueBuffer", [v, B, C.c_uint32, v]), ("AudioQueueStart", [v, v]), ("AudioQueueStop", [v, C.c_ubyte]), ("AudioQueueDispose", [v, C.c_ubyte])):
                f = getattr(at, nome)
                f.restype, f.argtypes = C.c_int32, arg
            forma, q = _Formato(HZ, int.from_bytes(b"lpcm", "big"), 1 | 8, 8, 1, 8, 2, 32, 0), v()
            self.chiama = _CHIAMA(self._riempi)                       # va tenuto vivo finché la coda esiste
            if at.AudioQueueNewOutput(C.byref(forma), self.chiama, None, None, None, 0, C.byref(q)):
                return False
            self.q, self.acceso = q, True
            for _ in range(CODA):
                b = B()
                if at.AudioQueueAllocateBuffer(q, 8 * BLOCCO, C.byref(b)):
                    raise OSError
                self._riempi(None, q, b)
            if at.AudioQueueStart(q, None):
                raise OSError
        except (OSError, AttributeError):
            self.spegni()
        return self.acceso

    def _riempi(self, _, q, b):
        """Chiamata dal thread dell'audio quando un blocco è finito."""
        if not self.acceso:
            return
        try:
            x = self.sintesi.blocco()
        except Exception:                                             # un errore qui non deve fermare il volo: silenzio
            x = np.zeros((BLOCCO, 2), np.float32)
        C.memmove(b.contents.dati, x.ctypes.data, 8 * BLOCCO)
        b.contents.byte = 8 * BLOCCO
        self.at.AudioQueueEnqueueBuffer(q, b, 0, None)

    def spegni(self):
        self.acceso, q, self.q = False, self.q, None
        if q:
            self.at.AudioQueueStop(q, 1)
            self.at.AudioQueueDispose(q, 1)

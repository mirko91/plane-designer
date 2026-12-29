"""Joystick e radiocomandi USB letti direttamente dal sistema (IOKit di macOS), senza librerie in più.

Un radiocomando collegato in modalità joystick si presenta come un dispositivo HID: una fila di assi (i canali) e di pulsanti.
Si leggono solo joystick, gamepad e controlli a più assi: tastiere e mouse non vengono mai aperti.
"""
from __future__ import annotations

import ctypes as C
import ctypes.util
import sys

TIPI = {4: "joystick", 5: "gamepad", 8: "controllo a più assi"}      # usi della pagina 1 (Generic Desktop)
ASSI = {(1, u): n for u, n in zip(range(0x30, 0x39), ("X", "Y", "Z", "Rx", "Ry", "Rz", "Cursore", "Manopola", "Rotella"))}
ASSI |= {(2, 0xBA): "Timone", (2, 0xBB): "Gas", (2, 0xC4): "Acceleratore", (2, 0xC5): "Freno"}
_L = None


def _librerie():
    """(IOKit, CoreFoundation) con i tipi delle funzioni usate; None fuori da macOS."""
    global _L
    if _L is None:
        _L = ()
        if sys.platform == "darwin":
            io, cf = (C.CDLL(ctypes.util.find_library(n)) for n in ("IOKit", "CoreFoundation"))
            v, i, u, l = C.c_void_p, C.c_int, C.c_uint32, C.c_long
            for lib, nome, torna, arg in (
                    (io, "IOHIDManagerCreate", v, [v, u]), (io, "IOHIDManagerSetDeviceMatchingMultiple", None, [v, v]), (io, "IOHIDManagerCopyDevices", v, [v]),
                    (io, "IOHIDDeviceGetProperty", v, [v, v]), (io, "IOHIDDeviceCopyMatchingElements", v, [v, v, u]), (io, "IOHIDDeviceOpen", i, [v, u]),
                    (io, "IOHIDDeviceClose", i, [v, u]), (io, "IOHIDDeviceGetValue", i, [v, v, C.POINTER(v)]), (io, "IOHIDElementGetUsagePage", u, [v]),
                    (io, "IOHIDElementGetUsage", u, [v]), (io, "IOHIDElementGetType", i, [v]), (io, "IOHIDElementGetCookie", u, [v]),
                    (io, "IOHIDElementGetReportSize", u, [v]), (io, "IOHIDElementGetReportCount", u, [v]),
                    (io, "IOHIDElementGetLogicalMin", l, [v]), (io, "IOHIDElementGetLogicalMax", l, [v]), (io, "IOHIDValueGetIntegerValue", l, [v]),
                    (cf, "CFSetGetCount", l, [v]), (cf, "CFSetGetValues", None, [v, v]), (cf, "CFArrayGetCount", l, [v]), (cf, "CFArrayGetValueAtIndex", v, [v, l]),
                    (cf, "CFArrayCreate", v, [v, v, l, v]), (cf, "CFDictionaryCreate", v, [v, v, v, l, v, v]), (cf, "CFNumberCreate", v, [v, l, v]),
                    (cf, "CFStringCreateWithCString", v, [v, C.c_char_p, u]), (cf, "CFNumberGetValue", C.c_ubyte, [v, l, v]),
                    (cf, "CFStringGetCString", C.c_ubyte, [v, C.c_char_p, l, u]), (cf, "CFRetain", v, [v]), (cf, "CFRelease", None, [v])):
                f = getattr(lib, nome)
                f.restype, f.argtypes = torna, arg
            _L = (io, cf)
    return _L or None


class Dispositivo:
    """Un controllo aperto: `leggi()` restituisce (assi, segnali) con i valori grezzi, oppure None se è stato scollegato."""

    def __init__(self, rif, nome, uso, assi, pulsanti, altri=()):
        self.rif, self.nome, self.uso = rif, nome, uso
        self._assi, self._pulsanti = assi, pulsanti                   # [(elemento, nome, minimo, massimo)], [elemento]
        self._altri = list(altri)                                     # [(elemento, quanti bit)]: selettori a croce e dati fuori standard, spesso gli interruttori
        self.nomi = [q[1] for q in assi]
        self.campo = [(q[2], q[3]) for q in assi]
        self.n_pulsanti = len(pulsanti)
        self.segnali = [f"pulsante {i + 1}" for i in range(len(pulsanti))] + [f"segnale {i + 1}.{b + 1}" for i, (_, m) in enumerate(self._altri) for b in range(m)]
        self.aperto = False

    def apri(self):
        io, _ = _librerie()
        self.aperto = io.IOHIDDeviceOpen(self.rif, 0) == 0
        return self.aperto

    def _valore(self, e):
        io, _ = _librerie()
        v = C.c_void_p()
        if io.IOHIDDeviceGetValue(self.rif, e, C.byref(v)) or not v.value:
            raise OSError
        return io.IOHIDValueGetIntegerValue(v)

    def _forse(self, e, manca=0):
        """Come `_valore`, ma un dato fuori standard che non risponde non fa sembrare staccata la radio."""
        try:
            return self._valore(e)
        except OSError:
            return manca

    def leggi(self):
        if not self.aperto:
            return None
        try:
            assi = [-1 + 2 * ((self._forse(e, a) if t == "Canale" else self._valore(e)) - a) / max(b - a, 1) for e, t, a, b in self._assi]
            altri = [(self._forse(e), m) for e, m in self._altri]
            return assi, [bool(self._valore(e)) for e in self._pulsanti] + [bool(v >> b & 1) for v, m in altri for b in range(m)]
        except OSError:
            self.aperto = False
            return None

    def chiudi(self):
        L = _librerie()
        if L and self.rif:
            if self.aperto:
                L[0].IOHIDDeviceClose(self.rif, 0)
            L[1].CFRelease(self.rif)
        self.rif, self.aperto = None, False

    __del__ = chiudi


def _ordina(elementi):
    """(assi, pulsanti, altri) per `Dispositivo` da [(cookie, elemento, pagina, uso, minimo, massimo, bit)].

    Ciò che non è né asse né pulsante dichiarato non si butta: può essere un interruttore. Un canale di tipo insolito si legge sia come asse sia bit per bit
    (l'InterLink ha un byte così). I canali insoliti stanno in coda: le calibrazioni salvate contano gli assi per posizione."""
    assi, pulsanti, altri, dopo = [], [], [], []
    for _, e, pagina, uso, basso, alto, bit in sorted(elementi, key=lambda q: q[0]):
        if (pagina, uso) in ASSI:
            assi.append((e, ASSI[pagina, uso], basso, alto))
        elif pagina == 9:
            pulsanti.append(e)
        elif pagina != 7:                                             # mai i tasti di una tastiera
            if pagina in (1, 2) and alto - basso >= 16:
                dopo.append((e, "Canale", basso, alto))
            if 0 < bit <= 32:
                altri.append((e, bit))
    return assi + dopo if assi else [], pulsanti, altri


def cerca(usi=tuple(TIPI)) -> list:
    """I controlli collegati adesso, non ancora aperti; i joystick veri prima degli altri."""
    L = _librerie()
    if not L:
        return []
    io, cf = L
    testo = lambda t: cf.CFStringCreateWithCString(None, t.encode(), 0x08000100)

    def numero(d, chiave):
        k, x = testo(chiave), C.c_int32()
        p = io.IOHIDDeviceGetProperty(d, k)
        cf.CFRelease(k)
        return x.value if p and cf.CFNumberGetValue(p, 3, C.byref(x)) else 0

    def scritta(d, chiave):
        k, b = testo(chiave), C.create_string_buffer(256)
        p = io.IOHIDDeviceGetProperty(d, k)
        cf.CFRelease(k)
        return b.value.decode("utf-8", "replace").strip() if p and cf.CFStringGetCString(p, b, 256, 0x08000100) else ""

    tasto, valore = (C.addressof(C.c_char.in_dll(cf, n)) for n in ("kCFTypeDictionaryKeyCallBacks", "kCFTypeDictionaryValueCallBacks"))
    elenco = C.addressof(C.c_char.in_dll(cf, "kCFTypeArrayCallBacks"))
    chiavi, filtri = (C.c_void_p * 2)(testo("DeviceUsagePage"), testo("DeviceUsage")), []
    for u in usi:
        num = (C.c_void_p * 2)(*(cf.CFNumberCreate(None, 3, C.byref(C.c_int32(x))) for x in (1, u)))
        filtri.append(cf.CFDictionaryCreate(None, chiavi, num, 2, tasto, valore))
        for q in num:
            cf.CFRelease(q)
    m, a = io.IOHIDManagerCreate(None, 0), cf.CFArrayCreate(None, (C.c_void_p * len(filtri))(*filtri), len(filtri), elenco)
    io.IOHIDManagerSetDeviceMatchingMultiple(m, a)
    S, out = io.IOHIDManagerCopyDevices(m), []
    if S:
        n = cf.CFSetGetCount(S)
        D = (C.c_void_p * n)()
        cf.CFSetGetValues(S, D)
        for d in D:
            E, elementi = io.IOHIDDeviceCopyMatchingElements(d, None, 0), []
            for i in range(cf.CFArrayGetCount(E) if E else 0):
                e = cf.CFArrayGetValueAtIndex(E, i)
                if io.IOHIDElementGetType(e) in (1, 2, 3):            # solo ingressi
                    elementi.append((io.IOHIDElementGetCookie(e), e, io.IOHIDElementGetUsagePage(e), io.IOHIDElementGetUsage(e), io.IOHIDElementGetLogicalMin(e), io.IOHIDElementGetLogicalMax(e),
                                     io.IOHIDElementGetReportSize(e) * io.IOHIDElementGetReportCount(e)))
            if E:
                cf.CFRelease(E)                                       # gli elementi restano del dispositivo
            q = _ordina(elementi)
            if q[0]:
                cf.CFRetain(d)
                out.append(Dispositivo(d, scritta(d, "Product") or "Joystick", numero(d, "PrimaryUsage"), *q))
        cf.CFRelease(S)
    for q in (*filtri, *chiavi, a, m):
        cf.CFRelease(q)
    return sorted(out, key=lambda d: (list(TIPI).index(d.uso) if d.uso in TIPI else 9, d.nome))

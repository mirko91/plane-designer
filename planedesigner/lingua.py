"""Lingue dell'interfaccia: italiano, inglese e tedesco.

I testi nel codice sono in italiano e passano da `tr`, che cerca la traduzione in `lingue/en.json` o `lingue/de.json`; se manca resta l'italiano.
I nomi salvati nei progetti (categorie, materiali, tipi di coda, componenti) restano sempre in italiano e si traducono solo quando si mostrano:
così un progetto si apre in qualsiasi lingua. La lingua si sceglie prima di caricare il resto del programma, quindi un cambio vale dal prossimo avvio.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

LINGUE = {"it": "Italiano", "en": "English", "de": "Deutsch"}
# Testi che in italiano si mostrano in un altro modo: parole che nelle altre lingue ne chiedono due («Annulla» è Undo o Cancel) e nomi interni scritti nei progetti
ITALIANO = {"Annulla la finestra": "Annulla", "Velocità di volo": "Velocità", "Passo delle prove": "Passo", "Equilibratore": "Elevatore", "equilibratore": "elevatore", "equilibratore e direzionale": "elevatore e direzionale"}
_FERMO = re.compile(r"^(\s*)(.*?)(\s*)$", re.S)
codice, _testi, _indietro = "it", dict(ITALIANO), {}


def cartella() -> Path:
    """Dove il programma tiene le preferenze, secondo il sistema."""
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Plane Designer"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / "Plane Designer"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "plane-designer"


def _preferenze(dove=None) -> dict:
    try:
        d = json.loads(((dove or cartella()) / "preferenze.json").read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def scelta(sistema="", dove=None) -> str:
    """Lingua da usare: variabile PLANE_DESIGNER_LINGUA, poi la scelta dell'utente, poi quella del sistema; se non è tra le nostre, inglese."""
    for q in (os.environ.get("PLANE_DESIGNER_LINGUA"), _preferenze(dove).get("lingua")):
        if q in LINGUE:
            return q
    return sistema[:2] if sistema[:2] in LINGUE else "en"


def _salva(dove=None, **voci):
    d = dove or cartella()
    d.mkdir(parents=True, exist_ok=True)
    (d / "preferenze.json").write_text(json.dumps({**_preferenze(d), **voci}, ensure_ascii=False, indent=1), "utf-8")


def ricorda(quale: str, dove=None):
    """Salva la scelta dell'utente per i prossimi avvii."""
    _salva(dove, lingua=quale)


def imposta(quale: str):
    """Carica i testi di una lingua. Va chiamata prima di importare il resto: molti testi si leggono al caricamento dei moduli."""
    global codice
    codice = quale if quale in LINGUE else "en"
    _testi.clear()
    _indietro.clear()
    _testi.update(ITALIANO if codice == "it" else json.loads((Path(__file__).parent / "lingue" / f"{codice}.json").read_text("utf-8")))


def _cerca(testo: str):
    a, t, b = _FERMO.match(testo).groups()
    q = _testi.get(t)
    if q is None and t[:1].islower():                                 # nome scritto minuscolo: vale la voce con la maiuscola; in tedesco i nomi la tengono
        q = _testi.get(t[0].upper() + t[1:])
        q = q if q is None or codice == "de" else q[0].lower() + q[1:]
    return None if q is None else a + q + b


def tr(testo, *valori):
    """`testo` nella lingua scelta. Con `valori` riempie i segnaposto {}; un valore che è a sua volta un nome da tradurre viene tradotto."""
    if isinstance(testo, str) and testo:
        testo = _cerca(testo) or testo
        valori = [(_cerca(v) or v) if type(v) is str and v else v for v in valori]
    return testo.format(*valori) if valori else testo


def originale(testo: str) -> str:
    """Il nome italiano di un nome mostrato, per rimetterlo nel progetto; quello che ha scritto l'utente resta com'è."""
    if not _indietro:
        _indietro.update({v: k for k, v in reversed(_testi.items())})
    return _indietro.get(testo, testo)


def pezzo(nome: str) -> str:
    """Nome di una parte nei file esportati: «ala destra», «cerniera flap sinistro», «soletta superiore destro 2»."""
    m = re.fullmatch(r"(.+?)(?: (destr[ao]|sinistr[ao]))?( \d+)?", nome)
    if not m:
        return nome
    base, lato, n = m.groups()
    if codice == "it":
        return tr(base) + nome[len(base):] if not base.startswith("cerniera ") else "cerniera " + tr(base[9:]) + nome[len(base):]
    for inizio in ("cerniera ", "soletta "):
        if base.startswith(inizio) and _cerca(base) is None:
            base = f"{tr(inizio)}{tr(base[len(inizio):])}"
    return tr(base) + (" " + tr("a destra" if lato[0] == "d" else "a sinistra").split()[-1] if lato else "") + (n or "")


def maiuscola(testo: str) -> str:
    """Solo la prima lettera: `capitalize` toglierebbe le maiuscole ai nomi tedeschi."""
    return testo[:1].upper() + testo[1:]


def minuscola(testo: str) -> str:
    """Prima lettera minuscola a metà frase, tranne in tedesco dove i nomi la vogliono maiuscola."""
    return testo if codice == "de" else testo[:1].lower() + testo[1:]


def decimali(testo: str) -> str:
    """Un numero scritto col punto, come si usa nella lingua scelta."""
    return testo if codice == "en" else testo.replace(".", ",")

"""Dati del progetto (dimensioni in mm e grammi) e salvataggio JSON."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from ..lingua import tr

# Valori Vht/Vvt, bracci e rapporti delle parti mobili: tabelle di Raymer nel PDF (pag. 1-3).
# Margine statico: nell'intervallo 2-10% del PDF; la scelta per categoria è una regola pratica RC.
CATEGORIE = {
    "Aliante da termica": dict(vht=0.50, vvt=0.02, braccio=0.65, eq=0.43, dir=0.40, ms=10, ncrit=9, motore=False, rif=tr("Sailplane")),
    # RES (FAI F3L): direzionale, elevatore e aerofreni, niente alettoni. Deriva più grande dei veleggiatori, perché è lei a far virare
    "Aliante RES": dict(vht=0.45, vvt=0.025, braccio=0.60, eq=0.35, dir=0.45, ms=10, ncrit=9, motore=False, rif=tr("regola pratica")),
    "Aliante veloce / pendio": dict(vht=0.50, vvt=0.02, braccio=0.65, eq=0.43, dir=0.40, ms=7, ncrit=9, motore=False, rif=tr("Sailplane")),
    "Motoaliante": dict(vht=0.50, vvt=0.02, braccio=0.65, eq=0.43, dir=0.40, ms=10, ncrit=9, motore=True, rif=tr("Sailplane")),
    "Acrobatico": dict(vht=0.50, vvt=0.05, braccio=0.60, eq=0.45, dir=0.40, ms=5, ncrit=7, motore=True, rif=tr("Homebuilt")),
    "Trainer / divertimento": dict(vht=0.70, vvt=0.04, braccio=0.60, eq=0.45, dir=0.40, ms=10, ncrit=7, motore=True, rif=tr("General aviation, monomotore")),
}
# Senza coda e canard: valori di partenza RC; Vht del canard e braccio 30-50% dal PDF (dia 4, punto 16)
CATEGORIE |= {
    "Tuttala": dict(vht=0.0, vvt=0.02, braccio=0.65, eq=0.43, dir=0.35, ms=5, ncrit=9, motore=False, config="Senza coda", rif=tr("regola pratica")),
    # Ala dritta: volume di deriva misurato sul Foffo, un modello volante (vedi esempio)
    "Tuttala dritta": dict(vht=0.0, vvt=0.0159, braccio=0.65, eq=0.43, dir=0.35, ms=5, ncrit=9, motore=False, config="Senza coda", rif=tr("modello volante")),
    "Delta": dict(vht=0.0, vvt=0.04, braccio=0.60, eq=0.43, dir=0.35, ms=6, ncrit=7, motore=True, config="Senza coda", rif=tr("regola pratica")),
    "Canard": dict(vht=0.30, vvt=0.04, braccio=0.42, eq=0.40, dir=0.40, ms=8, ncrit=7, motore=True, config="Canard", rif=tr("regola pratica")),
}
# Jet con ventola intubata (EDF): volumi di coda da jet sportivo, coda più vicina all'ala perché la fusoliera è lunga
# La deriva è più grande di quella dei jet veri: la fusoliera larga ne annulla due terzi, e con 0,06 un colpo di direzionale metteva il modello di traverso
CATEGORIE["Jet EDF"] = dict(vht=0.50, vvt=0.085, braccio=0.42, eq=0.38, dir=0.32, ms=8, ncrit=7, motore=True, ventola=70.0, rif=tr("regola pratica"))
# Riproduzioni di caccia a elica: ala bassa rastremata, carico alto. Volumi di coda un po' sopra quelli degli aerei veri, che in scala sarebbero critici
CATEGORIE["Warbird"] = dict(vht=0.55, vvt=0.05, braccio=0.60, eq=0.38, dir=0.38, ms=8, ncrit=7, motore=True, rif=tr("regola pratica"))
SPORTIVI = ("Acrobatico", "Warbird", "Trainer / divertimento", "Jet EDF", "Delta", "Canard")
PIENA = 0.76                                                         # area spazzata di una ventola / cerchio della girante: 2874 mm² per una da 70 mm (4-Max)
CONFIGURAZIONI = ["Classica", "Canard", "Senza coda"]
CARICHI = {"Aliante da termica": 10, "Aliante RES": 10, "Aliante veloce / pendio": 20, "Motoaliante": 10, "Acrobatico": 12, "Trainer / divertimento": 6, "Jet EDF": 12, "Warbird": 10,
           "Tuttala": 10, "Tuttala dritta": 10, "Delta": 10, "Canard": 8}     # fattori di carico di partenza, regola pratica
DERIVE = ["Centrale", "Alle estremità"]
CARRELLI = ["Fisso", "Retrattile", "Assente"]
COSTRUZIONI = ["Tradizionale (balsa/compensato, laser)", "Stampa 3D", "Foam core", "Composito in stampi"]
TIPI_CODA = ["Convenzionale", "A T", "A croce", "A V"]
PIANTE_CODA = ["Trapezia", "Ellittica", "Spline"]
ZONE = ["Tutta l'ala", "Solo cassone anteriore"]
# Tipi proposti all'utente. Delta e canard restano nel calcolo per aprire i progetti già salvati
PROPOSTI = ["Aliante da termica", "Aliante RES", "Aliante veloce / pendio", "Motoaliante", "Acrobatico", "Trainer / divertimento", "Warbird", "Jet EDF", "Tuttala dritta", "Tuttala"]
# Corsa dell'elevatore e del direzionale di partenza [gradi]: abbastanza per stallare in atterraggio, non tanta da far partire un tonneau di scatto a ogni strappo in velocità
CORSE_CODA = {"Acrobatico": (15, 25), "Warbird": (12, 18), "Jet EDF": (11, 12), "Trainer / divertimento": (14, 20)}
# Forme di fusoliera tolte, con quella che le sostituisce quando si apre un progetto vecchio
FORME_VECCHIE = {"F3F con motore": "Baccello con motore", "Acrobatica da gara": "Acrobatica", "Acrobatica classica": "Acrobatica", "Acrobatica a muso lungo": "Acrobatica", "Gondola e trave": "Affusolata",
                 "Caccia tipo P-51D": "Warbird", "Turismo tipo X-Cub": "Scatolata", "Acrobatico tipo Extra 300": "Acrobatica", "Warbird WWII stellare": "Warbird"}


@dataclass
class Sezione:
    y: float          # distanza dalla mezzeria [mm]
    corda: float      # [mm]
    x_ba: float       # arretramento del bordo d'attacco rispetto alla radice [mm]
    diedro: float     # del pannello che parte da questa sezione [gradi]
    svergolo: float   # positivo = naso in su [gradi]
    profilo: str


@dataclass
class Progetto:
    nome: str = tr("Nuovo aliante")
    categoria: str = "Aliante da termica"
    massa: float = 1100.0          # massa totale in volo [g]
    densita_ala: float = 19.0      # massa per unità di superficie dell'ala [g/dm²], usata se cambia l'area
    quota: float = 200.0           # [m]
    ncrit: float = 9.0
    resistenza_extra: float = 8.0  # [%] interferenze, squadrette, fessure
    sezioni: list = field(default_factory=list)
    # Pianta a curva (pianta = "Curva"): corde e bordo d'attacco delle sezioni seguono la curva
    pianta: str = "Sezioni"
    pianta_corda: float = 220.0    # corda alla radice [mm]
    pianta_x: list = field(default_factory=lambda: [0.0, 0.5523, 1.0, 1.0])
    pianta_y: list = field(default_factory=lambda: [1.0, 1.0, 0.5523, 0.10])
    pianta_rif: float = 75.0       # [% corda] davanti alla linea di riferimento, alla radice
    pianta_rif_e: float = 75.0     # e all'estremità
    pianta_freccia: float = 0.0    # della linea di riferimento [gradi]
    piega_x: list = field(default_factory=lambda: [0.0, 1.0])
    piega_y: list = field(default_factory=lambda: [0.0, 0.0])
    pianta_dis: dict = field(default_factory=dict)      # contorno disegnato {ba, bu, img}: se c'è vale al posto della Bézier (vedi disegno.py)
    pianta_n: int = 14             # sezioni usate da calcolo ed esportazioni
    # Bordo d'uscita: spessore costante lungo l'apertura [mm], 0 = quello del profilo
    bordo_ala: float = 0.0
    bordo_coda: float = 0.0
    # Parti mobili dell'ala
    flap_corda: float = 25.0       # [% corda]
    flap_termica: float = 3.0      # [gradi], positivo = giù
    flap_crociera: float = 0.0
    flap_veloce: float = -2.0
    flap_da: float = 0.0           # [% semiala]
    flap_a: float = 55.0           # non oltre l'inizio degli alettoni
    alettone_da: float = 55.0      # [% semiala]
    alettone_a: float = 98.0
    alettone_gradi: float = 20.0
    flap_interni: bool = False     # solo senza coda: flap tra la radice e gli elevoni, in `flap_da`-`flap_a`
    alettoni_flap: bool = True     # con i flap delle fasi di volo si muovono anche gli alettoni; falso = solo i flap (senza coda non conta)
    senza_alettoni: bool = False   # ala senza alettoni né flap: si vira con direzionale e diedro (non vale senza coda)
    # Aerofreni a lama sul dorso; ci sono se freni_a > freni_da
    freni_da: float = 0.0          # [% semiala]
    freni_a: float = 0.0
    freni_pos: float = 55.0        # bordo davanti, dove sta la cerniera [% corda]
    freni_corda: float = 30.0      # larghezza della lama [mm]
    freni_gradi: float = 80.0      # apertura massima
    # Fusoliera
    fus_lunghezza: float = 1250.0
    fus_larghezza: float = 55.0
    fus_altezza: float = 65.0
    fus_larg_ala: float = 0.0      # larghezza a metà della corda di radice dell'ala [mm], 0 = quella della forma
    fus_larg_deriva: float = 0.0   # lo stesso alla deriva (o alla coda a V)
    fus_trave: float = 18.0
    x_ala: float = 330.0           # dal naso al bordo d'attacco alla radice
    z_ala: float = 25.0            # ala sopra l'asse fusoliera
    fus_forma: str = "Baccello e trave"
    fus_dis: dict = field(default_factory=dict)         # stazioni di una fusoliera ricalcata (vedi ricalco.py), usate con la forma RICALCATA
    fus_parete: float = 1.5        # [mm], tolta allo spazio per i componenti
    # Coda
    config: str = "Classica"
    deriva_tipo: str = "Centrale"  # per canard e senza coda
    braccio_v: float = 0.30        # braccio della deriva centrale per canard e senza coda, frazione della fusoliera
    deriva_fissa: bool = False     # senza direzionale: si vira con i soli alettoni o elevoni
    coda_tipo: str = "Convenzionale"
    coda_auto: bool = True
    tutto_mobile: bool = False
    diedro_vcoda: float = 0.0      # coda a V: angolo di ogni pannello sull'orizzontale [gradi], 0 = automatico
    vht: float = 0.50
    vvt: float = 0.02
    braccio: float = 0.65          # frazione della fusoliera
    pianta_h: str = "Trapezia"     # forma del piano orizzontale, del canard o dei pannelli a V
    pianta_v: str = "Trapezia"     # forma della deriva
    # Con la pianta "Spline": punti di controllo della corda (posizioni, corde), in frazioni di semiapertura e corda di radice
    curva_h: list = field(default_factory=lambda: [[0, 0.5523, 1, 1], [1, 1, 0.5523, 0.10]])
    curva_v: list = field(default_factory=lambda: [[0, 0.5523, 1, 1], [1, 1, 0.5523, 0.10]])
    ar_h: float = 5.0
    lam_h: float = 0.7
    ar_v: float = 1.5
    lam_v: float = 0.6
    freccia_h: float = 0.0         # della linea dritta: 25% corda nei trapezi, cerniera nelle altre piante [gradi]
    freccia_v: float = 0.0
    deriva_x: float = 0.0          # deriva più indietro dello stabilizzatore (tra i 25% CMA) [mm], solo classica
    eq_corda: float = 0.43
    dir_corda: float = 0.40
    profilo_coda: str = "naca0008"
    bh: float = 420.0              # misure manuali (coda_auto = False)
    crh: float = 95.0
    cth: float = 70.0
    bv: float = 180.0
    crv: float = 140.0
    ctv: float = 85.0
    # Bilanciamento
    ms: float = 10.0               # margine statico voluto [% CMA]
    cg_auto: bool = True
    cg: float = 70.0               # dal bordo d'attacco alla radice [mm] se cg_auto = False
    carrello: float = 0.0          # passo carrello triciclo [mm], 0 = assente
    carrello_tipo: str = "Fisso"   # voce di CARRELLI; conta solo con il motore. Il retrattile frena solo da aperto
    # Motore
    motore: bool = False
    spinta: float = 800.0          # statica [g]
    elica_passo: float = 6.0       # [pollici]
    elica_giri: float = 8000.0
    elica_d: float = 0.0           # diametro [pollici], 0 = stimato da spinta e giri
    # Ventola intubata al posto dell'elica: `spinta` ed `elica_giri` sono i suoi, quelli dichiarati a tutto gas e da ferma
    ventola_d: float = 0.0         # diametro della girante [mm], 0 = elica
    ventola_a: float = 65.0        # corrente a tutto gas, da ferma [A]
    mot_kv: float = 0.0            # [giri/min/V], 0 = gruppo motore non ancora scelto
    mot_r: float = 50.0            # resistenza [mΩ]
    mot_i0: float = 1.0            # corrente a vuoto [A]
    mot_imax: float = 30.0
    mot_massa: float = 100.0       # [g]
    bat_celle: int = 3
    bat_mah: float = 2200.0
    bat_r: float = 4.0             # resistenza di ogni cella [mΩ]
    # Misure e versioni
    misure: dict = field(default_factory=dict)          # pesi e punti di volo misurati (vedi taratura.py)
    versioni: list = field(default_factory=list)        # [{nome, dati}]: altre versioni del progetto da confrontare
    # Costruzione
    costruzione: str = COSTRUZIONI[0]
    rivestimento: float = 0.0      # spessore del rivestimento dell'ala [mm], tolto da centine e nuclei
    passo_centine: float = 60.0    # [mm]
    taglio_scarto: float = 0.3     # quanto i tratti tagliati a filo possono scostarsi dalla forma [mm]
    taglio_minimo: float = 10.0    # tratto più corto che si vuole tagliare [mm]
    # Servi
    servi_v: float = 0.0           # velocità di verifica [m/s], 0 = automatica
    servi_sicurezza: float = 2.0
    servi_leve: dict = field(default_factory=dict)      # superficie -> [corsa gradi, leva servo mm, squadretta mm, n. servi]
    # Masse
    componenti: list = field(default_factory=list)      # [nome, massa g, x dal naso mm, lungh., largh., alt., z mm]
    densita_coda: float = 9.0      # [g/dm²]
    densita_fus: float = 11.0      # [g/dm²] di superficie esterna
    zavorra_x: float = 25.0        # posizione della zavorra dal naso [mm]
    # Struttura
    n_max: float = 10.0            # fattore di carico
    sic_strutt: float = 1.5
    long_tipo: str = "Solette + anima"
    long_mat: str = "Carbonio pultruso"
    long_pos: float = 30.0         # [% corda]
    long_larg: float = 6.0         # [mm]
    long_sp_r: float = 1.0         # spessore soletta alla radice [mm]
    long_sp_e: float = 0.5
    tubo_d: float = 10.0
    tubo_di: float = 8.0
    bai_mat: str = "Acciaio armonico"
    bai_d: float = 8.0
    bai_l: float = 120.0           # inserimento in ogni semiala [mm]
    bai_y: float = 0.0             # posizione del giunto [mm]
    riv_mat: str = "Balsa"
    riv_zona: str = "Tutta l'ala"
    nucleo: str = "Vuoto o centine"
    anima_sp: float = 0.8          # anima tra le solette, solo per il disegno [mm]
    cg_sez: float = 42.0           # baricentro della sezione alare [% corda]
    profili_personali: dict = field(default_factory=dict)
    stampi: dict = field(default_factory=dict)          # {superficie: misure dello stampo} scelte dall'utente (vedi stampo.py): non toccano il calcolo
    miscele: dict = field(default_factory=dict)         # miscele della radio usate nel simulatore (vedi `MISCELE` in simulatore.py): non toccano il calcolo
    ricalco: dict = field(default_factory=dict)         # immagini e contorni ricalcati, per riprenderli (vedi ricalco.py): non toccano il calcolo
    altro: dict = field(default_factory=dict)           # voci del file che questo programma non usa (vedi il ramo «costruzione»): si riscrivono uguali

    @property
    def apertura(self):
        return 2 * self.sezioni[-1].y

    def scala_apertura(self, b):
        k = b / self.apertura
        for s in self.sezioni:
            s.y *= k
        if self.pianta == "Curva":
            from .pianta import aggiorna
            aggiorna(self)

    def flap_tipici(self):
        """Flap dal fianco della fusoliera, con 5 mm di aria, fino agli alettoni."""
        self.flap_da = float(min(math.ceil(100 * ((0 if self.fus_larg_ala else self.fus_larghezza / 2) + 5) / self.sezioni[-1].y), self.alettone_da))
        self.flap_a = self.alettone_da

    def verifica(self) -> list[str]:
        """Errori che impediscono il calcolo."""
        e, s = [], self.sezioni
        if len(s) < 2:
            return [tr("Servono almeno due sezioni alari.")]
        if abs(s[0].y) > 1e-6:
            e.append(tr("La prima sezione deve essere alla radice (y = 0)."))
        if any(b.y - a.y < 1 for a, b in zip(s, s[1:])):
            e.append(tr("Le sezioni devono avere distanze y crescenti."))
        if self.pianta != "Curva" and any(q.corda < 10 for q in s):
            e.append(tr("Ogni corda deve essere di almeno 10 mm."))
        if self.config == "Classica" and self.coda_tipo == "A V" and self.diedro_vcoda and not 20 <= self.diedro_vcoda <= 60:
            e.append(tr("L'angolo della coda a V deve essere tra 20 e 60 gradi, oppure 0 per quello automatico."))
        if self.pianta == "Curva":
            x, y = self.pianta_x, self.pianta_y
            if len(x) != len(y) or len(x) < 3 or x[-1] != 1 or any(b < a for a, b in zip(x, x[1:])) or min(y) <= 0:
                e.append(tr("La curva dell'ala non è valida: i punti devono andare dalla radice alla punta, con corde positive."))
            if not self.pianta_dis.get("ba") and self.pianta_corda * y[-1] < 5:
                e.append(tr("La corda alla punta è inferiore a 5 mm."))
        if self.senza_coda and self.alettone_a - self.alettone_da < 10:
            e.append(tr("Gli elevoni devono coprire almeno il 10% della semiala: senza coda sono l'unico comando di beccheggio. Correggi inizio e fine nel riquadro «Flap e alettoni»."))
        if not self.senza_coda and self.coda_auto and self.vht <= 0:
            e.append(tr("Con un piano orizzontale il volume Vht deve essere maggiore di zero: impostalo nel riquadro «Piani di coda» (di solito 0,5)."))
        if self.massa <= 0:
            e.append(tr("La massa deve essere positiva."))
        if self.fus_lunghezza <= 0 or self.fus_larghezza <= 0 or self.fus_altezza <= 0 or min(self.fus_larg_ala, self.fus_larg_deriva) < 0:
            e.append(tr("Le dimensioni della fusoliera devono essere positive."))
        return e

    def applica_categoria(self, nome):
        c = CATEGORIE[nome]
        self.categoria = nome
        self.config = c.get("config", "Classica")
        self.n_max = CARICHI[nome]
        self.vht, self.vvt, self.braccio = c["vht"], c["vvt"], c["braccio"]
        self.eq_corda, self.dir_corda, self.ms = c["eq"], c["dir"], c["ms"]
        self.ncrit, self.motore = c["ncrit"], c["motore"]
        if bool(c.get("ventola")) != self.ventola:
            self.ventola_d = c.get("ventola", 0.0)

    @property
    def sportivo(self):
        return self.categoria in SPORTIVI

    @property
    def flap_atterraggio(self):
        """Modelli dal carico alare alto: nella fase lenta i flap scendono parecchio, per decollo e atterraggio."""
        return self.ventola or self.categoria == "Warbird"

    @property
    def con_ruote(self):
        """I modelli a motore hanno le ruote, tranne i motoalianti e quelli che atterrano sulla pancia."""
        return self.motore and self.categoria != "Motoaliante" and self.carrello_tipo != "Assente"

    @property
    def ventola(self):
        """Motore con ventola intubata invece dell'elica."""
        return self.motore and self.ventola_d > 0

    @property
    def area_ventola(self):
        """Area spazzata dalla girante [m²], tolto il mozzo."""
        return PIENA * math.pi / 4 * (self.ventola_d / 1000) ** 2

    @property
    def v_spinta(self):
        """Velocità [m/s] a cui la spinta si annulla: passo per giri con l'elica, velocità del getto con la ventola.

        La ventola prende aria a V e la butta a Ve: spinta = portata x (Ve - V), e da ferma rho A Ve². La spinta dichiarata dà quindi anche il getto."""
        if self.ventola:
            return math.sqrt(self.spinta / 1000 * 9.80665 / (1.225 * self.area_ventola))
        return self.elica_passo * 0.0254 * self.elica_giri / 60

    @property
    def senza_coda(self):
        return self.config == "Senza coda"

    def a_dict(self):
        return asdict(self)

    @classmethod
    def da_dict(cls, d):
        noti = {f.name for f in fields(cls)}
        d = {**{k: v for k, v in d.items() if k in noti}, "altro": {**d.get("altro", {}), **{k: v for k, v in d.items() if k not in noti}}}
        d["fus_forma"] = FORME_VECCHIE.get(d.get("fus_forma"), d.get("fus_forma", cls.fus_forma))
        if d.get("riv_zona", cls.riv_zona) not in ZONE:
            d["riv_zona"] = ZONE[1]                                   # zone scelte a mano: per la torsione conta al più il cassone
        d.setdefault("flap_a", d.get("alettone_da", cls.alettone_da))     # prima i flap finivano sempre dove iniziano gli alettoni
        d["sezioni"] = [Sezione(**s) for s in d.get("sezioni", [])]
        return cls(**d)

    def copia(self):
        return self.da_dict(json.loads(json.dumps(self.a_dict())))

    def salva(self, percorso):
        Path(percorso).write_text(json.dumps({**self.altro, **{k: v for k, v in self.a_dict().items() if k != "altro"}}, indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def apri(cls, percorso):
        return cls.da_dict(json.loads(Path(percorso).read_text(encoding="utf-8")))



def esempio(categoria="Aliante da termica") -> Progetto:
    """Punto di partenza ragionevole per ogni categoria."""
    S = Sezione
    p = Progetto()
    if categoria == "Aliante da termica":
        p.sezioni = [S(0, 210, 0, 2, 0, "ag35"), S(550, 200, 4, 6, 0, "ag35"),
                     S(850, 165, 18, 8, 0, "ag36"), S(1000, 110, 42, 0, 0, "ag37")]
    elif categoria == "Aliante RES":
        # Misure nel mezzo dei modelli in commercio (Wiki, Eli, Fresh, Miria, RESCO): 2 m, 34-36,7 dm², 112-130 cm, da 370 a 440 g, AG36 e simili, diedro equivalente 11-12°.
        # Lama degli aerofreni, masse dei componenti e volumi di coda sono stime
        p = Progetto(nome=tr("Nuovo RES"), massa=450, densita_ala=6.8, densita_coda=5.0, densita_fus=8.5, fus_lunghezza=1200, fus_larghezza=40, fus_altezza=46, fus_trave=12, x_ala=330, z_ala=20,
                     flap_termica=0, flap_veloce=0, senza_alettoni=True, freni_da=8, freni_a=38, profilo_coda="naca0006", ar_h=5.0, fus_parete=1.5,
                     long_larg=5, bai_d=6, bai_l=80, zavorra_x=20)
        p.sezioni = [S(0, 200, 0, 6, 0, "ag35"), S(500, 192, 4, 11, 0, "ag36"), S(800, 158, 18, 16, 0, "ag36"), S(1000, 100, 45, 0, 0, "ag37")]
    elif categoria == "Aliante veloce / pendio":
        p = Progetto(nome=tr("Nuovo pendio"), massa=1750, densita_ala=35, fus_lunghezza=1250, x_ala=340,
                     coda_tipo="A V", pianta_h="Ellittica", pianta_v="Ellittica", flap_termica=3, flap_veloce=-2, pianta="Curva", pianta_corda=220,
                     pianta_x=[0.0, 0.55, 1.0, 1.0], pianta_y=[1.0, 1.0, 0.584, 0.10])
        p.sezioni = [S(0, 220, 0, 1.5, 0, "mh32"), S(550, 200, 6, 1.5, 0, "mh32"), S(1050, 22, 148, 0, 0, "mh30")]
        p.scala_apertura(2100)
    elif categoria == "Motoaliante":
        p = Progetto(nome=tr("Nuovo motoaliante"), massa=1500, densita_ala=19, fus_forma="Baccello con motore", spinta=1300, elica_passo=6, elica_giri=7500)
        p.x_ala = 285
        p.sezioni = [S(0, 215, 0, 2, 0, "sd7037"), S(600, 205, 4, 5, 0, "sd7037"),
                     S(900, 165, 18, 5, 0, "sd7037"), S(1050, 110, 42, 0, 0, "sd7037")]
    elif categoria == "Acrobatico":
        p = Progetto(nome=tr("Nuovo acrobatico"), massa=1700, densita_ala=17, fus_lunghezza=1150, fus_larghezza=95,
                     fus_altezza=150, fus_trave=30, x_ala=290, z_ala=0, spinta=2600, elica_passo=7, elica_giri=9000,
                     flap_termica=0, flap_veloce=0, alettone_da=10, alettone_a=98, alettone_gradi=20, profilo_coda="naca0010", ar_h=3.5)
        p.sezioni = [S(0, 330, 0, 0, 0, "naca0014"), S(600, 200, 65, 0, 0, "naca0013")]
    elif categoria == "Tuttala":
        p = Progetto(nome=tr("Nuova tuttala"), massa=900, densita_ala=20, fus_lunghezza=430, fus_larghezza=60, fus_altezza=60, fus_trave=20,
                     fus_forma="Gondola", x_ala=180, z_ala=10, flap_corda=22, flap_termica=0, flap_veloce=0, alettone_da=45, alettone_a=98, alettone_gradi=15,
                     deriva_tipo="Alle estremità", ar_v=1.6, lam_v=0.6)
        p.sezioni = [S(0, 230, 0, 1, 0, "mh60"), S(800, 150, 290, 0, -3, "mh60")]
    elif categoria == "Tuttala dritta":
        # Pianta trapezia (o ellittica: `crea`) con il 25% della corda dritto, quindi senza freccia. Allungamento 7,6, diedro 2°, fusoliera e deriva fissa
        # hanno le proporzioni di un modello volante, il Foffo di jimyjamaica, tuttala da pendio da 760 mm. Qui è a 1500 mm: più piccola, in punta il Reynolds è troppo basso per fidarsi delle polari. Masse, elevoni e baricentro sono stime.
        # Rispetto all'originale la deriva è una volta e mezza e il muso più corto, con del piombo in punta: con le sue misure scodinzolava e il beccheggio lento non si smorzava
        p = Progetto(nome=tr("Nuova tuttala dritta"), massa=907, densita_ala=18, fus_lunghezza=670, fus_larghezza=50, fus_altezza=59, fus_trave=28,
                     fus_forma="Affusolata", x_ala=167, z_ala=10, flap_corda=26, flap_termica=0, flap_veloce=0, alettone_da=25, alettone_a=95, alettone_gradi=12,
                     pianta_corda=250, pianta_rif=25, pianta_rif_e=25, deriva_fissa=True, braccio_v=0.5045, ar_v=1.12)
        p.sezioni = [S(0, 254, 0, 2, 0, "PW51i"), S(750, 140, 28.5, 0, 0, "PW51i")]
    elif categoria == "Jet EDF":
        # Jet sportivo da 70 mm. Allungamento, carico alare e lunghezza stanno tra quelli dei modelli in commercio (FMS Futura 64 e Avanti 90, XFly Sirius 80);
        # freccia, spessori, posizione della ventola e masse dei componenti sono stime. In più di resistenza: prese d'aria, sportelli e fessure; il carrello è contato a parte
        p = Progetto(nome=tr("Nuovo jet"), massa=1790, densita_ala=17, densita_fus=9.5, fus_lunghezza=1110, fus_larghezza=108, fus_altezza=118, fus_trave=62, fus_forma="Jet EDF", x_ala=430, z_ala=-12,
                     resistenza_extra=25, spinta=2240, elica_giri=40800, ventola_d=70, ventola_a=65, mot_kv=2300, mot_imax=75, mot_massa=178, bat_celle=6, bat_mah=4000, bat_r=3,
                     flap_corda=26, flap_termica=12, flap_veloce=0, alettone_da=55, alettone_a=96, alettone_gradi=13, profilo_coda="naca0008", ar_h=3.6, lam_h=0.6, ar_v=1.2, lam_v=0.5)
        # Punta larga, svergolo e profilo del 12%: con profili sottili, tirando a fondo in velocità, fa un tonneau di scatto invece di cedere
        p.sezioni = [S(0, 237, 0, 2, 0, "naca2412"), S(500, 155, 105, 0, -2.5, "naca2412")]
    elif categoria == "Warbird":
        # Caccia a elica della seconda guerra, senza riprodurne uno. Allungamento e rastremazione stanno tra quelli dei veri (5,5-6 e circa 0,5), il carico alare tra quelli dei modelli da 1,4 m.
        # Svergolo e punta larga più che sul vero: a questi Reynolds la punta stalla presto. Masse e profili sono stime
        p = Progetto(nome=tr("Nuovo warbird"), massa=2300, densita_ala=22, densita_fus=9.5, fus_lunghezza=1150, fus_larghezza=115, fus_altezza=205, fus_trave=22, fus_forma="Warbird", x_ala=235, z_ala=-55,
                     spinta=2700, elica_passo=8, elica_giri=8500, flap_corda=24, flap_termica=15, flap_veloce=0, alettone_da=55, alettone_a=96, alettone_gradi=14, profilo_coda="naca0009",
                     ar_h=4.0, lam_h=0.6, ar_v=1.5, lam_v=0.5, carrello_tipo="Retrattile")
        p.sezioni = [S(0, 312, 0, 5, 0, "naca2414"), S(700, 172, 40, 0, -2.5, "naca2412")]
    elif categoria == "Delta":
        p = Progetto(nome=tr("Nuovo delta"), massa=900, densita_ala=14, fus_lunghezza=620, fus_larghezza=60, fus_altezza=65, fus_trave=45,
                     fus_forma="Scatolata", x_ala=110, z_ala=0, spinta=1100, elica_passo=6, elica_giri=11000, flap_corda=16, flap_termica=0,
                     flap_veloce=0, alettone_da=12, alettone_a=95, alettone_gradi=20, braccio_v=0.30, ar_v=1.2, lam_v=0.5, profilo_coda="naca0008")
        p.sezioni = [S(0, 480, 0, 0, 0, "naca0008"), S(420, 170, 290, 0, -2, "naca0008")]
    elif categoria == "Canard":
        p = Progetto(nome=tr("Nuovo canard"), massa=1150, densita_ala=15, fus_lunghezza=1080, fus_larghezza=75, fus_altezza=85, fus_trave=50,
                     fus_forma="Scatolata", x_ala=590, z_ala=0, spinta=1300, elica_passo=6, elica_giri=8500, flap_termica=0, flap_veloce=0,
                     alettone_da=55, profilo_coda="clarky", ar_h=6, lam_h=0.8, braccio_v=0.185, ar_v=2.0)   # deriva snella e avanzata: dietro gira l'elica
        p.sezioni = [S(0, 230, 0, 1, 0, "sd7037"), S(650, 170, 130, 0, -1, "sd7037")]
    else:
        p = Progetto(nome=tr("Nuovo trainer"), massa=1400, densita_ala=15, fus_lunghezza=1050, fus_larghezza=90,
                     fus_altezza=110, fus_trave=45, x_ala=260, z_ala=50, spinta=1300, elica_passo=5, elica_giri=8500,
                     flap_termica=0, flap_veloce=0, alettone_da=55, profilo_coda="naca0009", ar_h=4.0)
        p.sezioni = [S(0, 240, 0, 3, 0, "clarky"), S(700, 240, 0, 0, -1.5, "clarky")]
    p.applica_categoria(categoria)
    from .masse import componenti_tipici
    forme = {"Acrobatico": "Acrobatica", "Trainer / divertimento": "Scatolata", "Aliante veloce / pendio": "F3F"}
    p.fus_forma = forme.get(categoria, p.fus_forma)
    lista = {"Aliante da termica": ("Balsa", 1.5), "Aliante RES": ("Balsa", 1.0), "Aliante veloce / pendio": ("Carbonio ±45°", 0.2), "Motoaliante": ("Balsa", 1.5),
             "Acrobatico": ("Balsa", 1.5), "Trainer / divertimento": ("Balsa", 1.5), "Warbird": ("Balsa", 1.5), "Tuttala": ("Vetro ±45°", 0.15), "Tuttala dritta": ("Vetro ±45°", 0.10),
             "Jet EDF": ("Balsa", 1.5), "Delta": ("Balsa", 2.0), "Canard": ("Balsa", 1.5)}
    p.riv_mat, p.rivestimento = lista[categoria]
    if categoria in ("Aliante veloce / pendio", "Tuttala", "Tuttala dritta", "Jet EDF"):
        p.nucleo = "XPS"
    p.componenti = componenti_tipici(p)
    if categoria in CORSE_CODA:
        from .servi import PREDEFINITI
        p.servi_leve = {n: [float(g), *PREDEFINITI[n][1:]] for n, g in zip(("Equilibratore", "Direzionale"), CORSE_CODA[categoria])}
    p.flap_tipici()
    return p

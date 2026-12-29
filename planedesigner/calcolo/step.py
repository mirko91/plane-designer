"""Esportazione STEP (AP214) di ala e piani di coda con solidi B-rep veri, tramite OpenCascade.

Le superfici sono quelle di `superfici.py`, scritte così come sono: poche facce lisce, con dorso, ventre e bordo d'uscita distinti. I due lati sono
l'uno lo specchio esatto dell'altro. Ogni parte ha il suo nome nell'albero del CAD. Unità: mm. Assi: x verso la coda, y a destra, z in alto, origine sul naso.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..lingua import maiuscola, pezzo, tr
from . import superfici as Q
from .avanzamento import nessuno, tratto
from .esporta import geometria_longherone
from .fusoliera import anelli, posizioni
from .mobili import _smusso, superficie_ala, superficie_coda
from .prestazioni import Risultati, tratti_mobili
from .servi import parte_ala, parte_coda

COLORI = dict(ala=(0.80, 0.86, 0.92), mobile=(0.44, 0.70, 0.95), coda=(0.95, 0.68, 0.45), fusoliera=(0.62, 0.70, 0.78), struttura=(0.20, 0.20, 0.22), riferimento=(0.85, 0.20, 0.20))
MOBILI = ["Ala e coda intere, senza tagli", "Superfici mobili separate", "Senza superfici mobili"]
LATI = ["Un solo solido da punta a punta", "Due metà separate", "Solo la metà destra"]
CUCITURA = 1e-3                                                       # i bordi in comune coincidono già: basta un micron [mm]


class ErroreStep(ValueError):
    pass


def _occ():
    try:
        from OCP.Message import Message, Message_Gravity
        for q in Message.DefaultMessenger_s().Printers():
            q.SetTraceLevel(Message_Gravity.Message_Fail)              # niente statistiche nel terminale
    except ImportError as e:
        raise ErroreStep(tr("Manca la libreria OpenCascade. Chiudi l'app e riaprila con avvia.command: la installa da solo.")) from e


def _spline(punti, par, chiusa=False):
    """Curva B-spline C2 che passa per i punti; stessi parametri in ogni sezione = superfici leggere."""
    from OCP.GeomAPI import GeomAPI_Interpolate
    from OCP.gp import gp_Pnt
    from OCP.collections import HArray1_double, HArray1_gp_Pnt
    n = len(punti)
    P, U = HArray1_gp_Pnt(1, n), HArray1_double(1, len(par))
    for i, q in enumerate(punti):
        P.SetValue(i + 1, gp_Pnt(*map(float, q)))
    for i, u in enumerate(par):
        U.SetValue(i + 1, float(u))
    g = GeomAPI_Interpolate(P, U, chiusa, 1e-7)
    g.Perform()
    if not g.IsDone():
        raise ErroreStep(tr("Una sezione non si può descrivere con una curva regolare."))
    return g.Curve()


def _filo(*spigoli):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeWire
    w = BRepBuilderAPI_MakeWire()
    for e in spigoli:
        w.Add(e)
    if not w.IsDone():
        raise ErroreStep(tr("Il contorno di una sezione non si chiude."))
    return w.Wire()


def _loft(fili, rigata):
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.ShapeFix import ShapeFix_Solid
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    l = BRepOffsetAPI_ThruSections(True, rigata, 1e-5)
    l.CheckCompatibility(False)
    for f in fili:
        l.AddWire(f)
    l.Build()
    if not l.IsDone():
        raise ErroreStep(tr("La superficie tra le sezioni non si chiude."))
    s = l.Shape()
    if not BRepCheck_Analyzer(s).IsValid():
        ex = TopExp_Explorer(s, TopAbs_SOLID)
        fx = ShapeFix_Solid(TopoDS.Solid(ex.Current()))
        fx.Perform()
        s = fx.Solid()
    return _orienta(s)


def _orienta(s):
    if volume(s) < 0:
        s = s.Reversed()
    return s


def volume(s):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(s, g, 1e-4)          # senza tolleranza l'integrale sulle spline è impreciso
    return g.Mass()


# ------------------------------------------------------------------ dalle B-spline ai solidi
def _nodi(U, g):
    """Nodi e molteplicità per OpenCascade da un vettore di nodi pieno."""
    from OCP.collections import Array1_double, Array1_int
    u, m = np.unique(np.round(U, 12), return_counts=True)
    A, B = Array1_double(1, len(u)), Array1_int(1, len(u))
    for i, (a, b) in enumerate(zip(u, m)):
        A.SetValue(i + 1, float(a))
        B.SetValue(i + 1, int(b))
    return A, B


def _faccia(P, U, gu, W, gw):
    """Faccia di una superficie B-spline: punti di controllo P[u, w, xyz]."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.Geom import Geom_BSplineSurface
    from OCP.collections import Array2_gp_Pnt
    from OCP.gp import gp_Pnt
    A = Array2_gp_Pnt(1, P.shape[0], 1, P.shape[1])
    for i, riga in enumerate(P.tolist()):
        for j, q in enumerate(riga):
            A.SetValue(i + 1, j + 1, gp_Pnt(*q))
    (ku, mu), (kw, mw) = _nodi(U, gu), _nodi(W, gw)
    return BRepBuilderAPI_MakeFace(Geom_BSplineSurface(A, ku, kw, mu, mw, gu, gw, False, False), 1e-6).Face()


def _curva(P, U, g, parte=()):
    """Spigolo dalla B-spline; `parte` = (inizio, fine) nel parametro per prenderne solo un tratto."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.Geom import Geom_BSplineCurve
    from OCP.collections import Array1_gp_Pnt
    from OCP.gp import gp_Pnt
    A = Array1_gp_Pnt(1, len(P))
    for i, q in enumerate(P.tolist()):
        A.SetValue(i + 1, gp_Pnt(*q))
    return BRepBuilderAPI_MakeEdge(Geom_BSplineCurve(A, *_nodi(U, g), g, False), *parte).Edge()


def _specchia(s):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf
    t = gp_Trsf()
    t.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0)))
    return BRepBuilderAPI_Transform(s, t, True).Shape()


def _facce(g, radice=True):
    """Facce di una superficie: dorso, ventre e bordo d'uscita di ogni pezzo, più la chiusura d'estremità e, se richiesta, quella di radice."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    k = Q.GRADO
    kk, su = Q._meta(g.K, 1)
    giu = Q._meta(g.K, -1)[1]
    U, out = Q._nodi_pieni(kk), []
    for V, W, gw in g.pezzi:
        D, B = (np.einsum("ij,wjx->iwx", M, V) for M in (su, giu))
        out += [_faccia(D, U, k, W, gw), _faccia(B, U, k, W, gw), _faccia(np.stack([D[-1], B[-1]]), [0, 0, 1, 1], 1, W, gw)]
    for V, serve in ((g.pezzi[0][0][0], radice), (g.pezzi[-1][0][-1], True)):
        if serve:
            d, b = su @ V, giu @ V
            f = BRepBuilderAPI_MakeFace(_filo(_curva(d, U, k), _curva(np.stack([d[-1], b[-1]]), [0, 0, 1, 1], 1), _curva(b, U, k)), True)
            if not f.IsDone():
                raise ErroreStep(tr("Non riesco a chiudere l'estremità di {}.", g.nome))
            out.append(f.Face())
    return out


def _cuci(facce, nome):
    """Un solido chiuso dalle sue facce; se resta un bordo aperto è un errore, non un file sbagliato."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    c = BRepBuilderAPI_Sewing(CUCITURA)
    for f in facce:
        c.Add(f)
    c.Perform()
    ex = TopExp_Explorer(c.SewedShape(), TopAbs_SHELL)
    if c.NbFreeEdges() or not ex.More():
        raise ErroreStep(tr("La superficie di {} non si chiude: semplifica la pianta, soprattutto vicino all'estremità.", nome))
    s = _orienta(BRepBuilderAPI_MakeSolid(TopoDS.Shell(ex.Current())).Solid())
    if not BRepCheck_Analyzer(s).IsValid():
        raise ErroreStep(tr("Il solido di {} non è valido: prova a semplificare la pianta o a cambiare profilo.", nome))
    return s


def _fusoliera(p, ns=22, k=24):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    t = posizioni(ns, 0.02 ** 1.6)
    fili = []
    for x, A in zip(t, 1000 * anelli(p, t, k)):
        P = np.concatenate([np.full((k, 1), x * p.fus_lunghezza), A], 1)
        fili.append(_filo(BRepBuilderAPI_MakeEdge(_spline(P, np.arange(k + 1) / k, True)).Edge()))
    return _loft(fili, False)


def _poligono(P):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon
    from OCP.gp import gp_Pnt
    w = BRepBuilderAPI_MakePolygon()
    for q in P:
        w.Add(gp_Pnt(*map(float, q)))
    w.Close()
    return w.Wire()


def _cilindro(a, b, d, di=0.0):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    v = np.asarray(b, float) - a
    ax = gp_Ax2(gp_Pnt(*map(float, a)), gp_Dir(*map(float, v)))
    s = BRepPrimAPI_MakeCylinder(ax, d / 2, float(np.linalg.norm(v))).Shape()
    return BRepAlgoAPI_Cut(s, BRepPrimAPI_MakeCylinder(ax, di / 2, float(np.linalg.norm(v))).Shape()).Shape() if di > 0 else s


def _struttura(r):
    """Solette o tubo del longherone e baionetta, alla posizione scelta."""
    p, G, out = r.m.p, geometria_longherone(r), []
    for lato, sg in (("destro", 1), ("sinistro", -1)):
        v, dy = np.array([1, sg, 1]), np.array([0, G.y0, 0])
        if p.long_tipo == "Tubo":
            out += [(f"tubo longherone {lato} {i + 1}", _cilindro((A + dy) * v, (B + dy) * v, p.tubo_d, p.tubo_di)) for i, A, B in G.tubi]
        else:
            L = p.long_larg / 2
            yy = np.append(G.y[G.y < G.fine - 0.5], G.fine)            # le punte arrotondate restano senza
            lungo = lambda alto: (np.interp(yy, G.y, G.x), yy, np.interp(yy, G.y, alto), np.interp(yy, G.y, G.sp))
            for nome, alto in (("superiore", G.z + G.su), ("inferiore", G.z + G.giu + G.sp)):
                fili = [_poligono([(x + dx, sg * (y + G.y0), q) for dx, q in ((-L, z), (L, z), (L, z - t), (-L, z - t))]) for x, y, z, t in zip(*lungo(alto))]
                out.append((f"soletta {nome} {lato}", _loft(fili, True)))
    for lato, sg in (("destra", 1), ("sinistra", -1)):
        out.append((f"baionetta {lato}", _cilindro(*((P + [0, G.y0, 0]) * [1, sg, 1] for P in G.bai), p.bai_d)))
    return out


# ------------------------------------------------------------------ superfici mobili
def _dritti(P, tolleranza=0.02):
    """Indici dei punti che servono a descrivere una spezzata: quelli allineati si tolgono, così una cerniera dritta è una faccia sola."""
    tieni, coda = {0, len(P) - 1}, [(0, len(P) - 1)]
    while coda:
        a, b = coda.pop()
        if b - a < 2:
            continue
        w = (P[a + 1:b, :1] - P[a, 0]) / max(P[b, 0] - P[a, 0], 1e-9)
        d = np.linalg.norm(P[a + 1:b] - (P[a] + w * (P[b] - P[a])), axis=1)
        if d.max() > tolleranza:
            k = a + 1 + int(d.argmax())
            tieni.add(k)
            coda += [(a, k), (k, b)]
    return sorted(tieni)


def _blocco(q, a, b, gradi, gioco):
    """Spazio dietro la cerniera tra a e b [mm]: contiene la parte mobile. Con `gradi` il fronte è smussato, sotto la cerniera che sta sul dorso.

    a < 0 o b oltre l'estremità = il blocco sporge, per tagliare anche la chiusura."""
    t, H = np.tan(np.radians(gradi)), 60 + q.corda(0) / 4
    dentro = q.s[(q.s > a + 0.5) & (q.s < b - 0.5)]
    ss = np.unique(np.r_[a, dentro, b])
    if len(q.s) > 12:                                                 # superfici curve: sezioni regolari, poi restano solo quelle che servono
        ss = np.linspace(a, b, 25)
    P = []
    for s in ss:
        c = float(np.clip(s, 0, q.b))
        P.append(q.cerniera(c) + q.verso(c) * (s - c))
    P, fili = np.array(P), []
    # Conta la posizione in pianta; l'altezza meno, perché sposta il taglio solo dove il fronte è inclinato
    for i in _dritti(np.column_stack([ss, P * [1, *((0.3, 0.3) if gradi else (0.1, 0.1))]])):
        c = float(np.clip(ss[i], 0, q.b))
        _, e1, e2 = q.piano(c)
        o, L = P[i] + gioco * e1, 300 + H * t + q.corda(0)
        fili.append(_poligono([o + H * e2, o, o + H * t * e1 - H * e2, o + L * e1 - H * e2, o + L * e1 + H * e2]))
    return _loft(fili, True)


def _solidi(s):
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    ex, out = TopExp_Explorer(s, TopAbs_SOLID), []
    while ex.More():
        out.append(_orienta(ex.Current()))
        ex.Next()
    return out


def _dividi(forma, blocco, nome, avanza=nessuno):
    """(solidi fuori dal blocco, solidi dentro), con un taglio solo. OpenCascade a volte lo salta senza dirlo: se non resta niente da una parte, o i
    volumi non tornano, si riprova con più tolleranza."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Splitter
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_IN
    from OCP.collections import List_TopoDS_Shape
    V, attrezzo = volume(forma), blocco()
    dentro_ = BRepClass3d_SolidClassifier(attrezzo)
    avanza(0.1, tr("Taglio {}", nome))
    for k, tolleranza in enumerate((0.0, 1e-3, 5e-3, 2e-2)):
        A, B = List_TopoDS_Shape(), List_TopoDS_Shape()
        A.Append(forma)
        B.Append(attrezzo)
        o = BRepAlgoAPI_Splitter()
        o.SetArguments(A)
        o.SetTools(B)
        o.SetFuzzyValue(tolleranza)
        o.Build()
        avanza((0.5, 0.7, 0.8, 0.9)[k], tr("Taglio {}", nome))
        fuori, dentro = [], []
        for s in _solidi(o.Shape()):
            g = GProp_GProps()
            BRepGProp.VolumeProperties_s(s, g, 1e-3)
            dentro_.Perform(g.CentreOfMass(), 1e-3)
            (dentro if dentro_.State() == TopAbs_IN else fuori).append(s)
        if fuori and dentro and abs(sum(map(volume, fuori + dentro)) - V) < 2e-4 * V + 1 and all(BRepCheck_Analyzer(s).IsValid() for s in fuori + dentro):
            return fuori, dentro
    raise ErroreStep(tr("Non riesco a separare {}: cambia di poco dove comincia o finisce, oppure esporta l'ala intera.", nome))


def _separa(r, q, intero, tratti, mobili, gioco, smussi, passo):
    """(parti fisse, [(nome, solido)]) di una superficie destra o di una deriva. tratti = [(nome della scheda Servi, nome nel file, a, b)] in mm."""
    fisse, out = [intero], []
    for servo, nome, a, b in tratti:
        fine, inizio = b >= q.b - 1e-6, a <= 1e-6
        fuori = q.b + 5 if fine else b
        intere = fisse[0]                                             # il pezzo più grande: gli altri sono ritagli già separati
        resto, tolti = _dividi(intere, lambda: _blocco(q, -5 if inizio else a, fuori, 0, 0), nome, passo())
        fisse = sorted((s for s in (*resto, *fisse[1:]) if volume(s) > 1), key=volume, reverse=True)
        if mobili == MOBILI[1]:
            # In mezzeria le due parti mobili si dividono il gioco; una deriva poggia sulla fusoliera e lo prende intero
            a1 = (a if not inizio else 0) + (gioco / 2 if inizio and q.ruolo != "v" else gioco)
            gradi = _smusso(r, q, servo, a, b) if smussi else 0
            _, pezzi = _dividi(intero, lambda: _blocco(q, a1 or -5, fuori if fine else b - gioco, gradi, gioco), nome, passo())
            pezzo = max(pezzi, key=volume)
            if volume(pezzo) > 1.001 * max(map(volume, tolti)):
                raise ErroreStep(tr("Il taglio di {} non è riuscito.", nome))
            out.append((nome, pezzo))
    return fisse, out


def _unisci(a, b):
    """Le due metà fisse in un solido solo, senza la faccia in mezzeria."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    s = _solidi(BRepAlgoAPI_Fuse(a, b).Shape())
    if len(s) != 1:
        raise ErroreStep(tr("Le due metà non si uniscono in mezzeria: esportale separate."))
    return s[0]


def _nome(base, lato):
    """«ala destra», «stabilizzatore destro»: dal nome del lato destro a quello chiesto."""
    return base if lato == "d" else base.replace("destra", "sinistra").replace("destro", "sinistro") if lato == "s" else base.replace(" destra", "").replace(" destro", "")


def parti(r: Risultati, bordo=0.4, ala=True, coda=True, fusoliera=False, struttura=False, riferimenti=False, lati=LATI[0], mobili=MOBILI[0], gioco=0.5, smussi=True, avanza=nessuno) -> list:
    """Elenco (nome, forma, colore). `lati`: una voce di LATI; `mobili`: una voce di MOBILI; `gioco` [mm] separa le superfici mobili da ala e coda;
    `smussi` ne inclina il fronte perché possano scendere."""
    _occ()
    p, t, out = r.m.p, r.m.t, []
    G = [g for g in Q.gusci(r, bordo) if (ala if g.ala else coda)]
    # Un passo per ogni superficie, uno per ogni taglio: sono i tagli a portare via il tempo
    tagli = 0 if mobili == MOBILI[0] else (2 if mobili == MOBILI[1] else 1) * sum(len(tratti_mobili(p)) if g.ala else 1 for g in G)
    totale, fatti = len(G) + tagli + fusoliera + struttura, [0]

    def passo():
        fatti[0] += 1
        return tratto(avanza, min((fatti[0] - 1) / totale, 1), min(fatti[0] / totale, 1))
    for g in G:
        passo()(0, maiuscola(pezzo(_nome(g.nome, "u"))))
        colore, uniti = COLORI["ala" if g.ala else "coda"], lati == LATI[0] and g.specchio and g.unibile
        aggiungi = lambda nome, s, c=colore: out.append((nome, s, c))
        f = None if g.ala else next(f for f in t.sup if g.nome.startswith(f.nome.lower()))
        intera = mobili == MOBILI[0] or f is not None and (p.deriva_fissa if f.ruolo == "v" else p.tutto_mobile)
        if intera and uniti:                                          # senza chiusura in mezzeria: le facce dei due lati si cuciono direttamente
            F = _facce(g, False)
            aggiungi(_nome(g.nome, "u"), _cuci(F + [_specchia(q) for q in F], g.nome))
            continue
        s = _cuci(_facce(g), g.nome)
        if intera:
            fisse, mosse = [s], []
        else:
            q = superficie_ala(r) if g.ala else superficie_coda(r, f)
            if g.ala:
                L = q.b
                tratti = [(parte_ala(p, a), parte_ala(p, a).lower() + " destro", a * L, b * L) for a, b in tratti_mobili(p)]
            else:
                servo = parte_coda(f.ruolo, t.tipo)
                lato = " destro" if g.specchio else ""
                tratti = [(servo, {"Pannello coda a V": "timone a V"}.get(servo, servo.lower()) + lato, 0.0, q.b)]
            fisse, mosse = _separa(r, q, s, tratti, mobili, gioco, smussi, passo)
        due = g.specchio and lati != LATI[2]
        if uniti:
            aggiungi(_nome(g.nome, "u"), _unisci(fisse[0], _specchia(fisse[0])))
            resto = fisse[1:]
        else:
            resto = fisse
        for lato in ("d", "s") if due else ("d",):
            verso = _specchia if lato == "s" else (lambda q: q)
            for i, q in enumerate(resto):
                aggiungi(_nome(g.nome, lato) + (f" {i + 1 + uniti}" if i + uniti else ""), _orienta(verso(q)))
            for nome, q in mosse:
                aggiungi(_nome(nome, lato), _orienta(verso(q)), COLORI["mobile"])
    if fusoliera:
        passo()(0, tr("Fusoliera"))
        out.append(("fusoliera", _fusoliera(p), COLORI["fusoliera"]))
    if struttura:
        passo()(0, tr("Longherone e baionetta"))
        out += [(n, s, COLORI["struttura"]) for n, s in _struttura(r)]
    if riferimenti:
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere
        from OCP.gp import gp_Pnt
        out.append(("baricentro", BRepPrimAPI_MakeSphere(gp_Pnt(p.x_ala + 1000 * r.m.cg, 0, p.z_ala), 3.0).Shape(), COLORI["riferimento"]))
        q = superficie_ala(r)
        for a, b in tratti_mobili(p):
            s = np.unique(np.r_[a * q.b, q.s[(q.s > a * q.b) & (q.s < b * q.b)], b * q.b])
            P = np.array([q.cerniera(v) for v in s])
            P = P[_dritti(np.column_stack([s, P]))]
            for lato, sg in (("destro", 1), ("sinistro", -1)):
                V = [gp_Pnt(float(x), float(sg * y), float(z)) for x, y, z in P]
                out.append((f"cerniera {parte_ala(p, a).lower()} {lato}", _filo(*[BRepBuilderAPI_MakeEdge(u, w).Edge() for u, w in zip(V, V[1:])]), COLORI["riferimento"]))
    if not out:
        raise ErroreStep(tr("Scegli almeno una parte da esportare."))
    return out


def facce(s) -> int:
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    ex, n = TopExp_Explorer(s, TopAbs_FACE), 0
    while ex.More():
        n += 1
        ex.Next()
    return n


def esporta_step(r: Risultati, percorso, avanza=nessuno, **k):
    """Scrive un solo file STEP con tutte le parti con nome e colore. Restituisce il numero di parti."""
    P = parti(r, avanza=tratto(avanza, 0.0, 0.92), **k)
    scrivi(P, percorso, avanza)
    return len(P)


def scrivi(P, percorso, avanza=nessuno):
    """File STEP di un elenco (nome, forma, colore)."""
    avanza(0.92, tr("Preparo il file"))
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Interface import Interface_Static
    from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_AsIs
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.XCAFApp import XCAFApp_Application
    from OCP.XCAFDoc import XCAFDoc_ColorGen, XCAFDoc_DocumentTool
    app = XCAFApp_Application.GetApplication_s()
    doc = TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
    app.NewDocument(TCollection_ExtendedString("MDTV-XCAF"), doc)
    forme, colori = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main()), XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    for nome, s, c in P:
        lab = forme.AddShape(s, False)
        TDataStd_Name.Set_s(lab, TCollection_ExtendedString(pezzo(nome), True))
        colori.SetColor(lab, Quantity_Color(*c, Quantity_TOC_RGB), XCAFDoc_ColorGen)
    wr = STEPCAFControl_Writer()
    Interface_Static.SetCVal_s("write.step.schema", "AP214IS")
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    wr.SetNameMode(True)
    wr.SetColorMode(True)
    wr.Transfer(doc, STEPControl_AsIs)
    avanza(0.96, tr("Scrivo il file"))                                    # ultimo punto in cui ci si può fermare: dopo il file c'è
    if wr.Write(str(Path(percorso))) != IFSelect_RetDone:
        raise ErroreStep(tr("Il file STEP non è stato scritto: controlla la cartella di destinazione."))

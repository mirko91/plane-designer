"""Semistampi di ala e coda: cavità uguale all'ala, chiusura senza vuoti, misure rispettate, file rileggibile."""
import numpy as np
import pytest

from planedesigner.calcolo import stampo as T
from planedesigner.calcolo import step as X
from planedesigner.calcolo.prestazioni import analizza
from planedesigner.calcolo.progetto import Progetto, esempio

pytest.importorskip("OCP")
CASI = ("Aliante veloce / pendio", "Aliante da termica", "Tuttala", "Trainer / divertimento")
_R = {}


def _r(cat):
    if cat not in _R:
        _R[cat] = analizza(esempio(cat))
    return _R[cat]


def _s(r, **k):
    s = T.scelte(r.m.p)
    s.__dict__.update(k)
    return s


def _comune(a, b):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    return sum(map(X.volume, X._solidi(BRepAlgoAPI_Common(a, b).Shape())))


def _dentro(s):
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    from OCP.gp import gp_Pnt
    c = BRepClass3d_SolidClassifier(s)

    def f(*q):
        c.Perform(gp_Pnt(*map(float, q)), 1e-6)
        return c.State() == TopAbs_IN
    return f


def _dentro_raggi(s):
    """Come `_dentro`, contando le facce attraversate da cinque raggi: oltre la punta il classificatore di OpenCascade dà fuori anche punti interni."""
    from OCP.BRepIntCurveSurface import BRepIntCurveSurface_Inter
    from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

    def f(*q):
        voti = 0
        for v in ((0.31, 0.52, 0.79), (-0.43, 0.27, 0.86), (0.18, -0.61, -0.77), (-0.55, -0.35, 0.76), (0.47, 0.66, -0.59)):
            i, w = BRepIntCurveSurface_Inter(), []
            i.Init(s, gp_Lin(gp_Pnt(*map(float, q)), gp_Dir(*v)), 1e-6)
            while i.More():
                w.append(i.W())
                i.Next()
            voti += len(np.unique(np.round([k for k in w if k > 0], 4))) % 2
        return voti >= 3
    return f


def _ingombro(s):
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(s, b, False, False)
    a, c = b.CornerMin(), b.CornerMax()
    return np.array([[a.X(), a.Y(), a.Z()], [c.X(), c.Y(), c.Z()]])


def _coda(cat, **k):
    chiave = (cat, *sorted(k.items()))
    if chiave not in _R:
        p = esempio(cat)
        p.__dict__.update(k)
        _R[chiave] = analizza(p)
    return _R[chiave]


SUP = [(_r, c, "ala") for c in CASI] + [(_coda, *q) for q in (("Trainer / divertimento", "stabilizzatore"), ("Trainer / divertimento", "deriva"), ("Aliante veloce / pendio", None),
                                                             ("Aliante da termica", "stabilizzatore"), ("Tuttala", None), ("Canard", None))]


def _caso(f, cat, nome):
    r = f(cat)
    return r, nome or next(q for q in T.superfici(r) if q != "ala")


@pytest.mark.parametrize("chiusa", T.RADICE)
@pytest.mark.parametrize("f, cat, nome", SUP)
def test_cavita_uguale_alla_superficie(f, cat, nome, chiusa):
    """Appena fuori dalla pelle c'è stampo, appena dentro no; sopra la pelle non c'è nulla che trattenga il pezzo."""
    r, nome = _caso(f, cat, nome)
    s = T.scelte(r.m.p, nome)
    s.chiusa = chiusa
    P = T.progetta(r, s, nome)
    assert not P.errori and not P.avvisi
    for meta, q in P.skin.items():
        dentro = _dentro(T._grezzo(P, meta))
        for i in range(3, len(q.P) - 3, 11):
            for j in (4, 20, 45, 70, 84):
                x, y, z = q.P[i, j]
                assert dentro(x, y, z - 0.03) and not dentro(x, y, z + 0.03), (meta, i, j)
                assert not any(dentro(x, y, z + h) for h in (0.5, 3, 20))


@pytest.mark.parametrize("chiusa", T.RADICE)
@pytest.mark.parametrize("f, cat, nome", SUP)
def test_i_due_semistampi_chiudono(f, cat, nome, chiusa):
    """Senza labbro i due pezzi si toccano senza entrare uno nell'altro, e insieme al pezzo riempiono tutto il blocco."""
    r, nome = _caso(f, cat, nome)
    s = T.scelte(r.m.p, nome)
    s.labbro_h, s.canale_d, s.chiusa = 0.0, 0.0, chiusa
    P = T.progetta(r, s, nome)
    giu, su = T._grezzo(P, "inferiore"), T._muovi(T._grezzo(P, "superiore"), specchio="z")
    assert _comune(giu, su) < 1
    x = [q[0] for q in P.angoli]
    area = ((x[3] - x[0]) + (x[2] - x[1])) / 2 * (P.y1 - P.y0)
    vuoto = area * (-P.skin["superiore"].fondo - P.skin["inferiore"].fondo) - X.volume(giu) - X.volume(su)
    pezzo = X.volume(X._cuci(X._facce(next(g for g in X.Q.gusci(r, 0.4) if g.nome == P.D.nome)), nome))
    radice = sum(np.trapezoid(q.P[0, :, 2], q.P[0, :, 0]) for q in P.skin.values())
    assert vuoto == pytest.approx(pezzo - radice * (0 if P.chiusa else s.radice), rel=3e-3 if not P.chiusa else 1.5e-3)


@pytest.mark.parametrize("f, cat, nome", [q for q in SUP if q[1] != "Canard"])
def test_radice_chiusa(f, cat, nome):
    """La cavità finisce con la faccia di radice vera: appena oltre c'è stampo, appena prima no."""
    r, nome = _caso(f, cat, nome)
    s = T.scelte(r.m.p, nome)
    s.chiusa = T.RADICE[1]
    P = T.progetta(r, s, nome)
    assert len(T.costruisci(P)) == 2 and P.y0 == -s.flangia and any(y < 0 for _, y in P.fori)
    assert (abs(P.piega) > 0.2) == bool(P.note)
    if nome == "ala" and len({q.diedro for q in r.m.p.sezioni[:-1]}) == 1:
        assert abs(P.piega) == pytest.approx(abs(r.m.p.sezioni[0].diedro), abs=0.3)
    for meta, q in P.skin.items():
        d = _dentro(T._grezzo(P, meta))
        for j in (20, 45, 70):
            x, y, z = q.P[0, j]
            y += 0.4 * np.tan(np.radians(P.piega)) * q.segno
            assert d(x, y - 0.1, z + 0.4) and not d(x, y + 0.1, z + 0.4), (meta, j)


@pytest.mark.parametrize("profilo", (None, "sd7037", "s1223", "goe417a"))
def test_divisione_piana_alle_estremita(profilo):
    """Oltre radice e punta i due semistampi si toccano su un piano, dal bordo d'attacco al bordo d'uscita, anche se la pelle lo attraversa (ventre concavo)."""
    p = esempio("Aliante veloce / pendio")
    if profilo:
        p.sezioni[0].diedro = 4
        for q in p.sezioni:
            q.profilo = profilo
    r = analizza(p)
    s = _s(r, chiusa=T.RADICE[1], labbro_h=0.0)
    P = T.progetta(r, s)
    if P.serve > s.spessore:
        s.spessore = P.serve
        P = T.progetta(r, s)
    giu, su = T._grezzo(P, "inferiore"), T._muovi(T._grezzo(P, "superiore"), specchio="z")
    assert _comune(giu, su) < 1
    sotto, sopra = _dentro_raggi(giu), _dentro_raggi(su)
    for k, y in ((0, P.y0 / 2), (-1, (P.semi + P.y1) / 2)):
        for u in (0.05, 0.25, 0.5, 0.75, 0.95):
            x, _, z = P.ba[k] + u * (P.bu[k] - P.ba[k])
            assert sotto(x, y, z - 0.02) and not sotto(x, y, z + 0.02), (k, u)
            assert sopra(x, y, z + 0.02) and not sopra(x, y, z - 0.02), (k, u)
    assert len(T.costruisci(P)) == 2


@pytest.mark.parametrize("coda", ("Convenzionale", "A T", "A croce", "A V"))
@pytest.mark.parametrize("forma", ("Trapezia", "Ellittica", "Spline"))
def test_ogni_coda(coda, forma):
    """Tutte le code e le due piante danno stampi completi, con fori e tubi; la deriva ha un lato solo."""
    from planedesigner.calcolo.progetto import TIPI_CODA
    assert coda in TIPI_CODA
    r = _coda("Aliante da termica", coda_tipo=coda, pianta_h=forma, pianta_v=forma)
    for nome in T.superfici(r)[1:]:
        s = T.scelte(r.m.p, nome)
        s.lati = T.LATI[2]
        P = T.progetta(r, s, nome)
        Z = T.costruisci(P)
        assert P.D.unico == (coda == "A T" and nome == "stabilizzatore")
        assert len(Z) == (4 if P.D.specchio else 2) and len({n for n, *_ in Z}) == len(Z)
        assert P.D.specchio == (nome != "deriva" and not P.D.unico) and all(abs(_ingombro(z)[0, 2]) < 1e-3 for _, z, _ in Z)
        assert ("lato destro" in Z[0][0]) == (nome == "deriva")


def test_labbro_canale_e_fondo():
    r = _r("Trainer / divertimento")
    s = _s(r, labbro_l=4.0, labbro_h=1.5, canale_d=6.0, spessore=12.0)
    P = T.progetta(r, s)
    y = 0.4 * P.semi
    for nome, q in P.skin.items():
        z = T._grezzo(P, nome)
        d = _dentro(z)
        LE = [float(np.interp(y, P.ba[:, 1], P.ba[:, k])) for k in (0, 1, 2)]
        TE = [float(np.interp(y, P.bu[:, 1], P.bu[:, k])) for k in (0, 1, 2)]
        zl, zt = q.segno * LE[2], q.segno * TE[2]
        assert d(LE[0] - 0.2, y, zl + 1.4) and d(LE[0] - 3.8, y, zl + 1.4)          # il labbro sporge di 1,5 mm su 4
        assert not d(LE[0] - 2, y, zl + 1.6) and not d(LE[0] - 4.3, y, zl + 0.1) and d(LE[0] - 4.3, y, zl - 0.1)
        assert not d(TE[0] + 3, y, zt - 2.9) and d(TE[0] + 3, y, zt - 3.1)          # canale: mezzo cerchio di 6 mm che comincia dal bordo d'uscita
        assert not d(TE[0] + 0.1, y, zt - 0.05) and not d(TE[0] + 5.9, y, zt - 0.1) and d(TE[0] + 6.2, y, zt - 0.1)
        b = _ingombro(z)
        assert b[0, 2] == pytest.approx(q.fondo, abs=1e-3) and q.P[..., 2].min() - q.fondo >= 12 - 1e-6
        # stesso spessore da radice a punta
        assert [d(LE[0] - 10, v, q.fondo + 0.05) for v in (P.y0 + 1, y, P.y1 - 1)] == [True] * 3


@pytest.mark.parametrize("tipo", T.TUBI)
def test_fori_tubi_e_tronchi(tipo):
    r = _r("Aliante veloce / pendio")
    s = _s(r, tubi_tipo=tipo, tubi_d=6.0, tubi_l=6.0, tubi_h=5.0, divisione=T.DIVISIONE[1], tronco=250.0, meta=T.META[1], lati=T.LATI[2])
    P = T.progetta(r, s)
    assert not P.errori and len(P.tagli) == 4
    Z = T.costruisci(P)
    assert len(Z) == 10 and len({n for n, *_ in Z}) == 10
    assert np.ptp([t.b - t.a for t in P.tubi]) < 1e-9 and np.ptp(np.diff([t.a for t in P.tubi])) < 1e-9          # paralleli e a passo uguale
    q, y = P.skin["inferiore"], 0.5 * P.tagli[0]
    d = _dentro(Z[0][1])                                              # sul banco: il fondo sta a z = 0
    for t in P.tubi:
        x = t.a + (t.b - t.a) * (y - P.y0) / (P.y1 - P.y0)
        assert not d(x, y, T.PARETE + t.h / 2) and d(x, y, T.PARETE / 2) and d(x + t.l / 2 + 1, y, T.PARETE + t.h / 2)
    x, y = next(f for f in P.fori if f[1] < P.tagli[0])
    assert not d(x, y, 5) and d(x + s.fori_d / 2 + 0.5, y, 5)
    for nome, z, _ in Z:
        b = _ingombro(z)
        assert abs(b[0, 2]) < 1e-3 and b[1, 1] - b[0, 1] <= 250 + 1e-3
        assert (b[1, 1] <= P.y0) if "sinistra" in nome else (b[0, 1] >= P.y0 - 1e-3)
    assert min(abs(y - t) for _, y in P.fori for t in P.tagli) > s.fori_d / 2


def test_spessore_insufficiente_per_i_tubi():
    r = _r("Aliante veloce / pendio")
    P = T.progetta(r, _s(r, spessore=5.0))
    assert P.errori and P.serve > 5
    with pytest.raises(X.ErroreStep):
        T.costruisci(P)
    assert not T.progetta(r, _s(r, spessore=P.serve)).errori
    P = T.progetta(r, _s(r, spessore=5.0, tubi_n=0))
    assert not P.errori
    assert min(q.P[..., 2].min() - q.fondo for q in P.skin.values()) == pytest.approx(5)
    assert T.progetta(r, _s(r, spessore=4.0, tubi_n=0)).errori


@pytest.mark.parametrize("k", (dict(canale_d=0.0), dict(canale_dist=2.0), dict(labbro_h=0.0), dict(tubi_n=0, fori_d=0.0, spessore=5.0), dict(posa=T.POSA[1]), dict(radice=5.0, bordo=1.0)))
def test_varianti(k):
    r = _r("Aliante veloce / pendio")
    assert len(T.costruisci(T.progetta(r, _s(r, **k)))) == 2


def test_file_e_scelte(tmp_path):
    from OCP.STEPControl import STEPControl_Reader
    r, passi = _r("Trainer / divertimento"), []
    f = tmp_path / "stampo.step"
    assert T.esporta(r, _s(r), f, lambda q, t="": passi.append(q)) == 2
    assert passi == sorted(passi) and passi[-1] <= 1
    q = STEPControl_Reader()
    q.ReadFile(str(f))
    q.TransferRoots()
    assert len(X._solidi(q.OneShape())) == 2
    p = Progetto()
    p.stampi = {"ala": {"spessore": 22.0, "ignota": 1}}
    s = T.scelte(p)
    assert s.spessore == 22.0 and not hasattr(s, "ignota") and s.fori_d == T.PREDEFINITI["fori_d"]


def test_finestra(tmp_path):
    """Le misure passano dal progetto alla finestra e tornano nel progetto solo dopo un'esportazione riuscita."""
    import time
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    from planedesigner.interfaccia.stampo import DialogoStampo
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    r = _r("Trainer / divertimento")
    p = esempio("Trainer / divertimento")
    p.stampi = {"ala": {"spessore": 5.0, "meta": T.META[1]}}
    d = DialogoStampo(None, p, r)

    def aspetta(f):
        t = time.time()
        while not f() and time.time() - t < 60:
            app.processEvents()
            time.sleep(0.002)
        assert f()
    aspetta(lambda: d.P is not None)
    d.superficie.setCurrentText("Deriva")                             # altra superficie, altre misure; quelle dell'ala non si perdono
    aspetta(lambda: d.P is not None and d.P.nome == "deriva")
    assert d.w["meta"].currentText() == "Lato destro e lato sinistro" and d.w["spessore"].value() == T.CODA["spessore"] and not d.w["lati"].isEnabled()
    d.superficie.setCurrentText("Ala")
    aspetta(lambda: d.P.nome == "ala")
    assert not d.ok.isEnabled() and d.P.serve > 5                      # i tubi non ci stanno: si può solo adattare lo spessore
    d.adatta.click()
    aspetta(d.ok.isEnabled)
    f = tmp_path / "s.step"
    d.salva(str(f))
    aspetta(lambda: d.lavoro is None)
    assert d.result() == 1 and f.stat().st_size > 1e5
    assert p.stampi["ala"]["spessore"] == d.P.serve and p.stampi["ala"]["meta"] == T.META[1]


def test_flangia_in_una_faccia_sola():
    """Senza svergolo la divisione è piana: una faccia davanti al canale, radice e punta comprese, una dietro, e il fondo."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    P = T.progetta(_r(CASI[0]), _s(_r(CASI[0]), chiusa=T.RADICE[1], labbro_h=0.0))
    for nome in P.skin:
        e, quote = TopExp_Explorer(T._grezzo(P, nome), TopAbs_FACE), []
        while e.More():
            f = BRepAdaptor_Surface(TopoDS.Face(e.Current()))
            if f.GetType() == GeomAbs_Plane and abs(f.Plane().Axis().Direction().Z()) > 0.999:
                quote.append(f.Plane().Location().Z())
            e.Next()
        assert sorted(quote) == pytest.approx([P.skin[nome].fondo, 0.0, 0.0], abs=1e-6)


def test_divisione_a_misura():
    r = _r(CASI[0])
    P = T.progetta(r, _s(r, divisione=T.DIVISIONE[2], tronco=300.0))
    L = np.diff([P.y0, *P.tagli, P.y1])
    assert np.allclose(L[:-1], 300) and 0 < L[-1] <= 300
    assert not T.progetta(r, _s(r)).tagli
    p = esempio(CASI[0])
    p.stampi = {"ala": {"tronco": 250.0}, "coda a v": {"tronco": 0.0}}          # salvati prima della scelta
    assert T.scelte(p).divisione == T.DIVISIONE[1] and T.scelte(p, "coda a v").divisione == T.DIVISIONE[0]


@pytest.mark.parametrize("forma", ("Trapezia", "Ellittica", "Spline"))
def test_stampo_unico_della_coda_a_t(forma):
    """Nella coda a T lo stabilizzatore ha uno stampo solo da punta a punta: simmetrico, con la cavità uguale alle due metà del pezzo."""
    r, nome = _coda("Aliante da termica", coda_tipo="A T", pianta_h=forma), "stabilizzatore"
    assert T.unico(r, nome) and not T.unico(r, "deriva") and not T.unico(_coda("Aliante da termica", coda_tipo="A croce"), nome)
    s = T.scelte(r.m.p, nome)
    s.lati = T.LATI[2]                                                    # salvato prima: qui non conta
    P = T.progetta(r, s, nome)
    assert not P.errori and not P.avvisi and len(T.costruisci(P)) == 2
    assert P.semi == pytest.approx(1000 * r.m.t.h.b, abs=0.05)
    assert np.allclose(P.ba[:, 0], P.ba[::-1, 0], atol=0.01) and all(b == 0 for _, b in P.lati)
    s.labbro_h, s.canale_d = 0.0, 0.0
    P = T.progetta(r, s, nome)
    giu, su = T._grezzo(P, "inferiore"), T._muovi(T._grezzo(P, "superiore"), specchio="z")
    assert _comune(giu, su) < 1
    x = [q[0] for q in P.angoli]
    vuoto = (max(x) - min(x)) * (P.y1 - P.y0) * (-P.skin["superiore"].fondo - P.skin["inferiore"].fondo) - X.volume(giu) - X.volume(su)
    pezzo = X.volume(X._cuci(X._facce(next(g for g in X.Q.gusci(r, 0.4) if g.nome == "stabilizzatore destro")), nome))
    assert vuoto == pytest.approx(2 * pezzo, rel=2e-3)


# ------------------------------------------------------------------ plug: gli stessi stampi in positivo
@pytest.mark.parametrize("chiusa", T.RADICE)
@pytest.mark.parametrize("cat, nome", [("Aliante veloce / pendio", "ala"), ("Aliante veloce / pendio", "coda a v"), ("Tuttala", "ala"), ("Trainer / divertimento", "deriva")])
def test_plug_complemento_dello_stampo(cat, nome, chiusa):
    """Stampo e plug, uno dentro l'altro, riempiono il blocco senza vuoti né sovrapposizioni: lo stampo laminato sopra esce uguale a quello in STEP."""
    r = _r(cat)
    s = T.scelte(r.m.p, nome)
    s.chiusa = chiusa
    a, b = T.progetta(r, s, nome), T.progetta(r, s, nome, True)
    assert not a.errori and not b.errori and a.fori == b.fori
    X._occ()
    q = np.array(b.angoli)
    area = abs(np.sum(q[:, 0] * np.roll(q[:, 1], -1) - q[:, 1] * np.roll(q[:, 0], -1))) / 2
    for m in ("inferiore", "superiore"):
        A, B = T._grezzo(a, m), T._grezzo(b, m)
        blocco = area * (b.skin[m].fondo - a.skin[m].fondo)
        assert X.volume(A) + X.volume(B) == pytest.approx(blocco, abs=2 + 1e-6 * blocco) and _comune(A, B) < 1


@pytest.mark.parametrize("fori", T.FORI_PLUG)
def test_fori_del_plug(fori):
    """Fori passanti nelle stesse posizioni dello stampo, oppure flangia liscia; i tubi stanno chiusi nella base. Niente sporge dalla flangia."""
    r = _r("Trainer / divertimento")
    s = _s(r, fori_plug=fori)
    a, b = T.progetta(r, s), T.progetta(r, s, plug=True)
    assert b.fori == (a.fori if fori == T.FORI_PLUG[0] else []) and a.fori
    X._occ()
    for m in ("inferiore", "superiore"):
        cil, tubi, tolto = T._attrezzi(b, m)
        z = T._togli(T._togli(T._grezzo(b, m), cil, T._volume_fori(b, m), "i fori"), tubi, tolto, "i tubi")
        dentro, q = _dentro(z), b.skin[m]
        x, y = a.fori[3]
        f = T._quote(a, m)[3]
        assert not dentro(x, y, f - 0.5) and all(dentro(x, y, h) == (fori == T.FORI_PLUG[1]) for h in (f + 0.5, q.fondo - 0.5))
        t = b.tubi[1]
        xm, ym, zc = (t.a + t.b) / 2, (b.y0 + b.y1) / 2, q.fondo - T.PARETE - t.h / 2
        assert not dentro(xm, ym, zc) and dentro(xm, ym, zc + t.h / 2 + 1) and dentro(xm, ym, zc - t.h / 2 - 1)


def test_plug_salvati_con_i_perni():
    """I perni in rilievo della prima versione non ci sono più: chi li aveva scelti trova i fori passanti."""
    p = esempio("Trainer / divertimento")
    p.stampi = {"ala": {"perni": "Perni in rilievo", "perni_h": 20.0, "base": 17.0}}
    s = T.scelte(p)
    assert s.fori_plug == T.FORI_PLUG[0] and s.base == 17.0 and not hasattr(s, "perni")


def test_plug_sul_banco(tmp_path):
    """Base a quota zero e ala in alto, altezza come dichiarata; sinistra, tronchi e file rileggibile."""
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    r = _r("Trainer / divertimento")
    s = _s(r, lati=T.LATI[2], divisione=T.DIVISIONE[1], tronco=300.0)
    P = T.progetta(r, s, plug=True)
    out = T.costruisci(P)
    assert len(out) == 4 * (len(P.tagli) + 1) and all(n.startswith("plug ala") for n, _, _ in out)
    alti = {}
    for n, z, _ in out:
        b = Bnd_Box()
        BRepBndLib.AddOptimal_s(z, b, False, False)
        c = [getattr(q, k)() for q in (b.CornerMin(), b.CornerMax()) for k in "XYZ"]
        assert c[2] == pytest.approx(0, abs=0.01) and T._centro(z)[2] < c[5] / 2      # il grosso del materiale sta in basso
        k = "inferiore" if "inferiore" in n else "superiore"
        alti[k] = max(alti.get(k, 0), c[5])
    assert alti == pytest.approx(P.misure[2], abs=0.2)
    f = tmp_path / "plug.step"
    assert T.esporta(r, T.scelte(r.m.p, "deriva"), str(f), nome="deriva", plug=True) == 2 and "plug deriva" in f.read_text(errors="ignore")


def test_plug_unico_e_base_sottile():
    p = esempio("Trainer / divertimento")
    p.coda_tipo = "A T"
    p.stampi = {}
    r = analizza(p)
    s = T.scelte(p, "stabilizzatore")
    P = T.progetta(r, s, "stabilizzatore", True)
    assert P.D.unico and len(T.costruisci(P)) == 2
    s.base = 9.0
    Q = T.progetta(r, s, "stabilizzatore", True)
    assert any("nella base" in e for e in Q.errori)
    s.base = Q.serve
    assert not T.progetta(r, s, "stabilizzatore", True).errori


def test_finestra_dei_plug(tmp_path):
    import time
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    from planedesigner.interfaccia.stampo import DialogoStampo
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    p = esempio("Trainer / divertimento")
    p.stampi = {"ala": {"spessore": 21.0}}
    d = DialogoStampo(None, p, _r("Trainer / divertimento"), True)
    t = time.time()
    while not d.ok.isEnabled() and time.time() - t < 60:
        app.processEvents()
        time.sleep(0.002)
    assert d.w["spessore"].isHidden() and d.w["posa"].isHidden() and not d.w["base"].isHidden() and not d.w["fori_plug"].isHidden()
    d.w["base"].setValue(18.0)
    f = tmp_path / "p.step"
    while not d.ok.isEnabled() and time.time() - t < 60:
        app.processEvents()
        time.sleep(0.002)
    d.salva(str(f))
    while d.lavoro is not None and time.time() - t < 90:
        app.processEvents()
        time.sleep(0.002)
    assert d.result() == 1 and f.stat().st_size > 1e5 and p.stampi["ala"]["base"] == 18.0 and p.stampi["ala"]["spessore"] == 21.0

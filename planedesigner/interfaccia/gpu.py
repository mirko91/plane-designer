"""Terreno e modello del simulatore disegnati dalla scheda grafica con OpenGL. Il resto della scena resta a QPainter, che usa la stessa scheda.

Senza una scheda adatta `disponibile()` è falso e il simulatore disegna tutto con il processore (`Scenario.terreno`, `dipingi`).
Con PLANE_DESIGNER_GPU=0 nell'ambiente si forza il processore."""
import os

import numpy as np
from PySide6.QtGui import QGuiApplication, QImage, QOffscreenSurface, QOpenGLContext
from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram, QOpenGLTexture, QOpenGLVertexArrayObject

from .avvio import formato
from .tema import ORIZZONTE, TAGLIO
from .vista3d import con_freni, muovi, piega

TRIANGOLI, FLOAT, PROFONDITA, MISTO, FACCE, BIT_PROFONDITA, MINORE, DAVANTI, DIETRO = 0x0004, 0x1406, 0x0B71, 0x0BE2, 0x0B44, 0x0100, 0x0203, 0x0404, 0x0405
STRISCE_MAX, PIANI_MAX = 256, 24
_esito = None


def disponibile():
    """True se c'è una vera scheda grafica con OpenGL 3.3; la risposta si ricorda."""
    global _esito
    if _esito is None:
        _esito = os.environ.get("PLANE_DESIGNER_GPU") != "0" and QGuiApplication.platformName() not in ("offscreen", "minimal") and _prova()
    return _esito


def _prova():
    c = QOpenGLContext()
    c.setFormat(formato())
    if not c.create():
        return False
    s = QOffscreenSurface()
    s.setFormat(c.format())
    s.create()
    if not c.makeCurrent(s):
        return False
    nome = str(c.functions().glGetString(0x1F01)).lower()
    c.doneCurrent()
    return c.format().version() >= (3, 3) and not any(k in nome for k in ("llvmpipe", "software", "gdi generic", "swiftshader"))


VERTICI_TERRENO = """#version 330 core
void main() { gl_Position = vec4(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0, 0.0, 1.0); }"""

# Gli stessi conti di Scenario._striscia, un raggio per ogni punto dello schermo
COLORI_TERRENO = """#version 330 core
uniform vec2 mezzo;  uniform float dens, f, alto, sole, lato, scuro;
uniform vec3 C, destra, su, avanti, orizzonte;
uniform int quanti;  uniform vec4 piani[%d];
uniform sampler2D tessera, dettaglio;
out vec4 colore;
void main() {
    vec2 p = gl_FragCoord.xy / dens - mezzo;
    vec3 D = destra * p.x / f + su * p.y / f + avanti;
    float d = 1e9, m = 0.0;
    for (int i = 0; i < quanti; i++) {
        vec4 q = piani[i];
        float den = D.z - q.w * D.x;
        if (den > -1e-5) continue;
        float s = (q.z + q.w * (C.x - q.x) - C.z) / den, x = C.x + s * D.x;
        if (s > 0.0 && s < d && x >= q.x - 0.01 && x <= q.y + 0.01) { d = s; m = q.w; }
    }
    if (d > 6000.0) discard;
    vec2 P = C.xy + d * D.xy;
    // Quanto si sposta il punto a terra passando al punto accanto dello schermo: sceglie da sé quanto sfocare, anche di sbieco
    float passo1 = 1.0 / (f * dens), den = D.z - m * D.x;
    vec3 a = destra * passo1, b = su * passo1;
    vec2 Pa = d * a.xy - D.xy * d * (a.z - m * a.x) / den, Pb = d * b.xy - D.xy * d * (b.z - m * b.x) / den;
    vec2 uv = (P.yx + lato / 2.0) / lato;
    vec3 I = 255.0 * textureGrad(tessera, uv, Pa.yx / lato, Pb.yx / lato).rgb;
    float passo = d / f * 0.8 * sqrt(max(d / alto, 1.0)), luce = 1.0;
    luce += (texture(dettaglio, P.yx * 14.0 / 256.0).r - 0.5) * scuro * clamp(1.1 - passo * 5.0, 0.0, 1.0);
    luce += (texture(dettaglio, P.yx * 2.3 / 256.0).r - 0.5) * scuro * clamp(1.1 - passo, 0.0, 1.0);
    if (quanti > 1) luce *= clamp((1.0 - m * sole) / sqrt(1.0 + m * m), 0.4, 1.15);
    float velo = 1.0 - exp(-d / 1100.0);
    colore = vec4((I * luce * (1.0 - velo) + orizzonte * velo) / 255.0, 1.0);
}""" % PIANI_MAX

VERTICI_MODELLO = """#version 330 core
layout(location = 0) in vec3 punto;
layout(location = 1) in vec3 normale;
layout(location = 2) in vec4 bordi;       // distanza [m] dai quattro lati della faccia che sono un taglio; molto grande per gli altri
layout(location = 3) in vec4 cerniera;    // normale della striscia e distanza [m] dietro la cerniera
layout(location = 4) in vec2 altro;       // numero della striscia, vetro
layout(location = 5) in vec3 tinta;
layout(location = 6) in vec2 piega;       // freccia dell'ala qui per freccia unitaria all'estremità, sinistra e destra
uniform float defl[%d];
uniform vec2 freccia;                      // delle due estremità [m]
uniform vec3 cg, C, pos, destra, su, avanti;
uniform mat3 R;                            // dal corpo al mondo
uniform vec4 vista;                        // f / mezza larghezza, f / mezza altezza, vicino, lontano
out vec3 P, N, col, Q;  out vec4 lati;  flat out float vetro;
void main() {
    float a = cerniera.w > 0.0 || cerniera.w < 0.0 ? defl[int(altro.x)] : 0.0, s = sin(a), c = cos(a);
    vec3 X = vec3(1.0, 0.0, 0.0), n = cerniera.xyz;
    P = punto - cerniera.w * (s * n + vec3(1.0 - c, 0.0, 0.0)) - cg + vec3(0.0, 0.0, dot(piega, freccia));
    N = normale + dot(normale, X) * (c * X - s * n - X) + dot(normale, n) * (c * n + s * X - n);
    col = tinta;  lati = bordi;  vetro = altro.y;
    vec3 q = pos + R * P - C;
    Q = q;
    float w = dot(q, avanti), v = vista.z, l = vista.w;
    gl_Position = vec4(dot(q, destra) * vista.x, dot(q, su) * vista.y, ((l + v) * w - 2.0 * l * v) / (l - v), w);
}""" % STRISCE_MAX

COLORI_MODELLO = """#version 330 core
in vec3 P, N, col, Q;  in vec4 lati;  flat in float vetro;
uniform vec3 occhio, sole, alto, luce_sole, luce_cielo, luce_prato, taglio;   // in assi corpo
uniform float velo, spesso;
uniform vec2 ciglio;                       // spigolo del pendio che copre il modello, rispetto a chi guarda (x, z); x = 0: nessuno
out vec4 colore;
void main() {
    if (ciglio.x != 0.0 && Q.x / ciglio.x > 1.0 && Q.z < ciglio.y * Q.x / ciglio.x) discard;
    vec3 n = normalize(N), V = normalize(occhio - P);
    float d = max(dot(n, sole), 0.0), cielo = 0.5 + 0.5 * dot(n, alto);
    float lucido = pow(max(dot(n, normalize(sole + V)), 0.0), 45.0) * step(1e-4, d);
    vec3 c = col * (0.72 * d * luce_sole + 0.42 * cielo * luce_cielo + 0.20 * (1.0 - cielo) * luce_prato) + 120.0 * lucido;
    // La capottina riflette il cielo quando la si guarda di striscio
    float riflesso = vetro * (0.08 + 0.72 * pow(1.0 - max(dot(n, V), 0.0), 3.0));
    c = mix(c, vec3(205.0, 224.0, 240.0) * (0.45 + 0.55 * cielo), riflesso);
    float l = min(min(lati.x, lati.y), min(lati.z, lati.w)), punto = fwidth(l);
    if (l < 100.0) c = mix(taglio, c, clamp(l / max(punto, 1e-6) - spesso * 0.5 + 0.5, 0.0, 1.0));
    if (!gl_FrontFacing) c = 0.3 * col;                             // l'interno, che si intravede solo alle estremità e nelle fessure
    c = c * (1.0 - velo) + 225.0 * velo;
    colore = vec4(clamp(c / 255.0, 0.0, 1.0), 1.0);
}"""


def _rgb(c):
    return [float(int(c[i:i + 2], 16)) for i in (1, 3, 5)]


def normali_morbide(F, fuori, tipo, spigolo=38.0):
    """Normale di ogni vertice (n, 4, 3): media delle facce vicine che formano un angolo sotto `spigolo` gradi, così i bordi netti restano netti."""
    n = np.cross(F[:, 2] - F[:, 0], F[:, 3] - F[:, 1]) * np.asarray(fuori)[:, None]
    area = np.linalg.norm(n, axis=1)
    u = n / (area + 1e-12)[:, None]
    chiave = np.column_stack([np.rint(F.reshape(-1, 3) / np.ptp(F.reshape(-1, 3), 0).max() * 2e5).astype(np.int64), np.repeat(tipo, 4)])
    _, g = np.unique(chiave, axis=0, return_inverse=True)
    g = g.ravel()
    ordine = np.argsort(g, kind="stable")
    inizio = np.flatnonzero(np.diff(g[ordine], prepend=-1))
    quanti = np.diff(np.append(inizio, len(g)))
    out = np.zeros((len(g), 3))
    limite = np.cos(np.radians(spigolo))
    faccia = ordine // 4
    # Tutte le coppie di facce che hanno in comune un vertice, un giro alla volta
    posto = np.arange(len(g)) - np.repeat(inizio, quanti)
    base, giro = np.repeat(inizio, quanti), np.repeat(quanti, quanti)
    for k in range(int(quanti.max())):
        v = np.flatnonzero(k < giro)
        altra = faccia[base[v] + (posto[v] + k) % giro[v]]
        ok = (u[faccia[v]] * u[altra]).sum(1) > limite
        out[ordine[v[ok]]] += n[altra[ok]]
    L = np.linalg.norm(out, axis=1, keepdims=True)
    out = np.where(L > 1e-12, out / (L + 1e-30), np.repeat(u, 4, 0))
    return out.reshape(-1, 4, 3)


SEI = np.array([[0, 1, 2, 0, 2, 3], [0, 2, 1, 0, 3, 2]])             # una faccia di quattro vertici sono due triangoli; seconda riga: girata al contrario


def giri(M):
    """Ordine dei vertici di ogni faccia, antiorario visto da fuori: così la scheda riconosce le facce viste dall'interno."""
    return SEI[(np.asarray(M.fuori) < 0).astype(int)]


def vertici(M, a):
    """Tutto ciò che la scheda deve sapere di una maglia vista3d, un'unica volta: (6 n, 18) valori [m]. I colori sono a parte."""
    F = M.facce / 1000
    muovi(M, a, np.zeros(len(a.pos)))                               # prepara M.giro
    cern, striscia = np.zeros((len(F), 4, 4)), np.zeros((len(F), 4))
    for k, i, d, n in M.giro:
        cern[k, :, :3], cern[k, :, 3] = n, d / 1000
        striscia[k] = i[:, None]
    bordi = np.full((len(F), 4, 4), 1000.0)
    for j in range(4):
        k = np.flatnonzero(M.tagli[:, j])
        if len(k):
            A, u = F[k, j], F[k, (j + 1) % 4] - F[k, j]
            u /= np.linalg.norm(u, axis=1, keepdims=True) + 1e-12
            bordi[k, :, j] = np.linalg.norm(np.cross(F[k] - A[:, None], u[:, None]), axis=2)
    vetro = np.repeat(M.vetri.astype(float)[:, None], 4, 1)
    V = np.concatenate([F, normali_morbide(F, M.fuori, M.tipo), bordi, cern, striscia[..., None], vetro[..., None], piega(M, a)], 2)
    return np.take_along_axis(V, giri(M)[..., None], 1).reshape(-1, 18).astype(np.float32)


def _tinte(C):
    return np.repeat(np.asarray(C, np.float32), 6, 0)


class Pittore:
    """Programmi, tessere e vertici sulla scheda. Si crea e si usa con il contesto OpenGL attivo; RuntimeError se la scheda rifiuta i programmi."""

    def __init__(self):
        self.g = QOpenGLContext.currentContext().functions()
        self.terra, self.aereo = self._programma(VERTICI_TERRENO, COLORI_TERRENO), self._programma(VERTICI_MODELLO, COLORI_MODELLO)
        self.vuoto = QOpenGLVertexArrayObject()
        self.vuoto.create()
        self.tessere, self.scenario = [], None
        self.M, self.vao, self.dati, self.tinte, self.colorato = None, None, None, None, False

    @staticmethod
    def _programma(v, c):
        p = QOpenGLShaderProgram()
        if not (p.addShaderFromSourceCode(QOpenGLShader.Vertex, v) and p.addShaderFromSourceCode(QOpenGLShader.Fragment, c) and p.link()):
            raise RuntimeError(p.log())
        return p

    def _metti(self, p, **valori):
        g = self.g
        for k, v in valori.items():
            i = p.uniformLocation(k)
            if isinstance(v, int):
                g.glUniform1i(i, v)
            else:
                v = np.ravel(v).astype(float).tolist()
                (g.glUniform1f if len(v) == 1 else g.glUniform2f if len(v) == 2 else g.glUniform3f if len(v) == 3 else g.glUniform4f)(i, *v)

    # ------------------------------------------------------------ terreno
    def _tessera(self, I):
        t = QOpenGLTexture(QImage(I.data, I.shape[1], I.shape[0], 4 * I.shape[1], QImage.Format_RGBA8888))
        t.setWrapMode(QOpenGLTexture.Repeat)
        t.setMinMagFilters(QOpenGLTexture.LinearMipMapLinear, QOpenGLTexture.Linear)
        t.setMaximumAnisotropy(8)
        return t

    def terreno(self, s, W, H, dens, C, B, f):
        """`s` è lo Scenario già finito; W e H in punti logici, `dens` quanti punti veri ognuno."""
        from .scenario import LATO, SOLE
        g = self.g
        if self.scenario is not s:
            for t in self.tessere:
                t.destroy()
            self.scuro = 2 * float(np.abs(s.dettaglio).max())
            grigio = np.rint((s.dettaglio / self.scuro + 0.5) * 255).astype(np.uint8)
            self.tessere = [self._tessera(np.ascontiguousarray(s.tessera[:LATO * LATO]).view(np.uint8).reshape(LATO, LATO, 4)),
                            self._tessera(np.ascontiguousarray(np.dstack([grigio] * 3 + [np.full_like(grigio, 255)])))]
            self.scenario = s
        g.glDisable(PROFONDITA)
        g.glDisable(MISTO)
        g.glDisable(FACCE)
        p = self.terra
        p.bind()
        for i, t in enumerate(self.tessere):
            t.bind(i)
        self._metti(p, mezzo=(W / 2, H / 2), dens=dens, f=f, alto=max(C[2] - float(s.aria.quota(C[0], C[1])), 0.5), sole=SOLE[0] / SOLE[2], lato=float(LATO), scuro=self.scuro,
                    C=C, destra=B[0], su=B[1], avanti=B[2], orizzonte=_rgb(ORIZZONTE), quanti=len(s.piani), tessera=0, dettaglio=1)
        for i, q in enumerate(s.piani):
            self._metti(p, **{f"piani[{i}]": q})
        self.vuoto.bind()
        g.glDrawArrays(TRIANGOLI, 0, 3)
        self.vuoto.release()
        for i, t in reversed(list(enumerate(self.tessere))):
            t.release(i)
        p.release()

    # ------------------------------------------------------------ modello
    def _carica(self, M, a):
        self.libera_modello()
        self.vao = QOpenGLVertexArrayObject()
        self.vao.create()
        self.vao.bind()
        V = vertici(M, a)
        self.n = len(V)
        self.dati, self.tinte = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer), QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
        p = self.aereo
        for buffer, X, campi in ((self.dati, V, ((0, 0, 3), (1, 3, 3), (2, 6, 4), (3, 10, 4), (4, 14, 2), (6, 16, 2))), (self.tinte, _tinte(M.livrea), ((5, 0, 3),))):
            buffer.create()
            buffer.setUsagePattern(QOpenGLBuffer.DynamicDraw)
            buffer.bind()
            buffer.allocate(X.tobytes(), X.nbytes)
            for posto, da, quanti in campi:
                p.enableAttributeArray(posto)
                p.setAttributeBuffer(posto, FLOAT, 4 * da, quanti, 4 * X.shape[1])
            buffer.release()
        self.vao.release()
        self.M, self.colorato = M, False

    def modello(self, M, a, v, posizione, C, B, f, W, H, colori=None, velo=0.0, spesso=1.0, ciglio=None):
        """`v` è il Volo, `v.st` lo stato delle strisce; colori = RGB per faccia al posto della livrea."""
        from .scenario import LUCE_CIELO, LUCE_PRATO, LUCE_SOLE, SOLE
        g, p = self.g, self.aereo
        p.bind()
        if self.M is not M:
            self._carica(M, a)
        if colori is not None or self.colorato:
            X = _tinte(M.livrea if colori is None else colori)
            self.tinte.bind()
            self.tinte.write(0, X.tobytes(), X.nbytes)
            self.tinte.release()
            self.colorato = colori is not None
        R = v.R
        lontano = float(np.linalg.norm(posizione - C))
        raggio = 1.2 * max(a.b, a.p.fus_lunghezza / 1000)
        vicino = max(lontano - raggio, 0.04)
        g.glEnable(PROFONDITA)
        g.glDepthMask(True)
        g.glDepthFunc(MINORE)
        g.glDisable(MISTO)
        g.glEnable(FACCE)
        self._metti(p, cg=a.cg, C=C, pos=posizione, destra=B[0], su=B[1], avanti=B[2], vista=(2 * f / W, 2 * f / H, vicino, lontano + raggio),
                    occhio=R.T @ (C - posizione), sole=R.T @ SOLE, alto=R.T[:, 2], luce_sole=LUCE_SOLE, luce_cielo=LUCE_CIELO, luce_prato=LUCE_PRATO,
                    taglio=_rgb(TAGLIO), velo=float(velo), spesso=float(spesso), ciglio=ciglio or (0.0, 0.0))
        g.glUniformMatrix3fv(p.uniformLocation("R"), 1, False, R.T.ravel().astype(float).tolist())
        if v.st is not None:
            d = con_freni(getattr(v, "viste", v.st.defl), v.alzo_freni)[:STRISCE_MAX].tolist()
            g.glUniform1fv(p.uniformLocation("defl"), len(d), d)
        x = v.fless.x if getattr(v, "fless", None) else (0.0, 0.0)
        g.glUniform2f(p.uniformLocation("freccia"), float(x[0]), float(x[1]))
        self.vao.bind()
        # Prima l'interno, poi da capo l'esterno: dove la pelle è sottilissima (bordo d'uscita) l'interno non deve spuntare
        for nascoste in (DAVANTI, DIETRO):
            g.glClear(BIT_PROFONDITA)
            g.glCullFace(nascoste)
            g.glDrawArrays(TRIANGOLI, 0, self.n)
        self.vao.release()
        p.release()
        g.glDisable(PROFONDITA)
        g.glDisable(FACCE)

    # ------------------------------------------------------------ chiusura
    def libera_modello(self):
        for q in (self.dati, self.tinte, self.vao):
            if q is not None:
                q.destroy()
        self.M = self.vao = self.dati = self.tinte = None

    def chiudi(self):
        """Con il contesto ancora attivo: dopo, la memoria della scheda non si può più restituire."""
        self.libera_modello()
        for t in self.tessere:
            t.destroy()
        self.vuoto.destroy()
        self.tessere, self.scenario = [], None

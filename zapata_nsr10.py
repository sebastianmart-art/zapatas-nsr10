"""
zapata_nsr10.py
Diseño y chequeo ESTRUCTURAL de zapatas aisladas rectangulares (NSR-10, Título C).

Unidades: kN, m, kPa, MPa.
Convención (igual que en clase):
  * L = lado en la dirección del momento (la excentricidad e = M/P se mide a lo largo de L).
  * B = lado perpendicular.
  * La columna se ubica con (desp_L, desp_B) = desplazamiento de su centro respecto al centro
    de la zapata, POSITIVO hacia el borde donde actúa σmax (criterio de clase para zapatas de
    borde y esquina). Con (0, 0) la columna es interior.
  * El tipo de columna (interior / borde / esquina) y αs se deducen de la geometría.
  * Como en clase, la presión se calcula con P y M en el centroide de la zapata.
Geotecnia: sigma_adm es solo un DATO de entrada para comparar.

Modos:  DISEÑO  -> B, L, h, armado = None (el programa los determina)
        CHEQUEO -> se entregan B, L, h, r_prima y armado (el programa verifica)
Cada verificación se hace para TODAS las combinaciones y se reporta la más desfavorable
(la teoría pide diseñar "para cada combinación, sin envolventes de combinaciones").
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from math import ceil, floor, sqrt
from typing import Dict, List, Optional, Tuple

PHI_V = 0.75    # cortante
PHI_M = 0.90    # flexión
PHI_APL = 0.65  # aplastamiento (C.9.3.2.4)

# Barras NSR-10: No. -> (diámetro mm, área cm²)
BARRAS = {3: (9.5, 0.71), 4: (12.7, 1.29), 5: (15.9, 2.00), 6: (19.1, 2.84),
          7: (22.2, 3.87), 8: (25.4, 5.10)}

ALFA_S = {0: 40, 1: 30, 2: 20}                      # según # de bordes que corta el perímetro
TIPO = {0: "medianera", 1: "de borde", 2: "esquinera"}


# ----------------------------------------------------------------------------------
# Datos de entrada
# ----------------------------------------------------------------------------------
@dataclass
class Materiales:
    fc: float = 21.0    # MPa
    fy: float = 420.0   # MPa
    lam: float = 1.0


@dataclass
class Columna:
    c_L: float              # dimensión paralela a L [m]
    c_B: float              # dimensión paralela a B [m]
    desp_L: float = 0.0     # + hacia el borde de σmax (a lo largo de L)
    desp_B: float = 0.0     # + hacia un borde (a lo largo de B)
    ras_L: bool = False     # columna al ras del lindero de σmax en L (calcula desp_L solo)
    ras_B: bool = False     # columna al ras de un borde en B (calcula desp_B solo)


@dataclass
class Comb:
    nombre: str
    P: float   # kN
    M: float   # kN·m, momento en la dirección L (la presión varía a lo largo de L)
    Mb: float = 0.0   # kN·m, momento en la dirección B (opcional; activa el chequeo biaxial)


@dataclass
class Entrada:
    mat: Materiales
    col: Columna
    sigma_adm: float
    serv: List[Comb]
    ult: List[Comb]
    B: Optional[float] = None
    L: Optional[float] = None
    h: Optional[float] = None
    r_prima: Optional[float] = None
    rec: float = 0.075
    barra_malla: int = 4
    barra_col: int = 5
    porticos_DES: bool = False
    factor_peso: float = 1.1
    armado_L: Optional[Tuple[int, int]] = None   # (No. barra, cantidad) barras // L
    armado_B: Optional[Tuple[int, int]] = None   # (No. barra, cantidad) barras // B
    exc_columna: bool = True   # sumar P·e (columna desplazada del centroide) al momento; False = viga de amarre la absorbe


# ----------------------------------------------------------------------------------
# Utilidades
# ----------------------------------------------------------------------------------
def redondear_dim(x: float, paso: float = 0.05) -> float:
    return round(ceil(x / paso - 1e-9) * paso, 2)


def redondear_h(x: float, paso: float = 0.05, tol: float = 0.01) -> float:
    """Sube a múltiplo de 5 cm aceptando hasta 1 cm de exceso (criterio de clase)."""
    return round(ceil((x - tol) / paso - 1e-9) * paso, 2)


def lado_cuadrado(P: float, e: float, s_adm: float) -> float:
    f = lambda x: s_adm * x ** 3 - P * x - 6 * P * e
    lo, hi = 0.1, 50.0
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if f(mid) > 0 else (mid, hi)
    return hi


def largo_dado_B(P: float, e: float, s_adm: float, B: float) -> float:
    a = s_adm * B
    return (P + sqrt(P * P + 24 * a * P * e)) / (2 * a)


# ----------------------------------------------------------------------------------
# Presión de contacto (uniaxial) y biaxial
# ----------------------------------------------------------------------------------
@dataclass
class Presion:
    nombre: str
    P: float
    e: float
    s_max: float
    s_min: float
    lc: float
    parcial: bool


def presion(c: Comb, B: float, L: float, factor: float = 1.0) -> Presion:
    P = c.P * factor
    e = abs(c.M) / P
    if e <= L / 6 + 1e-12:
        q = P / (B * L)
        return Presion(c.nombre, P, e, q * (1 + 6 * e / L), q * (1 - 6 * e / L), L, False)
    lc = 3 * (L / 2 - e)
    if lc <= 0:
        raise ValueError(f"{c.nombre}: e={e:.3f} m >= L/2, la resultante queda fuera de la zapata")
    return Presion(c.nombre, P, e, 2 * P / (lc * B), 0.0, lc, True)


def presion_biaxial(P: float, Mx: float, My: float, B: float, L: float,
                    factor: float = 1.1) -> Dict:
    """σ = P*/(BL) ± Mx·(B/2)/(L·B³/12) ± My·(L/2)/(B·L³/12) en las 4 esquinas.
    Mx: momento alrededor del eje x (actúa a lo largo de B). My: alrededor de y (a lo largo de L)."""
    Ps = P * factor
    q = Ps / (B * L)
    dx = abs(Mx) * (B / 2) / (L * B ** 3 / 12)
    dy = abs(My) * (L / 2) / (B * L ** 3 / 12)
    esq = {"σ1 (+,+)": q + dx + dy, "σ2 (-,-)": q - dx - dy,
           "σ3 (-,+)": q - dx + dy, "σ4 (+,-)": q + dx - dy}
    return dict(P_star=Ps, q=q, d_sx=dx, d_sy=dy, esquinas=esq, rombo=(dx + dy) / q,
                s_max=max(esq.values()), s_min=min(esq.values()),
                tension=min(esq.values()) < 0)


class Distribucion:
    """Presión lineal q(y), y medido desde el borde de σmax. Valores por unidad de ancho."""

    def __init__(self, p: Presion):
        self.smax, self.yc = p.s_max, p.lc
        self.m = (p.s_max - p.s_min) / p.lc

    def F(self, a: float, b: float) -> float:      # ∫ q dy
        a, b = min(a, self.yc), min(b, self.yc)
        return self.smax * (b - a) - self.m * (b * b - a * a) / 2

    def G(self, a: float, b: float) -> float:      # ∫ q·y dy
        a, b = min(a, self.yc), min(b, self.yc)
        return self.smax * (b * b - a * a) / 2 - self.m * (b ** 3 - a ** 3) / 3


# ----------------------------------------------------------------------------------
# Longitudes de desarrollo (cm), db en mm
# ----------------------------------------------------------------------------------
def ld_traccion_cm(db: float, m: Materiales) -> int:        # C.12.2.2
    k = 2.1 if db <= 19.1 else 1.7
    return ceil(max(m.fy / (k * m.lam * sqrt(m.fc)) * db, 300) / 10 - 1e-9)


def ldc_cm(db: float, m: Materiales) -> int:                # C.12.3.2
    return ceil(max(0.24 * m.fy / (m.lam * sqrt(m.fc)) * db, 0.043 * m.fy * db) / 10 - 1e-9)


def ldh_cm(db: float, m: Materiales) -> int:                # C.12.5.2
    return ceil(max(0.24 * m.fy / (m.lam * sqrt(m.fc)) * db, 8 * db, 150) / 10 - 1e-9)


# ----------------------------------------------------------------------------------
# Geometría de la columna dentro de la zapata y perímetro crítico
# ----------------------------------------------------------------------------------
def geometria_col(col: Columna, B: float, L: float, d: float) -> Dict:
    sn = L / 2 - col.desp_L - col.c_L / 2     # voladizo lado σmax (a lo largo de L)
    sf = L / 2 + col.desp_L - col.c_L / 2     # voladizo lado opuesto
    bn = B / 2 - col.desp_B - col.c_B / 2
    bf = B / 2 + col.desp_B - col.c_B / 2
    if min(sn, sf, bn, bf) < -1e-9:
        raise ValueError("La columna se sale de la zapata")
    sn, sf, bn, bf = (max(x, 0.0) for x in (sn, sf, bn, bf))
    eLn, eLf, eBn, eBf = (min(d / 2, x) for x in (sn, sf, bn, bf))
    b1 = col.c_L + eLn + eLf
    b2 = col.c_B + eBn + eBf
    hits_L = int(sn < d / 2 - 1e-9) + int(sf < d / 2 - 1e-9)
    hits_B = int(bn < d / 2 - 1e-9) + int(bf < d / 2 - 1e-9)
    n = min(hits_L + hits_B, 2)
    return dict(sn=sn, sf=sf, bn=bn, bf=bf, b1=b1, b2=b2,
                bo=2 * b1 + 2 * b2 - hits_L * b2 - hits_B * b1, Ao=b1 * b2,
                tipo=TIPO[n], alfa_s=ALFA_S[n],
                y_a=sn - eLn, y_b=sn + col.c_L + eLf,
                beta=max(col.c_L, col.c_B) / min(col.c_L, col.c_B))


def capacidad_punz(geo: Dict, d: float, mat: Materiales) -> Dict[str, float]:
    k = PHI_V * mat.lam * sqrt(mat.fc) * 1000
    bo = geo["bo"]
    v1 = k * 0.17 * (1 + 2 / geo["beta"]) * bo * d
    v2 = k * 0.083 * (geo["alfa_s"] * d / bo + 2) * bo * d
    v3 = k * 0.33 * bo * d
    return dict(phiVc1=v1, phiVc2=v2, phiVc3=v3, phiVc=min(v1, v2, v3))


def demanda(c: Comb, B: float, L: float, d: float, geo: Dict, mat: Materiales) -> Dict:
    p = presion(c, B, L, 1.0)
    dist = Distribucion(p)
    Pu = c.P
    k = PHI_V * mat.lam * sqrt(mat.fc) * 1000
    sn, sf = geo["sn"], geo["sf"]

    # Punzonamiento: reacción del suelo dentro de Ao
    Vu_p = Pu - geo["b2"] * dist.F(geo["y_a"], geo["y_b"])

    # Cortante en una dirección (sentido L): franjas lado σmax (y=0) y lado opuesto
    XLn, XLf = sn - d, sf - d
    Vu_L = max(B * dist.F(0, XLn) if XLn > 1e-9 else 0.0,
               B * dist.F(L - XLf, L) if XLf > 1e-9 else 0.0)
    # Sentido B: la presión es uniforme en B
    XB = max(geo["bn"], geo["bf"]) - d
    Vu_B = Pu * XB / B if XB > 1e-9 else 0.0

    # Momentos en la cara de la columna
    Mn = B * (sn * dist.F(0, sn) - dist.G(0, sn)) if sn > 1e-9 else 0.0
    a = L - sf
    Mf = B * (dist.G(a, L) - a * dist.F(a, L)) if sf > 1e-9 else 0.0
    sB = max(geo["bn"], geo["bf"])
    return dict(nombre=c.nombre, Pu=Pu, e=p.e, s_max=p.s_max, s_min=p.s_min, parcial=p.parcial,
                Vu_p=Vu_p, Vu_L=Vu_L, Vu_B=Vu_B,
                phiVc_L=k * 0.17 * B * d, phiVc_B=k * 0.17 * L * d,
                Mu_L=max(Mn, Mf), Mu_B=Pu * sB ** 2 / (2 * B))


# ----------------------------------------------------------------------------------
# Flexión, refuerzo, anclaje, aplastamiento
# ----------------------------------------------------------------------------------
def rho_min(fy: float) -> float:       # C.7.12.2.1
    if fy < 420:
        return 0.0020
    return max(0.0018 * 420 / fy, 0.0014)


def flexion(Mu: float, b: float, d: float, h: float, mat: Materiales, rec: float,
            barra: int, armado: Optional[Tuple[int, int]]) -> Dict:
    fy, fc = mat.fy * 1000, mat.fc * 1000
    A_, B_ = PHI_M * fy ** 2 / (1.7 * fc * b), PHI_M * fy * d
    disc = B_ ** 2 - 4 * A_ * Mu
    As_req = (B_ - sqrt(disc)) / (2 * A_) * 1e4 if disc >= 0 else float("inf")   # cm²
    As_min = rho_min(mat.fy) * b * h * 1e4
    As_nec = max(As_req, As_min)
    s_max = min(3 * h, 0.45)

    def geom(nb, n):
        db = BARRAS[nb][0] / 1000
        s = (b - 2 * rec - db) / (n - 1) if n > 1 else float("inf")
        return db, s, floor(s * 100 + 1e-9) / 100          # s adoptada: redondeo por debajo

    if armado is not None:
        nb, n = armado
        db, s, s_ad = geom(nb, n)
    else:
        for nb in range(barra, 9):
            n = ceil(As_nec / BARRAS[nb][1] - 1e-9)
            db = BARRAS[nb][0] / 1000
            n = max(n, ceil((b - 2 * rec - db) / s_max - 1e-9) + 1)
            db, s, s_ad = geom(nb, n)
            if s_ad - db >= max(db, 0.025):
                break
    As_sum = n * BARRAS[nb][1]
    a = As_sum / 1e4 * fy / (1.7 * fc * b)
    phiMn = PHI_M * As_sum / 1e4 * fy * (d - a)
    ok_s = s_ad <= s_max + 1e-9 and s_ad - db >= max(db, 0.025) - 1e-9
    ok = As_sum >= As_nec - 1e-9 and phiMn >= Mu - 1e-9 and ok_s
    return dict(Mu=Mu, b=b, As_req=As_req, As_min=As_min, As_nec=As_nec, barra=nb, n=n,
                As_sum=As_sum, phiMn=phiMn, eta=Mu / phiMn if phiMn > 0 else float("inf"),
                s=s, s_ad=s_ad, s_max=s_max, ok_s=ok_s, ok=ok)


def anclaje(barra: int, voladizos: List[float], rec: float, mat: Materiales) -> Dict:
    """Desarrollo del refuerzo de la zapata en el voladizo más corto (con momento)."""
    db = BARRAS[barra][0]
    vol = min(v for v in voladizos if v > 1e-9)
    disp = (vol - rec) * 100
    ld, ldh = ld_traccion_cm(db, mat), ldh_cm(db, mat)
    return dict(barra=barra, disp=disp, ld=ld, ldh=ldh, recto=ld <= disp,
                gancho_ok=ldh <= disp)


def anclaje_columna(en: Entrada, r_p: float, h: float) -> Dict:
    """Desarrollo de las barras de la columna dentro de la zapata: h >= Ld + r' (teoría)."""
    db = BARRAS[en.barra_col][0]
    ldc, ldh = ldc_cm(db, en.mat), ldh_cm(db, en.mat)
    usa = max(ldc, ldh) if en.porticos_DES else ldc
    h_req = usa / 100 + r_p
    return dict(barra=en.barra_col, ldc=ldc, ldh=ldh, usa=usa, h_req=h_req,
                ok=h >= h_req - 0.01 - 1e-9)


def aplastamiento(Pu: float, col: Columna, geo: Dict, h: float, mat: Materiales) -> Dict:
    """C.10.14: φ·0.85·f'c·A1·min(√(A2/A1), 2); pendiente 1V:2H para A2."""
    A1 = col.c_L * col.c_B
    ext_L = min(2 * h, geo["sn"], geo["sf"])
    ext_B = min(2 * h, geo["bn"], geo["bf"])
    A2 = (col.c_L + 2 * ext_L) * (col.c_B + 2 * ext_B)
    fac = min(sqrt(A2 / A1), 2.0)
    cap = PHI_APL * 0.85 * mat.fc * 1000 * A1 * fac
    return dict(A1=A1, A2=A2, factor=fac, phiBn=cap, Pu=Pu, eta=Pu / cap, ok=Pu <= cap)


def viga_amarre(luz: float, Aa: float, P: float, b: float, h: float,
                barra: int, n_barras: int, mat: Materiales) -> Dict:
    """Viga de amarre (criterio de clase): hmin = luz/20, Pu = 0.25·Aa·P, φPnt = 0.9·As·fy,
    As,min = 0.0018·b·h. Confirmar el factor de fuerza axial en el numeral vigente de la NSR-10."""
    As = n_barras * BARRAS[barra][1]
    Pu_t = 0.25 * Aa * P
    phiPnt = 0.9 * As / 1e4 * mat.fy * 1000
    As_min = 0.0018 * b * h * 1e4
    return dict(h_min=luz / 20, ok_h=h >= luz / 20 - 1e-9, Pu=Pu_t, As=As, As_min=As_min,
                ok_As=As >= As_min, phiPnt=phiPnt, ok_P=phiPnt >= Pu_t)


# ----------------------------------------------------------------------------------
# Cálculo principal
# ----------------------------------------------------------------------------------
def calcular(en: Entrada) -> Dict:
    mat, col = en.mat, en.col
    notas: List[str] = []

    # 1) Dimensiones -------------------------------------------------------------
    B, L = en.B, en.L
    dims_calculadas = B is None or L is None
    B_libre = en.B is None
    if B is None or L is None:
        if B is None and L is not None:
            raise ValueError("Si entrega L, entregue también B")
        req = []
        for c in en.serv:
            P = c.P * en.factor_peso
            e = abs(c.M) / P
            req.append(lado_cuadrado(P, e, en.sigma_adm) if B is None
                       else largo_dado_B(P, e, en.sigma_adm, B))
        dim = redondear_dim(max(req))
        L = dim
        B = dim if B is None else B
        notas.append(f"Dimensiones por presión admisible (máx. requerido {max(req):.2f} m)")

    # 1b) Excentricidad de la columna y presiones (uniaxial en L y biaxial en las 4 esquinas)
    def _desp(Bx, Lx):
        dL = (Lx / 2 - col.c_L / 2) if col.ras_L else col.desp_L
        dB = (Bx / 2 - col.c_B / 2) if col.ras_B else col.desp_B
        return dL, dB

    def _eff(cs, Bx, Lx):
        """Momentos respecto al centroide de la zapata: M + P·(desplazamiento de la columna)."""
        if not en.exc_columna:
            return list(cs)
        dL, dB = _desp(Bx, Lx)
        return [Comb(c.nombre, c.P, abs(c.M) + c.P * dL, abs(c.Mb) + c.P * dB) for c in cs]

    es_esq = (col.ras_L and col.ras_B) or (col.desp_L > 0 and col.desp_B > 0)   # esquinera: siempre biaxial

    def _serv(Bx, Lx):
        cs = _eff(en.serv, Bx, Lx)
        pr = [presion(c, Bx, Lx, en.factor_peso) for c in cs]
        bx = ([dict(nombre=c.nombre, **presion_biaxial(c.P, c.Mb, c.M, Bx, Lx, en.factor_peso))
               for c in cs] if (es_esq or any(abs(c.Mb) > 1e-12 for c in cs)) else [])
        ok_u = True if es_esq else all(x.s_max <= en.sigma_adm + 1e-9 and not x.parcial for x in pr)
        ok_b = all(b["s_max"] <= en.sigma_adm + 1e-9 and not b["tension"] for b in bx)
        return cs, pr, bx, ok_u, ok_b

    hay_extra = any(abs(c.Mb) > 1e-12 for c in en.serv) or (
        en.exc_columna and (col.ras_L or col.ras_B or col.desp_L > 0 or col.desp_B > 0))
    if hay_extra and dims_calculadas:
        antes = (B, L)
        listo = False
        for _ in range(300):
            try:
                _, _, _, ok_u, ok_b = _serv(B, L)
                listo = ok_u and ok_b
            except ValueError:
                listo = False
            if listo:
                break
            L = round(L + 0.05, 2)
            if B_libre:
                B = L
        if not listo:
            raise ValueError(
                "Con la columna al ras del lindero y sin viga de amarre, la resultante queda fuera del "
                "tercio central para cualquier tamaño de zapata (e = L/2 − c/2 crece con L). Marca que "
                "una viga de amarre absorbe la excentricidad, o usa el modo Chequear.")
        if (B, L) != antes:
            notas.append(f"Dimensiones aumentadas a B={B:.2f} m, L={L:.2f} m para cumplir las presiones "
                         "(excentricidad de la columna y/o presión biaxial)")

    if col.ras_L or col.ras_B:       # columna al ras de bordes: se calcula el desplazamiento
        dL_, dB_ = _desp(B, L)
        col = replace(col, desp_L=dL_, desp_B=dB_)
        en = replace(en, col=col)

    ubic = 2 if ((col.ras_L and col.ras_B) or (col.desp_L > 0 and col.desp_B > 0)) else \
        (1 if (col.ras_L or col.ras_B or col.desp_L > 0 or col.desp_B > 0) else 0)   # ubicación declarada
    serv_c, serv, biax, ok_serv, ok_biax = _serv(B, L)
    hay_biax = bool(biax)
    exc_on = bool(en.exc_columna and (col.desp_L > 0 or col.desp_B > 0))
    ult_c = _eff(en.ult, B, L)

    # 2) Espesor y altura efectiva ----------------------------------------------------
    db_malla = BARRAS[en.barra_malla][0] / 1000
    r_p = en.r_prima if en.r_prima is not None else round(en.rec + 2 * db_malla, 2)
    h_fijo = en.h is not None
    if h_fijo:
        h = en.h
    else:
        db_c = BARRAS[en.barra_col][0]
        l_anc = (max(ldc_cm(db_c, mat), ldh_cm(db_c, mat)) if en.porticos_DES
                 else ldc_cm(db_c, mat)) / 100
        h = max(redondear_h(l_anc + r_p), redondear_h(r_p + 0.15, tol=0))
        notas.append(f"h inicial = anclaje de la columna ({l_anc*100:.0f} cm) + r' ({r_p*100:.0f} cm)")

    while True:
        d = round(h - r_p, 4)
        geo = geometria_col(col, B, L, d)
        pz = {**geo, **capacidad_punz(geo, d, mat)}
        dem = [demanda(c, B, L, d, geo, mat) for c in ult_c]
        env = {k: max(x[k] for x in dem) for k in ("Vu_p", "Vu_L", "Vu_B", "Mu_L", "Mu_B")}
        ok_cort = (env["Vu_p"] <= pz["phiVc"] and env["Vu_L"] <= dem[0]["phiVc_L"]
                   and env["Vu_B"] <= dem[0]["phiVc_B"])
        if ok_cort or h_fijo or h >= 1.5:
            break
        notas.append(f"h={h:.2f} m no cumple cortante -> se aumenta a {h + 0.05:.2f} m")
        h = round(h + 0.05, 2)

    # 3) Flexión y refuerzo ----------------------------------------------------------
    fl_L = flexion(env["Mu_L"], B, d, h, mat, en.rec, en.barra_malla, en.armado_L)
    fl_B = flexion(env["Mu_B"], L, d, h, mat, en.rec, en.barra_malla, en.armado_B)
    if abs(L - B) > 1e-9:       # banda central en la dirección corta (C.15.4.4.2)
        corta = fl_B if L > B else fl_L
        gam = 2 / (max(L, B) / min(L, B) + 1)
        corta["banda"] = dict(gamma=gam, As=gam * corta["As_sum"],
                              n=ceil(gam * corta["n"] - 1e-9), ancho=min(L, B))

    # 4) Anclajes y aplastamiento ----------------------------------------------------
    an_L = anclaje(fl_L["barra"], [geo["sn"], geo["sf"]], en.rec, mat)
    an_B = anclaje(fl_B["barra"], [geo["bn"], geo["bf"]], en.rec, mat)
    an_col = anclaje_columna(en, r_p, h)
    apl = aplastamiento(max(c.P for c in en.ult), col, geo, h, mat)

    ok_d = d >= 0.15 - 1e-9
    ok_anc = an_L["recto"] and an_B["recto"]
    for nom, a in (("L", an_L), ("B", an_B)):
        if not a["recto"] and a["gancho_ok"]:
            notas.append(f"Barras // {nom}: no desarrollan rectas; con gancho estándar "
                         f"(Ldh={a['ldh']} cm) sí cabe.")
    if ubic != 0:
        notas.append(f"Columna {TIPO[ubic]}: no incluye transferencia de momento (γv·Mu) "
                     "ni equilibrio de la excentricidad de la columna (viga de amarre); revisar aparte.")
    if any(x["parcial"] for x in dem):
        notas.append("Hay combinaciones últimas con contacto parcial (e > L/6).")
    if hay_biax:
        notas.append("Con momento en la dirección B solo se hace el chequeo de presiones biaxiales de "
                     "servicio; cortante y flexión usan el momento en la dirección L.")

    cumple = (ok_serv and ok_biax and ok_cort and fl_L["ok"] and fl_B["ok"] and ok_anc
              and an_col["ok"] and apl["ok"] and ok_d)
    return dict(ubic=ubic, tipo_ub=TIPO[ubic], en=en, B=B, L=L, h=h, d=d, r_p=r_p, serv=serv, serv_c=serv_c, ult_c=ult_c, exc_on=exc_on, ok_serv=ok_serv, biax=biax, ok_biax=ok_biax, hay_biax=hay_biax, dem=dem,
                env=env, pz=pz, geo=geo, ok_cort=ok_cort, fl_L=fl_L, fl_B=fl_B,
                an_L=an_L, an_B=an_B, an_col=an_col, apl=apl, ok_d=ok_d, ok_anc=ok_anc,
                notas=notas, cumple=cumple)


# ----------------------------------------------------------------------------------
# Memoria de cálculo
# ----------------------------------------------------------------------------------
def _ck(x: bool) -> str:
    return "OK" if x else "NO CUMPLE"


def memoria(r: Dict, titulo: str = "ZAPATA") -> str:
    en, pz, env, geo = r["en"], r["pz"], r["env"], r["geo"]
    B, L, h, d = r["B"], r["L"], r["h"], r["d"]
    out: List[str] = []
    w = out.append
    w("=" * 78)
    w(f" MEMORIA DE CÁLCULO — {titulo}  (NSR-10, Título C)")
    w("=" * 78)
    w(f"f'c={en.mat.fc} MPa  fy={en.mat.fy} MPa  Columna {en.col.c_L}x{en.col.c_B} m "
      f"-> {r['tipo_ub']} (perímetro crítico de punzonamiento tipo {geo['tipo']}, αs={geo['alfa_s']})")
    w(f"Zapata B={B:.2f} m  L={L:.2f} m  h={h:.2f} m  r'={r['r_p']:.3f} m  d={d:.3f} m"
      f"   [{_ck(r['ok_d'])}: d >= 150 mm, C.15.7]")
    for n in r["notas"]:
        w(f" * {n}")
    if r["exc_on"]:
        w(f" * Presiones con M total = |M| + P·e_c (e_c = {en.col.desp_L:.3f} m en L"
          + (f", {en.col.desp_B:.3f} m en B" if en.col.desp_B > 0 else "") + "); sin viga de amarre")

    esq = r["ubic"] == 2
    if not esq:
        w("\n1. PRESIONES DE SERVICIO (P* = %.2f P)   σadm = %.1f kPa" % (en.factor_peso, en.sigma_adm))
        w(f"{'Comb':<6}{'P*':>9}{'e':>8}{'L/6':>7}{'σmax':>9}{'σmin':>9}   e<=L/6   σmax<=σadm")
        for p in r["serv"]:
            w(f"{p.nombre:<6}{p.P:>9.2f}{p.e:>8.3f}{L/6:>7.3f}{p.s_max:>9.2f}{p.s_min:>9.2f}"
              f"   {'OK' if not p.parcial else 'NO':<8} {'OK' if p.s_max <= en.sigma_adm + 1e-9 else 'NO'}")
        w(f"   -> {_ck(r['ok_serv'])}")

    if r["hay_biax"]:
        w(("\n1. PRESIONES DE SERVICIO, ESQUINERA (4 esquinas)" if esq else "\n1b. PRESIONES BIAXIALES EN LAS 4 ESQUINAS (servicio)")
          + f"   σadm = {en.sigma_adm:.1f} kPa\n    σ = P*/(BL) ± Mb·(B/2)/(L·B³/12) ± M·(L/2)/(B·L³/12)")
        w(f"{'Comb':<6}{'σ1':>9}{'σ2':>9}{'σ3':>9}{'σ4':>9}{'σmax':>9}{'σmin':>9}  6eB/B+6eL/L  σmax<=σadm  sin tensión")
        for b in r["biax"]:
            e4 = list(b["esquinas"].values())
            w(f"{b['nombre']:<6}{e4[0]:>9.2f}{e4[1]:>9.2f}{e4[2]:>9.2f}{e4[3]:>9.2f}{b['s_max']:>9.2f}"
              f"{b['s_min']:>9.2f}  {b['rombo']:>11.3f}   {'OK' if b['s_max'] <= en.sigma_adm + 1e-9 else 'NO':<11} "
              f"{'OK' if not b['tension'] else 'NO'}")
        w(f"   -> {_ck(r['ok_biax'])}")

    w("\n2. PRESIONES ÚLTIMAS Y DEMANDAS POR COMBINACIÓN")
    w(f"{'Comb':<6}{'Pu':>8}{'e':>7}{'σmax':>9}{'σmin':>8}{'Vu punz':>9}{'Vu L':>8}{'Vu B':>8}"
      f"{'Mu L':>8}{'Mu B':>8}")
    for x in r["dem"]:
        w(f"{x['nombre']:<6}{x['Pu']:>8.1f}{x['e']:>7.3f}{x['s_max']:>9.2f}{x['s_min']:>8.2f}"
          f"{x['Vu_p']:>9.1f}{x['Vu_L']:>8.1f}{x['Vu_B']:>8.1f}{x['Mu_L']:>8.1f}{x['Mu_B']:>8.1f}")
    w(f"{'MAX':<6}{'':>8}{'':>7}{'':>9}{'':>8}{env['Vu_p']:>9.1f}{env['Vu_L']:>8.1f}"
      f"{env['Vu_B']:>8.1f}{env['Mu_L']:>8.1f}{env['Mu_B']:>8.1f}   (peor caso de cada verificación)")

    w("\n3. PUNZONAMIENTO (C.11.11.2)")
    w(f"αs={pz['alfa_s']}  β={pz['beta']:.3f}  bo={pz['bo']:.3f} m  Ao={pz['Ao']:.4f} m²")
    w(f"φVc1={pz['phiVc1']:.1f}  φVc2={pz['phiVc2']:.1f}  φVc3={pz['phiVc3']:.1f}  "
      f"-> φVc={pz['phiVc']:.1f} kN")
    w(f"Vu={env['Vu_p']:.1f} kN   η={env['Vu_p']/pz['phiVc']:.2f}  -> {_ck(env['Vu_p'] <= pz['phiVc'])}")

    w("\n4. CORTANTE EN UNA DIRECCIÓN (C.11.2)")
    c0 = r["dem"][0]
    w(f"Sentido L: Vu={env['Vu_L']:.1f}  φVc={c0['phiVc_L']:.1f} kN  "
      f"η={env['Vu_L']/c0['phiVc_L']:.2f}  -> {_ck(env['Vu_L'] <= c0['phiVc_L'])}")
    w(f"Sentido B: Vu={env['Vu_B']:.1f}  φVc={c0['phiVc_B']:.1f} kN  "
      f"η={env['Vu_B']/c0['phiVc_B']:.2f}  -> {_ck(env['Vu_B'] <= c0['phiVc_B'])}")

    w("\n5. FLEXIÓN (C.15.4, C.10, C.7.12)")
    for nom, f in (("Sentido L (barras // L)", r["fl_L"]), ("Sentido B (barras // B)", r["fl_B"])):
        w(f"{nom}: Mu={f['Mu']:.1f} kN·m  b={f['b']:.2f} m")
        w(f"   As,req={f['As_req']:.2f}  As,min={f['As_min']:.2f}  -> As necesario={f['As_nec']:.2f} cm²")
        w(f"   Armado: {f['n']}#{f['barra']}  (As={f['As_sum']:.2f} cm²)  "
          f"s={f['s']*100:.1f} cm -> @{f['s_ad']:.2f} m (máx {f['s_max']*100:.0f} cm)  "
          f"φMn={f['phiMn']:.1f} kN·m  η={f['eta']:.2f}  -> {_ck(f['ok'])}")
        if "banda" in f:
            bd = f["banda"]
            w(f"   Dirección corta: banda central de {bd['ancho']:.2f} m con γ={bd['gamma']:.3f} "
              f"-> As={bd['As']:.2f} cm² (>= {bd['n']} barras en la banda); resto en los extremos (C.15.4.4.2)")

    w("\n6. ANCLAJE DEL REFUERZO DE LA ZAPATA (C.12)")
    for nom, a in (("Sentido L", r["an_L"]), ("Sentido B", r["an_B"])):
        est = ("OK recto" if a["recto"] else
               (f"NO CUMPLE recto; con GANCHO estándar sí cabe (Ldh={a['ldh']} cm)"
                if a["gancho_ok"] else "NO CUMPLE (ni con gancho)"))
        w(f"{nom}: #{a['barra']}  Ld={a['ld']} cm  disponible={a['disp']:.1f} cm  -> {est}")

    ac = r["an_col"]
    w("\n7. ANCLAJE DE LA COLUMNA EN LA ZAPATA (espesor mínimo)")
    w(f"Barra de columna #{ac['barra']}: Ldc={ac['ldc']} cm, Ldh={ac['ldh']} cm "
      f"({'DES: se usa el mayor' if en.porticos_DES else 'se usa Ldc'})  -> h requerido={ac['h_req']:.3f} m "
      f"vs h={h:.2f} m  -> {_ck(ac['ok'])}")

    ap = r["apl"]
    w("\n8. APLASTAMIENTO EN LA BASE DE LA COLUMNA (C.10.14)")
    w(f"A1={ap['A1']:.3f} m²  A2={ap['A2']:.3f} m²  √(A2/A1)≤2 -> {ap['factor']:.2f}  "
      f"φBn={ap['phiBn']:.0f} kN  Pu={ap['Pu']:.1f} kN  η={ap['eta']:.2f}  -> {_ck(ap['ok'])}")

    from normativa import texto_normativa
    w(texto_normativa(r))

    w("\n" + "-" * 78)
    w(f" RESULTADO GLOBAL: {'CUMPLE' if r['cumple'] else 'NO CUMPLE'}")
    w("-" * 78)
    return "\n".join(out)

"""
paso_a_paso.py
Explica el cálculo de la zapata en el orden de las hojas de clase: para cada paso da la teoría,
la fórmula, los números reemplazados con los datos del usuario y el resultado.

pasos(r)      -> lista de pasos a partir del resultado de zapata_nsr10.calcular()
Las fórmulas están en LaTeX (se muestran con st.latex).
"""
from __future__ import annotations

from math import sqrt
from typing import Dict, List

import informe as inf
import zapata_nsr10 as z


def pasos(r: Dict) -> List[Dict]:
    en, mat, col = r["en"], r["en"].mat, r["en"].col
    B, L, h, d, rp = r["B"], r["L"], r["h"], r["d"], r["r_p"]
    geo, pz, env, dem = r["geo"], r["pz"], r["env"], r["dem"]
    fc, fy, lam = mat.fc, mat.fy, mat.lam
    sq = sqrt(fc)
    S: List[Dict] = []

    def add(titulo, teoria, formulas, reemplazos, resultado, estado=None, norma=""):
        S.append(dict(titulo=titulo, teoria=teoria, formulas=formulas, reemplazos=reemplazos,
                      resultado=resultado, estado=estado, norma=norma))

    # ------------------------------------------------------------------ 0. datos
    add("Datos y convenciones",
        "L es el lado en la dirección del momento y B el lado perpendicular. El área de la zapata se "
        "dimensiona con cargas de servicio (el suelo ya trae su factor de seguridad en σadm) y el "
        "concreto se diseña con cargas mayoradas (resistencia última). Cada verificación se hace "
        "para todas las combinaciones y se toma la más desfavorable.",
        [], [],
        f"Columna {col.c_L} × {col.c_B} m ({r["tipo_ub"]}), f'c = {fc:g} MPa, fy = {fy:g} MPa, "
        f"σadm = {en.sigma_adm:g} kPa, factor de peso = {en.factor_peso:g}.")

    # ------------------------------------------------------------------ 1. B y L (solo diseño)
    if en.L is None:
        filas, reqs = [], []
        for c in en.serv:
            P = c.P * en.factor_peso
            e = abs(c.M) / P
            x = (z.lado_cuadrado(P, e, en.sigma_adm) if en.B is None
                 else z.largo_dado_B(P, e, en.sigma_adm, en.B))
            reqs.append(x)
            filas.append(rf"\text{{Comb. {c.nombre}: }} P^*={P:.2f}\ \text{{kN}},\ e={e:.3f}\ \text{{m}}"
                         rf"\ \Rightarrow\ x={x:.2f}\ \text{{m}}")
        add("Dimensiones en planta B y L",
            "Para cada combinación de servicio se busca el lado x (zapata cuadrada, B = L = x) con el "
            "que la presión máxima iguala a la admisible. Se escoge el mayor x y se aproxima a "
            "múltiplos de 5 cm. Después se comprueba que la excentricidad cumpla e ≤ L/6.",
            [r"\sigma_{adm} = \dfrac{P^*}{x^2}\left(1+\dfrac{6e}{x}\right)"],
            filas,
            f"x máximo = {max(reqs):.2f} m  →  B = L = {L:.2f} m.", True,
            "Presión admisible (dato del estudio de suelos)")

    # ------------------------------------------------------------------ 2. presiones de servicio
    ps = max(r["serv"], key=lambda p: p.s_max)
    c = r["serv_c"][r["serv"].index(ps)]            # combinación con momentos respecto al centroide
    c0 = en.serv[r["serv"].index(ps)]
    rem = [rf"P^* = {en.factor_peso:.2f}\cdot {c.P:.2f} = {ps.P:.2f}\ \text{{kN}}"]
    if r["exc_on"]:
        rem += [rf"M_{{total}} = |M| + P\cdot e_c = {abs(c0.M):.2f} + {c.P:.2f}\cdot {en.col.desp_L:.3f} "
                rf"= {abs(c.M):.2f}\ \text{{kN·m}}"]
    rem += [rf"e = \dfrac{{{abs(c.M):.2f}}}{{{ps.P:.2f}}} = {ps.e:.3f}\ \text{{m}}\quad "
            rf"\text{{y}}\quad L/6 = {L/6:.3f}\ \text{{m}}"]
    if ps.parcial:
        rem += [rf"c = \dfrac{{L}}{{2}} - e = {ps.lc/3:.3f}\ \text{{m}}",
                rf"\sigma_{{max}} = \dfrac{{2\cdot {ps.P:.2f}}}{{3\cdot {ps.lc/3:.3f}\cdot {B:.2f}}} "
                rf"= {ps.s_max:.2f}\ \text{{kPa}}"]
    else:
        rem += [rf"\sigma_{{max}} = \dfrac{{{ps.P:.2f}}}{{{B:.2f}\cdot {L:.2f}}}\left(1+\dfrac{{6\cdot "
                rf"{ps.e:.3f}}}{{{L:.2f}}}\right) = {ps.s_max:.2f}\ \text{{kPa}}",
                rf"\sigma_{{min}} = \dfrac{{{ps.P:.2f}}}{{{B:.2f}\cdot {L:.2f}}}\left(1-\dfrac{{6\cdot "
                rf"{ps.e:.3f}}}{{{L:.2f}}}\right) = {ps.s_min:.2f}\ \text{{kPa}}"]
    exc_txt = ("Como la columna está desplazada del centroide una distancia e_c (al ras del lindero), su "
               "carga produce un momento adicional P·e_c y se usa M_total = |M| + P·e_c. Si una viga de "
               "amarre absorbe ese momento, se desactiva esta opción. " if r["exc_on"] else "")
    tipo = r["tipo_ub"]
    titulo_serv = {"medianera": "Presiones de servicio, medianera (momento en una dirección)",
                   "de borde": "Presiones de servicio, de borde (M + P·e de la columna)",
                   "esquinera": "Presiones de servicio, esquinera (dirección L)"}[tipo]
    intro = {"medianera": "La columna está en el centro de la zapata: la resultante solo se desplaza por el "
                          "momento M. ",
             "de borde": "La columna está al ras de UN lindero: además del momento M, la carga queda "
                         "desplazada del centroide en la dirección L y produce P·e_c. ",
             "esquinera": "La columna está al ras de DOS linderos: hay excentricidad en L y en B. En este paso "
                          "se revisa la dirección L; la dirección B y las 4 esquinas se calculan en el paso "
                          "siguiente. "}[tipo]
    add(titulo_serv,
        intro + exc_txt + "P* = f·P estima el peso de la zapata y del relleno. La excentricidad e = M/P* debe quedar en "
        "el tercio central (e ≤ L/6) para que no haya tensión bajo la zapata. Si e > L/6 hay contacto "
        "parcial: el suelo no resiste tensión, σmin = 0 y σmax = 2P*/(3cB) con c = L/2 − e. "
        f"Combinación más desfavorable: la {ps.nombre}.",
        [r"P^* = f\,P", r"e = \dfrac{|M|}{P^*}",
         r"\sigma_{max,min} = \dfrac{P^*}{B\,L}\left(1 \pm \dfrac{6e}{L}\right)"],
        rem,
        f"σmax = {ps.s_max:.1f} kPa frente a σadm = {en.sigma_adm:g} kPa; e = {ps.e:.3f} m frente a "
        f"L/6 = {L/6:.3f} m.", r["ok_serv"], "Se compara con la presión admisible, que es un dato")
    if tipo == "de borde":       # zapata de borde: fórmulas propias (casos A y B)
        S.pop()
        ec = en.col.desp_L
        rb = []
        if col.ras_L:
            rb += [rf"e_c = \dfrac{{L}}{{2}} - \dfrac{{c_L}}{{2}} = \dfrac{{{L:.2f}}}{{2}} - "
                   rf"\dfrac{{{col.c_L:.2f}}}{{2}} = {ec:.3f}\ \text{{m}}"]
        rb += [rf"P^* = {en.factor_peso:.2f}\cdot {c.P:.2f} = {ps.P:.2f}\ \text{{kN}}"]
        if r["exc_on"]:
            rb += [rf"M_{{total}} = |M| + P\cdot e_c = {abs(c0.M):.2f} + {c.P:.2f}\cdot {ec:.3f} = "
                   rf"{abs(c.M):.2f}\ \text{{kN·m}}"]
        rb += [rf"e = \dfrac{{M_{{total}}}}{{P^*}} = \dfrac{{{abs(c.M):.2f}}}{{{ps.P:.2f}}} = {ps.e:.3f}\ \text{{m}}"
               rf"\quad \text{{y}}\quad L/6 = {L/6:.3f}\ \text{{m}}"]
        if ps.parcial:
            rb += [rf"e = {ps.e:.3f} > L/6 \Rightarrow \text{{Caso B (contacto parcial)}}",
                   rf"\text{{ancho en contacto}} = 3\left(\dfrac{{L}}{{2}} - e\right) = {ps.lc:.3f}\ \text{{m}}",
                   rf"\sigma_{{max}} = \dfrac{{4P^*}}{{3B\,(L-2e)}} = \dfrac{{4\cdot {ps.P:.2f}}}"
                   rf"{{3\cdot {B:.2f}\cdot ({L:.2f}-2\cdot {ps.e:.3f})}} = {ps.s_max:.2f}\ \text{{kPa}}",
                   r"\sigma_{min} = 0"]
        else:
            rb += [rf"e = {ps.e:.3f} \le L/6 \Rightarrow \text{{Caso A (toda la base en compresión)}}",
                   rf"\sigma_{{max}} = \dfrac{{{ps.P:.2f}}}{{{B:.2f}\cdot {L:.2f}}}\left(1+\dfrac{{6\cdot "
                   rf"{ps.e:.3f}}}{{{L:.2f}}}\right) = {ps.s_max:.2f}\ \text{{kPa}}",
                   rf"\sigma_{{min}} = \dfrac{{{ps.P:.2f}}}{{{B:.2f}\cdot {L:.2f}}}\left(1-\dfrac{{6\cdot "
                   rf"{ps.e:.3f}}}{{{L:.2f}}}\right) = {ps.s_min:.2f}\ \text{{kPa}}"]
        add("Presiones de servicio, de borde (casos A y B)",
            "La columna está al ras de UN lindero, así que su carga queda a una distancia e_c del centroide "
            "de la zapata (e_c = L/2 − c/2, donde L es el lado perpendicular al lindero; en el libro de Das "
            "este lado se llama B). La excentricidad total se compara con el tercio central L/6: Caso A si "
            "e ≤ L/6 (toda la base comprimida) y Caso B si e > L/6 (despegue parcial, σmin = 0). "
            + ("Como no hay viga de amarre, se suma P·e_c al momento M. " if r["exc_on"] else
               "Una viga de amarre absorbe P·e_c, por eso solo se usa el momento M. ")
            + f"Combinación más desfavorable: la {ps.nombre}.",
            [r"e_c = \dfrac{L}{2} - \dfrac{c_L}{2}", r"e = \dfrac{|M| + P\,e_c}{P^*}",
             r"\text{Caso A } (e \le L/6):\ \sigma_{max,min} = \dfrac{P^*}{B\,L}\left(1 \pm \dfrac{6e}{L}\right)",
             r"\text{Caso B } (e > L/6):\ \sigma_{max} = \dfrac{4P^*}{3B\,(L-2e)},\ \sigma_{min}=0,\ "
             r"\text{ancho en contacto} = 3\left(\dfrac{L}{2}-e\right)"],
            rb,
            f"σmax = {ps.s_max:.1f} kPa frente a σadm = {en.sigma_adm:g} kPa; e = {ps.e:.3f} m frente a "
            f"L/6 = {L/6:.3f} m.", r["ok_serv"], "Se compara con la presión admisible, que es un dato")
    if tipo == "esquinera":      # en la esquinera la presión es solo la biaxial (paso siguiente)
        S.pop()

    # ------------------------------------------------------------------ 2b. presiones biaxiales
    if r["hay_biax"]:
        bm = max(r["biax"], key=lambda b: b["s_max"])
        cb = r["serv_c"][r["biax"].index(bm)]
        e4 = bm["esquinas"]
        cb0 = en.serv[r["biax"].index(bm)]
        eB_, eL_ = abs(cb.Mb) / bm["P_star"], abs(cb.M) / bm["P_star"]
        extra = []
        if r["exc_on"] and en.col.desp_B > 0:
            extra = [rf"M_{{b,total}} = |M_b| + P\cdot e_{{cB}} = {abs(cb0.Mb):.2f} + {cb.P:.2f}\cdot "
                     rf"{en.col.desp_B:.3f} = {abs(cb.Mb):.2f}\ \text{{kN·m}}"]
        add("Presiones de servicio, esquinera (4 esquinas)" if tipo == "esquinera"
            else "Presiones biaxiales en las 4 esquinas (servicio)",
            ("La columna está al ras de DOS linderos: la resultante tiene excentricidad en L y en B, y la "
             "presión de servicio se calcula directamente en las 4 esquinas. " if tipo == "esquinera" else "") +
            "Cuando hay momento en las dos direcciones, la presión es un plano que se calcula en cada "
            "esquina sumando a la presión media P*/(BL) los dos aportes de flexión. Se revisa que ninguna "
            "esquina supere σadm y que ninguna quede en tensión (σ < 0), porque el suelo no resiste "
            f"tensión. Combinación más desfavorable: la {bm['nombre']}.",
            [r"\sigma = \dfrac{P^*}{B\,L} \pm \dfrac{M_b\,(B/2)}{L\,B^3/12} \pm \dfrac{M\,(L/2)}{B\,L^3/12}",
             r"\dfrac{6e_B}{B} + \dfrac{6e_L}{L} \le 1 \quad \text{(núcleo romboidal: sin tensión)}"],
            extra + [rf"e_B = {eB_:.3f}\ \text{{m}},\quad e_L = {eL_:.3f}\ \text{{m}}",
             rf"\dfrac{{6\cdot {eB_:.3f}}}{{{B:.2f}}} + \dfrac{{6\cdot {eL_:.3f}}}{{{L:.2f}}} = "
             rf"{6*eB_/B + 6*eL_/L:.3f}",
             rf"\dfrac{{P^*}}{{BL}} = \dfrac{{{bm['P_star']:.2f}}}{{{B:.2f}\cdot {L:.2f}}} = {bm['q']:.2f}\ \text{{kPa}}",
             rf"\Delta\sigma_B = \dfrac{{{abs(cb.Mb):.2f}\cdot {B/2:.3f}}}{{{L:.2f}\cdot {B:.2f}^3/12}} = {bm['d_sx']:.2f}\ \text{{kPa}}",
             rf"\Delta\sigma_L = \dfrac{{{abs(cb.M):.2f}\cdot {L/2:.3f}}}{{{B:.2f}\cdot {L:.2f}^3/12}} = {bm['d_sy']:.2f}\ \text{{kPa}}",
             rf"\sigma_1={list(e4.values())[0]:.2f},\ \sigma_2={list(e4.values())[1]:.2f},\ "
             rf"\sigma_3={list(e4.values())[2]:.2f},\ \sigma_4={list(e4.values())[3]:.2f}\ \text{{kPa}}"],
            f"σmax = {bm['s_max']:.1f} kPa frente a σadm = {en.sigma_adm:g} kPa; σmin = {bm['s_min']:.1f} kPa.",
            r["ok_biax"], "Presión admisible (dato); sin tensión")

    # ------------------------------------------------------------------ 3. presiones últimas
    xu = max(dem, key=lambda x: x["s_max"])
    cu = r["ult_c"][dem.index(xu)]
    cu0 = en.ult[dem.index(xu)]
    add("Presiones con cargas mayoradas",
        "Las cargas mayoradas Pu y Mu (ya combinadas según el Título B) producen las presiones que se "
        "aplican al concreto. Aquí no se multiplica por 1.1 ni se suma el peso de la cimentación: es "
        "la presión neta que el suelo devuelve a la columna. La combinación con mayor σmax es la más "
        f"crítica por resistencia (la {xu['nombre']}).",
        [r"e = \dfrac{|M_u|}{P_u}",
         r"\sigma_{u,max,min} = \dfrac{P_u}{B\,L}\left(1 \pm \dfrac{6e}{L}\right)"],
        ([rf"M_{{u,total}} = |M_u| + P_u\cdot e_c = {abs(cu0.M):.2f} + {cu.P:.2f}\cdot {en.col.desp_L:.3f} = "
          rf"{abs(cu.M):.2f}\ \text{{kN·m}}"] if (r["exc_on"] and tipo == "de borde") else []) +
        [rf"e = \dfrac{{{abs(cu.M):.2f}}}{{{cu.P:.2f}}} = {xu['e']:.3f}\ \text{{m}}"] +
        ([rf"e > L/6 \Rightarrow \sigma_{{u,max}} = \dfrac{{4P_u}}{{3B\,(L-2e)}} = "
          rf"\dfrac{{4\cdot {cu.P:.1f}}}{{3\cdot {B:.2f}\cdot ({L:.2f}-2\cdot {xu['e']:.3f})}} = {xu['s_max']:.2f}\ \text{{kPa}}"]
         if (tipo == "de borde" and xu["parcial"]) else []) +
        [rf"\sigma_{{u,max}} = {xu['s_max']:.2f}\ \text{{kPa}},\quad "
         rf"\sigma_{{u,min}} = {xu['s_min']:.2f}\ \text{{kPa}}"],
        f"Pu = {xu['Pu']:.1f} kN, σu,max = {xu['s_max']:.1f} kPa, σu,min = {xu['s_min']:.1f} kPa.",
        None, "Título B (combinaciones)")

    # ------------------------------------------------------------------ 4. espesor
    ac = r["an_col"]
    db = z.BARRAS[ac["barra"]][0]
    t1 = 0.24 * fy / (lam * sq) * db / 10
    t2 = 0.043 * fy * db / 10
    add("Espesor h y altura efectiva d (anclaje de la columna)",
        "Las barras de la columna deben desarrollarse dentro de la zapata. Se toma la longitud de "
        "desarrollo a compresión Ldc (y también Ldh, con gancho de 90°, si la columna es parte de un "
        "pórtico DES). El espesor mínimo es h = Ld + r', donde r' es la distancia de la cara inferior "
        "al centroide del refuerzo. Luego d = h − r' (desde la fibra en compresión hasta el acero).",
        [r"L_{dc} = \max\left(\dfrac{0.24\,f_y}{\lambda\sqrt{f'_c}}\,d_b,\ 0.043\,f_y\,d_b\right)",
         r"h = L_d + r' \qquad d = h - r'"],
        [rf"L_{{dc}} = \max\left(\dfrac{{0.24\cdot {fy:g}}}{{{lam:g}\sqrt{{{fc:g}}}}}\cdot {db:.1f},\ "
         rf"0.043\cdot {fy:g}\cdot {db:.1f}\right) = \max({t1:.1f},\ {t2:.1f})\ \text{{cm}}"
         rf"\ \Rightarrow\ {ac['usa']}\ \text{{cm}}",
         rf"h \ge {ac['usa']/100:.2f} + {rp:.2f} = {ac['h_req']:.2f}\ \text{{m}}",
         rf"h = {h:.2f}\ \text{{m}} \Rightarrow d = {h:.2f} - {rp:.2f} = {d:.2f}\ \text{{m}}"],
        f"h = {h:.2f} m y d = {d:.3f} m (se exige h ≥ {ac['h_req']:.2f} m por el anclaje de la columna).",
        ac["ok"] and r["ok_d"], "C.12.3 (compresión), C.12.5 (gancho), C.15.7 (d ≥ 150 mm)")

    # ------------------------------------------------------------------ 5. punzonamiento
    xp = max(dem, key=lambda x: x["Vu_p"])
    FR = xp["Pu"] - xp["Vu_p"]
    beta = pz["beta"]
    b1, b2, bo = pz["b1"], pz["b2"], pz["bo"]
    add("Cortante bidireccional (punzonamiento)",
        "El perímetro crítico bo está a d/2 de la cara de la columna. Su forma depende de la ubicación: "
        f"la ubicación es {r['tipo_ub']} y su perímetro crítico es de tipo {geo['tipo']} (según cuántos lados corta el borde de la zapata), por eso αs = {pz['alfa_s']} (40 medianera, 30 de borde, 20 esquinera). "
        "La resistencia φVc es el MENOR de las tres expresiones, con φ = 0.75. La fuerza que se compara "
        "es Vu = Pu − FR, donde FR es la reacción del suelo dentro del área Ao encerrada por bo "
        "(esa parte de la carga baja directo y no punzona). Se evalúa la combinación con mayor Vu "
        f"(la {xp['nombre']}).",
        [r"\phi V_{c1} = \phi\,0.17\left(1+\dfrac{2}{\beta}\right)\lambda\sqrt{f'_c}\,b_o\,d",
         r"\phi V_{c2} = \phi\,0.083\left(\dfrac{\alpha_s\,d}{b_o}+2\right)\lambda\sqrt{f'_c}\,b_o\,d",
         r"\phi V_{c3} = \phi\,0.33\,\lambda\sqrt{f'_c}\,b_o\,d",
         r"V_u = P_u - F_R \qquad F_R = \sigma_{prom}\cdot A_o"],
        [rf"b_1 = {b1:.3f}\ \text{{m}},\ b_2 = {b2:.3f}\ \text{{m}},\ b_o = {bo:.3f}\ \text{{m}},\ "
         rf"A_o = {pz['Ao']:.4f}\ \text{{m}}^2,\ \beta = {beta:.3f}",
         rf"\phi V_{{c1}} = 0.75\cdot 0.17\left(1+\dfrac{{2}}{{{beta:.2f}}}\right)\cdot {lam:g}\cdot "
         rf"\sqrt{{{fc:g}}}\cdot 1000\cdot {bo:.3f}\cdot {d:.3f} = {pz['phiVc1']:.1f}\ \text{{kN}}",
         rf"\phi V_{{c2}} = 0.75\cdot 0.083\left(\dfrac{{{pz['alfa_s']}\cdot {d:.3f}}}{{{bo:.3f}}}+2\right)\cdot "
         rf"{lam:g}\cdot\sqrt{{{fc:g}}}\cdot 1000\cdot {bo:.3f}\cdot {d:.3f} = {pz['phiVc2']:.1f}\ \text{{kN}}",
         rf"\phi V_{{c3}} = 0.75\cdot 0.33\cdot {lam:g}\cdot\sqrt{{{fc:g}}}\cdot 1000\cdot {bo:.3f}\cdot "
         rf"{d:.3f} = {pz['phiVc3']:.1f}\ \text{{kN}}",
         rf"V_u = {xp['Pu']:.1f} - {FR:.1f} = {xp['Vu_p']:.1f}\ \text{{kN}}"],
        f"φVc = mín(…) = {pz['phiVc']:.1f} kN frente a Vu = {xp['Vu_p']:.1f} kN  →  "
        f"η = Vu/φVc = {xp['Vu_p']/pz['phiVc']:.2f}  (cumple si η ≤ 1).",
        xp["Vu_p"] <= pz["phiVc"] + 1e-9, "C.11.11.2")

    # ------------------------------------------------------------------ 6. cortante una dirección
    xl = max(dem, key=lambda x: x["Vu_L"])
    xb = max(dem, key=lambda x: x["Vu_B"])
    c0 = dem[0]
    ok1 = env["Vu_L"] <= c0["phiVc_L"] + 1e-9 and env["Vu_B"] <= c0["phiVc_B"] + 1e-9
    add("Cortante en una dirección (viga ancha)",
        "Se revisa como una viga ancha: la sección crítica está a una distancia d de la cara de la "
        "columna y la franja abarca todo el ancho de la zapata (b = B en sentido L; b = L en sentido B). "
        "Vu es la fuerza de reacción del suelo en el voladizo que queda más allá de esa sección. "
        "Si no cumple: aumentar h, aumentar f'c o aumentar el ancho de la zapata.",
        [r"\phi V_c = \phi\,0.17\,\lambda\sqrt{f'_c}\;b\,d", r"\eta = \dfrac{V_u}{\phi V_c}"],
        [rf"\text{{Sentido L (b = B): }}\ \phi V_c = 0.75\cdot 0.17\cdot {lam:g}\cdot\sqrt{{{fc:g}}}"
         rf"\cdot 1000\cdot {B:.2f}\cdot {d:.3f} = {c0['phiVc_L']:.1f}\ \text{{kN}},\ "
         rf"V_u = {xl['Vu_L']:.1f}\ \text{{kN}}\ (\eta={xl['Vu_L']/c0['phiVc_L']:.2f})",
         rf"\text{{Sentido B (b = L): }}\ \phi V_c = 0.75\cdot 0.17\cdot {lam:g}\cdot\sqrt{{{fc:g}}}"
         rf"\cdot 1000\cdot {L:.2f}\cdot {d:.3f} = {c0['phiVc_B']:.1f}\ \text{{kN}},\ "
         rf"V_u = {xb['Vu_B']:.1f}\ \text{{kN}}\ (\eta={xb['Vu_B']/c0['phiVc_B']:.2f})"],
        f"Sentido L: Vu = {env['Vu_L']:.1f} kN frente a φVc = {c0['phiVc_L']:.1f} kN. "
        f"Sentido B: Vu = {env['Vu_B']:.1f} kN frente a φVc = {c0['phiVc_B']:.1f} kN.",
        ok1, "C.11.2")

    # ------------------------------------------------------------------ 7. flexión
    for nom, f, b, key, xcomb in (("L", r["fl_L"], B, "Mu_L", max(dem, key=lambda x: x["Mu_L"])),
                                   ("B", r["fl_B"], L, "Mu_B", max(dem, key=lambda x: x["Mu_B"]))):
        rho = z.rho_min(fy)
        n, bar = f["n"], f["barra"]
        rem = [rf"M_u = {f['Mu']:.1f}\ \text{{kN}}\cdot\text{{m}}\ \ (\text{{comb. }}{xcomb['nombre']})",
               rf"A_{{s,req}} = {f['As_req']:.2f}\ \text{{cm}}^2 \quad (b = {b:.2f}\ \text{{m}},\ d = {d:.3f}\ \text{{m}})",
               rf"A_{{s,min}} = {rho:.4f}\cdot {b:.2f}\cdot {h:.2f} = {f['As_min']:.2f}\ \text{{cm}}^2"
               rf"\ \Rightarrow\ A_s = \max = {f['As_nec']:.2f}\ \text{{cm}}^2",
               rf"N = \dfrac{{{f['As_nec']:.2f}}}{{{z.BARRAS[bar][1]:.2f}}}\ \Rightarrow\ "
               rf"{n}\ \text{{barras \#{bar}}}\ \ (A_{{s,sum}} = {f['As_sum']:.2f}\ \text{{cm}}^2)",
               rf"s = \dfrac{{{b:.2f} - 2\cdot {en.rec:.3f} - {z.BARRAS[bar][0]/1000:.4f}}}{{{n}-1}} = "
               rf"{f['s']*100:.1f}\ \text{{cm}}\ \Rightarrow\ @{f['s_ad']*100:.0f}\ \text{{cm}}",
               rf"\phi M_n = {f['phiMn']:.1f}\ \text{{kN}}\cdot\text{{m}}\ \Rightarrow\ \eta = {f['eta']:.2f}"]
        extra = ""
        if "banda" in f:
            bd = f["banda"]
            extra = (f" Esta es la dirección corta: {bd['n']} barras (γ = {bd['gamma']:.3f}) van en la "
                     f"banda central de {bd['ancho']:.2f} m y el resto en los extremos.")
        add(f"Flexión y refuerzo, sentido {nom}",
            "El momento Mu se calcula en la cara de la columna con la presión del suelo sobre el voladizo. "
            "As se despeja de Mu = φ·As·fy·(d − 0.59·As·fy/(b·f'c)) con φ = 0.9. Se compara con el acero "
            "mínimo por retracción y temperatura y se usa el mayor. Se escoge la cantidad de barras, se "
            "calcula la separación (se aproxima por debajo) y se verifica φMn ≥ Mu." + extra,
            [r"M_u = \phi\,A_s\,f_y\left(d - 0.59\,\dfrac{A_s\,f_y}{b\,f'_c}\right)",
             r"A_{s,min} = \rho_{min}\,b\,h", r"s = \dfrac{b - 2\,r_{rec} - d_b}{N-1}"],
            rem,
            f"{n}#{bar} @ {f['s_ad']*100:.0f} cm, As = {f['As_sum']:.2f} cm²: φMn = {f['phiMn']:.1f} kN·m "
            f"frente a Mu = {f['Mu']:.1f} kN·m (η = {f['eta']:.2f}).",
            f["ok"], "C.15.4, C.10 (flexión), C.7.12.2.1 (acero mínimo)")

    # ------------------------------------------------------------------ 8. anclaje
    aL, aB = r["an_L"], r["an_B"]
    dbL = z.BARRAS[aL["barra"]][0]
    add("Anclaje del refuerzo de la zapata",
        "Las barras deben desarrollar su esfuerzo dentro del voladizo, medido desde la cara de la "
        "columna hasta el borde menos el recubrimiento. Se revisa el lado más corto, que es el caso "
        "crítico. Si Ld no cabe en barra recta, se coloca gancho estándar y se usa Ldh.",
        [r"L_d = \dfrac{f_y}{2.1\,\lambda\sqrt{f'_c}}\,d_b \ \ (\ge 30\ \text{cm},\ d_b \le \#6)",
         r"L_{d,disp} = \text{voladizo} - r_{rec}"],
        [rf"L_d = \dfrac{{{fy:g}}}{{2.1\cdot {lam:g}\sqrt{{{fc:g}}}}}\cdot {dbL:.1f} \Rightarrow "
         rf"{aL['ld']}\ \text{{cm}}",
         rf"\text{{Sentido L: disponible }} = {aL['disp']:.1f}\ \text{{cm}}\quad "
         rf"\text{{Sentido B: disponible }} = {aB['disp']:.1f}\ \text{{cm}}"],
        (f"Sentido L: Ld = {aL['ld']} cm contra {aL['disp']:.0f} cm disponibles "
         f"({'cumple recta' if aL['recto'] else 'NO cumple recta' + (', con gancho sí cabe' if aL['gancho_ok'] else '')}). "
         f"Sentido B: Ld = {aB['ld']} cm contra {aB['disp']:.0f} cm "
         f"({'cumple recta' if aB['recto'] else 'NO cumple recta' + (', con gancho sí cabe' if aB['gancho_ok'] else '')})."),
        aL["recto"] and aB["recto"], "C.12.2 (tracción), C.12.5 (gancho)")

    # ------------------------------------------------------------------ 9. aplastamiento
    ap = r["apl"]
    add("Aplastamiento en la unión columna-zapata",
        "La columna transmite su carga a la zapata por contacto. La resistencia al aplastamiento "
        "aumenta por el confinamiento del concreto que rodea el área cargada A1: se usa A2, el área "
        "mayor de la base del tronco con pendiente 1 vertical : 2 horizontal, y el factor √(A2/A1) "
        "no puede pasar de 2. (Este paso no aparece desarrollado en las hojas de clase; confirma "
        "con el profesor si lo exige.)",
        [r"\phi B_n = \phi\,0.85\,f'_c\,A_1\sqrt{\dfrac{A_2}{A_1}} \qquad \sqrt{\dfrac{A_2}{A_1}} \le 2"],
        [rf"A_1 = {ap['A1']:.3f}\ \text{{m}}^2,\quad A_2 = {ap['A2']:.3f}\ \text{{m}}^2,\quad "
         rf"\sqrt{{A_2/A_1}} \to {ap['factor']:.2f}",
         rf"\phi B_n = 0.65\cdot 0.85\cdot {fc:g}\cdot 1000\cdot {ap['A1']:.3f}\cdot {ap['factor']:.2f} = "
         rf"{ap['phiBn']:.0f}\ \text{{kN}}"],
        f"φBn = {ap['phiBn']:.0f} kN frente a Pu = {ap['Pu']:.0f} kN (η = {ap['eta']:.2f}).",
        ap["ok"], "C.10.14")

    # ------------------------------------------------------------------ 10. conclusión
    tv = inf.tabla_verificaciones(r)
    malas = [f["nombre"] for f in tv if not f["ok"]]
    add("Conclusión",
        "Se revisaron todas las verificaciones. La zapata cumple solo si todas cumplen. En la pestaña "
        "Diagnóstico están las sugerencias concretas para lo que no cumple.",
        [], [],
        "CUMPLE: todas las verificaciones están bien." if r["cumple"] else
        "NO CUMPLE. Fallan: " + "; ".join(malas) + ".",
        r["cumple"])
    return S

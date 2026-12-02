"""
informe.py
Diagnóstico (cumple / no cumple / qué cambiar), exportación a Excel y a informe PDF
a partir del resultado de zapata_nsr10.calcular().

Si no se da ruta, las funciones de exportación devuelven los bytes del archivo
(útil para los botones de descarga de la app).
"""
from __future__ import annotations

import io
import os
from dataclasses import replace
from datetime import date
from math import ceil
from typing import Dict, List, Optional

import zapata_nsr10 as z

VERDE, ROJO, AMARILLO = "C6EFCE", "FFC7CE", "FFEB9C"


# ----------------------------------------------------------------------------------
# Tabla de verificaciones
# ----------------------------------------------------------------------------------
def tabla_verificaciones(r: Dict) -> List[Dict]:
    """Una fila por verificación: demanda, capacidad, η y estado."""
    en, env, pz = r["en"], r["env"], r["pz"]
    c0 = r["dem"][0]
    s_max = max(p.s_max for p in r["serv"])
    e_max = max(p.e for p in r["serv"])
    L, h = r["L"], r["h"]
    f_L, f_B, a_L, a_B, ac, ap = (r["fl_L"], r["fl_B"], r["an_L"], r["an_B"],
                                  r["an_col"], r["apl"])

    def fila(nombre, dem, cap, unidad, ref, modo="<="):
        if modo == "<=":
            ok = dem <= cap + 1e-9
            eta = dem / cap if cap else float("inf")
        else:                               # demanda debe ser >= capacidad (p. ej. As suministrada >= mínima)
            ok = dem >= cap - 1e-9
            eta = cap / dem if dem else float("inf")
        return dict(nombre=nombre, demanda=dem, capacidad=cap, unidad=unidad, eta=eta,
                    ok=ok, ref=ref)

    esq = r["geo"]["tipo"] == "esquinera"
    f = [] if esq else [
        fila("Presión de contacto máx. (servicio)", s_max, en.sigma_adm, "kPa", "Presión admisible (dato)"),
        fila("Excentricidad máx. (servicio)", e_max, L / 6, "m", "e ≤ L/6 (tercio central)"),
    ]
    f += [
        fila("Punzonamiento", env["Vu_p"], pz["phiVc"], "kN", "C.11.11.2"),
        fila("Cortante 1 dirección, sentido L", env["Vu_L"], c0["phiVc_L"], "kN", "C.11.2"),
        fila("Cortante 1 dirección, sentido B", env["Vu_B"], c0["phiVc_B"], "kN", "C.11.2"),
        fila("Flexión sentido L (Mu ≤ φMn)", f_L["Mu"], f_L["phiMn"], "kN·m", "C.15.4 / C.10"),
        fila("Acero sentido L (As ≥ As mín)", f_L["As_sum"], f_L["As_min"], "cm²", "C.7.12.2.1", ">="),
        fila("Flexión sentido B (Mu ≤ φMn)", f_B["Mu"], f_B["phiMn"], "kN·m", "C.15.4 / C.10"),
        fila("Acero sentido B (As ≥ As mín)", f_B["As_sum"], f_B["As_min"], "cm²", "C.7.12.2.1", ">="),
        fila("Anclaje barras sentido L (recto)", a_L["ld"], a_L["disp"], "cm", "C.12.2"),
        fila("Anclaje barras sentido B (recto)", a_B["ld"], a_B["disp"], "cm", "C.12.2"),
        fila("Anclaje de la columna (espesor h)", ac["h_req"], h, "m", "C.12.3 / C.12.5"),
        fila("Aplastamiento", ap["Pu"], ap["phiBn"], "kN", "C.10.14"),
        fila("Altura efectiva mínima d ≥ 0.15 m", 0.15, r["d"], "m", "C.15.7"),
    ]
    if r["hay_biax"]:
        sb = max(b["s_max"] for b in r["biax"])
        k = 0 if esq else 2
        f.insert(k, fila("Presión máx. en las 4 esquinas (servicio)", sb, en.sigma_adm, "kPa",
                         "Presión admisible (dato)"))
        if esq:
            f.insert(k + 1, fila("Núcleo romboidal: 6eB/B + 6eL/L ≤ 1", max(b["rombo"] for b in r["biax"]),
                                 1.0, "", "Sin tensión bajo la zapata"))
        else:
            f.insert(k + 1, fila("Presión biaxial mín. (sin tensión)", min(b["s_min"] for b in r["biax"]),
                                 0.0, "kPa", "σmin ≥ 0", ">="))
    if not f_L["ok_s"]:
        f.append(dict(nombre="Separación de barras sentido L", demanda=f_L["s_ad"],
                      capacidad=f_L["s_max"], unidad="m", eta=f_L["s_ad"] / f_L["s_max"],
                      ok=False, ref="C.7.6 / C.10.5.4"))
    if not f_B["ok_s"]:
        f.append(dict(nombre="Separación de barras sentido B", demanda=f_B["s_ad"],
                      capacidad=f_B["s_max"], unidad="m", eta=f_B["s_ad"] / f_B["s_max"],
                      ok=False, ref="C.7.6 / C.10.5.4"))
    return f


# ----------------------------------------------------------------------------------
# Diagnóstico y sugerencias
# ----------------------------------------------------------------------------------
def _h_necesario(en: z.Entrada) -> Optional[float]:
    """Menor h (pasos de 5 cm) con el que cumple cortante, probando con el mismo r'."""
    r_p = en.r_prima
    for k in range(1, 40):
        h = round((en.h or 0.3) + 0.05 * k, 2)
        try:
            t = z.calcular(replace(en, h=h, armado_L=None, armado_B=None, r_prima=r_p))
        except ValueError:
            continue
        if t["ok_cort"]:
            return h
    return None


def diagnostico(r: Dict) -> List[Dict]:
    """Lista de hallazgos: {tema, estado, detalle, sugerencia}. estado: CUMPLE / NO CUMPLE / AVISO."""
    en, env, pz = r["en"], r["env"], r["pz"]
    B, L, h, d = r["B"], r["L"], r["h"], r["d"]
    out: List[Dict] = []

    def add(tema, ok, detalle, sug="", aviso=False):
        out.append(dict(tema=tema, estado="CUMPLE" if ok else ("AVISO" if aviso else "NO CUMPLE"),
                        detalle=detalle, sugerencia=sug if not ok else ""))

    # --- presiones de servicio ---
    smax = max(p.s_max for p in r["serv"])
    emax = max(p.e for p in r["serv"])
    sug = ""
    if smax > en.sigma_adm:
        reqs = []
        for c in en.serv:
            P, e = c.P * en.factor_peso, abs(c.M) / (c.P * en.factor_peso)
            reqs.append(z.lado_cuadrado(P, e, en.sigma_adm) if abs(B - L) < 1e-9
                        else z.largo_dado_B(P, e, en.sigma_adm, B))
        if abs(B - L) < 1e-9:
            sug = f"Aumentar B y L a al menos {z.redondear_dim(max(reqs)):.2f} m."
        else:
            sug = f"Con B={B:.2f} m, aumentar L a al menos {z.redondear_dim(max(reqs)):.2f} m."
    sug_e = f"Aumentar L a al menos {ceil(6 * emax * 20) / 20:.2f} m para que la resultante quede en el tercio central."
    if r["exc_on"]:
        txt_v = ("La columna al ras del lindero produce un momento P·e que aumenta con L, así que agrandar "
                 "la zapata no lo corrige. Usa una viga de amarre (o centradora) que absorba P·e, o una zapata "
                 "combinada, y marca esa opción en el programa.")
        sug, sug_e = txt_v, txt_v
    det_exc = (f" (incluye P·e de la columna: e = {r['en'].col.desp_L:.3f} m desde el centroide en L)"
               if r["exc_on"] else "")
    esq = r["geo"]["tipo"] == "esquinera"
    if not esq:
        add("Presión de contacto (servicio)", smax <= en.sigma_adm + 1e-9,
            f"σmax = {smax:.1f} kPa contra σadm = {en.sigma_adm:.0f} kPa{det_exc}.", sug)
        add("Excentricidad (servicio)", emax <= L / 6 + 1e-9,
            f"e máx = {emax:.3f} m contra L/6 = {L/6:.3f} m.", sug_e)

    if r["hay_biax"]:
        sb = max(b["s_max"] for b in r["biax"])
        tb = min(b["s_min"] for b in r["biax"])
        rb = max(b["rombo"] for b in r["biax"])
        txt_b = ("Aumentar B y/o L hasta que σmax ≤ σadm en las 4 esquinas y ninguna esquina quede en tensión."
                 if not r["exc_on"] else
                 "La columna en la esquina produce momentos P·e en L y en B que no se corrigen agrandando la "
                 "zapata. Usa viga(s) de amarre que absorban P·e y marca esa opción en el programa.")
        add("Presión en las 4 esquinas (servicio)" if esq else "Presión biaxial (4 esquinas)", r["ok_biax"],
            f"σmax = {sb:.1f} kPa (σadm = {en.sigma_adm:.0f} kPa); σmin = {tb:.1f} kPa; "
            f"6eB/B + 6eL/L = {rb:.2f} (debe ser ≤ 1){det_exc if esq else ''}.", txt_b)

    # --- cortante ---
    h_nec = None
    if not r["ok_cort"]:
        h_nec = _h_necesario(en)
    sug_h = (f"Aumentar h a {h_nec:.2f} m (d = {h_nec - r['r_p']:.2f} m)." if h_nec else
             "Aumentar h, f'c o las dimensiones de la zapata.")
    add("Punzonamiento", env["Vu_p"] <= pz["phiVc"] + 1e-9,
        f"Vu = {env['Vu_p']:.1f} kN contra φVc = {pz['phiVc']:.1f} kN "
        f"(η = {env['Vu_p']/pz['phiVc']:.2f}, columna {r['geo']['tipo']}).", sug_h)
    c0 = r["dem"][0]
    add("Cortante en una dirección",
        env["Vu_L"] <= c0["phiVc_L"] + 1e-9 and env["Vu_B"] <= c0["phiVc_B"] + 1e-9,
        f"Sentido L: {env['Vu_L']:.1f} / {c0['phiVc_L']:.1f} kN. Sentido B: {env['Vu_B']:.1f} / {c0['phiVc_B']:.1f} kN.",
        sug_h)

    # --- flexión ---
    for nom, f, b in (("L", r["fl_L"], B), ("B", r["fl_B"], L)):
        prop = z.flexion(f["Mu"], b, d, h, en.mat, en.rec, en.barra_malla, None)
        sug = (f"Usar al menos {prop['n']}#{prop['barra']} (As = {prop['As_sum']:.2f} cm², "
               f"@{prop['s_ad']*100:.0f} cm). Mu = {f['Mu']:.1f} kN·m exige As = {f['As_req']:.2f} cm²; "
               f"el mínimo normativo es {f['As_min']:.2f} cm².")
        if f["As_req"] == float("inf"):
            sug = "La sección no resiste el momento: aumentar h."
        detalle = (f"Mu = {f['Mu']:.1f} kN·m, φMn = {f['phiMn']:.1f} kN·m con {f['n']}#{f['barra']} "
                   f"(As = {f['As_sum']:.2f} cm²; As,req = {f['As_req']:.2f}; As,mín = {f['As_min']:.2f}).")
        if not f["ok_s"]:
            detalle += f" Separación {f['s_ad']*100:.0f} cm fuera de límites (máx. {f['s_max']*100:.0f} cm)."
        add(f"Flexión y acero, sentido {nom}", f["ok"], detalle, sug)

    # --- anclajes ---
    for nom, a in (("L", r["an_L"]), ("B", r["an_B"])):
        ok = a["recto"]
        sug = (f"Colocar gancho estándar (Ldh = {a['ldh']} cm, cabe en {a['disp']:.0f} cm)."
               if a["gancho_ok"] else "Aumentar las dimensiones en planta o usar barras de menor diámetro.")
        add(f"Anclaje barras de zapata, sentido {nom}", ok,
            f"Ld = {a['ld']} cm contra {a['disp']:.0f} cm disponibles.", sug)
    ac = r["an_col"]
    add("Anclaje de la columna en la zapata", ac["ok"],
        f"Barra #{ac['barra']}: se requiere h ≥ {ac['h_req']:.2f} m; h = {h:.2f} m.",
        f"Aumentar h a {z.redondear_h(ac['h_req']):.2f} m o usar barras de columna de menor diámetro.")
    ap = r["apl"]
    add("Aplastamiento", ap["ok"], f"Pu = {ap['Pu']:.0f} kN contra φBn = {ap['phiBn']:.0f} kN.",
        "Aumentar la sección de la columna o el f'c.")
    add("Altura efectiva mínima", r["ok_d"], f"d = {d:.3f} m (mínimo 0.15 m).", "Aumentar h.")

    for n in r["notas"]:
        if n.startswith("Columna de") or "contacto parcial" in n:
            out.append(dict(tema="Alcance del cálculo", estado="AVISO", detalle=n, sugerencia=""))
    return out


# ----------------------------------------------------------------------------------
# Excel
# ----------------------------------------------------------------------------------
def exportar_excel(r: Dict, ruta: Optional[str] = None, titulo: str = "Zapata"):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    en = r["en"]
    wb = Workbook()
    neg = Font(bold=True)

    def pintar(celda, ok):
        celda.fill = PatternFill("solid", fgColor=VERDE if ok else ROJO)

    def encabezado(ws, fila, textos):
        for j, t in enumerate(textos, 1):
            c = ws.cell(row=fila, column=j, value=t)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="305496")
            c.alignment = Alignment(horizontal="center", wrap_text=True)

    # Resumen
    ws = wb.active
    ws.title = "Resumen"
    ws["A1"] = f"{titulo} — NSR-10"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"Fecha: {date.today().isoformat()}"
    datos = [("f'c [MPa]", en.mat.fc), ("fy [MPa]", en.mat.fy), ("σadm [kPa]", en.sigma_adm),
             ("Columna c_L × c_B [m]", f"{en.col.c_L} × {en.col.c_B}"),
             ("Tipo de columna", r["geo"]["tipo"]), ("B [m]", r["B"]), ("L [m]", r["L"]),
             ("h [m]", r["h"]), ("d [m]", r["d"]), ("r' [m]", r["r_p"]),
             ("Armado sentido L", f"{r['fl_L']['n']}#{r['fl_L']['barra']} @ {r['fl_L']['s_ad']:.2f} m"),
             ("Armado sentido B", f"{r['fl_B']['n']}#{r['fl_B']['barra']} @ {r['fl_B']['s_ad']:.2f} m")]
    for i, (k, v) in enumerate(datos, 4):
        ws.cell(row=i, column=1, value=k).font = neg
        ws.cell(row=i, column=2, value=v)
    fila_v = 4 + len(datos) + 1
    ws.cell(row=fila_v, column=1, value="RESULTADO GLOBAL").font = neg
    c = ws.cell(row=fila_v, column=2, value="CUMPLE" if r["cumple"] else "NO CUMPLE")
    c.font = neg
    pintar(c, r["cumple"])
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 26

    # Verificaciones
    ws = wb.create_sheet("Verificaciones")
    encabezado(ws, 1, ["Verificación", "Demanda", "Capacidad / límite", "Unidad", "η", "Estado", "Referencia"])
    for i, f in enumerate(tabla_verificaciones(r), 2):
        ws.cell(row=i, column=1, value=f["nombre"])
        ws.cell(row=i, column=2, value=round(f["demanda"], 3))
        ws.cell(row=i, column=3, value=round(f["capacidad"], 3))
        ws.cell(row=i, column=4, value=f["unidad"])
        ws.cell(row=i, column=5, value=round(f["eta"], 3))
        c = ws.cell(row=i, column=6, value="CUMPLE" if f["ok"] else "NO CUMPLE")
        pintar(c, f["ok"])
        ws.cell(row=i, column=7, value=f["ref"])
    for j, w_ in enumerate([42, 12, 18, 9, 8, 13, 26], 1):
        ws.column_dimensions[get_column_letter(j)].width = w_

    # Presiones de servicio
    ws = wb.create_sheet("Presiones servicio")
    encabezado(ws, 1, ["Comb", "P* [kN]", "e [m]", "σmax [kPa]", "σmin [kPa]", "e ≤ L/6", "σmax ≤ σadm"])
    for i, p in enumerate(r["serv"], 2):
        vals = [p.nombre, round(p.P, 2), round(p.e, 3), round(p.s_max, 2), round(p.s_min, 2),
                "Sí" if not p.parcial else "No", "Sí" if p.s_max <= en.sigma_adm + 1e-9 else "No"]
        for j, v in enumerate(vals, 1):
            ws.cell(row=i, column=j, value=v)
        pintar(ws.cell(row=i, column=7), p.s_max <= en.sigma_adm + 1e-9)

    if r["hay_biax"]:
        ws = wb.create_sheet("Presiones biaxiales")
        encabezado(ws, 1, ["Comb", "σ1", "σ2", "σ3", "σ4", "σmax [kPa]", "σmin [kPa]",
                           "σmax ≤ σadm", "Sin tensión"])
        for i, b in enumerate(r["biax"], 2):
            e4 = list(b["esquinas"].values())
            vals = [b["nombre"], *[round(v, 2) for v in e4], round(b["s_max"], 2), round(b["s_min"], 2),
                    "Sí" if b["s_max"] <= en.sigma_adm + 1e-9 else "No", "Sí" if not b["tension"] else "No"]
            for j, v in enumerate(vals, 1):
                ws.cell(row=i, column=j, value=v)
            pintar(ws.cell(row=i, column=8), b["s_max"] <= en.sigma_adm + 1e-9)
            pintar(ws.cell(row=i, column=9), not b["tension"])

    # Demandas últimas
    ws = wb.create_sheet("Demandas últimas")
    encabezado(ws, 1, ["Comb", "Pu [kN]", "e [m]", "σmax", "σmin", "Vu punz [kN]", "Vu L [kN]",
                       "Vu B [kN]", "Mu L [kN·m]", "Mu B [kN·m]"])
    for i, x in enumerate(r["dem"], 2):
        vals = [x["nombre"], x["Pu"], x["e"], x["s_max"], x["s_min"], x["Vu_p"], x["Vu_L"],
                x["Vu_B"], x["Mu_L"], x["Mu_B"]]
        for j, v in enumerate(vals, 1):
            ws.cell(row=i, column=j, value=round(v, 3) if isinstance(v, float) else v)

    # Diagnóstico
    ws = wb.create_sheet("Diagnóstico")
    encabezado(ws, 1, ["Tema", "Estado", "Detalle", "Sugerencia"])
    for i, d_ in enumerate(diagnostico(r), 2):
        ws.cell(row=i, column=1, value=d_["tema"])
        c = ws.cell(row=i, column=2, value=d_["estado"])
        c.fill = PatternFill("solid", fgColor={"CUMPLE": VERDE, "NO CUMPLE": ROJO, "AVISO": AMARILLO}[d_["estado"]])
        ws.cell(row=i, column=3, value=d_["detalle"]).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row=i, column=4, value=d_["sugerencia"]).alignment = Alignment(wrap_text=True, vertical="top")
    for j, w_ in enumerate([36, 12, 70, 60], 1):
        ws.column_dimensions[get_column_letter(j)].width = w_

    from normativa import base_normativa, LIMITACIONES
    ws = wb.create_sheet("Base normativa")
    encabezado(ws, 1, ["Verificación", "Numeral NSR-10", "Criterio", "Valor usado"])
    for i, f_ in enumerate(base_normativa(r), 2):
        for j, k_ in enumerate(("v", "num", "crit", "usa"), 1):
            ws.cell(row=i, column=j, value=f_[k_]).alignment = Alignment(wrap_text=True, vertical="top")
    n0 = len(base_normativa(r)) + 3
    ws.cell(row=n0, column=1, value="Alcance NO cubierto por el programa").font = Font(bold=True)
    for k, t_ in enumerate(LIMITACIONES, 1):
        ws.cell(row=n0 + k, column=1, value=t_)
    for j, w_ in enumerate([38, 32, 80, 36], 1):
        ws.column_dimensions[get_column_letter(j)].width = w_

    if ruta:
        wb.save(ruta)
        return ruta
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ----------------------------------------------------------------------------------
# Figura (planta y presiones)
# ----------------------------------------------------------------------------------
def figura_planta(r: Dict) -> bytes:
    from matplotlib.figure import Figure      # API orientada a objetos: segura con varios usuarios a la vez
    from matplotlib.patches import Rectangle

    en, B, L = r["en"], r["B"], r["L"]
    col = en.col
    fig = Figure(figsize=(6.2, 6.4))
    ax, ax2 = fig.subplots(2, 1, gridspec_kw={"height_ratios": [3, 1.3]})

    # Planta: σmax a la izquierda (x=0), L horizontal, B vertical
    ax.add_patch(Rectangle((0, 0), L, B, fill=False, lw=2))
    cx = L / 2 - col.desp_L
    cy = B / 2 + col.desp_B
    ax.add_patch(Rectangle((cx - col.c_L / 2, cy - col.c_B / 2), col.c_L, col.c_B,
                           facecolor="#999999", edgecolor="k"))
    fL, fB = r["fl_L"], r["fl_B"]
    rec = en.rec
    for k in range(fL["n"]):            # barras // L (líneas horizontales repartidas en B)
        y = rec + k * (B - 2 * rec) / max(fL["n"] - 1, 1)
        ax.plot([rec, L - rec], [y, y], color="#1f77b4", lw=0.8)
    for k in range(fB["n"]):            # barras // B (líneas verticales repartidas en L)
        x = rec + k * (L - 2 * rec) / max(fB["n"] - 1, 1)
        ax.plot([x, x], [rec, B - rec], color="#d62728", lw=0.8)
    ax.set_xlim(-0.15 * L, 1.15 * L)
    ax.set_ylim(-0.2 * B, 1.1 * B)
    ax.set_aspect("equal")
    ax.set_title(f"Planta: B = {B:.2f} m, L = {L:.2f} m, h = {r['h']:.2f} m", fontsize=10)
    ax.text(L / 2, -0.12 * B, f"azul: {fL['n']}#{fL['barra']} // L   |   rojo: {fB['n']}#{fB['barra']} // B",
            ha="center", fontsize=8)
    ax.axis("off")

    # Presiones de la combinación más crítica
    crit = max(r["dem"], key=lambda x: x["s_max"])
    if crit["parcial"]:                       # contacto parcial: la presión llega a 0 en lc = 3(L/2 − e)
        lc = min(L, 3 * (L / 2 - crit["e"]))
        xp, yp = [0, lc, L], [crit["s_max"], 0, 0]
    else:
        xp, yp = [0, L], [crit["s_max"], crit["s_min"]]
    ax2.fill_between(xp, yp, color="#9ecae1")
    ax2.plot(xp, yp, color="#08519c")
    ax2.set_xlim(0, L)
    ax2.set_ylim(0, crit["s_max"] * 1.2)
    ax2.set_title(f"Presiones últimas, comb. {crit['nombre']}: σmax = {crit['s_max']:.0f} kPa, "
                  f"σmin = {crit['s_min']:.0f} kPa", fontsize=9)
    ax2.set_xlabel("L [m]", fontsize=8)
    ax2.set_ylabel("kPa", fontsize=8)
    ax2.tick_params(labelsize=8)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150)
    return buf.getvalue()


# ----------------------------------------------------------------------------------
# PDF
# ----------------------------------------------------------------------------------
_GRIEGO = {"σ": "sigma", "φ": "phi", "η": "eta", "γ": "gamma", "β": "beta", "α": "alpha",
           "≤": "<=", "≥": ">=", "×": "x", "·": "*", "²": "2", "Ø": "Ø", "—": "-", "′": "'",
           "ρ": "rho", "λ": "lambda", "Δ": "Delta", "√": "raiz", "∫": "int", "→": "->"}


def _registrar_fuente():
    """Devuelve (normal, negrita, unicode_ok). Prueba DejaVu (matplotlib) y Arial."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    pares = []
    try:
        import matplotlib
        base = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
        pares.append((os.path.join(base, "DejaVuSans.ttf"), os.path.join(base, "DejaVuSans-Bold.ttf")))
    except Exception:
        pass
    pares += [("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
              ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
              ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf")]
    for n, b in pares:
        if os.path.exists(n) and os.path.exists(b):
            try:
                pdfmetrics.registerFont(TTFont("Zap", n))
                pdfmetrics.registerFont(TTFont("Zap-B", b))
                return "Zap", "Zap-B", True
            except Exception:
                continue
    return "Helvetica", "Helvetica-Bold", False


def exportar_pdf(r: Dict, ruta: Optional[str] = None, titulo: str = "Zapata") -> bytes | str:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    fn, fb, uni = _registrar_fuente()

    def T(s) -> str:
        s = str(s)
        if not uni:
            for k, v in _GRIEGO.items():
                s = s.replace(k, v)
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    est = ParagraphStyle("n", fontName=fn, fontSize=9, leading=12)
    est_b = ParagraphStyle("b", parent=est, fontName=fb)
    h1 = ParagraphStyle("h1", fontName=fb, fontSize=16, leading=20, spaceAfter=6)
    h2 = ParagraphStyle("h2", fontName=fb, fontSize=12, leading=16, spaceBefore=10, spaceAfter=4)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.6 * cm,
                            title=f"Informe {titulo}")
    en = r["en"]
    el = [Paragraph(T(f"Informe de {titulo}: diseño y chequeo según NSR-10"), h1),
          Paragraph(T(f"Fecha: {date.today().isoformat()}"), est)]

    # Veredicto
    ok = r["cumple"]
    ver = Table([[Paragraph(T("RESULTADO: CUMPLE" if ok else "RESULTADO: NO CUMPLE — ver sugerencias"), est_b)]],
                colWidths=[17.5 * cm])
    ver.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#" + (VERDE if ok else ROJO))),
                             ("BOX", (0, 0), (-1, -1), 0.5, colors.grey),
                             ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    el += [Spacer(1, 6), ver, Paragraph(T("Datos y resultado geométrico"), h2)]

    fL, fB = r["fl_L"], r["fl_B"]
    datos = [["f'c", f"{en.mat.fc} MPa", "fy", f"{en.mat.fy} MPa"],
             ["Columna", f"{en.col.c_L} x {en.col.c_B} m ({r['geo']['tipo']})", "σadm", f"{en.sigma_adm:.0f} kPa"],
             ["B x L", f"{r['B']:.2f} x {r['L']:.2f} m", "h / d", f"{r['h']:.2f} / {r['d']:.2f} m"],
             ["Refuerzo // L", f"{fL['n']}#{fL['barra']} @ {fL['s_ad']:.2f} m", "Refuerzo // B",
              f"{fB['n']}#{fB['barra']} @ {fB['s_ad']:.2f} m"]]
    tab = Table([[Paragraph(T(c), est) for c in fila] for fila in datos], colWidths=[3 * cm, 6 * cm, 3 * cm, 5.5 * cm])
    tab.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
                             ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F2F2F2")),
                             ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F2F2F2"))]))
    el += [tab, Paragraph(T("Verificaciones"), h2)]

    filas = [[Paragraph(T(t), est_b) for t in ("Verificación", "Demanda", "Capacidad", "η", "Estado")]]
    tf = tabla_verificaciones(r)
    for f in tf:
        filas.append([Paragraph(T(f["nombre"]), est), Paragraph(T(f"{f['demanda']:.2f} {f['unidad']}"), est),
                      Paragraph(T(f"{f['capacidad']:.2f} {f['unidad']}"), est),
                      Paragraph(f"{f['eta']:.2f}", est),
                      Paragraph(T("CUMPLE" if f["ok"] else "NO CUMPLE"), est_b)])
    vt = Table(filas, colWidths=[6.7 * cm, 3.4 * cm, 3.4 * cm, 1.4 * cm, 2.6 * cm], repeatRows=1)
    estilo = [("GRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
              ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9E2F3"))]
    for i, f in enumerate(tf, 1):
        estilo.append(("BACKGROUND", (4, i), (4, i), colors.HexColor("#" + (VERDE if f["ok"] else ROJO))))
    vt.setStyle(TableStyle(estilo))
    el += [vt, Paragraph(T("Diagnóstico y sugerencias"), h2)]

    for d_ in diagnostico(r):
        marca = {"CUMPLE": "[OK]", "NO CUMPLE": "[NO CUMPLE]", "AVISO": "[AVISO]"}[d_["estado"]]
        color = {"CUMPLE": "#2E7D32", "NO CUMPLE": "#C62828", "AVISO": "#B26A00"}[d_["estado"]]
        txt = f"<font color='{color}'><b>{marca}</b></font> <b>{T(d_['tema'])}.</b> {T(d_['detalle'])}"
        if d_["sugerencia"]:
            txt += f"<br/><b>Sugerencia:</b> {T(d_['sugerencia'])}"
        el += [Paragraph(txt, est), Spacer(1, 4)]

    from normativa import base_normativa, LIMITACIONES
    el += [Paragraph(T("Base normativa (NSR-10, Título C)"), h2)]
    bn = [[Paragraph(T(t), est_b) for t in ("Verificación", "Numeral", "Criterio", "Valor usado")]]
    for f_ in base_normativa(r):
        bn.append([Paragraph(T(f_["v"]), est), Paragraph(T(f_["num"]), est),
                   Paragraph(T(f_["crit"]), est), Paragraph(T(f_["usa"]), est)])
    bt = Table(bn, colWidths=[3.4 * cm, 3.2 * cm, 7 * cm, 3.4 * cm], repeatRows=1)
    bt.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#CFD8E3")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    el += [bt, Spacer(1, 4), Paragraph(T("Alcance NO cubierto por el programa"), est_b)]
    for t_ in LIMITACIONES:
        el += [Paragraph(T("• " + t_), est)]
    el += [Paragraph(T("Esquema"), h2),
           Image(io.BytesIO(figura_planta(r)), width=12 * cm, height=12.4 * cm),
           Spacer(1, 6),
           Paragraph(T("Este informe es una ayuda de cálculo. Las hipótesis (presión con el momento respecto al "
                       "centroide, sin transferencia de momento por cortante en columnas de borde o esquinera) deben ser "
                       "revisadas por el ingeniero responsable."), est)]
    doc.build(el)
    datos_pdf = buf.getvalue()
    if ruta:
        with open(ruta, "wb") as fh:
            fh.write(datos_pdf)
        return ruta
    return datos_pdf

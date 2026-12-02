"""
app_zapata.py — Diseño y chequeo de zapatas aisladas (NSR-10) con pantalla.
Ejecutar:   streamlit run app_zapata.py
"""
import pandas as pd
import streamlit as st

import cargas_excel as cx
import informe as inf
import paso_a_paso as pp
import zapata_nsr10 as z

st.set_page_config(page_title="Zapatas NSR-10", page_icon="🏗️", layout="wide")

# ----------------------------------------------------------------------------------
# Ejemplos de clase (se cargan desde la barra lateral)
# ----------------------------------------------------------------------------------
EJEMPLOS = {
    "Ejercicio 1 · medianera (columna al centro)": dict(
        modo=0, fc=21.0, fy=420.0, sadm=115.0, c_L=0.4, c_B=0.4, ubic=0, barra_col=5,
        serv=[("1", 350.70, -21.68), ("2", 333.10, -20.60), ("3", 316.30, -82.89),
              ("4", 360.00, -69.74), ("5", 204.10, 75.95)],
        ult=[("1", 448.9, 27.45), ("2", 400.8, 25.15), ("3", 457.9, 118.8), ("4", 303.6, 109.2)],
        B=2.25, L=2.25, h=0.45, rp=0.10, bL=4, nL=15, bB=4, nB=15),
    "Ejercicio 2 · de borde (columna al ras de un lindero)": dict(
        modo=1, fc=21.0, fy=420.0, sadm=231.5, c_L=0.40, c_B=0.30, ubic=1, barra_col=5, fpeso=1.0,
        serv=[("Q", 457.8, 0.0)], ult=[("Qu", 686.7, 0.0)],
        B=6.60, L=0.60, h=0.80, rp=0.09, bL=6, nL=34, bB=8, nB=4, amarre=False,
        nota="Ejemplo 1.6 de Rochel Awad (Hormigón Reforzado): columna 30×40 cm, Pu = 70 tn = 686.7 kN, "
             "σadm = 23.6 tn/m² = 231.5 kPa, Pu/1.5 = 457.8 kN de servicio. Dimensiones del libro: B = 6.60 m, "
             "L = 0.60 m (e = L/6), h = 0.80 m; 4 #8 en B y 34 #6 en L. El libro usa φ = 0.85 en cortante "
             "(norma anterior); con NSR-10 (φ = 0.75) el cortante queda justo por encima: ver Base normativa."),
    "Ejercicio 3 · esquinera (columna al ras de dos linderos)": dict(
        modo=1, fc=21.0, fy=420.0, sadm=220.0, c_L=0.40, c_B=0.40, ubic=2, barra_col=5, fpeso=1.0,
        serv=[("Q", 550.0, 0.0)], ult=[("Qu", 740.0, 0.0)],
        B=2.10, L=2.10, h=0.60, rp=0.09, bL=5, nL=14, bB=5, nB=14, amarre=True,
        nota="Zapata esquinera de referencia (PDF «Diseño de Zapata Aislada Esquinera»): PD = 350 kN, "
             "PL = 200 kN, Pu = 1.2D + 1.6L = 740 kN, σadm = 220 kPa. Zapata del PDF: 2.10×2.10×0.60 m con "
             "14 #5 en cada sentido, con vigas de amarre que absorben los momentos (presión uniforme). "
             "Para que el programa busque la zapata mínima, cambia el modo a «Diseñar» (da 1.60×1.60×0.55 m)."),
}
UBICACIONES = ["Medianera (columna al centro de la zapata)", "De borde (al ras de un lindero)",
               "Esquinera (al ras de dos linderos)"]
BARRAS = [3, 4, 5, 6, 7, 8]

st.sidebar.title("Zapatas · NSR-10")
nombre_ej = st.sidebar.selectbox("Ejercicio", list(EJEMPLOS))
D = EJEMPLOS[nombre_ej]
K = list(EJEMPLOS).index(nombre_ej)


def kk(nombre):               # llave distinta por ejemplo, para que los campos se reinicien
    return f"{nombre}_{K}"


st.sidebar.markdown("### Modo")
modo = st.sidebar.radio("¿Qué quieres hacer?", ["Diseñar la zapata", "Chequear una zapata ya dimensionada"],
                        index=D["modo"], key=kk("modo"))
diseno = modo.startswith("Diseñar")

st.sidebar.markdown("### Materiales y parámetros")
fc = st.sidebar.number_input("f'c [MPa]", value=D["fc"], step=1.0, key=kk("fc"))
fy = st.sidebar.number_input("fy [MPa]", value=D["fy"], step=10.0, key=kk("fy"))
sadm = st.sidebar.number_input("Presión admisible σadm [kPa] (dato del estudio de suelos)",
                               value=D["sadm"], step=5.0, key=kk("sadm"))
fpeso = st.sidebar.number_input("Factor de peso de la zapata y relleno (P* = f·P)", value=D.get("fpeso", 1.10),
                                step=0.05, key=kk("fpeso"))
rec = st.sidebar.number_input("Recubrimiento contra el suelo [m]", value=0.075, step=0.005,
                              format="%.3f", key=kk("rec"))
barra_col = st.sidebar.selectbox("Barra longitudinal de la columna", BARRAS,
                                 index=BARRAS.index(D["barra_col"]), format_func=lambda n: f"#{n}",
                                 key=kk("barra_col"))
des = st.sidebar.checkbox("Columna de pórtico DES (usar también Ldh)", value=False, key=kk("des"))

# ----------------------------------------------------------------------------------
st.title("Diseño y chequeo de zapatas aisladas · NSR-10")
st.caption("Solo la parte estructural: la presión admisible del suelo se toma como dato. "
           "Las unidades son kN, m, kPa y MPa.")

st.header("1 · Columna")
c1, c2, c3 = st.columns(3)
c_L = c1.number_input("Dimensión de la columna paralela a L [m]", value=D["c_L"], step=0.05, key=kk("cL"))
c_B = c2.number_input("Dimensión de la columna paralela a B [m]", value=D["c_B"], step=0.05, key=kk("cB"))
ubic = c3.selectbox("Ubicación en la zapata", UBICACIONES, index=D["ubic"], key=kk("ubic"))
st.caption("L es el lado en la dirección del momento. En zapatas de borde o esquinera se supone que σmax "
           "actúa del lado de la columna, como en clase.")
amarre = False
if not ubic.startswith("Medianera"):
    amarre = st.checkbox("Una viga de amarre absorbe la excentricidad de la columna (no sumar P·e)",
                         value=D.get("amarre", False), key=kk("amarre"))
    st.caption("Si NO marcas esta casilla, la presión se calcula con el momento total M + P·e, donde e es la "
               "distancia de la columna al centroide de la zapata (columna al ras del lindero). Si la marcas, "
               "se usa solo el M que entregas, como en el Ejemplo 3 de clase.")

st.header("2 · Zapata")
if diseno:
    a1, a2 = st.columns(2)
    cuadrada = a1.checkbox("Zapata cuadrada (B = L)", value=True, key=kk("cuad"))
    B_fijo = None
    if not cuadrada:
        B_fijo = a2.number_input("Ancho B fijo [m]", value=2.0, step=0.05, key=kk("Bfijo"))
    st.info("El programa calcula B y L por la presión admisible, el espesor h por el anclaje de la "
            "columna y el cortante, y el refuerzo por flexión.")
    B = L = h = rp = None
    armado_L = armado_B = None
else:
    a1, a2, a3, a4 = st.columns(4)
    B = a1.number_input("B [m]", value=D["B"], step=0.05, key=kk("B"))
    L = a2.number_input("L [m]", value=D["L"], step=0.05, key=kk("L"))
    h = a3.number_input("Espesor h [m]", value=D["h"], step=0.05, key=kk("h"))
    rp = a4.number_input("r' (cara inferior al centroide del acero) [m]", value=D["rp"], step=0.005,
                         format="%.3f", key=kk("rp"))
    b1, b2, b3, b4 = st.columns(4)
    bL = b1.selectbox("Barra // L", BARRAS, index=BARRAS.index(D["bL"]), format_func=lambda n: f"#{n}",
                      key=kk("bL"))
    nL = b2.number_input("Cantidad // L", value=int(D["nL"]), min_value=2, step=1, key=kk("nL"))
    bB = b3.selectbox("Barra // B", BARRAS, index=BARRAS.index(D["bB"]), format_func=lambda n: f"#{n}",
                      key=kk("bB"))
    nB = b4.number_input("Cantidad // B", value=int(D["nB"]), min_value=2, step=1, key=kk("nB"))
    armado_L, armado_B = (bL, int(nL)), (bB, int(nB))
    B_fijo = None

st.header("3 · Cargas")
st.caption("Servicio: combinaciones sin mayorar (se multiplican por el factor de peso). "
           "Últimas: combinaciones ya mayoradas. El signo de M no importa. Puedes agregar o borrar filas.")
cols = ["Comb", "P [kN]", "M [kN·m]"]
cols_s = cols + ["Mb [kN·m]"]

with st.expander("📥 Cargar las combinaciones desde un Excel (opcional)"):
    st.write("Descarga la plantilla, escribe tus combinaciones (hoja **Servicio** y hoja **Ultimas**) "
             "y súbela. Las tablas de abajo se llenan solas y puedes corregirlas antes de calcular.")
    st.download_button("⬇️ Descargar plantilla de Excel", cx.plantilla_bytes(),
                       file_name="plantilla_cargas.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    subido = st.file_uploader("Sube tu Excel (.xlsx)", type=["xlsx"], key=kk("subido"))
    if subido is not None:
        firma = (subido.name, subido.size)
        if st.session_state.get(kk("firma")) != firma:
            st.session_state[kk("firma")] = firma
            try:
                s_df, u_df = cx.leer_cargas(subido)
                st.session_state[kk("xl")] = (s_df, u_df)
                st.session_state[kk("n")] = st.session_state.get(kk("n"), 0) + 1
                st.session_state[kk("err")] = None
                st.session_state.pop("res", None)         # los resultados viejos ya no corresponden
            except Exception as e:
                st.session_state[kk("err")] = str(e)
        if st.session_state.get(kk("err")):
            st.error(f"No se pudo leer el Excel: {st.session_state[kk('err')]}")

xl = st.session_state.get(kk("xl"))
n_xl = st.session_state.get(kk("n"), 0)
if xl is not None:
    st.info(f"Mostrando las combinaciones cargadas desde el Excel: {len(xl[0])} de servicio y "
            f"{len(xl[1])} últimas. Puedes editarlas aquí abajo.")
if xl is not None:
    base_s = xl[0].copy()
    if "Mb [kN·m]" not in base_s.columns:
        base_s["Mb [kN·m]"] = 0.0
else:
    base_s = pd.DataFrame([(tuple(f) + (0.0,))[:4] for f in D["serv"]], columns=cols_s)
base_u = xl[1] if xl is not None else pd.DataFrame(D["ult"], columns=cols)

t1, t2 = st.columns(2)
with t1:
    st.subheader("Servicio")
    df_s = st.data_editor(base_s, num_rows="dynamic", key=kk("serv") + f"_{n_xl}", hide_index=True)
    st.caption("**Mb** (opcional): momento en la otra dirección (B). Si es distinto de 0 se chequean las "
               "presiones biaxiales en las 4 esquinas.")
with t2:
    st.subheader("Últimas (mayoradas)")
    df_u = st.data_editor(base_u, num_rows="dynamic", key=kk("ult") + f"_{n_xl}", hide_index=True)


def a_comb(df):
    out = []
    for i, f in df.reset_index(drop=True).iterrows():
        if pd.notna(f["P [kN]"]) and pd.notna(f["M [kN·m]"]):
            nombre = str(f["Comb"]) if pd.notna(f["Comb"]) else str(i + 1)
            mb = f["Mb [kN·m]"] if "Mb [kN·m]" in df.columns and pd.notna(f.get("Mb [kN·m]")) else 0.0
            out.append(z.Comb(nombre, float(f["P [kN]"]), float(f["M [kN·m]"]), float(mb)))
    return out


calcular = st.button("Calcular", type="primary")

if calcular:
    try:
        serv, ult = a_comb(df_s), a_comb(df_u)
        if not serv or not ult:
            raise ValueError("Ingresa al menos una combinación de servicio y una última.")
        col = z.Columna(c_L, c_B,
                        ras_L=ubic.startswith(("De borde", "Esquinera")),
                        ras_B=ubic.startswith("Esquinera"))
        en = z.Entrada(mat=z.Materiales(fc=fc, fy=fy), col=col, sigma_adm=sadm, serv=serv, ult=ult,
                       B=B if not diseno else B_fijo, L=L, h=h, r_prima=rp, rec=rec,
                       barra_col=int(barra_col), porticos_DES=des, factor_peso=fpeso,
                       armado_L=armado_L, armado_B=armado_B, exc_columna=not amarre)
        res = z.calcular(en)
        st.session_state["res"] = (K, res, nombre_ej)
        st.session_state["fig"] = inf.figura_planta(res)     # se genera una sola vez por cálculo
        st.session_state.pop("archivos", None)               # PDF/Excel viejos ya no sirven
    except Exception as e:                      # mensaje claro en pantalla
        st.session_state.pop("res", None)
        st.error(f"No se pudo calcular: {e}")

# ----------------------------------------------------------------------------------
# Resultados
# ----------------------------------------------------------------------------------
if "res" in st.session_state and st.session_state["res"][0] == K:
    _, r, titulo = st.session_state["res"]
    st.divider()
    st.header("Resultados")
    if r["cumple"]:
        st.success("RESULTADO GLOBAL: CUMPLE")
    else:
        st.error("RESULTADO GLOBAL: NO CUMPLE. Revisa el diagnóstico y las sugerencias.")
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("B [m]", f"{r['B']:.2f}")
    m2.metric("L [m]", f"{r['L']:.2f}")
    m3.metric("h [m]", f"{r['h']:.2f}")
    m4.metric("Refuerzo // L", f"{r['fl_L']['n']}#{r['fl_L']['barra']} @{r['fl_L']['s_ad']:.2f}")
    m5.metric("Refuerzo // B", f"{r['fl_B']['n']}#{r['fl_B']['barra']} @{r['fl_B']['s_ad']:.2f}")

    tabs = st.tabs(["Diagnóstico", "Verificaciones", "Presiones", "Paso a paso",
                    "Memoria de cálculo", "Esquema", "Descargas", "Base normativa"])
    with tabs[0]:
        for d_ in inf.diagnostico(r):
            txt = f"**{d_['tema']}.** {d_['detalle']}"
            if d_["estado"] == "CUMPLE":
                st.success(txt)
            elif d_["estado"] == "AVISO":
                st.warning(txt)
            else:
                st.error(txt + (f"\n\n**Sugerencia:** {d_['sugerencia']}" if d_["sugerencia"] else ""))
    with tabs[1]:
        tv = pd.DataFrame([{
            "Verificación": f["nombre"], "Demanda": round(f["demanda"], 2),
            "Capacidad": round(f["capacidad"], 2), "Unidad": f["unidad"], "η": round(f["eta"], 2),
            "Estado": "CUMPLE" if f["ok"] else "NO CUMPLE", "Norma": f["ref"]}
            for f in inf.tabla_verificaciones(r)])
        st.dataframe(tv, hide_index=True, use_container_width=True)
    with tabs[2]:
        esq_ = r["geo"]["tipo"] == "esquinera"
        st.subheader("Servicio" if not esq_ else "Servicio (esquinera: presiones en las 4 esquinas)")
        if not esq_:
            st.dataframe(pd.DataFrame([{
                "Comb": p.nombre, "P* [kN]": round(p.P, 2), "e [m]": round(p.e, 3),
                "σmax [kPa]": round(p.s_max, 2), "σmin [kPa]": round(p.s_min, 2),
                "e ≤ L/6": "Sí" if not p.parcial else "No",
                "σmax ≤ σadm": "Sí" if p.s_max <= sadm + 1e-9 else "No"} for p in r["serv"]]),
                hide_index=True, use_container_width=True)
        if r["hay_biax"]:
            if not esq_:
                st.subheader("Presiones biaxiales en las 4 esquinas (servicio)")
            filas = []
            for b in r["biax"]:
                e4 = list(b["esquinas"].values())
                filas.append({"Comb": b["nombre"], "σ1": round(e4[0], 2), "σ2": round(e4[1], 2),
                              "σ3": round(e4[2], 2), "σ4": round(e4[3], 2),
                              "σmax [kPa]": round(b["s_max"], 2), "σmin [kPa]": round(b["s_min"], 2),
                              "6eB/B+6eL/L": round(b["rombo"], 3), "σmax ≤ σadm": "Sí" if b["s_max"] <= sadm + 1e-9 else "No",
                              "Sin tensión": "Sí" if not b["tension"] else "No"})
            st.dataframe(pd.DataFrame(filas), hide_index=True, use_container_width=True)
        st.subheader("Últimas y demandas por combinación")
        st.dataframe(pd.DataFrame([{
            "Comb": x["nombre"], "Pu [kN]": round(x["Pu"], 1), "e [m]": round(x["e"], 3),
            "σmax": round(x["s_max"], 2), "σmin": round(x["s_min"], 2),
            "Vu punz [kN]": round(x["Vu_p"], 1), "Vu L [kN]": round(x["Vu_L"], 1),
            "Vu B [kN]": round(x["Vu_B"], 1), "Mu L [kN·m]": round(x["Mu_L"], 1),
            "Mu B [kN·m]": round(x["Mu_B"], 1)} for x in r["dem"]]),
            hide_index=True, use_container_width=True)
    with tabs[3]:
        st.caption("El cálculo explicado en el orden de las hojas de clase, con los datos de esta zapata. "
                   "Los numerales de la norma son de referencia: confírmalos en tu copia de la NSR-10.")
        for i, p in enumerate(pp.pasos(r), 1):
            with st.container(border=True):
                st.subheader(f"Paso {i} · {p['titulo']}")
                if p["norma"]:
                    st.caption(f"Norma: {p['norma']}")
                st.write(p["teoria"])
                for fm in p["formulas"]:
                    st.latex(fm)
                if p["reemplazos"]:
                    st.markdown("**Con los datos de esta zapata:**")
                    for fm in p["reemplazos"]:
                        st.latex(fm)
                if p["estado"] is True:
                    st.success(p["resultado"])
                elif p["estado"] is False:
                    st.error(p["resultado"])
                else:
                    st.info(p["resultado"])
    with tabs[4]:
        st.code(z.memoria(r, titulo), language=None)
    with tabs[5]:
        if "fig" in st.session_state:
            st.image(st.session_state["fig"])
    with tabs[6]:
        st.write("Primero presiona **Preparar archivos** y luego descarga el que necesites.")
        if st.button("Preparar archivos"):
            with st.spinner("Generando el PDF y el Excel..."):
                st.session_state["archivos"] = (inf.exportar_pdf(r, None, titulo),
                                                inf.exportar_excel(r, None, titulo))
        d1, d2, d3 = st.columns(3)
        if "archivos" in st.session_state:
            pdf_bytes, xlsx_bytes = st.session_state["archivos"]
            d1.download_button("📄 Informe PDF", pdf_bytes,
                               file_name="informe_zapata.pdf", mime="application/pdf")
            d2.download_button("📊 Resultados en Excel", xlsx_bytes,
                               file_name="resultados_zapata.xlsx",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        d3.download_button("📝 Memoria de cálculo (texto)", z.memoria(r, titulo),
                           file_name="memoria_zapata.txt", mime="text/plain")
    with tabs[7]:
        from normativa import base_normativa, LIMITACIONES
        st.write("Numeral de NSR-10 (Título C) que sustenta cada verificación, con el valor usado en este cálculo.")
        st.dataframe(pd.DataFrame([{"Verificación": f_["v"], "Numeral": f_["num"], "Criterio": f_["crit"],
                                    "Valor usado": f_["usa"]} for f_ in base_normativa(r)]),
                     hide_index=True, use_container_width=True)
        st.warning("**Alcance NO cubierto por el programa**\n\n" + "\n".join("- " + t_ for t_ in LIMITACIONES))
else:
    st.info("Revisa los datos y presiona **Calcular**.")

st.divider()
st.caption("Herramienta de apoyo académico. No incluye transferencia de momento en columnas de borde o "
           "esquinera ni el equilibrio con viga de amarre; esos casos se deben revisar aparte.")

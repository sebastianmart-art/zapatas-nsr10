"""
cargas_excel.py
Lee las combinaciones de carga desde un Excel con el formato de la plantilla de la app y genera
esa plantilla. Hojas: 'Servicio' y 'Ultimas'; columnas: Comb, P [kN], M [kN·m]
(la primera fila es el encabezado). En 'Servicio' puede haber una cuarta columna opcional, Mb:
momento en la otra dirección (B), para el chequeo biaxial.
"""
from __future__ import annotations

import io
import unicodedata
from typing import Tuple

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

COLS = ["Comb", "P [kN]", "M [kN·m]"]
COL_MB = "Mb [kN·m]"          # opcional: momento en la dirección B (chequeo biaxial)


def plantilla_bytes() -> bytes:
    wb = Workbook()
    azul = PatternFill("solid", fgColor="305496")

    def hoja(ws, titulos, filas):
        for j, t in enumerate(titulos, 1):
            c = ws.cell(row=1, column=j, value=t)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = azul
            c.alignment = Alignment(horizontal="center")
        for f in filas:
            ws.append(f)
        ws.column_dimensions["A"].width = 26
        ws.column_dimensions["B"].width = 12
        ws.column_dimensions["C"].width = 14

    ws = wb.active
    ws.title = "Servicio"
    hoja(ws, COLS + ["Mb [kN·m] (opcional)"],
         [("D+L", 350.70, -21.68, 0), ("D+0.75L", 333.10, -20.60, 0),
          ("D+0.75(0.75E)+0.75L", 316.30, -82.89, 0), ("0.6D+0.75E", 360.00, -69.74, 0),
          ("D+0.75E", 204.10, 75.95, 0)])
    ws.column_dimensions["D"].width = 22
    ws = wb.create_sheet("Ultimas")
    hoja(ws, ["Comb", "Pu [kN]", "Mu [kN·m]"], [("1.2D+1.6L", 448.9, 27.45), ("Comb 2", 400.8, 25.15),
                                                ("Comb 3", 457.9, 118.8), ("Comb 4", 303.6, 109.2)])
    ws = wb.create_sheet("Instrucciones")
    ws.column_dimensions["A"].width = 100
    for t in ["Plantilla de cargas (los números son un ejemplo: reemplázalos por los tuyos).",
              "Hoja 'Servicio': combinaciones SIN mayorar (para la presión sobre el suelo).",
              "Hoja 'Ultimas': combinaciones YA mayoradas (para cortante y flexión).",
              "Una fila por combinación, con 3 columnas: Comb (nombre), P y M. La primera fila es el encabezado.",
              "Solo en 'Servicio' hay una 4.ª columna opcional, Mb: momento en la otra dirección (B). "
              "Déjala en 0 o vacía si no hay momento biaxial.",
              "P en kN y M en kN·m. El signo de M no importa. P debe ser mayor que cero.",
              "No cambies el nombre de las hojas 'Servicio' y 'Ultimas'."]:
        ws.append([t])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _buscar(hojas: dict, prefijo: str):
    for nombre, df in hojas.items():
        if _sin_acentos(str(nombre)).strip().lower().startswith(prefijo):
            return nombre, df
    return None, None


def _limpiar(df: pd.DataFrame, hoja: str, con_mb: bool = False) -> pd.DataFrame:
    if df.shape[1] < 3:
        raise ValueError(f"La hoja '{hoja}' debe tener 3 columnas: Comb, P y M.")
    tiene_mb = con_mb and df.shape[1] >= 4
    d = df.iloc[:, :4 if tiene_mb else 3].copy()
    d.columns = COLS + ([COL_MB] if tiene_mb else [])
    if tiene_mb:
        mb = pd.to_numeric(d[COL_MB], errors="coerce")
        if (d[COL_MB].notna() & mb.isna()).any():
            filas = ", ".join(str(i + 2) for i in d.index[d[COL_MB].notna() & mb.isna()][:5])
            raise ValueError(f"En la hoja '{hoja}' la columna Mb tiene texto en lugar de un número "
                             f"(fila {filas} del Excel).")
        d[COL_MB] = mb.fillna(0.0)
    d["P [kN]"] = pd.to_numeric(d["P [kN]"], errors="coerce")
    d["M [kN·m]"] = pd.to_numeric(d["M [kN·m]"], errors="coerce")
    vacias = d["P [kN]"].isna() & d["M [kN·m]"].isna()
    d = d[~vacias]
    incompletas = d[d["P [kN]"].isna() | d["M [kN·m]"].isna()]
    if len(incompletas):
        filas = ", ".join(str(i + 2) for i in incompletas.index[:5])
        raise ValueError(f"En la hoja '{hoja}' hay filas con P o M vacío o que no es un número "
                         f"(fila {filas} del Excel).")
    if (d["P [kN]"] <= 0).any():
        filas = ", ".join(str(i + 2) for i in d.index[d["P [kN]"] <= 0][:5])
        raise ValueError(f"En la hoja '{hoja}' la carga P debe ser mayor que cero (fila {filas}).")
    if d.empty:
        raise ValueError(f"La hoja '{hoja}' no tiene combinaciones.")
    d["Comb"] = [str(x) if pd.notna(x) and str(x).strip() else str(i + 1)
                 for i, x in enumerate(d["Comb"])]
    return d.reset_index(drop=True)


def leer_cargas(archivo) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (servicio, ultimas) como DataFrames con columnas COLS."""
    try:
        hojas = pd.read_excel(archivo, sheet_name=None, engine="openpyxl")
    except Exception:
        raise ValueError("No se pudo abrir el archivo. Debe ser un Excel .xlsx.")
    ns, s = _buscar(hojas, "serv")
    nu, u = _buscar(hojas, "ult")
    faltan = [n for n, h in (("Servicio", s), ("Ultimas", u)) if h is None]
    if faltan:
        raise ValueError("Faltan las hojas: " + ", ".join(faltan) +
                         ". Usa la plantilla y no cambies el nombre de las hojas.")
    return _limpiar(s, ns, con_mb=True), _limpiar(u, nu)

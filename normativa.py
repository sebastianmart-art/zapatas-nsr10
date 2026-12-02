# -*- coding: utf-8 -*-
"""Base normativa: qué numeral de la NSR-10 (Título C) sustenta cada verificación del programa
y qué parte NO está implementada. Numerales verificados contra el texto oficial del Título C
(Decreto 926 de 2010)."""
from typing import Dict, List


def base_normativa(r: Dict) -> List[Dict]:
    en, geo = r["en"], r["geo"]
    m = en.mat
    tipo, a = geo["tipo"], geo["alfa_s"]
    return [
        dict(v="Flexión (φ)", num="C.9.3.2.1", crit="Secciones controladas por tracción: φ = 0.90",
             usa="φ = 0.90"),
        dict(v="Cortante y punzonamiento (φ)", num="C.9.3.2.3",
             crit="Cortante y torsión: φ = 0.75 (el libro de Rochel usa 0.85, norma anterior)", usa="φ = 0.75"),
        dict(v="Aplastamiento (φ)", num="C.9.3.2.4", crit="Aplastamiento en el concreto: φ = 0.65", usa="φ = 0.65"),
        dict(v="Perímetro crítico de punzonamiento", num="C.11.11.1.2",
             crit="bo mínimo, a no menos de d/2 de la cara de la columna", usa=f"bo = {geo['bo']:.3f} m"),
        dict(v="Punzonamiento", num="C.11.11.2.1 (ecs. C.11-31 a C.11-33)",
             crit="Vc = menor de: 0.17(1+2/β)λ√f'c·bo·d ; (αs·d/bo+2)·0.083λ√f'c·bo·d ; 0.33λ√f'c·bo·d. "
                  "αs = 40 interior, 30 borde, 20 esquina",
             usa=f"columna {r['tipo_ub']}; perímetro crítico tipo {tipo}: αs = {a}, β = {geo['beta']:.2f}, λ = {m.lam}"),
        dict(v="Sección crítica de cortante en zapatas", num="C.15.5.1 / C.15.5.2",
             crit="Cumple C.11.11; sección crítica medida desde la cara de la columna", usa="Vu a d de la cara"),
        dict(v="Cortante en una dirección", num="C.11.2.1.1 (ec. C.11-3)", crit="Vc = 0.17 λ √f'c · bw · d",
             usa=f"f'c = {m.fc} MPa"),
        dict(v="Momento de diseño en zapatas", num="C.15.4.1 / C.15.4.2(a)",
             crit="Momento en la cara de la columna, con las fuerzas a un lado del plano", usa="Mu en la cara"),
        dict(v="Refuerzo mínimo (retracción y temperatura)", num="C.7.12.2.1(b) (y C.10.5)",
             crit="0.0018·b·h para barras Grado 420 (0.0018·420/fy, mínimo 0.0014, para otros fy)",
             usa=f"fy = {m.fy} MPa"),
        dict(v="Distribución en dirección corta", num="C.15.4.4.1 / C.15.4.4.2 (ec. C.15-1)",
             crit="Dir. larga uniforme; dir. corta: γs·As en la franja central, γs = 2/(β+1)",
             usa="γs calculado en la sección 5"),
        dict(v="Altura efectiva mínima", num="C.15.7", crit="≥ 150 mm sobre el refuerzo inferior (suelo)",
             usa=f"d = {r['d'] * 1000:.0f} mm"),
        dict(v="Longitud de desarrollo en tracción", num="C.12.2.1 / C.12.2.2",
             crit="Ld con ecuaciones simplificadas (ψt, ψe, λ, √f'c); mínimo 300 mm", usa=f"fy = {m.fy} MPa"),
        dict(v="Desarrollo con gancho estándar", num="C.12.5", crit="Ldh = 0.24·fy·ψe/(λ√f'c)·db; mín. 8 db y 150 mm",
             usa="Si Ld recto no cabe"),
        dict(v="Aplastamiento en la base de la columna", num="C.10.14",
             crit="φBn = φ·0.85·f'c·A1·√(A2/A1), con √(A2/A1) ≤ 2", usa=f"φ = 0.65, factor = {r['apl']['factor']:.2f}"),
        dict(v="Recubrimiento", num="C.7.7 (75 mm contra el suelo)",
             crit="Concreto vaciado contra el suelo y expuesto a él: no menor que 75 mm",
             usa=f"r' (cara inferior al centroide) = {r['r_p']:.3f} m"),
    ]


LIMITACIONES: List[str] = [
    "Transferencia de momento por excentricidad del cortante (γv·Mu), C.11.11.7: NO implementada. Con momento en "
    "la columna de borde o esquina, revisar aparte.",
    "Viga de amarre: no se diseña ni se verifica el equilibrio de P·e. Se supone que existe y absorbe P·e cuando "
    "se marca la casilla.",
    "Requisitos sísmicos de cimentaciones (Capítulo C.21): NO implementados.",
    "Con momento biaxial (Mb ≠ 0) se verifican las presiones de servicio en las 4 esquinas; el cortante y la flexión "
    "últimos usan el momento en la dirección L.",
    "El anclaje de las barras se exige con Ld completo también para acero mínimo (criterio conservador).",
    "Los φ son los de NSR-10 (C.9.3.2). Ejercicios de libros anteriores a 2002 usan φ distintos (p. ej. cortante 0.85).",
]


def texto_normativa(r: Dict) -> str:
    w = ["", "9. BASE NORMATIVA (NSR-10, Título C)"]
    for f in base_normativa(r):
        w.append(f" - {f['v']} [{f['num']}]: {f['crit']}  -> {f['usa']}")
    w.append("   Alcance NO cubierto por el programa:")
    for t in LIMITACIONES:
        w.append(f"   * {t}")
    return "\n".join(w)

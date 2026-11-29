# Zapatas NSR-10: diseño y chequeo

Aplicación web para **diseñar y chequear zapatas aisladas** (medianera, de borde y esquinera) según la NSR-10, solo en su parte estructural. La presión admisible del suelo es un dato.

- Modo **Diseñar** y modo **Chequear**.
- Carga de combinaciones de carga desde Excel.
- Pestaña **Paso a paso** con la teoría, la fórmula y los números de cada verificación.
- Descarga de informe en PDF y resultados en Excel.

Archivos: `app_zapata.py` (pantalla), `zapata_nsr10.py` (motor de cálculo), `informe.py` (PDF, Excel y diagnóstico), `paso_a_paso.py` (explicación), `cargas_excel.py` (lectura del Excel).

Herramienta de apoyo académico. El diseño final debe ser revisado por el ingeniero responsable.

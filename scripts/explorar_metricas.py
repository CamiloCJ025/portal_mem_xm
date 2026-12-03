"""Consulta el catálogo de métricas de la API XM (ListadoMetricas) y prueba métricas candidatas.
Uso temporal para documentar qué métricas existen; no lo usa el portal."""
import json
import sys
from datetime import date

import pandas as pd

from xm_api import XM

xm = XM(hilos=4)
cat = xm.listado("ListadoMetricas")
pd.set_option("display.width", 250, "display.max_colwidth", 90, "display.max_rows", 400)
print("Columnas del catálogo:", list(cat.columns), "· métricas:", len(cat))
claves = ["Esca", "Rest", "Dema", "Gene", "Segu", "Dispo", "Disp", "UPME", "Tarif", "Cargo", "Ideal"]
col_id = "MetricId" if "MetricId" in cat else cat.columns[0]
mask = pd.Series(False, index=cat.index)
for k in claves:
    mask |= cat[col_id].astype(str).str.contains(k, case=False)
    for c in ("MetricName", "MetricDescription"):
        if c in cat:
            mask |= cat[c].astype(str).str.contains(k, case=False)
cols = [c for c in ("MetricId", "MetricName", "Entity", "MetricUnits", "Type", "MaxDays", "MetricDescription") if c in cat]
print(cat.loc[mask, cols].sort_values(cols[0]).to_string())

# prueba de las candidatas en octubre de 2026
ini, fin = date(2026, 10, 1), date(2026, 10, 3)
pruebas = sys.argv[1:]
for p in pruebas:
    met, ent = p.split(":")
    fila = cat[(cat[col_id] == met) & (cat.get("Entity", ent) == ent)]
    tipo = str(fila["Type"].iloc[0]) if len(fila) and "Type" in fila else "HourlyEntities"
    ruta = {"HourlyEntities": "hourly", "DailyEntities": "daily", "MonthlyEntities": "monthly", "AnnualEntities": "annual"}.get(tipo, "hourly")
    try:
        df = xm.tramo(ruta, met, ent, ini, fin)
        print(f"\n== {met} / {ent} ({ruta}) filas={len(df)} columnas={list(df.columns)[:8]}")
        print(df.head(3).to_string()[:900])
    except Exception as exc:
        print(f"\n== {met} / {ent}: error {exc}")

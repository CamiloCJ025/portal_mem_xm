"""Diagnóstico temporal: estructura real de los conjuntos de SIMEM de proyecciones y operación."""
import json, sys
from datetime import date, timedelta
from pathlib import Path
import pandas as pd
sys.path.insert(0, "scripts")
from xm_api import SIMEM, XM
sm, xm = SIMEM(), XM()
H = date.today()
out = {}
def resumen(ds, a, b, paso=1, clave=None):
    df = sm.dataset(ds, a, b, paso=paso)
    r = {"filas": len(df), "columnas": list(df.columns)}
    if len(df):
        for c in df.columns:
            if df[c].dtype == object and df[c].nunique() <= 60:
                r[f"valores_{c}"] = df[c].value_counts().head(60).to_dict()
            if "fecha" in c.lower():
                r[f"rango_{c}"] = [str(df[c].min()), str(df[c].max())]
        if clave:
            r["muestra_ultima_pub"] = df[df[clave] == df[clave].max()].head(40).to_dict("records")
    out[ds] = r
    return df
for ds in ("06b8bc", "8d3ccd", "f62164"):
    resumen(ds, H - timedelta(days=3), H + timedelta(days=10), clave="FechaEjecucion")
for ds in ("82ae92", "509acf", "f63b8b", "596c1c", "eb6857"):
    resumen(ds, H, H + timedelta(days=62), clave="FechaPublicacion")
for ds in ("7f16cb", "b9f2ec", "3C77AF", "29f060", "03e35f", "74DE8E"):
    resumen(ds, H - timedelta(days=10), H)
resumen("6f94cf", H - timedelta(days=45), H)
resumen("d91840", (H.replace(day=1) - timedelta(days=1)).replace(day=1), H.replace(day=1) - timedelta(days=1))
# Sinergox: transacciones por agente, días recientes
for m in ("CompBolsNaciEner", "VentBolsNaciEner"):
    t = xm.horaria(m, "Agente", H - timedelta(days=10), H)
    out[m] = {"filas": len(t), "fechas": sorted(t["Date"].dt.strftime("%Y-%m-%d").unique().tolist()), "agentes": int(t["codigo"].nunique())}
Path("tmp_diag/salida").mkdir(exist_ok=True)
Path("tmp_diag/salida/diag.json").write_text(json.dumps(out, ensure_ascii=False, default=str, indent=1))
print("listo")

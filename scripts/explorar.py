import sys, datetime as dt
import pandas as pd
sys.path.insert(0, "scripts")
from xm_api import SIMEM
pd.set_option("display.width", 320); pd.set_option("display.max_colwidth", 80); pd.set_option("display.max_rows", 200); pd.set_option("display.max_columns", 40)
s = SIMEM(); D = dt.date
def ver(ds, a, b, n=4):
    d = s.dataset(ds, a, b)
    print(f"## {ds} {a}..{b} filas {len(d)}")
    if len(d): print(d.columns.tolist()); print(d.head(n).to_string())
    return d
for ds in ("a016ba", "d91840"):
    for a, b in ((D(2026, 11, 24), D(2026, 12, 14)), (D(2026, 12, 1), D(2026, 12, 14))):
        d = ver(ds, a, b, 2)
        if len(d):
            g = d.groupby("FechaPublicacion")["FechaHora"].agg(["min", "max", "count"]); print(g.to_string())
            print("areas", sorted(d.iloc[:, 3].unique()))
d = ver("51fea2", D(2026, 9, 1), D(2026, 10, 24), 8)
if len(d):
    for c in d.columns:
        if d[c].dtype == object and d[c].nunique() < 40: print("  ", c, d[c].value_counts().head(20).to_dict())
for ds in ("D387AB", "FE2899"):
    d = ver(ds, D(2026, 11, 1), D(2026, 11, 30), 3)
    if len(d):
        print("  valores", d["ValorTexto"].value_counts().to_dict()); print("  plantas", d["CodigoPlanta"].nunique())
        x = d[~d["ValorTexto"].isin(["Periodo sin pruebas", "NP"])]
        print(x.groupby(["CodigoPlanta", "ValorTexto"]).size().head(30).to_string())
for ds in ("14fabb", "d55202"):
    d = ver(ds, D(2026, 11, 25), D(2026, 12, 3), 3)
    if len(d): print(d.groupby(d.columns[1]).size().tail(3) if len(d.columns) > 1 else "")
d = ver("710e77", D(2020, 1, 1), D(2026, 12, 31), 10)

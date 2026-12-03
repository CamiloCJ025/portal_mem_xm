import sys, datetime as dt
import pandas as pd
sys.path.insert(0, "scripts")
import pydataxm.pydatasimem as ps
from xm_api import SIMEM
pd.set_option("display.width", 320); pd.set_option("display.max_colwidth", 60); pd.set_option("display.max_rows", 200); pd.set_option("display.max_columns", 40)
cat = ps.CatalogSIMEM("Datasets").get_data()
m = cat[cat["nombreConjuntoDatos"].str.contains("Bandera|Pronóstico|Pronostico|inflexib|demanda", case=False, na=False)]
print(m[["idDataset", "nombreConjuntoDatos", "inicioDato", "finDato", "fechaActualizacion"]].to_string())
s = SIMEM()
hoy = dt.date.today()
ids = ["48e773", "dac3c5", "3cf0d1", "710e77"] + m[m["nombreConjuntoDatos"].str.contains("Bandera|Pronóstico del CND", case=False, na=False)]["idDataset"].tolist()
for ds in ids:
    for ini, fin in ((hoy - dt.timedelta(days=10), hoy), (dt.date(2025, 1, 1), dt.date(2025, 1, 2))):
        try:
            d = s.dataset(ds, ini, fin)
        except Exception as e:
            print("##", ds, "error", e); continue
        print("##", ds, ini, fin, "filas", len(d))
        if len(d):
            print(d.columns.tolist()); print(d.head(6).to_string()); 
            for c in d.columns:
                if d[c].dtype == object and d[c].nunique() < 30: print("  ", c, sorted(d[c].dropna().unique().tolist())[:30])
            break

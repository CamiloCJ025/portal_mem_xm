import sys, pandas as pd
sys.path.insert(0, "scripts")
from xm_api import XM
x = XM()
m = x.listado("ListadoMetricas")
pd.set_option("display.width", 300); pd.set_option("display.max_colwidth", 140); pd.set_option("display.max_rows", 500)
print(m[["MetricId", "MetricName", "Entity", "Type", "MetricUnits"]].to_string())
for mid in ["PPPrecBolsNaci", "GeneFueraMerito", "GeneProgDesp", "GeneProgRedesp", "ENFICC", "ObligEnerFirme", "CostRestUni"]:
    d = m[m["MetricId"] == mid]
    for _, r in d.iterrows():
        print("##", mid, r["Entity"], "|", r["MetricDescription"])

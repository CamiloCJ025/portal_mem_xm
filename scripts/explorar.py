import sys, pandas as pd
sys.path.insert(0, "scripts")
from xm_api import XM
x = XM()
m = x.listado("ListadoMetricas")
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 200)
print(m.columns.tolist())
ids = ["RestAliv", "RestSinAliv", "DemaReal", "DemaRealReg", "DemaRealNoReg", "DemaCome", "DemaSIN", "CompContEner", "VentContEner",
       "PrecOferDesp", "DispoDeclarada", "DispoCome", "DispoReal", "PrecPromContRegu", "PrecPromContNoRegu", "PrecEsca", "PrecEscaAct",
       "PrecEscaMarg", "PrecEscaPon", "PrecEscaSup", "PrecEscaInf", "EscDemUPMEMedio", "GeneSeguridad", "GeneIdea"]
col = [c for c in m.columns if "Id" in c or "Metric" in c][0]
print(m[m[col].isin(ids)].to_string())
r = x.listado("ListadoRecursos")
t = r[r["Type"].str.upper().str.contains("TERM", na=False)][["Code", "Name", "Type", "EnerSource"]].drop_duplicates("Code")
print(t["EnerSource"].value_counts(dropna=False).to_string())
print(t[t["Name"].str.contains("SIERRA|VALLE|EMCALI|DORADA|CANDELARIA|FLORES|TEBSA", na=False)].to_string())
print(r["Type"].value_counts(dropna=False).to_string())

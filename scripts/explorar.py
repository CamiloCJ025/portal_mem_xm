import inspect, re, sys, json
import pandas as pd
pd.set_option("display.width", 300); pd.set_option("display.max_colwidth", 160); pd.set_option("display.max_rows", 400)
try:
    import pydataxm.pydatasimem as ps
    src = inspect.getsource(ps)
    print("URLS:", sorted(set(re.findall(r"https?://[^\s'\"]+", src))))
    print("IDS:", sorted(set(re.findall(r"datasetI[dD][^\n]{0,80}", src)))[:20])
    for nombre in dir(ps):
        obj = getattr(ps, nombre)
        if inspect.isclass(obj):
            print("CLASE", nombre, [m for m in dir(obj) if not m.startswith("__")])
    cat = None
    for cand in ("CatalogSIMEM", "ReadSIMEM"):
        if hasattr(ps, cand):
            print("probando", cand)
    try:
        c = ps.CatalogSIMEM("Datasets")
        cat = c.get_data()
    except Exception as e:
        print("CatalogSIMEM falla:", e)
    if cat is not None:
        print(cat.columns.tolist())
        m = cat[cat.astype(str).apply(lambda r: r.str.contains("SICEP|futuro|convocatoria", case=False)).any(axis=1)]
        print(m.to_string())
except Exception as e:
    print("ERROR", e)

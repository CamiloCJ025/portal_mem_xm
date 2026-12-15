"""Inventario de Sinergox y SIMEM: qué se publica, con qué granularidad y hasta qué fecha."""
import json, time, logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
import pandas as pd, requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger()
OUT = Path("salida"); OUT.mkdir(exist_ok=True)
HOY = date.today()
S = requests.Session()

def post(ruta, cuerpo, t=90):
    err = None
    for i in range(3):
        try:
            r = S.post(f"https://servapibi.xm.com.co/{ruta}", json=cuerpo, timeout=t); r.raise_for_status(); return r.json()
        except Exception as e:
            err = str(e)[:200]; time.sleep(2 * (i + 1))
    return {"error": err}

def get_simem(ds, a, b, t=90):
    err = None
    for i in range(3):
        try:
            r = S.get("https://www.simem.co/backend-files/api/PublicData", params={"startDate": str(a), "endDate": str(b), "datasetId": ds}, timeout=t)
            r.raise_for_status(); return r.json()
        except Exception as e:
            err = str(e)[:200]; time.sleep(2 * (i + 1))
    return {"error": err}

# ---------------- Sinergox
lm = post("lists", {"MetricId": "ListadoMetricas", "Entity": "Sistema"})
json.dump(lm, open(OUT / "xm_listado_crudo.json", "w"), ensure_ascii=False)
filas = [e.get("Values") or {} for it in (lm.get("Items") or []) for e in (it.get("ListEntities") or [])]
met = pd.DataFrame(filas)
met.to_csv(OUT / "xm_metricas.csv", index=False)
log.info("Sinergox: %d filas de métricas; columnas %s", len(met), list(met.columns))

def sondeo_xm(row):
    mid, ent = row.get("MetricId"), row.get("Entity")
    url = str(row.get("Url") or "").lower()
    ruta = next((r for r in ("hourly", "daily", "monthly", "annual", "lists") if r in url), "daily")
    if ruta == "lists":
        return {"MetricId": mid, "Entity": ent, "ruta": ruta}
    if ruta == "monthly":
        a, b = HOY - timedelta(days=400), HOY + timedelta(days=60)
    elif ruta == "annual":
        a, b = date(HOY.year - 3, 1, 1), HOY
    else:
        a, b = HOY - timedelta(days=(30 if ent == "Sistema" else 8)), HOY
    d = post(ruta, {"MetricId": mid, "StartDate": str(a), "EndDate": str(b), "Entity": ent, "Filter": []})
    its = d.get("Items") or []
    fechas = sorted({str(i.get("Date"))[:10] for i in its if i.get("Date")})
    muestra = None
    if its:
        k = [x for x in its[-1] if x != "Date"]
        v = its[-1][k[0]] if k else None
        muestra = v[:2] if isinstance(v, list) else v
    return {"MetricId": mid, "Entity": ent, "ruta": ruta, "ultima": fechas[-1] if fechas else None,
            "primera_en_ventana": fechas[0] if fechas else None, "n_fechas": len(fechas), "error": d.get("error"),
            "muestra": json.dumps(muestra, ensure_ascii=False)[:600]}

if len(met):
    with ThreadPoolExecutor(8) as ex:
        son = list(ex.map(sondeo_xm, met.to_dict("records")))
    pd.DataFrame(son).to_csv(OUT / "xm_sondeo.csv", index=False)

# ---------------- SIMEM: catálogo
cat = None
try:
    from pydataxm.pydatasimem import CatalogSIMEM
    for tipo in ("Datasets", "Variables"):
        try:
            c = CatalogSIMEM(tipo).get_data()
            c.to_csv(OUT / f"simem_catalogo_{tipo.lower()}.csv", index=False)
            log.info("SIMEM %s: %d filas; %s", tipo, len(c), list(c.columns))
            if tipo == "Datasets": cat = c
        except Exception as e:
            log.info("CatalogSIMEM %s falló: %s", tipo, e)
except Exception as e:
    log.info("pydatasimem no disponible: %s", e)

if cat is None or not len(cat):            # respaldo: catálogo (e007fb) e inventario de variables (a5a6c4) directo de la API
    for ds, nom in (("e007fb", "datasets"), ("a5a6c4", "variables")):
        d = get_simem(ds, date(2000, 1, 1), HOY)
        recs = ((d.get("result") or {}).get("records") or []) if isinstance(d, dict) else []
        c = pd.DataFrame(recs); c.to_csv(OUT / f"simem_catalogo_{nom}.csv", index=False)
        log.info("SIMEM %s directo: %d filas; %s", ds, len(c), list(c.columns))
        if nom == "datasets": cat = c
ids = []
if cat is not None and len(cat):
    col = next((c for c in cat.columns if c.lower() in ("idconjuntodatos", "datasetid", "id", "codigo", "idconjunto", "codigoconjuntodatos")), cat.columns[0])
    ids = [str(x) for x in cat[col].dropna().unique()]
log.info("SIMEM datasets a sondear: %d", len(ids))

def sondeo_simem(ds):
    try:
        return _sondeo_simem(ds)
    except Exception as e:
        return {"dataset": ds, "error": str(e)[:300]}

def _sondeo_simem(ds):
    res = {"dataset": ds}
    for nombre, (a, b) in {"reciente": (HOY - timedelta(days=30), HOY), "futuro": (HOY + timedelta(days=1), HOY + timedelta(days=31))}.items():
        d = get_simem(ds, a, b)
        r = (d.get("result") or {}) if isinstance(d, dict) else {}
        recs = r.get("records") or []
        if not isinstance(recs, list): recs = []
        res[f"{nombre}_n"] = len(recs); res[f"{nombre}_error"] = d.get("error") if isinstance(d, dict) else None
        if nombre == "reciente":
            res["nombre"] = r.get("name") or r.get("datasetName")
            res["meta"] = json.dumps({k: v for k, v in r.items() if k != "records"}, ensure_ascii=False, default=str)[:1500]
        if recs:
            df = pd.DataFrame(recs)
            res[f"{nombre}_columnas"] = "|".join(df.columns)
            for c in df.columns:
                if "fecha" in c.lower() or "date" in c.lower():
                    try: res[f"{nombre}_max_{c}"] = str(pd.to_datetime(df[c], errors="coerce").max())[:19]
                    except Exception: pass
            res[f"{nombre}_muestra"] = json.dumps(recs[-1], ensure_ascii=False, default=str)[:800]
    return res

if ids:
    with ThreadPoolExecutor(8) as ex:
        ss = list(ex.map(sondeo_simem, ids))
    pd.DataFrame(ss).to_csv(OUT / "simem_sondeo.csv", index=False)

# pronóstico oficial de demanda del CND (a016ba): estructura de la publicación mensual
regs = []
for m in range(-4, 3):
    a = (pd.Timestamp(HOY).to_period("M") + m).start_time.date(); b = pd.Period(a, "M").end_time.date()
    d = get_simem("a016ba", a, b); r = (d.get("result") or {}) if isinstance(d, dict) else {}
    rr = r.get("records") or []
    regs += rr if isinstance(rr, list) else []
    if m == 0: json.dump({k: v for k, v in r.items() if k != "records"}, open(OUT / "a016ba_meta.json", "w"), ensure_ascii=False, default=str)
if regs:
    df = pd.DataFrame(regs); df.to_csv(OUT / "a016ba_muestra.csv.gz", index=False)
    log.info("a016ba: %d registros; columnas %s", len(df), list(df.columns))
log.info("listo")

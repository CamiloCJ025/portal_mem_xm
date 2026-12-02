"""Descarga los datos del Mercado de Energía Mayorista desde las API de XM y genera docs/data/mem.json.

Lo ejecuta cada día GitHub Actions (.github/workflows/actualizar.yml); el portal (docs/index.html) solo lee el JSON.

    python scripts/actualizar_datos.py                 # corte: último mes con transacciones publicadas
    python scripts/actualizar_datos.py --fin 2026-09-30

Indicadores con las mismas definiciones del informe mensual del MEM:
- precio de bolsa: promedio aritmético de los precios horarios (PrecBolsNaci);
- embalse: volumen útil al último día publicado; semáforo = condición del Estatuto de Riesgo (SIMEM ebc2d1);
- cobertura de la demanda: 100% − compras en bolsa de comercializadores / demanda comercial;
- HHI y CR3 de la generación por grupo empresarial (prefijo de 3 letras del código SIC).
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from xm_api import SIMEM, XM

log = logging.getLogger("portal")
RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "docs" / "data"
GWH = 1e-6          # kWh -> GWh
MILMILL = 1e-9      # COP -> miles de millones

# ---------------------------------------------------------------------- configuración
PROPIO, NOMBRE_PROPIO = "GEC", "GECELCA"
ANIOS_HISTORIA, MESES_FORWARD, TOP_N = 5, 18, 10
NOMBRES_CORTOS = {
    "EPM": "EPM", "END": "Enel Colombia", "ISG": "ISAGEN", "CHV": "AES Colombia", "GEC": "GECELCA", "EPS": "Celsia",
    "CSI": "Air-e (intervenida)", "CMM": "Air-e", "EMI": "EMCALI", "SOC": "C. E. Sochagota", "TRM": "Termotasajero",
    "TER": "Termotasajero II", "BTG": "BTG Pactual", "HIM": "GENSA", "TBS": "TEBSA", "TCI": "Termocandelaria",
    "TMF": "Termoflores", "EMU": "Urrá", "GAS": "Generarco", "NTC": "Nitro Energy", "ENB": "Utility Digital",
    "CTC": "Termocartagena", "HDP": "Hidroeléctrica Alto Porce", "SPR": "Esprod Energy", "NMR": "Enermas", "ESS": "ESSA",
}
TECNOLOGIAS = {"HIDRAULICA": "Hidráulica", "TERMICA": "Térmica", "SOLAR": "Solar", "EOLICA": "Eólica", "COGENERADOR": "Cogeneración"}
COMBUSTIBLES = {"GAS": "Gas", "CARBON": "Carbón", "ACPM": "Líquidos", "COMBUSTOLEO": "Líquidos", "JET-A1": "Líquidos",
                "GLP": "Gas", "BAGAZO": "Biomasa", "BIOMASA": "Biomasa", "BIOGAS": "Biomasa"}
FUENTES_ORDEN = ["Hidráulica", "Carbón", "Gas", "Líquidos", "Biomasa", "Solar", "Eólica", "Cogeneración"]
# Embalse -> central que lo usa; el agente sale de ListadoRecursos (validado por Regulación, 2026-09-30)
EMBALSE_CENTRAL = {
    "AGREGADO BOGOTA": "PAGUA", "CHUZA": "PAGUA", "MUNA": "PAGUA", "BETANIA": "BETANIA", "EL QUIMBO": "EL QUIMBO",
    "GUAVIO": "GUAVIO", "ALTOANCHICAYA": "ALBAN", "CALIMA1": "CALIMA", "SALVAJINA": "SALVAJINA", "PRADO": "PRADO",
    "ESMERALDA": "CHIVOR", "AMANI": "MIEL I", "PUNCHINA": "SAN CARLOS", "SAN LORENZO": "JAGUAS", "TOPOCORO": "SOGAMOSO",
    "ITUANGO": "ITUANGO", "MIRAFLORES": "GUATRON", "TRONERAS": "GUATRON", "PENOL": "GUATAPE", "PLAYAS": "PLAYAS",
    "PORCE II": "PORCE II", "PORCE III": "PORCE III", "RIOGRANDE2": "LA TASAJERA", "URRA1": "URRA",
}
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MESES_L = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


# ---------------------------------------------------------------------- formatos
def fnum(x, dec=0):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n.d."
    return f"{round(float(x), dec) + 0.0:,.{dec}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def fvar(x, dec=1, unidad="%"):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return ("+" if round(x, dec) > 0 else "−" if round(x, dec) < 0 else "") + fnum(abs(x), dec) + (" p.p." if unidad == "pp" else unidad)


def mes_c(p):
    p = pd.Period(p, "M")
    return f"{MESES[p.month - 1]}-{str(p.year)[2:]}"


def mes_l(p):
    p = pd.Period(p, "M")
    return f"{MESES_L[p.month - 1]} de {p.year}"


def fecha(d):
    d = pd.Timestamp(d)
    return f"{d.day} de {MESES_L[d.month - 1]} de {d.year}"


def var_pct(a, b):
    return float("nan") if b in (0, None) or pd.isna(b) or pd.isna(a) else (a / b - 1) * 100


def r(x, dec=2):
    """Número JSON (None si no hay dato)."""
    if x is None or (isinstance(x, (float, np.floating)) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), dec)


def serie(s: pd.Series, idx, dec=2):
    return [r(s.get(i, np.nan), dec) for i in idx]


def mensual(df: pd.DataFrame, col="valor", how="sum", escala=1.0) -> pd.Series:
    if df.empty:
        return pd.Series(dtype=float)
    return df.assign(mes=df["Date"].dt.to_period("M")).groupby("mes")[col].agg(how) * escala


# ---------------------------------------------------------------------- agentes
def _norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def nombre_corto(n):
    n = re.sub(r"\b(S\.?\s?A\.?\s?S?\.?|E\.?\s?S\.?\s?P\.?|S\.?C\.?A\.?|LTDA\.?|& CIA\.?|CIA\.?)\b", "", str(n), flags=re.I)
    pal = re.sub(r"\s+", " ", re.sub(r"[.,]+", " ", n)).strip().title().split(" ")
    out = ""
    for p in pal:
        if len(out) + len(p) + 1 > 24:
            break
        out = f"{out} {p}".strip()
    return re.sub(r"(\s+(De|Del|La|Las|Los|Y|E|-))+$", "", out) or pal[0][:24]


def nombres_agentes(ag: pd.DataFrame) -> tuple[dict, dict]:
    """(código SIC -> nombre por negocio, prefijo -> nombre del grupo)."""
    a = ag.drop_duplicates("Code").copy()
    a["Code"] = a["Code"].str.upper()
    a["g"] = a["Code"].str[:3]
    a["prio"] = (~a["Activity"].str.upper().str.startswith("GENERA")).astype(int)
    grupos = a.sort_values(["g", "prio"]).drop_duplicates("g").set_index("g")["Name"].map(nombre_corto).to_dict()
    grupos.update(NOMBRES_CORTOS)
    neg = {"GENERA": "Gen", "COMERCIALIZ": "Com", "DISTRIB": "Dist", "TRANSMI": "Trans"}
    varios = a.groupby("g")["Code"].nunique()
    out = {}
    for x in a.itertuples():
        n = grupos.get(x.g, x.Code)
        if varios[x.g] > 1:
            n += " " + next((v for k, v in neg.items() if str(x.Activity).upper().startswith(k)), str(x.Activity).title()[:5])
        out[x.Code] = n
    rep = pd.Series(out).duplicated(keep=False)
    for c in rep[rep].index:
        out[c] = f"{out[c]} ({c})"
    return out, grupos


def ranking(df: pd.DataFrame, nombres: dict, n=TOP_N) -> list[dict]:
    """Top N por código SIC; el agente propio siempre aparece."""
    if df.empty:
        return []
    t = df.groupby("codigo")["gwh"].sum().sort_values(ascending=False)
    t = t[t > 0]
    total = t.sum()
    sel = list(t.index[:n]) + [c for c in t.index[n:] if c.startswith(PROPIO)][:3]
    return [{"agente": nombres.get(c, c), "codigo": c, "gwh": r(t[c], 1), "part": r(t[c] / total * 100, 1),
             "propio": c.startswith(PROPIO), "puesto": int(list(t.index).index(c)) + 1} for c in sel]


# ---------------------------------------------------------------------- proceso
def construir(xm: XM, sm: SIMEM, fin: date | None) -> dict:
    hoy = date.today()
    corte_d = xm.ultima_fecha("PrecBolsNaci") or hoy - timedelta(days=1)
    if fin is None:
        corte_tx = xm.ultima_fecha("CompBolsNaciEner") or hoy - timedelta(days=40)
        fin = corte_tx if pd.Timestamp(corte_tx).is_month_end else (pd.Timestamp(corte_tx).replace(day=1) - timedelta(days=1)).date()
    corte_tx = fin
    mf = pd.Period(fin, "M")
    meses = pd.period_range(mf - 11, mf, freq="M")                  # 12 meses del informe
    meses24 = pd.period_range(mf - 23, mf, freq="M")
    ini, ext = meses[0].start_time.date(), meses24[0].start_time.date()
    hist = date(fin.year - ANIOS_HISTORIA, 1, 1)
    log.info("Periodo %s a %s · corte diario %s", ini, fin, corte_d)

    # ---------------- descargas
    log.info("Sistema…")
    pb = xm.horaria("PrecBolsNaci", "Sistema", hist, corte_d, "mean")
    esc = xm.diaria("PrecEsca", "Sistema", ext, corte_d)
    vol = xm.diaria("PorcVoluUtilDiar", "Sistema", hist, corte_d)
    vgwh = xm.diaria("VoluUtilDiarEner", "Sistema", ext, corte_d)
    apo = xm.diaria("AporEner", "Sistema", ext, corte_d)
    med = xm.diaria("AporEnerMediHist", "Sistema", ext, corte_d)
    dem = xm.diaria("DemaSIN", "Sistema", ext, corte_d)
    gen = xm.horaria("Gene", "Sistema", ext, corte_d)
    dcom = xm.horaria("DemaCome", "Sistema", ext, fin)
    cbs = xm.horaria("CompBolsNaciEner", "Sistema", ext, fin)
    vcs = xm.horaria("VentContEner", "Sistema", ext, fin)
    cbc = xm.horaria("CompBolsaNacMoneda", "Sistema", ini, fin)
    reg = xm.horaria("PrecPromContRegu", "Sistema", ext, fin, "mean")
    noreg = xm.horaria("PrecPromContNoRegu", "Sistema", ext, fin, "mean")
    cargos = {k: xm.horaria(m, "Sistema", ext, fin) for k, m in
              (("rest", "RestAliv"), ("desv", "DesvMoneda"), ("agc", "RespComerAGC"))}
    upme = {e: xm.mensual(f"EscDemUPME{e}", "Sistema", ext, (mf + MESES_FORWARD).end_time.date()) for e in ("Bajo", "Medio", "Alto")}

    log.info("Listados, agentes y recursos…")
    agentes, recursos = xm.listado("ListadoAgentes"), xm.listado("ListadoRecursos")
    nombres, grupos = nombres_agentes(agentes)
    actividad = agentes.drop_duplicates("Code").assign(Code=lambda d: d["Code"].str.upper()).set_index("Code")["Activity"].str.upper()
    rec = recursos.drop_duplicates("Code")[["Code", "Name", "Type", "CompanyCode", "EnerSource", "State"]].copy()
    rec["tec"] = rec["Type"].str.upper().map(TECNOLOGIAS).fillna("Cogeneración")
    rec["comb"] = rec["EnerSource"].str.upper().map(COMBUSTIBLES).fillna("Otro")
    rec["fuente"] = np.where(rec["tec"] != "Térmica", rec["tec"],
                             np.where(rec["comb"].isin(["Carbón", "Gas", "Líquidos", "Biomasa"]), rec["comb"], "Líquidos"))
    rec["CompanyCode"] = rec["CompanyCode"].fillna("").str.upper()

    tx = {}
    for k, m in (("cb", "CompBolsNaciEner"), ("vb", "VentBolsNaciEner"), ("vc", "VentContEner"), ("cc", "CompContEner")):
        t = xm.horaria(m, "Agente", ini, fin)
        tx[k] = t.assign(codigo=t["codigo"].astype(str).str.upper(), gwh=t["valor"] * GWH)
    log.info("Generación por recurso…")
    gr = xm.horaria("Gene", "Recurso", ini, fin).merge(rec, left_on="codigo", right_on="Code", how="left")
    gr = gr.assign(gwh=gr["valor"] * GWH, agente=gr["CompanyCode"].fillna(""), fuente=gr["fuente"].fillna("Cogeneración"))
    gi = xm.horaria("GeneIdea", "Recurso", ini, fin).merge(rec[["Code", "CompanyCode"]], left_on="codigo", right_on="Code", how="left")
    gi = gi.assign(gwh=gi["valor"] * GWH, agente=gi["CompanyCode"].fillna(""))
    emb_ag = pd.merge(xm.diaria("VoluUtilDiarEner", "Embalse", corte_d - timedelta(days=6), corte_d).rename(columns={"valor": "vol"}),
                      xm.diaria("CapaUtilDiarEner", "Embalse", corte_d - timedelta(days=6), corte_d).rename(columns={"valor": "cap"}),
                      on=["Date", "codigo"])

    log.info("SIMEM…")
    fw = sm.dataset("178428", ini, (mf + MESES_FORWARD + 1).end_time.date(), paso=24)
    est = sm.dataset("ebc2d1", corte_d - timedelta(days=60), corte_d)

    # ---------------- series mensuales
    idx12, idx24 = list(meses), list(meses24)
    aa = lambda s: [r(s.get(p - 12, np.nan)) for p in idx12]
    P = mensual(pb, how="mean")
    ESC = mensual(esc, how="mean")
    REG, NOREG = mensual(reg, how="mean"), mensual(noreg, how="mean")
    DEM, GEN = mensual(dem, escala=GWH), mensual(gen, escala=GWH)
    DCOM, CBS, VCS = mensual(dcom, escala=GWH), mensual(cbs, escala=GWH), mensual(vcs, escala=GWH)
    CBC = mensual(cbc, escala=MILMILL)
    APO, MED = mensual(apo, escala=GWH), mensual(med, escala=GWH)
    CAR = {k: mensual(v, escala=MILMILL) for k, v in cargos.items()}
    cb_com = tx["cb"][tx["cb"]["codigo"].map(actividad).fillna("").str.startswith("COMERCIALIZ")]
    EXP = mensual(cb_com, "gwh") / DCOM * 100
    COB = 100 - EXP

    def vm(s, p=mf):        # valor del mes y variaciones m/m, a/a
        return s.get(p, np.nan), var_pct(s.get(p, np.nan), s.get(p - 1, np.nan)), var_pct(s.get(p, np.nan), s.get(p - 12, np.nan))

    def v12(s):             # total 12 meses y variación contra los 12 anteriores
        a, b = s.reindex(idx12).sum(min_count=1), s.reindex([p - 12 for p in idx12]).sum(min_count=1)
        return a, var_pct(a, b)

    # ---------------- precio
    p_mes, p_mm, p_aa = vm(P)
    p12 = pb[(pb["Date"] >= pd.Timestamp(ini)) & (pb["Date"] <= pd.Timestamp(fin))]["valor"].mean()
    p12_ant = pb[(pb["Date"] >= pd.Timestamp(ext)) & (pb["Date"] < pd.Timestamp(ini))]["valor"].mean()
    pm = pb[pb["Date"].dt.to_period("M") == mf]
    max_h = pm["max_h"].max() if len(pm) else np.nan
    ratio = p_mes / ESC.get(mf, np.nan) * 100

    d13 = pd.Timestamp(corte_d) - pd.DateOffset(months=13)
    pdia = pb[pb["Date"] > d13].merge(esc[["Date", "valor"]].rename(columns={"valor": "esc"}), on="Date", how="left")

    # ---------------- embalses y estatuto
    vol = vol.assign(pct=vol["valor"] * 100)
    e_ult = vol.iloc[-1] if len(vol) else None
    e_pct, e_fecha = (float(e_ult["pct"]), e_ult["Date"]) if e_ult is not None else (np.nan, pd.Timestamp(corte_d))
    vs = vol.set_index("Date")["pct"]
    e_aa = vs.get(e_fecha - pd.DateOffset(years=1), np.nan)
    edia = vol[vol["Date"] > d13]
    edia_aa = [r(vs.get(d - pd.DateOffset(years=1), np.nan)) for d in edia["Date"]]
    condicion = None
    if not est.empty and "ResultadoEvaluacionEstatuto" in est:
        e2 = est.assign(F=pd.to_datetime(est["Fecha"]), FP=pd.to_datetime(est["FechaPublicacion"])).sort_values(["F", "FP"])
        condicion = str(e2.iloc[-1]["ResultadoEvaluacionEstatuto"])
    sem = {"NORMAL": "verde", "VIGILANCIA": "ambar"}.get((condicion or "").upper(), "rojo" if condicion else "gris")

    ea = emb_ag[emb_ag["Date"] == emb_ag["Date"].max()].copy() if len(emb_ag) else emb_ag
    if len(ea):
        rh = rec[rec["Type"].str.upper().eq("HIDRAULICA")].assign(n=lambda d: d["Name"].map(_norm), o=lambda d: d["State"].str.upper().ne("OPERACION"))
        central_ag = rh.sort_values("o").drop_duplicates("n").set_index("n")["CompanyCode"].to_dict()
        ea["agente"] = ea["codigo"].str.strip().str.upper().map(EMBALSE_CENTRAL).map(lambda c: central_ag.get(_norm(c), "") if isinstance(c, str) else "")
        ea = ea[ea["agente"] != ""].groupby("agente")[["vol", "cap"]].sum()
        emb_rank = [{"agente": nombres.get(a, a), "pct": r(x.vol / x.cap * 100, 1), "propio": a.startswith(PROPIO)}
                    for a, x in ea.sort_values("cap", ascending=False).iterrows() if x.cap > 0]
        emb_rank.sort(key=lambda d: -(d["pct"] or 0))
    else:
        emb_rank = []

    # estacionalidad (mes calendario)
    y0 = mf.year
    def estac(df, col, how):
        d = df.assign(y=df["Date"].dt.year, m=df["Date"].dt.month)
        t = (d.groupby(["y", "m"])[col].mean() if how == "mean" else d.sort_values("Date").groupby(["y", "m"])[col].last()).unstack(0)
        h = t[[c for c in t.columns if y0 - ANIOS_HISTORIA <= c < y0]]
        return {"x": MESES, "actual": serie(t.get(y0, pd.Series(dtype=float)), range(1, 13), 1),
                "prom": serie(h.mean(axis=1), range(1, 13), 1), "min": serie(h.min(axis=1), range(1, 13), 1),
                "max": serie(h.max(axis=1), range(1, 13), 1)}
    est_p, est_e = estac(pb, "valor", "mean"), estac(vol, "pct", "last")
    hist_p = est_p["prom"][mf.month - 1]
    hist_e = est_e["prom"][mf.month - 1]

    # ---------------- aportes
    a_mes = APO.get(mf, np.nan) / MED.get(mf, np.nan) * 100
    a12 = APO.reindex(idx12).sum() / MED.reindex(idx12).sum() * 100
    deficit = int(((APO.reindex(idx12) / MED.reindex(idx12)) < 0.9).sum())

    # ---------------- generación
    g12 = gr[gr["Date"].dt.to_period("M").isin(meses)]
    gf = g12.assign(mes=g12["Date"].dt.to_period("M")).groupby(["mes", "fuente"])["gwh"].sum().unstack(fill_value=0)
    fuentes = [f for f in FUENTES_ORDEN if f in gf.columns]
    part = (gf.sum() / gf.sum().sum() * 100)
    termica = sum(part.get(f, 0) for f in ("Carbón", "Gas", "Líquidos", "Biomasa"))
    fncer = part.get("Solar", 0) + part.get("Eólica", 0)
    g_tot, g_var = v12(GEN)
    rk_gen = ranking(g12.assign(codigo=g12["agente"]).query("codigo != ''"), nombres)
    gg = g12[g12["agente"] != ""].assign(g=lambda d: d["agente"].str[:3]).groupby("g")["gwh"].sum()
    sh = gg / gg.sum() * 100
    hhi, cr3 = float((sh ** 2).sum()), float(sh.sort_values(ascending=False).head(3).sum())
    propio_part = float(sh.get(PROPIO, 0))

    # ---------------- transacciones
    d_tot, d_var = v12(DEM)
    cb_tot, cb_var = v12(CBS)
    vc_tot, _ = v12(VCS)
    cob12 = 100 - cb_com["gwh"].sum() / DCOM.reindex(idx12).sum() * 100
    cbm, _, cb_aa = vm(CBS)
    rk_cb, rk_vb, rk_vc = (ranking(tx[k], nombres) for k in ("cb", "vb", "vc"))

    # ---------------- agente propio
    gprop = g12[g12["agente"].str.startswith(PROPIO)]
    gpf = gprop.assign(mes=gprop["Date"].dt.to_period("M")).groupby(["mes", "fuente"])["gwh"].sum().unstack(fill_value=0)
    vc_p = tx["vc"][tx["vc"]["codigo"].str.startswith(PROPIO)].pipe(lambda d: mensual(d, "gwh"))
    cc_p = tx["cc"][tx["cc"]["codigo"].str.startswith(PROPIO)].pipe(lambda d: mensual(d, "gwh"))
    vb_p = tx["vb"][tx["vb"]["codigo"].str.startswith(PROPIO)].pipe(lambda d: mensual(d, "gwh"))
    cb_p = tx["cb"][tx["cb"]["codigo"].str.startswith(PROPIO)].pipe(lambda d: mensual(d, "gwh"))
    gi_p = gi[gi["agente"].str.startswith(PROPIO)].pipe(lambda d: mensual(d, "gwh"))
    neto = vb_p.reindex(idx12).fillna(0) - cb_p.reindex(idx12).fillna(0)
    balance = vc_p.reindex(idx12).sum() / (gi_p.reindex(idx12).sum() + cc_p.reindex(idx12).sum()) * 100

    # ---------------- contratos futuros (SIMEM 178428)
    fwd = {"x": [], "ppp": [], "p5": [], "p95": [], "publicacion": None}
    if not fw.empty and {"FechaPublicacion", "FechaProyectada"} <= set(fw.columns):
        f = fw[fw.get("CodigoDuracion", "P1M") == "P1M"].copy()
        f["FP"], f["FE"] = pd.to_datetime(f["FechaPublicacion"]), pd.to_datetime(f["FechaProyectada"])
        f = f[f["FP"] == f["FP"].max()].drop_duplicates("FE").sort_values("FE")
        f = f[f["FE"].dt.to_period("M") > mf]
        fwd = {"x": [mes_c(p) for p in f["FE"].dt.to_period("M")], "ppp": [r(v) for v in pd.to_numeric(f["PPP"])],
               "p5": [r(v) for v in pd.to_numeric(f["Percentil5"])], "p95": [r(v) for v in pd.to_numeric(f["Percentil95"])],
               "publicacion": fecha(f["FP"].max()) if len(f) else None}
    fwd12 = float(np.nanmean([v for v in fwd["ppp"][:12] if v is not None])) if fwd["ppp"] else np.nan

    # ---------------- UPME
    U = {e: (u.set_index(u["Date"].dt.to_period("M"))["valor"] * GWH) if len(u) else pd.Series(dtype=float) for e, u in upme.items()}
    idx_u = pd.period_range(mf - 11, mf + MESES_FORWARD, freq="M")
    u_med = U["Medio"].get(mf, np.nan)
    dev_upme = var_pct(DEM.get(mf, np.nan), u_med)

    # ---------------- titulares (mismo tono que el informe)
    def signo(v, dec=1, u="%"):
        return fvar(v, dec, u) or "sin comparativo"
    mtxt = mes_c(mf)
    rest_mes = CAR["rest"].get(mf, np.nan)
    rest_unit = rest_mes * 1000 / DCOM.get(mf, np.nan)
    tit = {
        "tablero": f"Bolsa en {fnum(p_mes)} $/kWh ({fnum(ratio)}% del precio de escasez), embalses en {fnum(e_pct, 1)}% y "
                   f"demanda {signo(vm(DEM)[2])} frente al año anterior en {mtxt}",
        "precio": f"El precio de bolsa promedió {fnum(p_mes, 1)} $/kWh en {mtxt}, {signo(p_aa)} frente al mismo mes de "
                  f"{mf.year - 1}; el máximo horario llegó a {fnum(max_h)} $/kWh",
        "estacionalidad": (f"En {mtxt} el precio estuvo {fnum(abs(var_pct(p_mes, hist_p)))}% "
                           f"{'por encima' if p_mes >= (hist_p or 0) else 'por debajo'} del promedio histórico del mes"
                           if hist_p else "Sin historia suficiente para comparar el mes"),
        "contratos_mercado": (f"Contratos regulados a {fnum(REG.get(mf, np.nan), 1)} $/kWh en {mtxt}, "
                              f"{fnum(abs(p_mes - REG.get(mf, np.nan)))} $/kWh {'por debajo' if p_mes >= REG.get(mf, np.nan) else 'por encima'} de bolsa"
                              + (f"; el mercado a futuro negocia {fnum(fwd12)} $/kWh para los próximos 12 meses" if not math.isnan(fwd12) else "")),
        "demanda": f"La demanda del SIN sumó {fnum(DEM.get(mf, np.nan))} GWh en {mtxt}, {signo(vm(DEM)[2])} frente al año anterior",
        "restricciones": f"Restricciones por ${fnum(rest_mes, 1)} mil millones en {mtxt}, {fnum(rest_unit, 1)} $/kWh de demanda comercial",
        "embalses": f"Embalses en {fnum(e_pct, 1)}% al {fecha(e_fecha)}, {signo(e_pct - e_aa, 1, 'pp')} frente a un año atrás"
                    + (f". Condición del Estatuto: {condicion}" if condicion else ""),
        "aportes": f"Aportes al {fnum(a_mes)}% de la media histórica en {mtxt}; {deficit} de los últimos 12 meses estuvieron por debajo del 90%",
        "generacion": f"El SIN generó {fnum(g_tot / 1000, 1)} TWh en 12 meses, {signo(g_var)} anual: térmica {fnum(termica)}%, "
                      f"solar y eólica {fnum(fncer, 1)}%",
        "generadores": f"Los 3 mayores grupos concentran {fnum(cr3)}% de la generación (HHI {fnum(hhi)}); {NOMBRE_PROPIO} aporta "
                       f"{fnum(propio_part, 1)}%",
        "bolsa": f"Compras en bolsa por {fnum(cbm)} GWh (${fnum(CBC.get(mf, np.nan))} mil millones) en {mtxt}, {signo(cb_aa)} anual",
        "contratos": f"La demanda comercial quedó cubierta en {fnum(COB.get(mf, np.nan), 1)}% con contratos en {mtxt}",
        "propio": f"{NOMBRE_PROPIO} generó {fnum(gprop['gwh'].sum())} GWh en 12 meses ({fnum(propio_part, 1)}% del SIN) y su neto en "
                  f"bolsa fue de {fvar(neto.sum(), 0, '')} GWh",
    }

    kpis = [
        {"seccion": "mercado", "rotulo": f"Precio de bolsa {mtxt}", "valor": fnum(p_mes), "unidad": "$/kWh",
         "variacion": f"{signo(p_mm)} frente al mes anterior", "nota": f"{signo(p_aa)} frente a {mes_c(mf - 12)}"},
        {"seccion": "mercado", "rotulo": "Precio promedio de 12 meses", "valor": fnum(p12), "unidad": "$/kWh",
         "variacion": f"{signo(var_pct(p12, p12_ant))} frente al año anterior", "nota": f"Máximo horario de {mtxt}: {fnum(max_h)} $/kWh"},
        {"seccion": "hidrologia", "rotulo": f"Embalses del SIN al {pd.Timestamp(e_fecha).day} de {MESES_L[pd.Timestamp(e_fecha).month - 1]}",
         "valor": fnum(e_pct, 1), "unidad": "%", "variacion": f"{signo(e_pct - e_aa, 1, 'pp')} frente a un año atrás",
         "nota": f"Estatuto de riesgo: {condicion}" if condicion else "Estatuto de riesgo: sin dato", "semaforo": sem},
        {"seccion": "hidrologia", "rotulo": f"Aportes hídricos {mtxt}", "valor": fnum(a_mes), "unidad": "% de la media",
         "variacion": f"12 meses: {fnum(a12, 1)}% de la media", "nota": f"{deficit} meses por debajo del 90%"},
        {"seccion": "generacion", "rotulo": "Generación del SIN, 12 meses", "valor": fnum(g_tot / 1000, 1), "unidad": "TWh",
         "variacion": f"{signo(g_var)} frente al año anterior", "nota": f"Térmica {fnum(termica)}%, solar y eólica {fnum(fncer, 1)}%"},
        {"seccion": "generacion", "rotulo": "Demanda del SIN, 12 meses", "valor": fnum(d_tot / 1000, 1), "unidad": "TWh",
         "variacion": f"{signo(d_var)} frente al año anterior", "nota": f"{mtxt}: {signo(vm(DEM)[2])} anual"},
        {"seccion": "transacciones", "rotulo": "Compras en bolsa, 12 meses", "valor": fnum(cb_tot / 1000, 1), "unidad": "TWh",
         "variacion": f"{signo(cb_var)} frente al año anterior", "nota": f"{mtxt}: {signo(cb_aa)} anual"},
        {"seccion": "transacciones", "rotulo": "Demanda cubierta con contratos", "valor": fnum(cob12, 1), "unidad": "%",
         "variacion": f"Ventas en contratos: {fnum(vc_tot / 1000, 1)} TWh", "nota": "100% − compras en bolsa de comercializadores / demanda comercial"},
    ]

    X12 = [mes_c(p) for p in idx12]
    return {
        "meta": {"generado": datetime.now(timezone(timedelta(hours=-5))).strftime("%Y-%m-%d %H:%M"),
                 "corte_diario": fecha(corte_d), "corte_tx": fecha(corte_tx), "mes": mtxt, "mes_largo": mes_l(mf),
                 "periodo": f"{mes_l(meses[0])} a {mes_l(mf)}", "propio": NOMBRE_PROPIO, "anios_historia": ANIOS_HISTORIA},
        "titulares": tit,
        "kpis": kpis,
        "precio": {
            "diario": {"x": [d.strftime("%Y-%m-%d") for d in pdia["Date"]], "bolsa": [r(v, 1) for v in pdia["valor"]],
                       "max_h": [r(v, 1) for v in pdia["max_h"]], "escasez": [r(v, 1) for v in pdia["esc"]]},
            "mensual": {"x": X12, "actual": serie(P, idx12, 1), "anterior": aa(P)},
            "kpis": [
                {"rotulo": f"Precio de bolsa {mtxt}", "valor": fnum(p_mes, 1), "unidad": "$/kWh", "variacion": f"{signo(p_aa)} anual"},
                {"rotulo": f"Máximo horario de {mtxt}", "valor": fnum(max_h), "unidad": "$/kWh", "variacion": f"{signo(p_mm)} el promedio frente al mes anterior"},
                {"rotulo": "Bolsa frente a escasez", "valor": fnum(ratio), "unidad": "%", "variacion": f"Escasez: {fnum(ESC.get(mf, np.nan), 1)} $/kWh"},
            ],
        },
        "estacionalidad": {"precio": est_p, "embalse": est_e, "anio": y0},
        "contratos_mercado": {"x": X12, "bolsa": serie(P, idx12, 1), "regulado": serie(REG, idx12, 1), "no_regulado": serie(NOREG, idx12, 1),
                              "forward": fwd},
        "demanda": {"x": X12, "actual": serie(DEM, idx12, 0), "anterior": aa(DEM),
                    "var": [r(var_pct(DEM.get(p, np.nan), DEM.get(p - 12, np.nan)), 1) for p in idx12],
                    "upme": {"x": [mes_c(p) for p in idx_u], "real": serie(DEM, idx_u, 0), "bajo": serie(U["Bajo"], idx_u, 0),
                             "medio": serie(U["Medio"], idx_u, 0), "alto": serie(U["Alto"], idx_u, 0)},
                    "dev_upme": r(dev_upme, 1)},
        "restricciones": {"x": X12, "rest": serie(CAR["rest"], idx12, 1), "desv": serie(CAR["desv"], idx12, 1), "agc": serie(CAR["agc"], idx12, 1),
                          "unitario": [r(CAR["rest"].get(p, np.nan) * 1000 / DCOM.get(p, np.nan), 2) for p in idx12]},
        "embalses": {"x": [d.strftime("%Y-%m-%d") for d in edia["Date"]], "actual": [r(v, 1) for v in edia["pct"]], "anterior": edia_aa,
                     "agentes": emb_rank, "condicion": condicion, "semaforo": sem},
        "aportes": {"x": X12, "aportes": serie(APO, idx12, 0), "media": serie(MED, idx12, 0),
                    "pct": [r(APO.get(p, np.nan) / MED.get(p, np.nan) * 100, 0) for p in idx12]},
        "generacion": {"x": X12, "fuentes": {f: serie(gf[f], idx12, 0) for f in fuentes},
                       "participacion": {f: r(part.get(f, 0), 1) for f in fuentes}},
        "generadores": {"ranking": rk_gen, "hhi": r(hhi, 0), "cr3": r(cr3, 1), "propio": r(propio_part, 1)},
        "bolsa": {"x": X12, "gwh": serie(CBS, idx12, 0), "cop": serie(CBC, idx12, 1), "compradores": rk_cb, "vendedores": rk_vb},
        "contratos": {"x": X12, "ventas": serie(VCS, idx12, 0), "demanda": serie(DCOM, idx12, 0), "cobertura": serie(COB, idx12, 1),
                      "vendedores": rk_vc},
        "propio": {"x": X12, "fuentes": {f: serie(gpf[f], idx12, 0) for f in FUENTES_ORDEN if f in gpf.columns},
                   "ventas_contratos": serie(vc_p, idx12, 0), "gen_ideal": serie(gi_p, idx12, 0), "compras_contratos": serie(cc_p, idx12, 0),
                   "neto_bolsa": [r(v, 0) for v in neto], "balance": r(balance, 0), "generacion": r(gprop["gwh"].sum(), 0),
                   "participacion": r(propio_part, 1)},
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fin", type=date.fromisoformat, help="último día del periodo (por defecto, último mes completo publicado)")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    datos = construir(XM(), SIMEM(), a.fin)
    SALIDA.mkdir(parents=True, exist_ok=True)
    (SALIDA / "mem.json").write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log.info("docs/data/mem.json · %s", datos["meta"]["generado"])


if __name__ == "__main__":
    main()

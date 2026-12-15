"""Bloques del portal que se arman a partir de series ya descargadas: comparativos del último día, compras y ventas en
bolsa por agente, operación reciente publicada en SIMEM y pronóstico mensual del CND.

Cada función recibe datos ya leídos de XM y devuelve un diccionario listo para el JSON; no descarga nada.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

GWH = 1e-6


def _r(x, dec=2):
    if x is None or (isinstance(x, (float, np.floating)) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), dec)


def _punto(s: pd.Series, f: pd.Timestamp, dec: int):
    v = s.get(f, np.nan)
    return {"f": f.strftime("%Y-%m-%d"), "v": _r(v, dec)}


# ---------------------------------------------------------------------- comparativos del último día
def comparar(s: pd.Series, dec: int = 1) -> dict | None:
    """Último día publicado de una serie diaria y sus referencias.

    Por fecha: día anterior, mismo día del mes anterior y del año anterior. Por día de la semana: 7, 28 y 364 días
    antes (mismo día de la semana). Una referencia sin dato publicado queda en None; no se estima.
    """
    s = s.dropna()
    if s.empty:
        return None
    s = s.copy()
    s.index = pd.to_datetime(s.index).normalize()
    s = s.groupby(level=0).last().sort_index()
    d = s.index.max()
    return {
        "d": _punto(s, d, dec),
        "fecha": {"d1": _punto(s, d - pd.Timedelta(days=1), dec), "m1": _punto(s, d - pd.DateOffset(months=1), dec),
                  "a1": _punto(s, d - pd.DateOffset(years=1), dec)},
        "semana": {"d1": _punto(s, d - pd.Timedelta(days=7), dec), "m1": _punto(s, d - pd.Timedelta(days=28), dec),
                   "a1": _punto(s, d - pd.Timedelta(days=364), dec)},
    }


def bloque_comparativo(filas: list[tuple]) -> list[dict]:
    """filas: (clave, nombre, unidad, tipo de variación 'pct' o 'pp', decimales, fuente, serie diaria)."""
    out = []
    for k, nombre, unidad, tipo, dec, fuente, serie in filas:
        c = comparar(serie, dec)
        if c:
            out.append({"k": k, "n": nombre, "u": unidad, "tipo": tipo, "dec": dec, "fuente": fuente, **c})
    return out


# ---------------------------------------------------------------------- compras y ventas en bolsa por agente
def bolsa_agentes(cb: pd.DataFrame, vb: pd.DataFrame, nombres: dict, grupos: dict, actividad: pd.Series, dias: int = 14) -> dict:
    """Compras y ventas en bolsa por agente (GWh) en los últimos `dias` días publicados.

    Solo cuentan los días que XM publicó para todo el sistema en ambas métricas; un agente sin registro ese día vale 0.
    """
    if cb.empty and vb.empty:
        return {}
    pub = sorted(set(cb["Date"]) & set(vb["Date"])) if len(cb) and len(vb) else sorted(set(cb["Date"]) | set(vb["Date"]))
    fechas = pub[-dias:]
    if not fechas:
        return {}
    tab = {}
    for k, df in (("cb", cb), ("vb", vb)):
        d = df[df["Date"].isin(fechas)].assign(codigo=lambda x: x["codigo"].astype(str).str.upper())
        tab[k] = d.groupby(["codigo", "Date"])["valor"].sum().unstack().reindex(columns=fechas).fillna(0) * GWH
    codigos = sorted(set(tab["cb"].index) | set(tab["vb"].index))
    act = {"GENERA": "Generación", "COMERCIALIZ": "Comercialización", "DISTRIB": "Distribución", "TRANSMI": "Transmisión"}
    agentes = []
    for c in codigos:
        fila = {"c": c, "n": nombres.get(c, c), "g": grupos.get(c[:3], c[:3]),
                "a": next((v for p, v in act.items() if str(actividad.get(c, "")).startswith(p)), "Otra")}
        for k in ("cb", "vb"):
            v = tab[k].loc[c].tolist() if c in tab[k].index else [0.0] * len(fechas)
            fila[k] = [_r(x, 3) for x in v]
        if any(fila["cb"]) or any(fila["vb"]):
            agentes.append(fila)
    return {"x": [pd.Timestamp(f).strftime("%Y-%m-%d") for f in fechas], "agentes": agentes}


# ---------------------------------------------------------------------- operación reciente en SIMEM
def _num(df, c):
    return pd.to_numeric(df[c], errors="coerce") if c in df else pd.Series(np.nan, index=df.index)


def intercambios(expo: pd.DataFrame, impo: pd.DataFrame, dias) -> dict:
    """Exportaciones e importaciones diarias con Ecuador (GWh), real estimada; SIMEM 7f16cb y b9f2ec."""
    def serie(df, col):
        if df.empty or "Fecha" not in df:
            return pd.Series(dtype=float)
        d = df.assign(F=pd.to_datetime(df["Fecha"]).dt.normalize(), v=_num(df, col))
        return d.groupby("F")["v"].sum(min_count=1) * GWH
    e, i = serie(expo, "EnergiaExportadaRealEstimada"), serie(impo, "EnergiaImportadaRealEstimada")
    if e.empty and i.empty:
        return {}
    ult = max([s.dropna().index.max() for s in (e, i) if len(s.dropna())], default=None)
    return {"x": [d.strftime("%Y-%m-%d") for d in dias], "expo": [_r(e.get(d, np.nan), 3) for d in dias],
            "impo": [_r(i.get(d, np.nan), 3) for d in dias], "ultimo": ult.strftime("%Y-%m-%d") if ult is not None else None}


def demanda_no_atendida(ev: pd.DataFrame, dias) -> dict:
    """Energía no atendida diaria (MWh) por origen y los eventos del último día con evento; SIMEM 3C77AF."""
    if ev.empty or "FechaHoraInicio" not in ev:
        return {}
    d = ev.assign(F=pd.to_datetime(ev["FechaHoraInicio"]).dt.normalize(), v=_num(ev, "EnergiaNoAtendida") / 1000,
                  o=ev.get("OrigenEvento", pd.Series("", index=ev.index)).astype(str))
    d = d.drop_duplicates([c for c in ("IdentificadorSuceso", "FechaHoraInicio", "CodigoSubAreaOperativa") if c in d] or None)
    tab = d.groupby(["o", "F"])["v"].sum().unstack(0).reindex(dias)
    ult = d["F"].max()
    u = d[d["F"] == ult].sort_values("v", ascending=False)
    return {"x": [x.strftime("%Y-%m-%d") for x in dias],
            "origen": {str(o): [_r(v, 1) for v in tab[o].values] for o in tab.columns},
            "ultimo": ult.strftime("%Y-%m-%d"), "eventos_ultimo": [
                {"subarea": str(r.get("CodigoSubAreaOperativa", "")), "origen": r["o"], "mwh": _r(r["v"], 1),
                 "inicio": str(r.get("FechaHoraInicio", ""))[:16], "fin": str(r.get("FechaHoraFin", ""))[:16],
                 "descripcion": str(r.get("DescripcionEvento", ""))[:240]} for _, r in u.head(8).iterrows()]}


def costo_marginal(desp: pd.DataFrame, redesp: pd.DataFrame, dias) -> dict:
    """Costo marginal del despacho (programado, llega hasta hoy o mañana) y del redespacho; SIMEM 29f060 y 03e35f.
    Promedio diario y las 24 horas del último día con despacho publicado ($/kWh)."""
    def horas(df, col):
        if df.empty or "FechaHora" not in df:
            return pd.Series(dtype=float)
        return df.assign(FH=pd.to_datetime(df["FechaHora"]), v=_num(df, col)).groupby("FH")["v"].mean().sort_index()
    hd, hr = horas(desp, "CostoMarginalDespacho"), horas(redesp, "CostoMarginalRedespacho")
    if hd.empty and hr.empty:
        return {}
    dd = hd.groupby(hd.index.normalize()).mean() if len(hd) else pd.Series(dtype=float)
    dr = hr.groupby(hr.index.normalize()).mean() if len(hr) else pd.Series(dtype=float)
    ult = hd.index.max().normalize() if len(hd) else None
    dias_ext = pd.date_range(dias[0], max(dias[-1], ult) if ult is not None else dias[-1], freq="D")
    h24 = hd[hd.index.normalize() == ult].reindex(pd.date_range(ult, periods=24, freq="h")) if ult is not None else None
    return {"x": [d.strftime("%Y-%m-%d") for d in dias_ext], "despacho": [_r(dd.get(d, np.nan), 1) for d in dias_ext],
            "redespacho": [_r(dr.get(d, np.nan), 1) for d in dias_ext],
            "ultimo_despacho": ult.strftime("%Y-%m-%d") if ult is not None else None,
            "ultimo_redespacho": dr.index.max().strftime("%Y-%m-%d") if len(dr) else None,
            "horas_ultimo": [_r(v, 1) for v in h24.values] if h24 is not None else []}


# ---------------------------------------------------------------------- pronóstico del CND, mes completo
def cnd_mensual(pron: pd.DataFrame, real_h: pd.Series) -> dict:
    """Pronóstico horario del CND (SIMEM a016ba, publicado el día 1 del mes siguiente) frente a la demanda real del
    último mes con pronóstico publicado. real_h: demanda real horaria en MWh indexada por fecha y hora."""
    if pron.empty or "PronDem" not in pron:
        return {}
    pr = pron.assign(FP=pd.to_datetime(pron["FechaPublicacion"]), FH=pd.to_datetime(pron["FechaHora"]), v=_num(pron, "PronDem"))
    pr = pr.sort_values("FP").drop_duplicates(["FH", "CodigoAreaOperativa"], keep="last")
    ph = pr.groupby("FH")["v"].sum(min_count=1) / 1000                                        # MWh
    mes = ph.index.max().to_period("M")
    ph = ph[ph.index.to_period("M") == mes]
    horas = pd.date_range(mes.start_time, mes.end_time.floor("h"), freq="h")
    rh = real_h.reindex(horas) if len(real_h) else pd.Series(np.nan, index=horas)
    dias = pd.date_range(mes.start_time, mes.end_time.normalize(), freq="D")
    p_d = ph.groupby(ph.index.normalize()).sum(min_count=24).reindex(dias) / 1000           # GWh, días con 24 horas
    r_d = rh.groupby(rh.index.normalize()).agg(lambda v: v.sum() if v.notna().sum() == 24 else np.nan).reindex(dias) / 1000
    comunes = ph.dropna().index.intersection(rh.dropna().index)
    err = ((ph[comunes] - rh[comunes]) / rh[comunes]).dropna() * 100
    perfil_p = ph.groupby(ph.index.hour).mean().reindex(range(24))
    perfil_r = rh.groupby(rh.index.hour).mean().reindex(range(24))
    return {"mes": f"{mes.year}-{mes.month:02d}", "publicacion": pr.loc[pr["FH"].dt.to_period("M") == mes, "FP"].max().strftime("%Y-%m-%d"),
            "dias": [d.strftime("%Y-%m-%d") for d in dias], "pron_d": [_r(v, 2) for v in p_d], "real_d": [_r(v, 2) for v in r_d],
            "perfil_pron": [_r(v, 0) for v in perfil_p], "perfil_real": [_r(v, 0) for v in perfil_r],
            "mape_h": _r(err.abs().mean(), 2) if len(err) else None, "sesgo_h": _r(err.mean(), 2) if len(err) else None,
            "horas_comparadas": int(len(err)), "pron_total": _r(ph.sum() / 1000, 1), "real_total": _r(rh.sum() / 1000, 1) if rh.notna().sum() == len(horas) else None}


# ---------------------------------------------------------------------- proyecciones del CND (SIMEM)
SIN = "Are0010"          # área operativa que SIMEM usa para el Sistema Interconectado Nacional completo


def _ultima(df: pd.DataFrame, col: str) -> pd.DataFrame:
    if df.empty or col not in df:
        return df
    f = pd.to_datetime(df[col])
    return df[f == f.max()]


def corto_plazo(balance: pd.DataFrame, embalse: pd.DataFrame) -> dict:
    """Última corrida semanal del CND a 7 días para el SIN: embalse agregado proyectado (8d3ccd) y balance energético
    (06b8bc: demanda, generación por tecnología y déficit), por escenario. Energía diaria en GWh."""
    out = {}
    e = _ultima(embalse, "FechaEjecucion")
    if len(e):
        e = e[(e.get("AreaOperativa", SIN) == SIN) & (e.get("CodigoVariable", "VolumenUtilPorcentaje") == "VolumenUtilPorcentaje")]
        e = e.assign(FH=pd.to_datetime(e["FechaHora"]), v=_num(e, "Valor") * 100)
        dias = sorted(e["FH"].dt.normalize().unique())
        out["embalse"] = {"x": [pd.Timestamp(d).strftime("%Y-%m-%d") for d in dias], "casos": {
            str(c): [_r(g[g["FH"].dt.normalize() == d].sort_values("FH")["v"].iloc[-1], 1) if (g["FH"].dt.normalize() == d).any() else None for d in dias]
            for c, g in e.groupby("NombreCaso")}, "ejecucion": str(pd.to_datetime(e["FechaEjecucion"]).max().date()) if len(e) else None}
    b = _ultima(balance, "FechaEjecucion")
    if len(b):
        b = b[b.get("AreaOperativa", SIN) == SIN].assign(FH=pd.to_datetime(b["FechaHora"]), v=_num(b, "Valor"))
        b["dia"] = b["FH"].dt.normalize()
        horas = b.groupby("dia")["FH"].nunique()
        dias = sorted(horas[horas == 24].index)                 # solo días con las 24 horas: el primero de la corrida suele venir parcial
        casos = {}
        for c, g in b.groupby("NombreCaso"):
            gen = g[g["CodigoVariable"] == "GeneracionProyectada"]
            tec = gen.groupby(["TipoGeneracion", "dia"])["v"].sum().unstack(0).reindex(dias) * GWH
            casos[str(c)] = {
                # la demanda de este conjunto viene en MWh (la generación en kWh): ~10.000 MWh por hora para el SIN
                "demanda": [_r(x, 1) for x in (g[g["CodigoVariable"] == "Demanda"].groupby("dia")["v"].sum().reindex(dias) * 1e-3)],
                "deficit": [_r(x, 3) for x in (g[g["CodigoVariable"] == "Deficit"].groupby("dia")["v"].sum().reindex(dias) * GWH)],
                "generacion": {str(t): [_r(x, 1) for x in tec[t]] for t in tec.columns},
            }
        out["balance"] = {"x": [pd.Timestamp(d).strftime("%Y-%m-%d") for d in dias], "casos": casos,
                          "ejecucion": str(pd.to_datetime(b["FechaEjecucion"]).max().date())}
    return out


def mediano_plazo(cmg: pd.DataFrame, reservas: pd.DataFrame, deficit: pd.DataFrame, demanda: pd.DataFrame) -> dict:
    """Última publicación del planeamiento energético de mediano plazo (104 semanas) para el SIN: costo marginal
    (USD/kWh, 82ae92), reservas en % de la capacidad útil (509acf), déficit (f63b8b) y demanda (596c1c), por caso."""
    out = {}

    def por_caso(df, col_v, col_f, escala=1.0, dec=3):
        d = _ultima(df, "FechaPublicacion")
        if d.empty or col_v not in d:
            return None
        d = d[d.get("CodigoAreaOperativa", SIN) == SIN].assign(F=pd.to_datetime(d[col_f]), v=_num(d, col_v) * escala)
        x = sorted(d["F"].unique())
        nombre = (d["NombreCaso"] if "NombreCaso" in d else pd.Series("SIN", index=d.index)).astype(str)
        tab = d.assign(caso=nombre).groupby(["caso", "F"])["v"].mean().unstack(0).reindex(x)
        return {"x": [pd.Timestamp(f).strftime("%Y-%m-%d") for f in x], "casos": {c: [_r(v, dec) for v in tab[c]] for c in tab.columns},
                "publicacion": str(pd.to_datetime(d["FechaPublicacion"]).max().date())}

    for k, df, col_v, col_f, esc, dec in (("costo_marginal", cmg, "CostoMarginal", "FechaInicio", 1.0, 4),
                                          ("reservas", reservas, "ReservasPorcentaje", "Fecha", 100.0, 1),
                                          ("deficit", deficit, "Deficit", "FechaInicio", GWH, 3),
                                          ("demanda", demanda, "DemandaSIN", "FechaInicio", GWH, 1)):
        r = por_caso(df, col_v, col_f, esc, dec)
        if r:
            out[k] = r
    return out

"""Descarga los datos del Mercado de Energía Mayorista desde las API de XM y genera docs/data/mem.json.

Lo ejecuta cada día GitHub Actions (.github/workflows/actualizar.yml); el portal (docs/index.html) solo lee el JSON.

    python scripts/actualizar_datos.py                 # corte: último mes con transacciones publicadas
    python scripts/actualizar_datos.py --fin 2026-09-30

Indicadores con las mismas definiciones del informe mensual del MEM:
- precio de bolsa: promedio aritmético de los precios horarios (PrecBolsNaci);
- embalse: volumen útil al último día publicado; resultado de la evaluación del Estatuto de desabastecimiento (SIMEM ebc2d1);
- cobertura de la demanda: 100% − compras en bolsa de comercializadores / demanda comercial;
- HHI y CR3 de la generación por grupo empresarial (prefijo de 3 letras del código SIC).
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import re
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import secciones as SEC
from xm_api import SIMEM, XM

log = logging.getLogger("portal")
RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "docs" / "data"
GWH = 1e-6          # kWh -> GWh
DIAS_RECIENTES = 45  # ventana única de la banda de operación diaria (últimos días, térmicas y pruebas)
DIAS_CND = 98       # 14 semanas de pronóstico del CND frente a la demanda real
DIAS_TERMICAS = DIAS_RECIENTES
MILMILL = 1e-9      # COP -> miles de millones

# ---------------------------------------------------------------------- configuración
ANIOS_HISTORIA, MESES_FORWARD = 5, 18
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
FUENTES_ORDEN = ["Hidráulica", "Carbón", "Gas", "Líquidos", "Biomasa", "Térmica sin clasificar", "Solar", "Eólica", "Cogeneración", "Sin clasificar"]
# Embalse -> central que lo usa; el agente sale de ListadoRecursos. Un embalse que no esté aquí se informa en meta.embalses_sin_agente
EMBALSE_CENTRAL = {
    "AGREGADO BOGOTA": "PAGUA", "CHUZA": "PAGUA", "MUNA": "PAGUA", "BETANIA": "BETANIA", "EL QUIMBO": "EL QUIMBO",
    "GUAVIO": "GUAVIO", "ALTOANCHICAYA": "ALBAN", "CALIMA1": "CALIMA", "SALVAJINA": "SALVAJINA", "PRADO": "PRADO",
    "ESMERALDA": "CHIVOR", "AMANI": "MIEL I", "PUNCHINA": "SAN CARLOS", "SAN LORENZO": "JAGUAS", "TOPOCORO": "SOGAMOSO",
    "ITUANGO": "ITUANGO", "MIRAFLORES": "GUATRON", "TRONERAS": "GUATRON", "PENOL": "GUATAPE", "PLAYAS": "PLAYAS",
    "PORCE II": "PORCE II", "PORCE III": "PORCE III", "RIOGRANDE2": "LA TASAJERA", "URRA1": "URRA",
}
# Solo los dos precios de escasez que sirven de referencia: el de activación (umbral a partir del cual se hacen exigibles las
# OEF) y el ponderado. PrecEscaMarg y PrecEscaSup coinciden con el de activación y PrecEscaInf no es un umbral del sistema.
ESCASEZ = {"PrecEscaAct": "Precio de escasez de activación", "PrecEscaPon": "Precio de escasez ponderado"}
# SIMEM 35d7ef: conceptos que se suman o se restan a las restricciones (nombres del diccionario de SIMEM)
CONCEPTOS_RESTRICCIONES = {
    "DIVRC": "Distribución valor a recaudar por comercializadores", "DAGAR": "Ejecución de garantías",
    "DPEVT": "Alivio excedente por valor total de desviaciones positivas", "DIARD": "Valor aliviar RD",
    "ALRAU": "Alivio restricciones autogeneradores", "DIAUD": "Distribución de auditorías",
    "DISEG": "Restricciones eléctricas u operativas", "DIRGT": "Ingreso regulado al grupo térmico (OPACGNI)",
    "DISAR": "Restricciones a cargo de la demanda", "DIEVE": "Alivio desviaciones estatuto de desabastecimiento",
    "ALDES": "Alivio de desviaciones Res. CREG 060 de 2019", "CIOEF": "Incumplimiento OEF de recursos NDC",
    "ERFI": "Excedentes por rendimientos financieros", "ALGEF": "Alivio de generación forzada en mérito",
    "RENAL": "Rentas de congestión", "VCGF": "Valor cobro por generación forzada",
    "DIRRD": "Valor a recaudar respuesta a la demanda", "DSNTF": "Saldo neto TIE fuera de mérito",
    "CDNCE": "Cobro a la demanda no cubierta por EVEA", "DIREC": "Pago de cogeneradores",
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


CONTROL = {"mes_fin": None, "incompletos": set()}   # meses cerrados con días faltantes en la publicación de XM
REINTENTOS_MES, ESPERA_REINTENTO = 2, 20             # nuevas consultas de un mes que llega con días faltantes (segundos entre ellas)


def meses_completos(df: pd.DataFrame) -> set:
    """Meses con todos sus días presentes en la respuesta de XM."""
    if df.empty:
        return set()
    n = df.groupby(df["Date"].dt.to_period("M"))["Date"].nunique()
    return {m for m, k in n.items() if k == m.days_in_month}


def solo_completos(df: pd.DataFrame, nombre: str) -> pd.DataFrame:
    """Filas de los meses completos; registra los meses cerrados incompletos."""
    if df.empty:
        return df
    ok = meses_completos(df)
    meses_df = df["Date"].dt.to_period("M")
    if CONTROL["mes_fin"] is not None:
        n = df.groupby(meses_df)["Date"].nunique()
        for m, k in n.items():
            if m not in ok and m <= CONTROL["mes_fin"]:
                CONTROL["incompletos"].add((nombre, str(m), int(k), m.days_in_month))
    return df[meses_df.isin(ok)]


def mensual(df: pd.DataFrame, col="valor", how="sum", escala=1.0, completo=False) -> pd.Series:
    """Agregado mensual. Con completo=True (series que XM publica todos los días), un mes cerrado al que le faltan días
    en la respuesta queda sin dato: no se completa ni se estima."""
    if df.empty:
        return pd.Series(dtype=float)
    d = df.assign(mes=df["Date"].dt.to_period("M"))
    out = d.groupby("mes")[col].agg(how) * escala
    dias = d.groupby("mes")["Date"].nunique()
    if completo and CONTROL["mes_fin"] is not None:
        for m in out.index:
            if dias.get(m, 0) < m.days_in_month:
                out[m] = np.nan            # mes en curso o con días faltantes: sin dato mensual
                if m <= CONTROL["mes_fin"]:
                    CONTROL["incompletos"].add((df.attrs.get("metrica", "serie"), str(m), int(dias.get(m, 0)), m.days_in_month))
    return out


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


def puente_restricciones(df: pd.DataFrame, idx12: list, sin_alivios, aliviadas, fmt_mes) -> dict:
    """Puente mensual de las restricciones sin alivios (RestSinAliv) a las aliviadas (RestAliv) con los conceptos que SIMEM
    publica en 35d7ef, con el signo con que se publican. Lo que esos conceptos no explican queda como residuo, sin repartir.
    Un mes con días faltantes en SIMEM queda sin dato. Valores en miles de millones de COP."""
    col = lambda *c: next((x for x in c if x in df.columns), None)
    cf, cc, cv, cver = col("Fecha", "FechaHora", "FechaOperacion"), col("CodigoVariable", "CodigoConcepto"), col("Valor"), col("Version")
    if df.empty or not (cf and cc and cv):
        return {}
    d = df.assign(F=pd.to_datetime(df[cf]).dt.normalize(), C=df[cc].astype(str).str.upper(), V=pd.to_numeric(df[cv], errors="coerce"))
    if cver:   # última versión de cada registro: todas las columnas que lo identifican (fecha, hora, agente, concepto…), no solo día y concepto
        clave = [c for c in df.columns if c not in (cv, cver) and not c.lower().startswith("fechapublicacion")]
        d = d.sort_values(cver).drop_duplicates(clave, keep="last")
    d = d.assign(mes=d["F"].dt.to_period("M"))
    ok = {m for m, n in d.groupby("mes")["F"].nunique().items() if n == m.days_in_month}
    tab = d[d["mes"].isin(ok)].groupby(["C", "mes"])["V"].sum().unstack().reindex(columns=idx12) * MILMILL
    tab = tab[tab.abs().sum(axis=1) > 0]
    tab = tab.reindex(tab.abs().sum(axis=1).sort_values(ascending=False).index)
    tot = tab.sum(min_count=1)
    conceptos = {c: {"n": CONCEPTOS_RESTRICCIONES.get(c, c), "v": [r(tab.loc[c, p] if p in ok else np.nan) for p in idx12]} for c in tab.index}
    res = [r(aliviadas.get(p, np.nan) - sin_alivios.get(p, np.nan) - tot.get(p, np.nan)) if p in ok else None for p in idx12]
    return {"x": [fmt_mes(p) for p in idx12], "sin_alivios": [r(sin_alivios.get(p, np.nan)) for p in idx12],
            "aliviadas": [r(aliviadas.get(p, np.nan)) for p in idx12], "conceptos": conceptos, "residuo": res}


# El mes cerrado es el último mes en que XM publicó completas todas estas series: si a una le falta un día, el informe
# se queda en el mes anterior. Los precios de contratos no frenan el mes (XM los publica con huecos); se informan aparte.
TX_CLAVE = ("CompBolsNaciEner", "CompBolsaNacMoneda", "DemaCome", "RestAliv")


def dias_faltantes(xm, metrica: str, mes: pd.Period) -> list[str]:
    """Fechas del mes que no llegan en la respuesta de Sinergox. Un mes incompleto se vuelve a consultar
    (Sinergox a veces responde un mes a medias sin dar error) antes de darlo por incompleto."""
    a, b = mes.start_time.date(), mes.end_time.date()
    todos = pd.date_range(mes.start_time, mes.end_time.normalize(), freq="D")
    faltan = []
    for intento in range(REINTENTOS_MES + 1):
        if intento:
            time.sleep(ESPERA_REINTENTO)
        hay = set(xm.horaria(metrica, "Sistema", a, b)["Date"].dt.normalize())
        faltan = [d.strftime("%Y-%m-%d") for d in todos if d not in hay]
        if not faltan or len(faltan) > 7:       # más de una semana sin publicar: el mes aún no está liquidado, no se reintenta
            break
    return faltan


def mes_con_transacciones_completas(xm, fin: date, intentos: int = 3) -> tuple[date, dict]:
    """Último mes con las transacciones clave completas y, por mes revisado, las fechas que faltaron en cada serie."""
    revision = {}
    for _ in range(intentos):
        mes = pd.Period(fin, "M")
        faltan = {m: f for m in TX_CLAVE if (f := dias_faltantes(xm, m, mes))}
        if not faltan:
            return fin, revision
        revision[mes] = faltan
        log.info("%s incompleto en %s (%s): el mes cerrado pasa al anterior", ", ".join(faltan), mes,
                 "; ".join(f"{m}: {', '.join(f) if len(f) <= 6 else f'{len(f)} días'}" for m, f in faltan.items()))
        fin = (mes.start_time - pd.Timedelta(days=1)).date()
    return fin, revision


def piso_publicado(ruta: Path) -> date | None:
    """Mes cerrado del JSON publicado: la página no vuelve a un mes anterior al que ya mostró."""
    try:
        return date.fromisoformat(json.loads(ruta.read_text(encoding="utf-8"))["meta"]["corte_tx_iso"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


class DatosIncompletos(RuntimeError):
    """Una serie clave llegó vacía: no se publica y se conserva el JSON anterior."""


def validar(d: dict) -> None:
    """Detiene la publicación si falta alguna serie clave del informe."""
    hay = lambda v: any(x is not None for x in (v or []))
    faltan = [n for n, ok in (
        ("precio de bolsa diario", hay(d["precio"]["diario"]["bolsa"])),
        ("precio de bolsa del mes", d["kpis"][0]["valor"] != "n.d."),
        ("embalses", hay(d["embalses"]["actual"])),
        ("demanda del SIN", hay(d["demanda"]["actual"])),
        ("compras en bolsa", hay(d["bolsa"]["gwh"])),
        ("demanda comercial", hay(d["contratos"]["demanda"])),
    ) if not ok]
    if faltan:
        raise DatosIncompletos("Series clave sin datos: " + ", ".join(faltan) + ". No se publica esta actualización.")


# ---------------------------------------------------------------------- proceso
def construir(xm: XM, sm: SIMEM, fin: date | None, piso: date | None = None) -> dict:
    """fin: último día del periodo (None = automático). piso: mes cerrado ya publicado; el automático no baja de él."""
    hoy = date.today()
    corte_d = xm.ultima_fecha("PrecBolsNaci") or hoy - timedelta(days=1)
    revision, sostenido = {}, False
    if fin is None:
        corte_tx = xm.ultima_fecha("CompBolsNaciEner") or hoy - timedelta(days=40)
        fin = corte_tx if pd.Timestamp(corte_tx).is_month_end else (pd.Timestamp(corte_tx).replace(day=1) - timedelta(days=1)).date()
        fin, revision = mes_con_transacciones_completas(xm, fin)
        if piso is not None and pd.Period(piso, "M") > pd.Period(fin, "M") and piso <= corte_d:
            # XM volvió a publicar incompleto un mes que ya se mostró cerrado (p. ej., mientras carga una reliquidación):
            # se sostiene ese mes y las series afectadas quedan sin dato mensual, con el aviso de las fechas que faltan
            log.info("Se sostiene el mes cerrado publicado (%s) en lugar de volver a %s", pd.Period(piso, "M"), pd.Period(fin, "M"))
            fin, sostenido = pd.Period(piso, "M").end_time.date(), True
    corte_tx = fin
    mf = pd.Period(fin, "M")
    CONTROL["mes_fin"], CONTROL["incompletos"] = mf, set()
    meses = pd.period_range(mf - 11, mf, freq="M")                  # 12 meses del informe
    meses24 = pd.period_range(mf - 23, mf, freq="M")
    ini, ext = meses[0].start_time.date(), meses24[0].start_time.date()
    hist = date(fin.year - ANIOS_HISTORIA, 1, 1)
    log.info("Periodo %s a %s · corte diario %s", ini, fin, corte_d)

    # ---------------- descargas
    log.info("Sistema…")
    pb = xm.horaria("PrecBolsNaci", "Sistema", hist, corte_d, "mean")
    vol = xm.diaria("PorcVoluUtilDiar", "Sistema", hist, corte_d)
    apo = xm.diaria("AporEner", "Sistema", ext, corte_d)
    med = xm.diaria("AporEnerMediHist", "Sistema", ext, corte_d)
    dem = xm.diaria("DemaSIN", "Sistema", ext, corte_d)
    gen = xm.horaria("Gene", "Sistema", ext, corte_d)
    dcom = xm.horaria("DemaCome", "Sistema", ext, corte_d)      # hasta el último día publicado: alimenta también el costo unitario diario
    cbs = xm.horaria("CompBolsNaciEner", "Sistema", ext, fin)
    cbc = xm.horaria("CompBolsaNacMoneda", "Sistema", ini, fin)
    reg = xm.horaria("PrecPromContRegu", "Sistema", ext, fin, "mean")
    noreg = xm.horaria("PrecPromContNoRegu", "Sistema", ext, fin, "mean")
    cargos = {k: xm.horaria(m, "Sistema", ext, corte_d if k == "rest" else fin) for k, m in
              (("rest", "RestAliv"), ("desv", "DesvMoneda"), ("agc", "RespComerAGC"))}
    upme = {e: xm.mensual(f"EscDemUPME{e}", "Sistema", ext, (mf + MESES_FORWARD).end_time.date()) for e in ("Bajo", "Medio", "Alto")}
    esc_todos = {m: xm.diaria(m, "Sistema", ext, corte_d) for m in ESCASEZ}
    esc = esc_todos["PrecEscaAct"]                                   # referencia: precio de escasez de activación
    rsa = xm.horaria("RestSinAliv", "Sistema", ext, fin)
    dreal = {k: xm.horaria(m, "Sistema", ext, corte_d) for k, m in (("total", "DemaReal"), ("reg", "DemaRealReg"), ("noreg", "DemaRealNoReg"))}

    log.info("Listados, agentes y recursos…")
    agentes, recursos = xm.listado("ListadoAgentes"), xm.listado("ListadoRecursos")
    nombres, grupos = nombres_agentes(agentes)
    actividad = agentes.drop_duplicates("Code").assign(Code=lambda d: d["Code"].str.upper()).set_index("Code")["Activity"].str.upper()
    rec = recursos.drop_duplicates("Code")[["Code", "Name", "Type", "CompanyCode", "EnerSource", "State"]].copy()
    rec["tec"] = rec["Type"].str.upper().map(TECNOLOGIAS).fillna("Sin clasificar")
    rec["comb"] = rec["EnerSource"].str.upper().map(COMBUSTIBLES).fillna("Otro")
    rec["fuente"] = np.where(rec["tec"] != "Térmica", rec["tec"],
                             np.where(rec["comb"].isin(["Carbón", "Gas", "Líquidos", "Biomasa"]), rec["comb"], "Térmica sin clasificar"))
    rec["CompanyCode"] = rec["CompanyCode"].fillna("").str.upper()

    tx = {}
    for k, m in (("cb", "CompBolsNaciEner"), ("vb", "VentBolsNaciEner"), ("vc", "VentContEner")):
        t = xm.horaria(m, "Agente", ini, fin)
        tx[k] = t.assign(codigo=t["codigo"].astype(str).str.upper(), gwh=t["valor"] * GWH)
    log.info("Generación por recurso…")
    gr = xm.horaria("Gene", "Recurso", ini, fin).merge(rec, left_on="codigo", right_on="Code", how="left")
    gr = gr.assign(gwh=gr["valor"] * GWH, agente=gr["CompanyCode"].fillna(""), fuente=gr["fuente"].fillna("Sin clasificar"), tec=gr["tec"].fillna("Sin clasificar"))
    gi = xm.horaria("GeneIdea", "Recurso", ini, fin).merge(rec[["Code", "CompanyCode"]], left_on="codigo", right_on="Code", how="left")
    gi = gi.assign(gwh=gi["valor"] * GWH, agente=gi["CompanyCode"].fillna(""))
    log.info("Generación de seguridad, disponibilidad y capacidad por recurso…")
    gseg = xm.horaria("GeneSeguridad", "Recurso", ini, fin)
    disp = xm.horaria("DispoReal", "Recurso", ini, fin, "mean")        # kW, promedio de las horas reportadas
    log.info("Últimos %s días por recurso…", DIAS_RECIENTES)
    d_ini = corte_d - timedelta(days=DIAS_RECIENTES - 1)
    t_ini = corte_d - timedelta(days=DIAS_TERMICAS - 1)                    # las series por recurso cubren también el seguimiento térmico
    disp_r = xm.horaria("DispoReal", "Recurso", t_ini, corte_d, "mean")    # kW, promedio de las horas reportadas en el día
    gen_r = xm.horaria("Gene", "Recurso", t_ini, corte_d)                  # kWh del día
    log.info("Seguimiento térmico: ideal, programada, fuera de mérito, ENFICC, OEF y capacidad…")
    gid_r = xm.horaria("GeneIdea", "Recurso", t_ini, corte_d)
    gpd_r = xm.horaria("GeneProgDesp", "Recurso", t_ini, corte_d)
    gfm_r = xm.horaria("GeneFueraMerito", "Recurso", t_ini, corte_d)
    enf_r = xm.diaria("ENFICC", "Recurso", t_ini, corte_d)
    oef_r = xm.diaria("ObligEnerFirme", "Recurso", t_ini, corte_d)
    cap_t = xm.diaria("CapEfecNeta", "Recurso", min(t_ini, fin - timedelta(days=6)), corte_d)   # una sola consulta de capacidad
    cap = cap_t[cap_t["Date"].between(pd.Timestamp(fin - timedelta(days=6)), pd.Timestamp(fin))]
    cap_r = cap_t[cap_t["Date"] >= pd.Timestamp(corte_d - timedelta(days=6))]
    cap_t = cap_t[cap_t["Date"] >= pd.Timestamp(t_ini)]
    ppp = xm.diaria("PPPrecBolsNaci", "Sistema", ext, corte_d)
    seg_r = xm.horaria("GeneSeguridad", "Recurso", d_ini, corte_d)         # kWh del día
    ph = xm.horas("PrecBolsNaci", "Sistema", d_ini, corte_d)               # $/kWh por hora
    mo = xm.horas("MaxPrecOferNal", "Sistema", d_ini, corte_d)             # máximo precio de oferta nacional por hora
    gh = xm.horas("Gene", "Sistema", d_ini, corte_d)                       # kWh por hora
    ofe = xm.horaria("PrecOferDesp", "Recurso", d_ini, corte_d, "mean")   # $/kWh, promedio de las horas del día
    emb_ag = pd.merge(xm.diaria("VoluUtilDiarEner", "Embalse", corte_d - timedelta(days=6), corte_d).rename(columns={"valor": "vol"}),
                      xm.diaria("CapaUtilDiarEner", "Embalse", corte_d - timedelta(days=6), corte_d).rename(columns={"valor": "cap"}),
                      on=["Date", "codigo"])

    log.info("SIMEM…")
    fw = sm.dataset("178428", ini, (mf + 60).end_time.date(), paso=24)      # contratos entre agentes, hasta 60 meses
    est = sm.dataset("ebc2d1", corte_d - timedelta(days=60), corte_d)
    log.info("SIMEM: convocatorias del SICEP, pronóstico del CND y banderas de pruebas…")
    sic = sm.dataset("48e773", (mf + 1).start_time.date(), (mf + 60).end_time.date(), paso=24)
    sic_com = sm.dataset("dac3c5", (mf + 1).start_time.date(), (mf + 12).end_time.date(), paso=12)
    sic_h = sm.dataset("3cf0d1", (mf + 1).start_time.date(), (mf + 12).end_time.date(), paso=12)
    pron = sm.dataset("a016ba", corte_d - timedelta(days=DIAS_CND), corte_d)
    log.info("SIMEM: intercambios con Ecuador, demanda no atendida y costo marginal del despacho…")
    hoy_sm = date.today()
    expo = sm.dataset("7f16cb", d_ini, hoy_sm)
    impo = sm.dataset("b9f2ec", d_ini, hoy_sm)
    dna = sm.dataset("3C77AF", d_ini, hoy_sm)
    cm_desp = sm.dataset("29f060", d_ini, hoy_sm + timedelta(days=1))
    cm_redesp = sm.dataset("03e35f", d_ini, hoy_sm)
    log.info("SIMEM: proyecciones del CND a corto y mediano plazo…")
    cp_balance = sm.dataset("06b8bc", hoy_sm - timedelta(days=2), hoy_sm + timedelta(days=12))
    cp_embalse = sm.dataset("8d3ccd", hoy_sm - timedelta(days=2), hoy_sm + timedelta(days=12))
    fin_mp = hoy_sm + timedelta(days=735)                                    # 104 semanas
    mp = {k: sm.dataset(ds, hoy_sm, fin_mp, paso=3) for k, ds in
          (("cmg", "82ae92"), ("reservas", "509acf"), ("deficit", "f63b8b"), ("demanda", "596c1c"))}
    log.info("Compras y ventas en bolsa por agente, días recientes…")
    cb_dia = xm.horaria("CompBolsNaciEner", "Agente", d_ini, corte_d)
    vb_dia = xm.horaria("VentBolsNaciEner", "Agente", d_ini, corte_d)
    real_h = xm.horas("DemaReal", "Sistema", corte_d - timedelta(days=DIAS_CND), corte_d)
    ban_ag = sm.dataset("D387AB", corte_d - timedelta(days=DIAS_TERMICAS - 1), corte_d)
    ban_cnd = sm.dataset("51fea2", corte_d - timedelta(days=365), corte_d)
    conc_r = sm.dataset("35d7ef", ini, fin)                                 # conceptos adicionados a restricciones
    upme_sm = sm.dataset("c10ec7", (mf + 1).start_time.date(), (mf + 60).end_time.date(), paso=24)   # DemandaUPME a 60 meses

    # ---------------- series mensuales
    idx12 = list(meses)
    aa = lambda s, dec=0: [r(s.get(p - 12, np.nan), dec) for p in idx12]
    P = mensual(pb, how="mean", completo=True)
    ESC = mensual(esc, how="mean", completo=True)
    REG, NOREG = mensual(reg, how="mean", completo=True), mensual(noreg, how="mean", completo=True)
    DEM, GEN = mensual(dem, escala=GWH, completo=True), mensual(gen, escala=GWH, completo=True)
    DCOM, CBS = (mensual(x, escala=GWH, completo=True) for x in (dcom, cbs))
    CBC = mensual(cbc, escala=MILMILL, completo=True)
    APO, MED = mensual(apo, escala=GWH, completo=True), mensual(med, escala=GWH, completo=True)
    # DesvMoneda no se publica todos los días: el mes suma los días publicados (se informa cuántos)
    CAR = {k: mensual(v, escala=MILMILL, completo=(k != "desv")) for k, v in cargos.items()}
    desv_dias = cargos["desv"].groupby(cargos["desv"]["Date"].dt.to_period("M"))["Date"].nunique() if len(cargos["desv"]) else pd.Series(dtype=float)
    cb_com = tx["cb"][tx["cb"]["codigo"].map(actividad).fillna("").str.startswith("COMERCIALIZ")]
    cb_com.attrs["metrica"] = "CompBolsNaciEner (comercializadores)"
    EXP = mensual(cb_com, "gwh", completo=True) / DCOM * 100

    COB = 100 - EXP

    def vm(s, p=mf):        # valor del mes y variaciones m/m, a/a
        return s.get(p, np.nan), var_pct(s.get(p, np.nan), s.get(p - 1, np.nan)), var_pct(s.get(p, np.nan), s.get(p - 12, np.nan))

    def v12(s):             # total 12 meses y variación contra los 12 anteriores
        a, b = s.reindex(idx12).sum(min_count=12), s.reindex([p - 12 for p in idx12]).sum(min_count=12)   # sin dato si falta un mes
        return a, var_pct(a, b)

    # ---------------- precio
    p_mes, p_mm, p_aa = vm(P)
    p12 = pb[(pb["Date"] >= pd.Timestamp(ini)) & (pb["Date"] <= pd.Timestamp(fin))]["valor"].mean() if P.reindex(idx12).notna().all() else np.nan
    p12_ant = (pb[(pb["Date"] >= pd.Timestamp(ext)) & (pb["Date"] < pd.Timestamp(ini))]["valor"].mean()
               if P.reindex([p - 12 for p in idx12]).notna().all() else np.nan)      # misma regla de meses completos
    pm = pb[pb["Date"].dt.to_period("M") == mf]
    max_h = pm["max_h"].max() if len(pm) else np.nan
    pm0 = pb[pb["Date"].dt.to_period("M") == mf - 1]
    max_h_ant = pm0["max_h"].max() if len(pm0) else np.nan
    ratio = p_mes / ESC.get(mf, np.nan) * 100                 # frente al precio de escasez de activación

    d13 = (pd.Period(corte_d, "M") - 12).start_time          # desde el primer día del mes, 13 meses calendario
    pdia = pb[pb["Date"] >= d13]

    # ---------------- embalses y estatuto
    vol = vol.assign(pct=vol["valor"] * 100)
    e_ult = vol.iloc[-1] if len(vol) else None
    e_pct, e_fecha = (float(e_ult["pct"]), e_ult["Date"]) if e_ult is not None else (np.nan, pd.Timestamp(corte_d))
    vs = vol.set_index("Date")["pct"]
    vm_ = vol[vol["Date"] <= pd.Timestamp(fin)]                       # embalse al cierre del mes del informe
    e_mf, e_mf_fecha = (float(vm_["pct"].iloc[-1]), vm_["Date"].iloc[-1]) if len(vm_) else (np.nan, pd.Timestamp(fin))
    e_mf_aa = vs.get(e_mf_fecha - pd.DateOffset(years=1), np.nan)
    edia = vol[vol["Date"] >= d13]
    edia_aa = [r(vs.get(d - pd.DateOffset(years=1), np.nan), 1) for d in edia["Date"]]
    condicion, cond_fecha = None, None
    if not est.empty and "ResultadoEvaluacionEstatuto" in est:
        e2 = est.assign(F=pd.to_datetime(est["Fecha"]), FP=pd.to_datetime(est["FechaPublicacion"])).sort_values(["F", "FP"])
        condicion = str(e2.iloc[-1]["ResultadoEvaluacionEstatuto"])
        cond_fecha = fecha(e2.iloc[-1]["F"])

    ea = emb_ag[emb_ag["Date"] == emb_ag["Date"].max()].copy() if len(emb_ag) else emb_ag
    emb_sin_agente = []
    if len(ea):
        rh = rec[rec["Type"].str.upper().eq("HIDRAULICA")].assign(n=lambda d: d["Name"].map(_norm), o=lambda d: d["State"].str.upper().ne("OPERACION"))
        central_ag = rh.sort_values("o").drop_duplicates("n").set_index("n")["CompanyCode"].to_dict()
        ea["agente"] = ea["codigo"].str.strip().str.upper().map(EMBALSE_CENTRAL).map(lambda c: central_ag.get(_norm(c), "") if isinstance(c, str) else "")
        emb_sin_agente = sorted(ea.loc[ea["agente"] == "", "codigo"].astype(str).str.strip().unique())
        ea = ea[ea["agente"] != ""].groupby("agente")[["vol", "cap"]].sum()
        emb_rank = [{"agente": grupos.get(a[:3], nombres.get(a, a)), "pct": r(x.vol / x.cap * 100, 1), "capacidad": r(x.cap * GWH, 0)}
                    for a, x in ea.sort_values("cap", ascending=False).iterrows() if x.cap > 0]
        emb_rank.sort(key=lambda d: -(d["pct"] or 0))
    else:
        emb_rank = []

    # estacionalidad (mes calendario)
    y0 = mf.year
    def estac(df, col, how):
        d = df[df["Date"].dt.to_period("M").isin(meses_completos(df))]
        d = d.assign(y=d["Date"].dt.year, m=d["Date"].dt.month)
        t = (d.groupby(["y", "m"])[col].mean() if how == "mean" else d.sort_values("Date").groupby(["y", "m"])[col].last()).unstack(0)
        h = t[[c for c in t.columns if y0 - ANIOS_HISTORIA <= c < y0]]
        act = t.get(y0, pd.Series(dtype=float))
        act = act[act.index <= mf.month]               # el año en curso llega hasta el mes cerrado, como el resto de la banda
        return {"x": MESES, "actual": serie(act, range(1, 13), 1),
                "prom": serie(h.mean(axis=1), range(1, 13), 1), "min": serie(h.min(axis=1), range(1, 13), 1),
                "max": serie(h.max(axis=1), range(1, 13), 1)}
    est_p, est_e = estac(pb, "valor", "mean"), estac(vol, "pct", "last")
    hist_p = est_p["prom"][mf.month - 1]

    # ---------------- aportes
    a_mes = APO.get(mf, np.nan) / MED.get(mf, np.nan) * 100
    am, mm = APO.reindex(idx12), MED.reindex(idx12)
    ok_a = am.notna() & mm.notna()
    a12 = am.sum() / mm.sum() * 100 if ok_a.all() else np.nan
    bajo_media, n_apo = int(((am / mm) < 1)[ok_a].sum()), int(ok_a.sum())

    # ---------------- generación
    gr.attrs["metrica"] = "Gene (Recurso)"
    g12 = solo_completos(gr[gr["Date"].dt.to_period("M").isin(meses)], "Gene (Recurso)")
    gf = g12.assign(mes=g12["Date"].dt.to_period("M")).groupby(["mes", "fuente"])["gwh"].sum().unstack(fill_value=0).reindex(idx12)
    fuentes = [f for f in FUENTES_ORDEN if f in gf.columns and gf[f].sum() > 0]       # sin categorías en cero

    # ---------------- transacciones
    d_tot, d_var = v12(DEM)
    cb_tot, cb_var = v12(CBS)
    cob12 = 100 - EXP.reindex(idx12).mul(DCOM.reindex(idx12)).sum(min_count=12) / DCOM.reindex(idx12).sum(min_count=12)
    cbm, _, cb_aa = vm(CBS)
    TXN = {"cb": "CompBolsNaciEner (Agente)", "vb": "VentBolsNaciEner (Agente)", "vc": "VentContEner (Agente)"}
    txc = {k: solo_completos(v, TXN[k]) for k, v in tx.items()}

    # ---------------- explorador de agentes: series mensuales por código SIC (el portal filtra y ordena)
    def por_agente(df, col_ag):
        d = df[df[col_ag].astype(str) != ""]
        d = d.assign(mes=d["Date"].dt.to_period("M"), ag=d[col_ag].astype(str).str.upper())
        return d[d["mes"].isin(meses)].groupby(["ag", "mes"])["gwh"].sum().unstack().reindex(columns=idx12)
    mat = {"gen": por_agente(g12, "agente"), "cb": por_agente(txc["cb"], "codigo"), "vb": por_agente(txc["vb"], "codigo"),
           "vc": por_agente(txc["vc"], "codigo")}
    codigos = sorted(set().union(*[set(m.index) for m in mat.values()]))
    act = {"GENERA": "Generación", "COMERCIALIZ": "Comercialización", "DISTRIB": "Distribución", "TRANSMI": "Transmisión"}
    for k in mat:      # meses sin dato completo en el sistema quedan vacíos para todos los agentes
        mat[k] = mat[k].reindex(columns=idx12)
    agentes_x = []
    for c in codigos:
        fila = {"c": c, "n": nombres.get(c, c), "g": grupos.get(c[:3], c[:3]),
                "a": next((v for k, v in act.items() if str(actividad.get(c, "")).startswith(k)), "Otra")}
        for k, m in mat.items():
            v = m.loc[c].tolist() if c in m.index else [None] * 12
            if any(x and x > 0 for x in v if x == x):
                fila[k] = [r(x, 1) for x in v]      # None = mes sin dato completo
        if len(fila) > 4:
            agentes_x.append(fila)

    # ---------------- contratos futuros (SIMEM 178428)
    # promedio de los 12 primeros meses de entrega de la última publicación (SIMEM publica desde el mes siguiente a la
    # publicación, que suele ir un mes por delante del último mes con transacciones)
    fwd12, fwd_rango, fwd_pub = np.nan, None, None
    if not fw.empty and {"FechaPublicacion", "FechaProyectada"} <= set(fw.columns):
        f = fw[fw.get("CodigoDuracion", "P1M") == "P1M"].copy()
        f["FP"], f["FE"] = pd.to_datetime(f["FechaPublicacion"]), pd.to_datetime(f["FechaProyectada"])
        f = f[f["FP"] == f["FP"].max()].drop_duplicates("FE").sort_values("FE")
        f12 = f[f["FE"].dt.to_period("M") > mf].head(12)
        if len(f12) == 12:
            fwd12 = float(pd.to_numeric(f12["PPP"], errors="coerce").mean())
            fwd_rango = f"{mes_c(f12['FE'].iloc[0].to_period('M'))} a {mes_c(f12['FE'].iloc[-1].to_period('M'))}"
            fwd_pub = fecha(f["FP"].max())

    # ---------------- convocatorias del SICEP para el mercado regulado (SIMEM)
    def ultima_pub(df):
        if df.empty or "FechaPublicacion" not in df:
            return df
        d = df[df.get("CodigoDuracion", "P1M") == "P1M"].copy() if "CodigoDuracion" in df else df.copy()
        d["FP"], d["FE"] = pd.to_datetime(d["FechaPublicacion"]), pd.to_datetime(d["FechaProyectada"])
        d = d[d["FE"].dt.to_period("M") > mf]
        return d[d["FP"] == d["FP"].max()] if len(d) else d
    num = lambda d, c: pd.to_numeric(d[c], errors="coerce") if c in d else pd.Series(np.nan, index=d.index)
    sicep = {}
    s1 = ultima_pub(sic)
    if len(s1):
        s1 = s1.drop_duplicates("FE").sort_values("FE")
        bil = fw
        b1 = ultima_pub(bil).drop_duplicates("FE").set_index("FE") if len(bil) else pd.DataFrame()
        sicep = {"publicacion": fecha(s1["FP"].max()), "x": [mes_c(p) for p in s1["FE"].dt.to_period("M")],
                 **{k: [r(v, 1) for v in num(s1, c)] for k, c in (("ppp", "PPP"), ("p5", "Percentil5"), ("p95", "Percentil95"))},
                 "contratos": [int(v) if v == v else None for v in num(s1, "TotalContratos")],
                 "bilateral_ppp": [r(pd.to_numeric(b1["PPP"], errors="coerce").get(fe, np.nan), 1) if len(b1) else None for fe in s1["FE"]]}
    c1 = ultima_pub(sic_com)
    if len(c1) and sicep:
        c1 = c1.assign(mes=c1["FE"].dt.to_period("M"), ppp=num(c1, "PPP"), n=num(c1, "TotalContratos"))
        meses12 = sorted(c1["mes"].unique())[:12]          # primeros 12 meses de entrega de la última publicación
        comp = []
        for (cod, vinc), g in c1.groupby(["CodigoAgenteComprador", "TipoVinculacion"]):
            sm_ = g.drop_duplicates("mes").set_index("mes")
            comp.append({"c": cod, "n": nombres.get(cod, cod), "vinc": vinc,
                         "ppp": [r(sm_["ppp"].get(p, np.nan), 1) for p in meses12],
                         "contratos": [int(v) if v == v else None for v in (sm_["n"].get(p, np.nan) for p in meses12)]})
        sicep["comercializadores"] = comp
        sicep["meses12"] = [mes_c(p) for p in meses12]
    h1 = ultima_pub(sic_h)
    if len(h1) and sicep:
        h1 = h1.assign(hora=pd.to_numeric(h1["Hora"], errors="coerce"), ppp=num(h1, "PPP"), p5=num(h1, "Percentil5"), p95=num(h1, "Percentil95"))
        prim = h1[h1["FE"] == h1["FE"].min()].groupby("hora")[["ppp", "p5", "p95"]].mean().reindex(range(24))
        doce = h1.groupby("hora")["ppp"].mean().reindex(range(24))
        sicep["horario"] = {"mes": mes_c(h1["FE"].min().to_period("M")), "ppp": [r(v, 1) for v in prim["ppp"]],
                            "p5": [r(v, 1) for v in prim["p5"]], "p95": [r(v, 1) for v in prim["p95"]],
                            "ppp12": [r(v, 1) for v in doce], "meses": int(h1["FE"].dt.to_period("M").nunique())}

    # ---------------- pronóstico del CND frente a la demanda real (horario)
    cnd = {}
    if len(pron):
        pr = pron.assign(FP=pd.to_datetime(pron["FechaPublicacion"]), FH=pd.to_datetime(pron["FechaHora"]), v=num(pron, "PronDem"))
        pr = pr.sort_values("FP").drop_duplicates(["FH", "CodigoAreaOperativa"], keep="last")      # última publicación de cada hora
        ph_ = pr.groupby("FH")["v"].sum(min_count=1) / 1000                                        # MWh
        # demanda real horaria: Sinergox (DemaReal) y, para las horas posteriores, SIMEM (Demanda real nacional, 14fabb)
        rh = pd.Series(dtype=float)
        if len(real_h):
            hc = [c for c in real_h.columns if c.startswith("h")]
            rr = real_h.melt(id_vars="Date", value_vars=hc, var_name="h", value_name="v").dropna()
            rr["FH"] = rr["Date"] + pd.to_timedelta(rr["h"].str[1:].astype(int) - 1, unit="h")
            rh = rr.set_index("FH")["v"].sort_index() / 1000
        # un día cuya demanda real horaria suma menos del 90% de la demanda del SIN del mismo día es una publicación parcial: se descarta
        if len(rh) and len(dem):
            sin_d = dem.groupby("Date")["valor"].sum() / 1000
            tot_d = rh.groupby(rh.index.normalize()).sum()
            parcial = [d for d, v in tot_d.items() if d in sin_d.index and v < 0.9 * sin_d[d]]
            rh = rh[~rh.index.normalize().isin(parcial)]
        fuente_real = "XM Sinergox (DemaReal)"
        ult_sin = rh.index.max() if len(rh) else pd.Timestamp(corte_d - timedelta(days=DIAS_CND))
        if ult_sin < ph_.index.max():
            sr = sm.dataset("14fabb", (ult_sin + pd.Timedelta(hours=1)).date(), corte_d)
            if len(sr):
                sr = sr[sr.get("CodigoVariable", "DdaReal") == "DdaReal"]
                sr = sr.assign(FH=pd.to_datetime(sr["FechaHora"]), v=num(sr, "Valor"))
                sr = sr.sort_values("Version").drop_duplicates(["FH", "CodigoSICAgente", "TipoMercado"], keep="last")
                extra = sr.groupby("FH")["v"].sum(min_count=1) / 1000
                extra = extra[extra.index > ult_sin]
                if len(extra):
                    rh = pd.concat([rh, extra]).sort_index()
                    fuente_real = "XM Sinergox (DemaReal) y, desde " + fecha(extra.index.min()) + ", SIMEM (Demanda real nacional)"
        cnd = SEC.cnd_mensual(pron, rh)        # SIMEM publica el día 1 de cada mes el pronóstico horario del mes anterior
        if cnd:
            cnd["fuente_real"] = fuente_real

    # ---------------- banderas de pruebas de disponibilidad (SIMEM)
    pruebas = {}
    dias_p = pd.date_range(pd.Timestamp(corte_d - timedelta(days=DIAS_TERMICAS - 1)), pd.Timestamp(corte_d), freq="D")
    if len(ban_ag):
        b = ban_ag.assign(FH=pd.to_datetime(ban_ag["FechaHora"]))
        b = b.sort_values("Version").drop_duplicates(["FH", "CodigoPlanta"], keep="last")
        pub_p = set(b["FH"].dt.normalize())
        bp = b[b["ValorTexto"].astype(str).str.contains("prueba programada", case=False) & ~b["ValorTexto"].astype(str).str.contains("sin pruebas", case=False)]
        bp = bp.assign(dia=bp["FH"].dt.normalize())
        n_pl = bp.groupby("dia")["CodigoPlanta"].nunique()
        n_h = bp.groupby("dia").size()
        pc = bp.groupby("CodigoPlanta").agg(horas=("FH", "size"), dias=("dia", "nunique"), ultima=("FH", "max"))
        pcnd = pd.DataFrame()
        if len(ban_cnd):
            bc = ban_cnd.assign(FH=pd.to_datetime(ban_cnd["FechaHora"]))
            bc = bc.sort_values("Version").drop_duplicates(["FH", "CodigoPlanta"], keep="last")
            bc = bc[~bc["ValorTexto"].astype(str).str.fullmatch("SinEvento", case=False)]
            pcnd = bc.groupby(["CodigoPlanta", "ValorTexto"]).size().unstack(fill_value=0)
            pruebas["cnd_estados"] = {str(k): int(v) for k, v in bc["ValorTexto"].value_counts().items()}
            pruebas["cnd_ultima"] = fecha(bc["FH"].max()) if len(bc) else None
            pruebas["cnd_desde"] = fecha(corte_d - timedelta(days=365))
        codigos = sorted(set(pc.index) | set(pcnd.index))
        info = rec.drop_duplicates("Code").set_index("Code")
        pruebas.update({
            "x": [d.strftime("%Y-%m-%d") for d in dias_p],
            "n_plantas": [int(n_pl.get(d, 0)) if d in pub_p else None for d in dias_p],
            "horas": [int(n_h.get(d, 0)) if d in pub_p else None for d in dias_p],
            "plantas": [{"c": c, "n": str(info["Name"].get(c, c)), "ag": nombres.get(str(info["CompanyCode"].get(c, "")), str(info["CompanyCode"].get(c, ""))),
                         "tec": str(info["tec"].get(c, "Sin clasificar")),
                         "horas": int(pc["horas"].get(c, 0)), "dias": int(pc["dias"].get(c, 0)),
                         "ultima": fecha(pc["ultima"].get(c)) if c in pc.index else None,
                         "cnd": {str(k): int(v) for k, v in (pcnd.loc[c].items() if c in pcnd.index else []) if v}} for c in codigos],
        })

    # ---------------- UPME
    # Sinergox publica los escenarios bajo, medio y alto a pocos meses; SIMEM (c10ec7, DemandaUPME) publica el escenario medio
    # de la última proyección de la UPME a 60 meses. El medio se arma con Sinergox donde existe y se extiende con SIMEM.
    U = {e: (u.set_index(u["Date"].dt.to_period("M"))["valor"] * GWH) if len(u) else pd.Series(dtype=float) for e, u in upme.items()}
    U_SM, pub_upme_sm = pd.Series(dtype=float), None
    if not upme_sm.empty and {"FechaProyectada", "DemandaUPME"} <= set(upme_sm.columns):
        t = upme_sm[upme_sm["CodigoDuracion"] == "P1M"] if "CodigoDuracion" in upme_sm.columns else upme_sm
        orden = [c for c in ("FechaPrcjDem", "FechaPublicacionCttos") if c in t.columns]
        t = t.sort_values(orden).drop_duplicates("FechaProyectada", keep="last")          # última proyección por mes
        U_SM = pd.Series(pd.to_numeric(t["DemandaUPME"], errors="coerce").values,
                         index=pd.to_datetime(t["FechaProyectada"]).dt.to_period("M")).sort_index().dropna()
        pub_upme_sm = fecha(pd.to_datetime(t["FechaPrcjDem"]).max()) if "FechaPrcjDem" in t.columns else None
    medio = U["Medio"].copy()
    nuevos = [p for p in U_SM.index if pd.isna(medio.get(p, np.nan))]
    medio = pd.concat([medio, U_SM[nuevos]]).sort_index()
    fuente_medio = {p: ("SIMEM" if p in nuevos else "Sinergox") for p in medio.index}
    comunes = [p for p in U_SM.index if p not in nuevos]
    dif_upme = max((abs(U_SM[p] / U["Medio"][p] - 1) * 100 for p in comunes), default=np.nan)   # control: ¿SIMEM = escenario medio?
    u_fin = medio.index.max() if len(medio) else mf
    idx_u = pd.period_range(mf - 11, min(mf + 60, u_fin), freq="M")
    u_med = medio.get(mf, np.nan)
    prox12 = medio.reindex(pd.period_range(mf + 1, mf + 12, freq="M"))
    upme12 = float(prox12.sum()) if prox12.notna().all() else np.nan
    dev_upme = var_pct(DEM.get(mf, np.nan), u_med)

    # ---------------- precios de escasez (todas las métricas publicadas)
    esc_d = {m: (df.assign(f=df["Date"].dt.strftime("%Y-%m-%d")).groupby("f")["valor"].mean() if len(df) else pd.Series(dtype=float))
             for m, df in esc_todos.items()}
    esc_m = {m: mensual(df, how="mean", completo=True) for m, df in esc_todos.items()}

    # ---------------- restricciones por kWh de demanda comercial (RestAliv y RestSinAliv ÷ DemaCome)
    RSA = mensual(rsa, escala=MILMILL, completo=True)
    por_kwh = lambda S, p: S.get(p, np.nan) * 1000 / DCOM.get(p, np.nan)     # miles de millones COP / GWh -> $/kWh

    # ---------------- demanda real
    DR = {k: mensual(v, escala=GWH, completo=True) for k, v in dreal.items()}
    DR["otros"] = DR["total"] - DR["reg"].reindex(DR["total"].index) - DR["noreg"].reindex(DR["total"].index)
    dr_dia = dreal["total"][dreal["total"]["Date"] >= d13]

    # ---------------- generación de seguridad
    gs2 = gseg.merge(rec[["Code", "Name", "CompanyCode", "tec", "fuente"]], left_on="codigo", right_on="Code", how="left")
    gs2 = gs2.assign(gwh=gs2["valor"] * GWH, mes=gs2["Date"].dt.to_period("M"))
    gs2.attrs["metrica"] = "GeneSeguridad (Recurso)"
    GSEG = mensual(gs2, "gwh", completo=True)
    gs2 = gs2[gs2["mes"].isin(meses_completos(gs2))]
    seg_pl = gs2[gs2["mes"].isin(meses)].groupby(["codigo", "mes"])["gwh"].sum().unstack().reindex(columns=idx12)
    info = rec.set_index("Code")
    plantas_seg = [{"c": c, "n": str(info["Name"].get(c, c)), "ag": nombres.get(str(info["CompanyCode"].get(c, "")), str(info["CompanyCode"].get(c, ""))),
                    "tec": str(info["tec"].get(c, "Sin clasificar")), "gwh": [r(v, 2) for v in seg_pl.loc[c]]}
                   for c in seg_pl.index if np.nansum(seg_pl.loc[c].values) > 0]

    # ---------------- generación real por tecnología
    gtec = g12.assign(mes=g12["Date"].dt.to_period("M")).groupby(["mes", "tec"])["gwh"].sum().unstack(fill_value=0).reindex(idx12)
    TEC_ORDEN = ["Hidráulica", "Térmica", "Solar", "Eólica", "Cogeneración"]
    tecs = [t for t in TEC_ORDEN + [c for c in gtec.columns if c not in TEC_ORDEN] if t in gtec.columns and gtec[t].sum() > 0]
    tec_mes = (gtec.loc[mf] / gtec.loc[mf].sum() * 100) if mf in gtec.index else pd.Series(dtype=float)
    gi_t = gi.merge(rec[["Code", "tec"]], left_on="codigo", right_on="Code", how="left", suffixes=("", "_r"))
    gi_t = gi_t.assign(mes=gi_t["Date"].dt.to_period("M"), tec=gi_t["tec"].fillna("Sin clasificar"))
    gi_t = solo_completos(gi_t[gi_t["mes"].isin(meses)], "GeneIdea (Recurso)")
    gitec = gi_t.groupby(["mes", "tec"])["gwh"].sum().unstack(fill_value=0).reindex(idx12)
    gitec = gitec[[t for t in gitec.columns if gitec[t].sum() > 0]]

    # ---------------- disponibilidad real (MW promedio) y capacidad efectiva neta
    dd = disp.merge(rec[["Code", "Name", "CompanyCode", "tec", "fuente"]], left_on="codigo", right_on="Code", how="left")
    dd = dd.assign(mes=dd["Date"].dt.to_period("M"), tec=dd["tec"].fillna("Sin clasificar"))
    disp_pl = dd.groupby(["codigo", "mes"])["valor"].mean().unstack().reindex(columns=idx12) / 1000
    disp_pl = disp_pl.where(pd.DataFrame({m: [m in meses_completos(disp)] * len(disp_pl) for m in idx12}, index=disp_pl.index))
    tec_pl = info["tec"].reindex(disp_pl.index).fillna("Sin clasificar")
    disp_tec = disp_pl.groupby(tec_pl).sum(min_count=1).T          # suma de los promedios mensuales de cada planta (MW)
    cap_ult = cap.sort_values("Date").drop_duplicates("codigo", keep="last").set_index("codigo")["valor"] / 1000 if len(cap) else pd.Series(dtype=float)
    cap_fecha = fecha(cap["Date"].max()) if len(cap) else None
    gen_pl = g12.assign(mes=g12["Date"].dt.to_period("M")).groupby(["codigo", "mes"])["gwh"].sum().unstack().reindex(columns=idx12)
    plantas_disp = []
    for c in disp_pl.index:
        v = disp_pl.loc[c]
        if not np.isfinite(v.values.astype(float)).any():
            continue
        plantas_disp.append({"c": c, "n": str(info["Name"].get(c, c)),
                             "ag": nombres.get(str(info["CompanyCode"].get(c, "")), str(info["CompanyCode"].get(c, ""))),
                             "tec": str(info["tec"].get(c, "Sin clasificar")), "fuente": str(info["fuente"].get(c, "")),
                             "cap": r(cap_ult.get(c, np.nan), 1), "disp": [r(x, 1) for x in v],
                             "gen": [r(x, 1) for x in gen_pl.loc[c]] if c in gen_pl.index else [None] * 12})
    disp_tot_mes = disp_tec.loc[mf].sum() if mf in disp_tec.index else np.nan
    rep = disp_pl[mf].notna() if mf in disp_pl.columns else pd.Series(dtype=bool)
    n_rep, cap_rep = int(rep.sum()), cap_ult.reindex(disp_pl.index[rep]).sum() if len(rep) else np.nan

    # ---------------- últimos días (series diarias tal como las publica XM; sin completar días faltantes)
    dias_r = pd.date_range(pd.Timestamp(d_ini), pd.Timestamp(corte_d), freq="D")
    xr = [d.strftime("%Y-%m-%d") for d in dias_r]
    por_dia = lambda df, col="valor", esc=1.0, dec=1: [r(v * esc, dec) for v in df.groupby("Date")[col].sum().reindex(dias_r).values] if len(df) else [None] * len(dias_r)
    ultimo_dia = lambda df: fecha(df["Date"].max()) if len(df) else None
    pb_r = pb.set_index("Date").reindex(dias_r)
    vol_r = vol.set_index("Date")["pct"].reindex(dias_r)
    apo_r, med_r = apo.groupby("Date")["valor"].sum().reindex(dias_r), med.groupby("Date")["valor"].sum().reindex(dias_r)
    pref = lambda df: df.merge(rec[["Code", "tec"]], left_on="codigo", right_on="Code", how="left").assign(tec=lambda d: d["tec"].fillna("Sin clasificar"))
    dr_r, gr_r, sr_r = pref(disp_r), pref(gen_r), pref(seg_r)
    tabla_dia = lambda df, esc, dec: {t: [r(v * esc, dec) if v == v else None for v in fila]
                                      for t, fila in df.groupby(["tec", "Date"])["valor"].sum().unstack().reindex(columns=dias_r).iterrows()} if len(df) else {}
    disp_dia_pl = dr_r.groupby(["codigo", "Date"])["valor"].mean().unstack().reindex(columns=dias_r) / 1000 if len(dr_r) else pd.DataFrame()
    gen_dia_pl = gr_r.groupby(["codigo", "Date"])["valor"].sum().unstack().reindex(columns=dias_r) if len(gr_r) else pd.DataFrame()
    seg_dia_pl = sr_r.groupby(["codigo", "Date"])["valor"].sum().unstack().reindex(columns=dias_r) if len(sr_r) else pd.DataFrame()
    cap_r_ult = cap_r.sort_values("Date").drop_duplicates("codigo", keep="last").set_index("codigo")["valor"] / 1000 if len(cap_r) else cap_ult
    ofe_pl = ofe.groupby(["codigo", "Date"])["valor"].mean().unstack().reindex(columns=dias_r) if len(ofe) else pd.DataFrame()
    horas_dia = lambda df, esc, dec: ({d.strftime("%Y-%m-%d"): [r(v * esc, dec) for v in fila.values]
                                       for d, fila in df.groupby("Date")[[c for c in df.columns if c.startswith("h")]].sum(min_count=1).iterrows()}
                                      if len(df) else {})
    lista = lambda fila, esc, dec: [r(v * esc, dec) if v == v else None for v in fila]
    plantas_r = []
    for c in disp_dia_pl.index:
        v = disp_dia_pl.loc[c]
        if not np.isfinite(v.values.astype(float)).any():
            continue
        plantas_r.append({"c": c, "n": str(info["Name"].get(c, c)),
                          "ag": nombres.get(str(info["CompanyCode"].get(c, "")), str(info["CompanyCode"].get(c, ""))),
                          "tec": str(info["tec"].get(c, "Sin clasificar")), "cap": r(cap_r_ult.get(c, np.nan), 1),
                          "disp": lista(v.values, 1, 1),
                          "gen": lista(gen_dia_pl.loc[c].values, 1 / 24000, 1) if c in gen_dia_pl.index else [None] * len(dias_r),
                          "seg": lista(seg_dia_pl.loc[c].values, GWH, 3) if c in seg_dia_pl.index else [None] * len(dias_r),
                          "ofe": lista(ofe_pl.loc[c].values, 1, 1) if c in ofe_pl.index else [None] * len(dias_r)})
    reciente = {
        "x": xr, "dias": DIAS_RECIENTES,
        "ultimo": {"precio": ultimo_dia(pb), "demanda": ultimo_dia(dem), "generacion": ultimo_dia(gen), "embalse": ultimo_dia(vol),
                   "aportes": ultimo_dia(apo), "disponibilidad": ultimo_dia(disp_r), "gen_recurso": ultimo_dia(gen_r),
                   "seguridad": ultimo_dia(seg_r), "capacidad": ultimo_dia(cap_r)},
        "precio": [r(v, 1) for v in pb_r["valor"]], "max_h": [r(v, 1) for v in pb_r["max_h"]],
        "escasez": {m: [r(esc_d[m].get(f, np.nan), 1) for f in xr] for m in ESCASEZ},
        "demanda": por_dia(dem, esc=GWH, dec=2), "generacion": por_dia(gen, esc=GWH, dec=2),
        "embalse": [r(v, 1) for v in vol_r], "aportes_pct": [r(a / m * 100, 0) if m else None for a, m in zip(apo_r, med_r)],
        "aportes": [r(v * GWH, 1) for v in apo_r],
        "disp_tec": tabla_dia(dr_r.groupby(["Date", "tec", "codigo"])["valor"].mean().reset_index() if len(dr_r) else dr_r, 1 / 1000, 0),
        "gen_tec": tabla_dia(gr_r, GWH, 2), "seg_total": por_dia(seg_r, esc=GWH, dec=2),
        "plantas": plantas_r,
        "precio_horario": horas_dia(ph, 1, 1), "gen_horaria": horas_dia(gh, 1 / 1000, 0), "max_oferta_horaria": horas_dia(mo, 1, 1),
        "con_ofertas": bool(len(ofe)),
    }

    # ---------------- seguimiento diario a la generación térmica despachada centralmente
    # térmicas despachadas centralmente: tipo térmico con generación programada en el despacho (GeneProgDesp) en la ventana
    cod_t = set(rec.loc[rec["tec"] == "Térmica", "Code"]) & (set(gpd_r["codigo"]) if len(gpd_r) else set())
    dias_t = pd.date_range(pd.Timestamp(t_ini), pd.Timestamp(corte_d), freq="D")
    term = lambda df: df[df["codigo"].isin(cod_t)] if len(df) else df
    gt_, gi_, gp_, gf_, dp_, en_, oe_, ca_ = (term(x) for x in (gen_r, gid_r, gpd_r, gfm_r, disp_r, enf_r, oef_r, cap_t))
    def dia_sum(df, esc=GWH, dec=1, completo=False):
        if not len(df):
            return [None] * len(dias_t)
        g = df.groupby("Date")["valor"].sum(min_count=1).reindex(dias_t)
        if completo:                     # día con menos recursos publicados que el máximo de la ventana: publicación parcial, sin dato
            n = df.groupby("Date")["codigo"].nunique().reindex(dias_t)
            g = g.where(n >= n.max())
        return [r(v * esc, dec) for v in g.values]
    def dia_n(df):                       # recursos con valor > 0 en el día; vacío si XM no publicó el día
        if not len(df):
            return [None] * len(dias_t)
        pub = set(df["Date"])
        n = df[df["valor"] > 0].groupby("Date")["codigo"].nunique()
        return [int(n.get(d, 0)) if d in pub else None for d in dias_t]
    pl_t = []
    for c in sorted(set(gt_["codigo"]) | set(gi_["codigo"]) | set(gf_["codigo"]) if len(gt_) else []):
        serie_pl = lambda df, esc=GWH, dec=3: ([r(v * esc, dec) for v in df[df["codigo"] == c].groupby("Date")["valor"].sum(min_count=1).reindex(dias_t).values]
                                             if len(df) else [None] * len(dias_t))
        pl_t.append({"c": c, "n": str(info["Name"].get(c, c)), "ag": nombres.get(str(info["CompanyCode"].get(c, "")), str(info["CompanyCode"].get(c, ""))),
                     "comb": str(info["fuente"].get(c, "")), "gen": serie_pl(gt_), "ideal": serie_pl(gi_), "fm": serie_pl(gf_), "prog": serie_pl(gp_)})
    termicas = {
        "x": [d.strftime("%Y-%m-%d") for d in dias_t],
        "disponibilidad": dia_sum(dp_, 24 / 1e6, 1), "capacidad": dia_sum(ca_, 24 / 1e6, 1),
        "enficc": dia_sum(en_, dec=1, completo=True), "oef": dia_sum(oe_, dec=1, completo=True),
        "n_generando": dia_n(gt_), "n_fuera_merito": dia_n(gf_), "n_ideal": dia_n(gi_), "n_disponibles": dia_n(dp_),
        "n_registradas": int(ca_[ca_["valor"] > 0]["codigo"].nunique()) if len(ca_) else None,
        "plantas": pl_t,
    }

    # ---------------- precio de bolsa ponderado y costo unitario de restricciones, diarios
    rest_d = cargos["rest"].groupby("Date")["valor"].sum(min_count=1)
    dcom_d = dcom.groupby("Date")["valor"].sum(min_count=1)
    cu_d = (rest_d / dcom_d).dropna()                                   # COP / kWh
    dias_rd = pd.date_range(d13, pd.Timestamp(corte_d), freq="D")
    ppp_d = ppp.groupby("Date")["valor"].mean() if len(ppp) else pd.Series(dtype=float)
    rest_diario = {"x": [d.strftime("%Y-%m-%d") for d in dias_rd], "ppp": [r(v, 1) for v in ppp_d.reindex(dias_rd).values],
                   "costo_unitario": [r(v, 2) for v in cu_d.reindex(dias_rd).values],
                   "ultimo_costo": fecha(cu_d.index.max()) if len(cu_d) else None, "ultimo_ppp": fecha(ppp_d.index.max()) if len(ppp_d) else None}

    # ---------------- cambios de costos de más de 3 veces frente al mes anterior (se señalan para validarlos, no se corrigen)
    saltos = []
    for k, nom in (("rest", "Restricciones aliviadas"), ("desv", "Desviaciones"), ("agc", "AGC")):
        for p in idx12:
            a, b = CAR[k].get(p, np.nan), CAR[k].get(p - 1, np.nan)
            if a > 0 and b > 0 and (a / b > 3 or a / b < 1 / 3):
                saltos.append({"mes": mes_c(p), "serie": nom, "factor": r(a / b, 2)})

    # ---------------- titulares (mismo tono que el informe)
    def signo(v, dec=1, u="%"):
        return fvar(v, dec, u) or "sin comparativo"
    mtxt = mes_c(mf)
    rest_mes = CAR["rest"].get(mf, np.nan)
    rest_unit = rest_mes * 1000 / DCOM.get(mf, np.nan)
    tit = {
        "tablero": f"Bolsa en {fnum(p_mes)} $/kWh en {mtxt} ({fnum(ratio)}% del precio de escasez de activación) y demanda del SIN "
                   f"{signo(vm(DEM)[2])} frente al año anterior; embalses en {fnum(e_mf, 1)}% al cierre del mes",
        "precio": f"El precio de bolsa promedió {fnum(p_mes, 1)} $/kWh en {mtxt}, {signo(p_aa)} frente al mismo mes de "
                  f"{mf.year - 1}; el máximo horario llegó a {fnum(max_h)} $/kWh",
        "estacionalidad": (f"En {mtxt} el precio estuvo {fnum(abs(var_pct(p_mes, hist_p)))}% "
                           f"{'por encima' if p_mes >= (hist_p or 0) else 'por debajo'} del promedio de {MESES_L[mf.month - 1]} de "
                           f"{mf.year - ANIOS_HISTORIA} a {mf.year - 1}"
                           if hist_p else "Sin historia suficiente para comparar el mes"),
        "contratos_mercado": (f"Contratos regulados a {fnum(REG.get(mf, np.nan), 1)} $/kWh en {mtxt}, "
                              f"{fnum(abs(p_mes - REG.get(mf, np.nan)))} $/kWh {'por debajo' if p_mes >= REG.get(mf, np.nan) else 'por encima'} de bolsa"
                              if not pd.isna(REG.get(mf, np.nan)) else
                              f"XM aún no publica completo el precio promedio de contratos de {mtxt}; el último mes con dato fue "
                              f"{mes_c(REG.dropna().index.max()) if REG.notna().any() else 'sin dato'}"),
        "futuro": (f"En la publicación de SIMEM del {fwd_pub}, los contratos entre agentes con entrega de {fwd_rango} promedian "
                   f"{fnum(fwd12)} $/kWh, {signo(var_pct(fwd12, p_mes))} frente a la bolsa de {mtxt}"
                   if not math.isnan(fwd12) else "SIMEM no publicó 12 meses de contratos con entrega futura"),
        "demanda": f"La demanda del SIN sumó {fnum(DEM.get(mf, np.nan))} GWh en {mtxt}, {signo(vm(DEM)[2])} frente al año anterior",
        "restricciones": f"Restricciones aliviadas por ${fnum(rest_mes, 1)} mil millones en {mtxt}, {fnum(rest_unit, 1)} $/kWh de demanda comercial",
        "embalses": f"Embalses en {fnum(e_mf, 1)}% al cierre de {mtxt}, {signo(e_mf - e_mf_aa, 1, 'pp')} frente a un año atrás",
        "aportes": f"Aportes al {fnum(a_mes)}% de la media histórica en {mtxt}; {bajo_media} de los últimos {n_apo} meses con dato estuvieron por debajo de la media",
        "bolsa": f"Compras en bolsa por {fnum(cbm)} GWh (${fnum(CBC.get(mf, np.nan))} mil millones) en {mtxt}, {signo(cb_aa)} anual",
        "contratos": (f"En {mtxt}, las compras en bolsa de los comercializadores equivalen al {fnum(EXP.get(mf, np.nan), 1)}% de la demanda comercial; "
                      f"cobertura: {fnum(COB.get(mf, np.nan), 1)}%"),
        "upme": ((f"La demanda del SIN de {mtxt} quedó {fnum(abs(dev_upme), 1)}% {'por debajo' if dev_upme < 0 else 'por encima'} del escenario medio de la UPME"
                  if not math.isnan(dev_upme) else "Sin proyección de la UPME para el mes")
                 + (f"; para los próximos 12 meses ({mes_c(mf + 1)} a {mes_c(mf + 12)}) ese escenario proyecta {fnum(upme12 / 1000, 1)} TWh, "
                    f"{signo(var_pct(upme12, DEM.reindex(idx12).sum(min_count=12)))} frente a los últimos 12 meses reales"
                    if not math.isnan(upme12) else "")),
    }

    seg_mes, gen_mes = GSEG.get(mf, np.nan), GEN.get(mf, np.nan)
    dr_mes = DR["total"].get(mf, np.nan)
    tit.update({
        "escasez": (f"En {mtxt} el precio de escasez de activación fue {fnum(esc_m['PrecEscaAct'].get(mf, np.nan), 1)} $/kWh y el ponderado "
                    f"{fnum(esc_m['PrecEscaPon'].get(mf, np.nan), 1)} $/kWh; el precio de bolsa del mes llegó al {fnum(ratio)}% del de activación"),
        "rest_tarifa": (f"En {mtxt} las restricciones aliviadas (RestAliv) equivalen a {fnum(por_kwh(CAR['rest'], mf), 1)} $/kWh de demanda comercial, "
                        f"{fnum(por_kwh(CAR['rest'], mf) / p_mes * 100, 1)}% del precio de bolsa del mes"),
        "demanda_real": (f"De la demanda real de {mtxt}, {fnum(DR['reg'].get(mf, np.nan) / dr_mes * 100, 1)}% fue del mercado regulado y "
                         f"{fnum(DR['noreg'].get(mf, np.nan) / dr_mes * 100, 1)}% del no regulado; el {fnum(DR['otros'].get(mf, np.nan) / dr_mes * 100, 1)}% "
                         f"restante XM no lo desagrega en esas dos métricas"),
        "seguridad": (f"En {mtxt} la generación de seguridad sumó {fnum(seg_mes)} GWh, {fnum(seg_mes / gen_mes * 100, 1)}% de la generación real "
                      f"del sistema"),
        "tecnologia": f"Generación real de {mtxt} por tecnología: " + ", ".join(f"{t.lower()} {fnum(v, 1)}%" for t, v in tec_mes.sort_values(ascending=False).items() if v >= 0.05),
        "disponibilidad": (f"Disponibilidad real promedio de {fnum(disp_tot_mes)} MW en {mtxt}, sumada sobre las {n_rep} plantas con DispoReal ese mes"
                           + (f"; la capacidad efectiva neta de esas plantas al {cap_fecha} es {fnum(cap_rep)} MW" if cap_fecha else "")),
    })

    # un titular nunca muestra «n.d.»: si le falta una cifra del mes, dice qué falta publicar
    FALTA = {"restricciones": "las restricciones aliviadas", "rest_tarifa": "las restricciones aliviadas",
             "bolsa": "el valor de las compras en bolsa", "contratos": "las compras en bolsa de los comercializadores",
             "contratos_mercado": "el precio promedio de contratos", "seguridad": "la generación de seguridad",
             "demanda_real": "la demanda real", "demanda": "la demanda del SIN", "aportes": "los aportes hídricos",
             "escasez": "los precios de escasez", "precio": "el precio de bolsa", "tecnologia": "la generación por tecnología",
             "disponibilidad": "la disponibilidad real", "embalses": "el volumen de los embalses", "upme": "la proyección de la UPME"}
    concuerda = {"el": "completo", "la": "completa", "los": "completos", "las": "completas"}
    for k, t in list(tit.items()):
        if "n.d." in t:
            que = FALTA.get(k, "el dato")
            tit[k] = f"XM aún no publica {concuerda[que.split(' ')[0]]} {que} de {mtxt}"

    kpis = [
        {"horizonte": "mes", "rotulo": f"Precio de bolsa {mtxt}", "valor": fnum(p_mes), "unidad": "$/kWh",
         "variacion": f"{signo(p_mm)} frente al mes anterior", "nota": f"{signo(p_aa)} frente a {mes_c(mf - 12)}"},
        {"horizonte": "mes", "rotulo": "Precio promedio de 12 meses", "valor": fnum(p12), "unidad": "$/kWh",
         "variacion": f"{signo(var_pct(p12, p12_ant))} frente al año anterior", "nota": f"Máximo horario de {mtxt}: {fnum(max_h)} $/kWh"},
        {"horizonte": "futuro", "rotulo": f"Contratos con entrega futura, {fwd_rango or 'próximos 12 meses'}", "valor": fnum(fwd12), "unidad": "$/kWh",
         "variacion": f"{signo(var_pct(fwd12, p_mes))} frente a la bolsa de {mtxt}",
         "nota": f"Contratos entre agentes, SIMEM, publicación del {fwd_pub}" if fwd_pub else "SIMEM no publicó 12 meses de entrega"},
        {"horizonte": "mes", "rotulo": f"Embalses del SIN al cierre de {mtxt}", "valor": fnum(e_mf, 1), "unidad": "%",
         "variacion": f"{signo(e_mf - e_mf_aa, 1, 'pp')} frente a un año atrás",
         "nota": f"Volumen útil al {fecha(e_mf_fecha)}"},
        {"horizonte": "mes", "rotulo": f"Aportes hídricos {mtxt}", "valor": fnum(a_mes), "unidad": "% de la media",
         "variacion": f"12 meses: {fnum(a12, 1)}% de la media", "nota": f"{bajo_media} de {n_apo} meses por debajo de la media"},
        {"horizonte": "mes", "rotulo": "Demanda del SIN, 12 meses", "valor": fnum(d_tot / 1000, 1), "unidad": "TWh",
         "variacion": f"{signo(d_var)} frente al año anterior", "nota": f"{mtxt}: {signo(vm(DEM)[2])} anual"},
        {"horizonte": "mes", "rotulo": "Compras en bolsa, 12 meses", "valor": fnum(cb_tot / 1000, 1), "unidad": "TWh",
         "variacion": f"{signo(cb_var)} frente al año anterior", "nota": f"{mtxt}: {signo(cb_aa)} anual"},
        {"horizonte": "mes", "rotulo": f"Cobertura de la demanda comercial, {mtxt}", "valor": fnum(COB.get(mf, np.nan), 1), "unidad": "%",
         "variacion": f"12 meses: {fnum(cob12, 1)}%", "nota": "100% − compras en bolsa de comercializadores ÷ demanda comercial"},
    ]
    ult_p = pb.dropna(subset=["valor"]).iloc[-1] if len(pb) else None
    ultimo = {"fecha": fecha(ult_p["Date"]) if ult_p is not None else None, "precio": r(ult_p["valor"], 1) if ult_p is not None else None,
              "embalse_fecha": fecha(e_fecha) if len(vol) else None, "embalse": r(e_pct, 1),
              "estatuto": condicion, "estatuto_fecha": cond_fecha}

    # ---------------- comparativos del último día publicado de cada serie (por fecha y por día de la semana)
    dia_s = lambda df, col="valor", how="sum", esc=1.0: (df.groupby("Date")[col].agg(how) * esc) if len(df) else pd.Series(dtype=float)
    tec_dia = lambda a, b, t: pd.concat([dia_s(x[x["tec"] == t], "gwh") for x in (a, b) if len(x)]).groupby(level=0).max() if len(a) or len(b) else pd.Series(dtype=float)
    gr_t = gr.assign(gwh=gr["gwh"]) if len(gr) else gr
    gen_r_t = gr_r.assign(gwh=gr_r["valor"] * GWH) if len(gr_r) else gr_r
    seg_hist = pd.concat([dia_s(gseg, esc=GWH), dia_s(seg_r, esc=GWH)]).groupby(level=0).max() if len(gseg) or len(seg_r) else pd.Series(dtype=float)
    apo_s, med_s = dia_s(apo), dia_s(med)
    comparativo = {
        "operativa": SEC.bloque_comparativo([
            ("demanda", "Demanda del SIN", "GWh", "pct", 1, "DemaSIN", dia_s(dem, esc=GWH)),
            ("generacion", "Generación real", "GWh", "pct", 1, "Gene", dia_s(gen, esc=GWH)),
            ("termica", "Generación térmica", "GWh", "pct", 1, "Gene por recurso", tec_dia(gr_t, gen_r_t, "Térmica")),
            ("hidraulica", "Generación hidráulica", "GWh", "pct", 1, "Gene por recurso", tec_dia(gr_t, gen_r_t, "Hidráulica")),
            ("seguridad", "Generación de seguridad", "GWh", "pct", 1, "GeneSeguridad", seg_hist),
            ("embalse", "Volumen útil de los embalses", "%", "pp", 1, "PorcVoluUtilDiar", vol.set_index("Date")["pct"]),
            ("aportes", "Aportes hídricos", "% de la media", "pp", 0, "AporEner ÷ AporEnerMediHist", (apo_s / med_s * 100).replace([np.inf, -np.inf], np.nan)),
        ]),
        "comercial": SEC.bloque_comparativo([
            ("precio", "Precio de bolsa, promedio aritmético", "$/kWh", "pct", 1, "PrecBolsNaci", pb.set_index("Date")["valor"]),
            ("ppp", "Precio de bolsa ponderado (PPP)", "$/kWh", "pct", 1, "PPPrecBolsNaci", dia_s(ppp, how="mean")),
            ("max_h", "Máximo precio horario", "$/kWh", "pct", 1, "PrecBolsNaci", pb.set_index("Date")["max_h"]),
            ("escasez", "Precio de escasez de activación", "$/kWh", "pct", 1, "PrecEscaAct", dia_s(esc_todos["PrecEscaAct"], how="mean")),
            ("restricciones", "Costo unitario de restricciones", "$/kWh", "pct", 2, "RestAliv ÷ DemaCome", cu_d),
        ]),
    }
    dias_op = pd.date_range(pd.Timestamp(d_ini), pd.Timestamp(date.today()), freq="D")
    operacion = {"intercambios": SEC.intercambios(expo, impo, dias_op), "dna": SEC.demanda_no_atendida(dna, dias_op),
                 "costo_marginal": SEC.costo_marginal(cm_desp, cm_redesp, dias_op)}
    bolsa_dia = SEC.bolsa_agentes(cb_dia, vb_dia, nombres, grupos, actividad)
    proyecciones = {"corto": SEC.corto_plazo(cp_balance, cp_embalse),
                    "mediano": SEC.mediano_plazo(mp["cmg"], mp["reservas"], mp["deficit"], mp["demanda"])}

    X12 = [mes_c(p) for p in idx12]
    return {
        "meta": {"generado": datetime.now(timezone(timedelta(hours=-5))).strftime("%Y-%m-%d %H:%M"),
                 "corte_diario": fecha(corte_d), "corte_tx": fecha(corte_tx), "mes": mtxt,
                 "corte_diario_iso": str(corte_d), "corte_tx_iso": str(corte_tx),
                 "futuro": {"desde": fwd_rango.split(" a ")[0] if fwd_rango else None, "publicacion": fwd_pub},
                 "periodo": f"{mes_l(meses[0])} a {mes_l(mf)}",
                 "incompletos": [{"metrica": m, "mes": mes_c(p), "dias": d, "dias_mes": t} for m, p, d, t in sorted(CONTROL["incompletos"])],
                 "mes_sostenido": sostenido,
                 "revision_tx": [{"mes": mes_c(p), "metrica": m, "fechas_faltantes": f} for p, ff in sorted(revision.items()) for m, f in ff.items()],
                 "fallas": list(getattr(xm, "fallas", [])) + list(getattr(sm, "fallas", [])),
                 "embalses_sin_agente": emb_sin_agente, "anios_historia": ANIOS_HISTORIA},
        "ultimo_dia": ultimo,
        "titulares": tit,
        "kpis": kpis,
        "precio": {
            "diario": {"x": [d.strftime("%Y-%m-%d") for d in pdia["Date"]], "bolsa": [r(v, 1) for v in pdia["valor"]],
                       "max_h": [r(v, 1) for v in pdia["max_h"]]},
            "mensual": {"x": X12, "actual": serie(P, idx12, 1), "anterior": aa(P, 1)},
            "kpis": [
                {"rotulo": f"Precio de bolsa {mtxt}", "valor": fnum(p_mes, 1), "unidad": "$/kWh", "variacion": f"{signo(p_aa)} anual"},
                {"rotulo": f"Máximo horario de {mtxt}", "valor": fnum(max_h), "unidad": "$/kWh", "variacion": f"Máximo de {mes_c(mf - 1)}: {fnum(max_h_ant)} $/kWh"},
                {"rotulo": "Bolsa ÷ precio de escasez de activación", "valor": fnum(ratio), "unidad": "%",
                 "variacion": f"Activación: {fnum(ESC.get(mf, np.nan), 1)}; ponderado: {fnum(esc_m['PrecEscaPon'].get(mf, np.nan), 1)} $/kWh"},
            ],
        },
        "estacionalidad": {"precio": est_p, "embalse": est_e, "anio": y0},
        "contratos_mercado": {"x": X12, "bolsa": serie(P, idx12, 1), "regulado": serie(REG, idx12, 1), "no_regulado": serie(NOREG, idx12, 1)},
        "demanda": {"x": X12, "actual": serie(DEM, idx12, 0), "anterior": aa(DEM),
                    "var": [r(var_pct(DEM.get(p, np.nan), DEM.get(p - 12, np.nan)), 1) for p in idx12],
                    "upme": {"x": [mes_c(p) for p in idx_u], "real": serie(DEM, idx_u, 0), "bajo": serie(U["Bajo"], idx_u, 0),
                             "medio": serie(medio, idx_u, 0), "alto": serie(U["Alto"], idx_u, 0),
                             "fuente_medio": [fuente_medio.get(p) for p in idx_u], "publicacion_simem": pub_upme_sm,
                             "dif_simem_sinergox_pct": r(dif_upme, 2)}},
        "escasez": {"nombres": ESCASEZ,
                    "diario": {m: [r(esc_d[m].get(f, np.nan), 1) for f in pdia["Date"].dt.strftime("%Y-%m-%d")] for m in ESCASEZ}},
        "rest_tarifa": {"x": X12, "bolsa": serie(P, idx12, 1),
                        "aliviadas": [r(por_kwh(CAR["rest"], p), 2) for p in idx12], "sin_alivio": [r(por_kwh(RSA, p), 2) for p in idx12]},
        "demanda_real": {"x": X12, "total": serie(DR["total"], idx12, 0), "anterior": aa(DR["total"]), "regulada": serie(DR["reg"], idx12, 0),
                         "no_regulada": serie(DR["noreg"], idx12, 0), "otros": serie(DR["otros"], idx12, 0),
                         "diario": {"x": [d.strftime("%Y-%m-%d") for d in dr_dia["Date"]], "v": [r(v * GWH, 2) for v in dr_dia["valor"]]}},
        "seguridad": {"x": X12, "seguridad": serie(GSEG, idx12, 1),
                      "pct": [r(GSEG.get(p, np.nan) / GEN.get(p, np.nan) * 100, 2) for p in idx12], "plantas": plantas_seg},
        "tecnologias": {"x": X12, "series": {t: serie(gtec[t], idx12, 0) for t in tecs},
                        "ideal": {t: serie(gitec[t], idx12, 0) for t in gitec.columns}},
        "disponibilidad": {"x": X12, "tecnologias": {t: serie(disp_tec[t], idx12, 0) for t in disp_tec.columns},
                           "plantas": plantas_disp, "cap_fecha": cap_fecha},
        "restricciones": {"x": X12, "rest": serie(CAR["rest"], idx12, 1), "desv": serie(CAR["desv"], idx12, 1), "agc": serie(CAR["agc"], idx12, 1),
                          "desv_dias": [int(desv_dias.get(p, 0)) for p in idx12], "saltos": saltos,
                          "puente": puente_restricciones(conc_r, idx12, RSA, CAR["rest"], mes_c)},
        "embalses": {"x": [d.strftime("%Y-%m-%d") for d in edia["Date"]], "actual": [r(v, 1) for v in edia["pct"]], "anterior": edia_aa,
                     "agentes": emb_rank, "condicion": condicion, "condicion_fecha": cond_fecha},
        "aportes": {"x": X12, "aportes": serie(APO, idx12, 0), "media": serie(MED, idx12, 0),
                    "pct": [r(APO.get(p, np.nan) / MED.get(p, np.nan) * 100, 0) for p in idx12]},
        "generacion": {"x": X12, "fuentes": {f: serie(gf[f], idx12, 0) for f in fuentes}},
        "reciente": reciente,
        "termicas": termicas,
        "rest_diario": rest_diario,
        "comparativo": comparativo,
        "operacion": operacion,
        "bolsa_dia": bolsa_dia,
        "proyecciones": proyecciones,
        "sicep": sicep,
        "cnd": cnd,
        "pruebas": pruebas,
        "agentes": agentes_x,
        "bolsa": {"x": X12, "gwh": serie(CBS, idx12, 0), "cop": serie(CBC, idx12, 1)},
        "contratos": {"x": X12, "demanda": serie(DCOM, idx12, 0), "cobertura": serie(COB, idx12, 1),
                      "bolsa_com": [r(EXP.get(p, np.nan) * DCOM.get(p, np.nan) / 100, 0) for p in idx12]},
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fin", type=date.fromisoformat, help="último día del periodo (por defecto, último mes completo publicado)")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    datos = construir(XM(), SIMEM(), a.fin, piso=None if a.fin else piso_publicado(SALIDA / "mem.json"))
    validar(datos)                     # si falta una serie clave, la tarea falla y queda publicado el JSON anterior
    SALIDA.mkdir(parents=True, exist_ok=True)
    (SALIDA / "mem.json").write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log.info("docs/data/mem.json · %s", datos["meta"]["generado"])


if __name__ == "__main__":
    main()

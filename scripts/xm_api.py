"""Clientes de las API públicas de XM: Sinergox (servapibi.xm.com.co) y SIMEM (simem.co).

Sinergox: POST https://servapibi.xm.com.co/{hourly|daily|monthly|lists} con
{"MetricId", "StartDate", "EndDate", "Entity", "Filter"}; el rango se parte en tramos mensuales (mismo protocolo que
pydataxm.ReadDB). SIMEM: GET https://www.simem.co/backend-files/api/PublicData?startDate&endDate&datasetId
(result.records). Ninguna de las dos pide credenciales.
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

log = logging.getLogger(__name__)

URL_XM = "https://servapibi.xm.com.co"
URL_SIMEM = "https://www.simem.co/backend-files/api/PublicData"


def _vacio(*cols):
    """Tabla vacía con tipos correctos (la consulta no trajo datos)."""
    tipos = {"Date": "datetime64[ns]", "codigo": "object"}
    return pd.DataFrame({c: pd.Series(dtype=tipos.get(c, "float64")) for c in cols})


RUTAS = {"hourly": "HourlyEntities", "daily": "DailyEntities", "monthly": "MonthlyEntities"}
HORAS = [f"Values_Hour{h:02d}" for h in range(1, 25)]
# Segundos sin respuesta de Sinergox antes de reintentar, por intento. Algunas consultas se quedan colgadas y responden al
# repetirlas: los dos primeros intentos esperan poco y los demás mantienen el margen para una respuesta lenta pero válida.
ESPERAS_XM = (60, 60, 180, 180, 180)
MESES_SIN_CACHE = 4      # los últimos meses no se guardan: XM los reliquida y puede cambiarlos


def tramos(ini: date, fin: date, paso: int = 1) -> list[tuple[date, date]]:
    """[ini, fin] en tramos de `paso` meses."""
    out, cur = [], ini
    while cur <= fin:
        sig = (pd.Timestamp(cur).replace(day=1) + pd.DateOffset(months=paso)).date()
        out.append((cur, min(sig - timedelta(days=1), fin)))
        cur = sig
    return out


class XM:
    def __init__(self, hilos: int = 6, cache: str | os.PathLike | None = None):
        """cache: carpeta para guardar los tramos antiguos y completos de la entidad Sistema (por defecto, $XM_CACHE).
        Evita volver a descargar cada día los 5 años de historia, que es donde Sinergox más se demora."""
        self.hilos = hilos
        cache = cache if cache is not None else os.environ.get("XM_CACHE")
        self.cache = Path(cache) if cache else None
        self.fallas: list[dict] = []          # consultas sin respuesta tras los reintentos (no son vacíos de XM)
        self.s = requests.Session()
        self.s.headers.update({"Content-Type": "application/json", "Accept": "application/json"})

    def _post(self, ruta: str, cuerpo: dict) -> dict:
        for intento, espera in enumerate(ESPERAS_XM):
            try:
                r = self.s.post(f"{URL_XM}/{ruta}", json=cuerpo, timeout=espera)
                r.raise_for_status()
                return r.json()
            except (requests.RequestException, ValueError) as exc:
                log.warning("XM %s %s %s (%s); reintento %d", ruta, cuerpo.get("MetricId"), cuerpo.get("StartDate"), exc, intento + 1)
                time.sleep(2 ** intento)
        log.error("XM sin respuesta: %s", cuerpo)
        self.fallas.append({"fuente": "Sinergox", "metrica": f"{cuerpo.get('MetricId')} ({cuerpo.get('Entity')})",
                            "desde": cuerpo.get("StartDate"), "hasta": cuerpo.get("EndDate")})
        return {}

    def _archivo(self, ruta, metrica, entidad, a: date, b: date) -> Path | None:
        """Archivo de caché del tramo, solo para la entidad Sistema y meses ya estables."""
        if self.cache is None or entidad != "Sistema" or ruta not in ("hourly", "daily"):
            return None
        limite = (pd.Timestamp(date.today()).to_period("M") - MESES_SIN_CACHE).start_time.date()
        return self.cache / f"{ruta}_{metrica}_{a}_{b}.json.gz" if b < limite else None

    def tramo(self, ruta: str, metrica: str, entidad: str, a: date, b: date) -> pd.DataFrame:
        """Respuesta cruda de un tramo, aplanada como pydataxm (columnas Values_*, Value, Name, Date)."""
        arch = self._archivo(ruta, metrica, entidad, a, b)
        d = None
        if arch is not None and arch.exists():
            try:
                d = json.loads(gzip.decompress(arch.read_bytes()))
            except (OSError, ValueError):
                d = None
        if d is None:
            d = self._post(ruta, {"MetricId": metrica, "StartDate": str(a), "EndDate": str(b), "Entity": entidad, "Filter": []})
            fechas = {str(i.get("Date"))[:10] for i in d.get("Items") or []}
            if arch is not None and len(fechas) == (b - a).days + 1:        # solo respuestas con todos los días del tramo
                arch.parent.mkdir(parents=True, exist_ok=True)
                arch.write_bytes(gzip.compress(json.dumps(d).encode("utf-8")))
        items = d.get("Items") or []
        if not items:
            return pd.DataFrame()
        return pd.json_normalize(items, RUTAS[ruta], "Date", sep="_")

    def _rango(self, ruta, metrica, entidad, ini, fin) -> pd.DataFrame:
        with ThreadPoolExecutor(self.hilos) as ex:
            partes = list(ex.map(lambda t: self.tramo(ruta, metrica, entidad, *t), tramos(ini, fin)))
        partes = [p for p in partes if not p.empty]
        if not partes:
            return pd.DataFrame()
        df = pd.concat(partes, ignore_index=True)
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
        return df

    def horaria(self, metrica, entidad, ini, fin, agregacion="sum") -> pd.DataFrame:
        """-> [Date, codigo, valor, max_h, min_h] diario."""
        df = self._rango("hourly", metrica, entidad, ini, fin)
        if df.empty:
            return _vacio("Date", "codigo", "valor", "max_h", "min_h")
        h = df[[c for c in HORAS if c in df]].apply(pd.to_numeric, errors="coerce")
        out = pd.DataFrame({"Date": df["Date"], "codigo": df.get("Values_code", "Sistema"),
                            "valor": h.sum(axis=1, min_count=1) if agregacion == "sum" else h.mean(axis=1),
                            "max_h": h.max(axis=1), "min_h": h.min(axis=1)})
        out = out.dropna(subset=["valor"]).sort_values("Date").reset_index(drop=True)
        out.attrs["metrica"] = f"{metrica} ({entidad})"
        return out

    def horas(self, metrica, entidad, ini, fin) -> pd.DataFrame:
        """-> [Date, codigo, h01..h24] valores horarios tal como los publica XM."""
        df = self._rango("hourly", metrica, entidad, ini, fin)
        cols = [c for c in HORAS if c in df] if not df.empty else []
        if df.empty or not cols:
            return _vacio("Date", "codigo")
        h = df[cols].apply(pd.to_numeric, errors="coerce")
        h.columns = [f"h{i + 1:02d}" for i in range(len(cols))]
        out = pd.concat([df[["Date"]], pd.Series(df.get("Values_code", "Sistema"), index=df.index, name="codigo"), h], axis=1)
        return out.sort_values("Date").reset_index(drop=True)

    def diaria(self, metrica, entidad, ini, fin, ruta="daily") -> pd.DataFrame:
        """-> [Date, codigo, valor]."""
        df = self._rango(ruta, metrica, entidad, ini, fin)
        if df.empty:
            return _vacio("Date", "codigo", "valor")
        cod = df["Values_code"] if "Values_code" in df else df.get("Name", df.get("Code", pd.Series("Sistema", index=df.index)))
        val = df["Value"] if "Value" in df else df.get("Values_Value")
        out = pd.DataFrame({"Date": df["Date"], "codigo": cod, "valor": pd.to_numeric(val, errors="coerce")})
        out = out.dropna(subset=["valor"]).sort_values("Date").reset_index(drop=True)
        out.attrs["metrica"] = f"{metrica} ({entidad})"
        return out

    def mensual(self, metrica, entidad, ini, fin) -> pd.DataFrame:
        return self.diaria(metrica, entidad, ini, fin, ruta="monthly")

    def listado(self, metrica: str) -> pd.DataFrame:
        d = self._post("lists", {"MetricId": metrica, "Entity": "Sistema"})
        items = d.get("Items") or []
        if not items:
            return pd.DataFrame()
        df = pd.json_normalize(items, "ListEntities", "Date", sep="_")
        df.columns = [c.replace("Values_", "") for c in df.columns]
        return df

    def ultima_fecha(self, metrica: str, dias: int = 40) -> date | None:
        fin = date.today()
        ruta = "hourly" if metrica in ("PrecBolsNaci", "CompBolsNaciEner") else "daily"
        df = self._rango(ruta, metrica, "Sistema", fin - timedelta(days=dias), fin)
        return None if df.empty else df["Date"].max().date()


class SIMEM:
    def __init__(self):
        self.fallas: list[dict] = []
        self.s = requests.Session()
        self.s.headers.update({"Accept": "application/json"})

    def tramo(self, dataset: str, a: date, b: date) -> list:
        for intento in range(3):
            try:
                r = self.s.get(URL_SIMEM, params={"startDate": str(a), "endDate": str(b), "datasetId": dataset}, timeout=180)
                r.raise_for_status()
                return (r.json().get("result") or {}).get("records") or []
            except (requests.RequestException, ValueError) as exc:
                log.warning("SIMEM %s %s (%s); reintento %d", dataset, a, exc, intento + 1)
                time.sleep(2 ** intento)
        log.error("SIMEM sin respuesta: %s %s a %s", dataset, a, b)
        self.fallas.append({"fuente": "SIMEM", "metrica": dataset, "desde": str(a), "hasta": str(b)})
        return []

    def dataset(self, dataset: str, ini: date, fin: date, paso: int = 1) -> pd.DataFrame:
        regs = [r for a, b in tramos(ini, fin, paso) for r in self.tramo(dataset, a, b)]
        return pd.DataFrame(regs).drop_duplicates() if regs else pd.DataFrame()

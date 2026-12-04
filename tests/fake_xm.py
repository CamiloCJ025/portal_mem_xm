"""Dobles de prueba de las API de XM (Sinergox y SIMEM) con datos sintéticos y deterministas.

Devuelven las mismas columnas que scripts/xm_api.py para que construir() corra completo sin red.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

CORTE_DIARIO = date(2026, 11, 30)
CORTE_TX = date(2026, 10, 31)

AGENTES = pd.DataFrame({
    "Code": ["EPMG", "EPMC", "ENDG", "ISGG", "GECG", "ABCC"],
    "Name": ["Empresas Publicas de Medellin E.S.P.", "Empresas Publicas de Medellin E.S.P.", "Enel Colombia S.A. E.S.P.",
             "Isagen S.A. E.S.P.", "Gecelca S.A. E.S.P.", "Comercializadora ABC S.A.S."],
    "Activity": ["GENERACION", "COMERCIALIZACION", "GENERACION", "GENERACION", "GENERACION", "COMERCIALIZACION"],
})
RECURSOS = pd.DataFrame({
    "Code": ["GUAT", "PAGU", "TGEC", "TFLO", "SOL1"],
    "Name": ["GUATAPE", "PAGUA", "GECELCA 3", "TERMOFLORES 1", "SOLAR UNO"],
    "Type": ["HIDRAULICA", "HIDRAULICA", "TERMICA", "TERMICA", "SOLAR"],
    "CompanyCode": ["EPMG", "ENDG", "GECG", "ISGG", "ISGG"],
    "EnerSource": ["AGUA", "AGUA", "CARBON", "GAS", "RAD SOLAR"],
    "State": ["OPERACION"] * 5,
})
# valor por hora (las métricas horarias suman o promedian 24 valores iguales)
VALORES = {
    "PrecBolsNaci": 600.0, "MaxPrecOferNal": 900.0, "PrecPromContRegu": 330.0, "PrecPromContNoRegu": 320.0,
    "PrecEsca": 750.0, "PrecEscaAct": 1500.0, "PrecEscaMarg": 1500.0, "PrecEscaPon": 1000.0, "PrecEscaSup": 1500.0, "PrecEscaInf": 330.0,
    "PorcVoluUtilDiar": 0.75, "PPPrecBolsNaci": 610.0,
}
SIN_PUBLICAR: set = set()          # métricas que la prueba quiere vacías
HUECOS: dict = {}                  # métrica -> fechas que XM "no publicó"


def _dias(ini, fin, metrica):
    fin = min(pd.Timestamp(fin), pd.Timestamp(CORTE_TX if metrica in ("CompBolsNaciEner", "VentBolsNaciEner", "VentContEner",
                                                                          "CompContEner", "DemaCome", "CompBolsaNacMoneda",
                                                                          "RestAliv", "RestSinAliv", "DesvMoneda", "RespComerAGC",
                                                                          "PrecPromContRegu", "PrecPromContNoRegu")
                                                    else CORTE_DIARIO))
    d = pd.date_range(pd.Timestamp(ini), fin, freq="D")
    return d[~d.isin([pd.Timestamp(x) for x in HUECOS.get(metrica, [])])]


def _codigos(entidad):
    return {"Sistema": ["Sistema"], "Agente": list(AGENTES["Code"]), "Recurso": list(RECURSOS["Code"]) + ["XXX0"],   # XXX0: recurso que no está en ListadoRecursos
            "Embalse": ["PENOL", "AGREGADO BOGOTA", "EMBALSE NUEVO"]}[entidad]


def _hora(metrica, codigo, d):
    if metrica in VALORES:
        return VALORES[metrica]
    if codigo == "XXX0":
        return 0.0
    base = 1000.0 + 10 * (sum(map(ord, codigo)) % 7)
    if metrica == "RestAliv":            # salto de más de 3 veces en julio de 2026
        return 2e6 if d.month == 7 and d.year == 2026 else 8e6
    return base


class FakeXM:
    def __init__(self):
        self.llamadas, self.fallas = [], []

    def _filas(self, metrica, entidad, ini, fin):
        self.llamadas.append((metrica, entidad))
        if metrica in SIN_PUBLICAR:
            return []
        return [(d, c) for d in _dias(ini, fin, metrica) for c in _codigos(entidad)]

    def horaria(self, metrica, entidad, ini, fin, agregacion="sum"):
        f = self._filas(metrica, entidad, ini, fin)
        if not f:
            return pd.DataFrame({"Date": pd.Series(dtype="datetime64[ns]"), "codigo": pd.Series(dtype=object),
                                 "valor": pd.Series(dtype=float), "max_h": pd.Series(dtype=float), "min_h": pd.Series(dtype=float)})
        v = [_hora(metrica, c, d) * (24 if agregacion == "sum" else 1) for d, c in f]
        out = pd.DataFrame({"Date": [d for d, _ in f], "codigo": [c for _, c in f], "valor": v})
        out["max_h"] = out["valor"] / (24 if agregacion == "sum" else 1) * 1.5
        out["min_h"] = out["valor"] / (24 if agregacion == "sum" else 1) * 0.5
        out.attrs["metrica"] = f"{metrica} ({entidad})"
        return out

    def horas(self, metrica, entidad, ini, fin):
        f = self._filas(metrica, entidad, ini, fin)
        out = pd.DataFrame({"Date": [d for d, _ in f], "codigo": [c for _, c in f]})
        for h in range(24):
            out[f"h{h + 1:02d}"] = [_hora(metrica, c, d) for d, c in f] if f else pd.Series(dtype=float)
        return out

    def diaria(self, metrica, entidad, ini, fin, ruta="daily"):
        f = self._filas(metrica, entidad, ini, fin)
        if not f:
            return pd.DataFrame({"Date": pd.Series(dtype="datetime64[ns]"), "codigo": pd.Series(dtype=object), "valor": pd.Series(dtype=float)})
        v = [VALORES.get(metrica, 2e7 if entidad == "Embalse" else 5e5) for _ in f]
        if metrica == "CapaUtilDiarEner":
            v = [3e7 for _ in f]
        out = pd.DataFrame({"Date": [d for d, _ in f], "codigo": [c for _, c in f], "valor": v})
        out.attrs["metrica"] = f"{metrica} ({entidad})"
        return out

    def mensual(self, metrica, entidad, ini, fin):
        self.llamadas.append((metrica, entidad))
        if metrica.startswith("EscDemUPME"):
            fin = min(pd.Timestamp(fin), pd.Timestamp("2026-12-31"))           # Sinergox publica la UPME hasta dic-26
        m = pd.period_range(pd.Timestamp(ini), pd.Timestamp(fin), freq="M")
        return pd.DataFrame({"Date": [p.start_time for p in m], "codigo": "Sistema", "valor": 7.6e9})

    def listado(self, metrica):
        self.llamadas.append((metrica, "lists"))
        return (AGENTES if metrica == "ListadoAgentes" else RECURSOS).copy()

    def ultima_fecha(self, metrica, dias=40):
        return CORTE_TX if metrica == "CompBolsNaciEner" else CORTE_DIARIO


class FakeSIMEM:
    def __init__(self):
        self.llamadas, self.fallas = [], []

    def dataset(self, ds, ini, fin, paso=1):
        self.llamadas.append(ds)
        pub = "2026-12-01"
        meses = pd.period_range("2026-12", "2031-11", freq="M")            # SIMEM publica desde el mes siguiente a la publicación
        meses = [m for m in meses if pd.Timestamp(ini) <= m.start_time <= pd.Timestamp(fin)]
        if ds in ("178428", "48e773"):
            return pd.DataFrame({"FechaPublicacion": pub, "FechaProyectada": [str(m.start_time.date()) for m in meses], "CodigoDuracion": "P1M",
                                 "PPP": [400.0 + i for i in range(len(meses))], "PPS": 401.0, "Percentil5": 300.0, "Percentil95": 500.0,
                                 "PrecioMinimo": 250.0, "PrecioMaximo": 550.0, "TotalContratos": 10})
        if ds == "dac3c5":
            return pd.DataFrame({"FechaPublicacion": pub, "FechaProyectada": [str(m.start_time.date()) for m in meses[:12]],
                                 "CodigoDuracion": "P1M", "PPP": 410.0, "TotalContratos": 3, "CodigoAgenteComprador": "EPMC",
                                 "TipoVinculacion": "Vinculado"})
        if ds == "3cf0d1":
            return pd.DataFrame([{"FechaPublicacion": pub, "FechaProyectada": str(m.start_time.date()), "CodigoDuracion": "P1M",
                                  "Hora": h, "PPP": 400.0 + h, "Percentil5": 300.0, "Percentil95": 500.0} for m in meses[:12] for h in range(24)])
        if ds == "710e77":
            return pd.DataFrame({"Fecha": ["2024-01-01", "2025-01-01"], "ConvocatoriasAdjudicadas": [3, 4],
                                 "ContratosRegistrados": [30, 40], "AgentesAsignados": [5, 6]})
        if ds == "ebc2d1":
            return pd.DataFrame({"Fecha": ["2026-11-30"], "FechaPublicacion": ["2026-12-01"], "ResultadoEvaluacionEstatuto": ["Riesgo"]})
        if ds == "a016ba":
            h = pd.date_range(pd.Timestamp(ini), pd.Timestamp(fin) + pd.Timedelta(hours=23), freq="h")
            return pd.DataFrame({"FechaPublicacion": pub, "FechaHora": h.astype(str), "PronDem": 1050.0 * 1000, "CodigoAreaOperativa": "Are0002"})
        if ds == "c10ec7":                # cobertura fuera del SICEP: trae DemandaUPME (escenario medio) a 60 meses, varias publicaciones
            meses_u = [m for m in pd.period_range("2026-11", "2031-10", freq="M")
                       if pd.Timestamp(ini) <= m.start_time <= pd.Timestamp(fin)]
            filas = []
            for prc, pubc, extra in (("2026-09-01", "2026-10-01", 50.0), ("2026-10-01", "2026-11-01", 0.0)):   # la segunda es la vigente
                for m in meses_u:
                    filas.append({"FechaPublicacionCttos": pubc, "FechaPrcjDem": prc, "FechaProyectada": str(m.start_time.date()),
                                  "CodigoDuracion": "P1M", "DemandaUPME": 7600.0 + 10 * (m - pd.Period("2026-11", "M")).n + extra})
            return pd.DataFrame(filas)
        if ds == "35d7ef":                # conceptos adicionados a restricciones: un cargo y un alivio por día, con dos versiones
            d = pd.date_range(max(pd.Timestamp(ini), pd.Timestamp("2026-05-01")), pd.Timestamp(fin), freq="D")
            filas = [{"Fecha": str(x.date()), "CodigoVariable": c, "Valor": v * k, "Version": ver}
                     for x in d for c, v in (("DIRGT", 1e8), ("RENAL", -4e7)) for ver, k in ((1, 0.5), (2, 1.0))]
            return pd.DataFrame(filas)
        if ds in ("D387AB", "51fea2"):
            h = pd.date_range(pd.Timestamp(ini), pd.Timestamp(fin), freq="D")
            return pd.DataFrame({"FechaHora": h.astype(str), "CodigoPlanta": "TGEC", "Version": 1,
                                 "ValorTexto": "Prueba programada" if ds == "D387AB" else "SinEvento"})
        return pd.DataFrame()


def reiniciar():
    SIN_PUBLICAR.clear()
    HUECOS.clear()

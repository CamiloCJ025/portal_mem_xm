"""Pruebas de scripts/actualizar_datos.py y scripts/xm_api.py con datos sintéticos (sin red).

    python -m pytest tests
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pytest
import requests

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "tests")]

import actualizar_datos as A  # noqa: E402
import fake_xm  # noqa: E402
import xm_api  # noqa: E402


def construir(**kw):
    xm, sm = fake_xm.FakeXM(), fake_xm.FakeSIMEM()
    d = A.construir(xm, sm, None)
    json.dumps(d)
    return d, xm, sm


@pytest.fixture(autouse=True)
def limpio(monkeypatch):
    monkeypatch.setattr(A, "ESPERA_REINTENTO", 0)
    fake_xm.reiniciar()
    yield
    fake_xm.reiniciar()


@pytest.fixture(scope="module")
def base():
    fake_xm.reiniciar()
    return construir()


# ---------------------------------------------------------------- lectura correcta del mercado
def test_bolsa_frente_a_escasez_de_activacion(base):
    d, _, _ = base
    k = next(x for x in d["precio"]["kpis"] if "escasez" in x["rotulo"])
    assert "activación" in k["rotulo"]
    assert k["valor"] == "40"                       # 600 / 1.500
    assert "40% del precio de escasez de activación" in d["titulares"]["tablero"]


def test_escasez_solo_activacion_y_ponderado(base):
    d, xm, _ = base
    assert set(d["escasez"]["nombres"]) == {"PrecEscaAct", "PrecEscaPon"}
    pedidas = {m for m, _ in xm.llamadas}
    assert not pedidas & {"PrecEscaMarg", "PrecEscaSup", "PrecEscaInf"}
    assert "bolsa promedió" not in d["titulares"]["escasez"]


def test_curva_futura_en_titular_con_primeros_12_meses_publicados(base):
    d, _, _ = base
    t = d["titulares"]["futuro"]                     # la curva futura va en la banda «Proyecciones»
    assert "dic-26 a nov-27" in t and "promedia" in t


def test_tablero_tiene_indicador_de_contratos_futuros_y_no_generacion_12m(base):
    d, _, _ = base
    rot = [k["rotulo"] for k in d["kpis"]]
    assert not any(r.startswith("Generación del SIN") for r in rot)
    assert any("Contratos con entrega futura" in r for r in rot)
    assert all("seccion" not in k for k in d["kpis"])


def test_embalse_del_tablero_al_cierre_del_mes(base):
    d, _, _ = base
    k = next(x for x in d["kpis"] if x["rotulo"].startswith("Embalses"))
    assert "oct-26" in k["rotulo"] and "Estatuto" not in k["nota"]
    assert d["ultimo_dia"]["fecha"] == "30 de noviembre de 2026"
    assert d["ultimo_dia"]["precio"] == 600.0 and d["ultimo_dia"]["embalse"] == 75.0


def test_titulares_sin_cifras_repetidas_de_demanda_y_bolsa(base):
    d, _, _ = base
    t = d["titulares"]
    assert "bolsa promedió" not in t["rest_tarifa"]
    assert "GWh en oct-26" not in t["demanda_real"]
    assert "GWh)" not in t["seguridad"]


# ---------------------------------------------------------------- confianza en el dato
def test_xm_registra_las_consultas_que_fallan(monkeypatch):
    monkeypatch.setattr(xm_api.time, "sleep", lambda s: None)
    xm = xm_api.XM()
    def falla(*a, **k):
        raise requests.ConnectionError("sin red")
    monkeypatch.setattr(xm.s, "post", falla)
    assert xm.tramo("daily", "DemaSIN", "Sistema", date(2026, 10, 1), date(2026, 10, 31)).empty
    assert xm.fallas == [{"fuente": "Sinergox", "metrica": "DemaSIN (Sistema)", "desde": "2026-10-01", "hasta": "2026-10-31"}]


def test_simem_registra_las_consultas_que_fallan(monkeypatch):
    monkeypatch.setattr(xm_api.time, "sleep", lambda s: None)
    sm = xm_api.SIMEM()
    monkeypatch.setattr(sm.s, "get", lambda *a, **k: (_ for _ in ()).throw(requests.Timeout("lento")))
    assert sm.tramo("178428", date(2026, 1, 1), date(2026, 1, 31)) == []
    assert sm.fallas[0]["fuente"] == "SIMEM" and sm.fallas[0]["metrica"] == "178428"


def test_meta_publica_las_fallas():
    xm, sm = fake_xm.FakeXM(), fake_xm.FakeSIMEM()
    xm.fallas.append({"fuente": "Sinergox", "metrica": "VentContEner (Agente)", "desde": "2026-07-01", "hasta": "2026-07-31"})
    d = A.construir(xm, sm, None)
    assert d["meta"]["fallas"][0]["metrica"] == "VentContEner (Agente)"


def test_validar_rechaza_series_clave_vacias():
    fake_xm.SIN_PUBLICAR.add("PrecBolsNaci")
    d = A.construir(fake_xm.FakeXM(), fake_xm.FakeSIMEM(), None)
    with pytest.raises(A.DatosIncompletos, match="precio de bolsa"):
        A.validar(d)


def test_validar_acepta_datos_completos(base):
    A.validar(base[0])


def test_variacion_del_precio_12m_exige_meses_completos_en_ambos_periodos():
    fake_xm.HUECOS["PrecBolsNaci"] = [date(2025, 3, 10)]      # mes del periodo anterior incompleto
    d = A.construir(fake_xm.FakeXM(), fake_xm.FakeSIMEM(), None)
    k = next(x for x in d["kpis"] if x["rotulo"] == "Precio promedio de 12 meses")
    assert k["variacion"].startswith("sin comparativo")


def test_saltos_de_costos_de_mas_de_3_veces(base):
    d, _, _ = base
    s = {x["mes"]: x for x in d["restricciones"]["saltos"]}
    assert set(s) == {"jul-26", "ago-26"}
    assert s["jul-26"]["serie"] == "Restricciones aliviadas" and s["jul-26"]["factor"] < 1


# ---------------------------------------------------------------- foco y limpieza
def test_no_descarga_metricas_sin_uso(base):
    _, xm, sm = base
    pedidas = [m for m, _ in xm.llamadas]
    assert "CompContEner" not in pedidas
    assert ("VoluUtilDiarEner", "Sistema") not in xm.llamadas        # por embalse sí se usa
    assert ("VentContEner", "Sistema") not in xm.llamadas
    assert ("GeneIdea", "Sistema") not in xm.llamadas
    assert pedidas.count("PrecEsca") <= 1
    assert pedidas.count("CapEfecNeta") == 1
    assert sm.llamadas.count("178428") == 1
    assert "710e77" not in sm.llamadas


def test_json_sin_campos_muertos(base):
    d, _, _ = base
    assert "generadores" not in d
    for k in ("real", "ideal", "programada", "fuera_merito", "merito", "por_combustible"):
        assert k not in d["termicas"], k
    for k in ("real", "ideal"):
        assert k not in d["seguridad"], k
    assert "ventas" not in d["contratos"] and "vendedores" not in d["contratos"]
    assert "compradores" not in d["bolsa"] and "vendedores" not in d["bolsa"]
    for k in ("generacion", "generadores"):
        assert k not in d["titulares"], k
    assert "mensual" not in d["escasez"] and "unitario" not in d["restricciones"]
    assert "participacion" not in d["generacion"] and "dev_upme" not in d["demanda"]
    assert "mes_largo" not in d["meta"] and "ofertas" not in d["reciente"]["ultimo"]
    for k in ("pps", "minimo", "maximo", "ic_inf", "ic_sup", "bilateral_publicacion", "anual"):
        assert k not in d["sicep"], k
    assert "areas" not in d["cnd"]


def test_sin_categorias_en_cero(base):
    d, _, _ = base
    assert "Sin clasificar" not in d["tecnologias"]["series"]
    assert "Sin clasificar" not in d["tecnologias"]["ideal"]
    assert "Sin clasificar" not in d["generacion"]["fuentes"]


def test_embalses_por_agente_con_nombre_de_grupo_y_capacidad(base):
    d, _, _ = base
    ag = {x["agente"]: x for x in d["embalses"]["agentes"]}
    assert "EPM" in ag and not any(n.endswith(" Gen") for n in ag)
    assert ag["EPM"]["capacidad"] == 30.0                    # 3e7 kWh = 30 GWh
    assert d["meta"]["embalses_sin_agente"] == ["EMBALSE NUEVO"]


def test_puente_de_restricciones_sin_alivios_a_aliviadas(base):
    d, _, sm = base
    pu = d["restricciones"]["puente"]
    assert "35d7ef" in sm.llamadas
    assert pu["x"] == d["restricciones"]["x"]
    c = pu["conceptos"]
    assert c["DIRGT"]["n"] == "Ingreso regulado al grupo térmico (OPACGNI)"
    i = pu["x"].index("oct-26")
    assert c["DIRGT"]["v"][i] == pytest.approx(1e8 * 31 / 1e9, abs=0.01)          # última versión de cada día, en miles de millones
    assert c["RENAL"]["v"][i] == pytest.approx(-4e7 * 31 / 1e9, abs=0.01)
    esperado = pu["aliviadas"][i] - pu["sin_alivios"][i] - c["DIRGT"]["v"][i] - c["RENAL"]["v"][i]
    assert pu["residuo"][i] == pytest.approx(esperado, abs=0.02)
    j = pu["x"].index("mar-26")                                                     # SIMEM aún no publicaba: sin dato
    assert c["DIRGT"]["v"][j] is None and pu["residuo"][j] is None


def test_puente_vacio_si_simem_no_trae_columnas_conocidas():
    assert A.puente_restricciones(fake_xm.pd.DataFrame({"x": [1]}), [], {}, {}, None) == {}


# ---------------------------------------------------------------- coherencia de fechas por banda
def test_estacionalidad_termina_en_el_mes_cerrado(base):
    d, _, _ = base
    e = d["estacionalidad"]
    assert e["precio"]["actual"][9] is not None                  # oct-26
    assert e["precio"]["actual"][10] is None and e["embalse"]["actual"][10] is None   # nov-26 va en la banda diaria


def test_una_sola_ventana_diaria(base):
    d, _, _ = base
    assert len(d["termicas"]["x"]) == len(d["reciente"]["x"]) == len(d["pruebas"]["x"]) == A.DIAS_RECIENTES


def test_titular_de_embalses_al_cierre_del_mes(base):
    d, _, _ = base
    assert "al cierre de oct-26" in d["titulares"]["embalses"]


def test_meta_con_cortes_por_banda(base):
    d, _, _ = base
    m = d["meta"]
    assert m["corte_diario_iso"] == "2026-11-30" and m["corte_tx_iso"] == "2026-10-31"
    assert m["futuro"] == {"desde": "dic-26", "publicacion": "1 de diciembre de 2026"}
    assert {k["horizonte"] for k in d["kpis"]} == {"mes", "futuro"}
    assert [k["horizonte"] for k in d["kpis"]].count("futuro") == 1


def test_titulares_separados_por_banda(base):
    d, _, _ = base
    t = d["titulares"]
    assert "SIMEM" not in t["contratos_mercado"]                  # mes cerrado: solo contratos vigentes frente a bolsa
    assert "dic-26 a nov-27" in t["futuro"] and "frente a la bolsa de oct-26" in t["futuro"]


# ---------------------------------------------------------------- mes cerrado = último mes con todas las transacciones clave completas
def test_mes_cerrado_retrocede_si_una_transaccion_clave_esta_incompleta():
    fake_xm.HUECOS["RestAliv"] = [date(2026, 10, 15)]
    d = A.construir(fake_xm.FakeXM(), fake_xm.FakeSIMEM(), None)
    assert d["meta"]["mes"] == "sep-26"
    assert d["meta"]["corte_tx_iso"] == "2026-09-30"


def test_titulares_sin_nd_cuando_falta_el_precio_de_contratos():
    fake_xm.HUECOS["PrecPromContRegu"] = [date(2026, 10, 15)]
    fake_xm.HUECOS["PrecPromContNoRegu"] = [date(2026, 10, 15)]
    d = A.construir(fake_xm.FakeXM(), fake_xm.FakeSIMEM(), None)
    assert d["meta"]["mes"] == "oct-26"                             # los precios de contratos no frenan el mes
    for k, t in d["titulares"].items():
        assert "n.d." not in t, (k, t)
    assert "aún no publica completo" in d["titulares"]["contratos_mercado"]


def test_titulares_nunca_muestran_nd_aunque_se_fuerce_un_mes_incompleto():
    fake_xm.HUECOS["RestAliv"] = [date(2026, 10, 6)]
    fake_xm.HUECOS["CompBolsaNacMoneda"] = [date(2026, 10, 6)]
    d = A.construir(fake_xm.FakeXM(), fake_xm.FakeSIMEM(), date(2026, 10, 31))      # fecha fijada a mano: no retrocede
    for k, t in d["titulares"].items():
        assert "n.d." not in t, (k, t)
    assert d["titulares"]["restricciones"].startswith("XM aún no publica completas las restricciones aliviadas de oct-26")


def test_puente_suma_todos_los_registros_horarios_y_por_agente_con_la_ultima_version():
    pd = fake_xm.pd
    filas = []
    for h in range(24):
        for ag in ("EPMC", "ABCC"):
            for ver, v in ((1, 1.0), (2, 2.0)):              # la versión 2 corrige a la 1
                filas.append({"Version": ver, "Valor": v * 1e6, "CodigoVariable": "DIRGT", "CodigoAgente": ag, "Hora": h})
    base = pd.DataFrame(filas)
    df = pd.concat([base.assign(Fecha=f"2026-10-{dd:02d}") for dd in range(1, 32)], ignore_index=True)
    idx = list(pd.period_range("2026-10", "2026-10", freq="M"))
    sin = pd.Series({idx[0]: 1.0}); ali = pd.Series({idx[0]: 4.0})
    pu = A.puente_restricciones(df, idx, sin, ali, str)
    total = 2e6 * 24 * 2 * 31 / 1e9                                   # 24 horas × 2 agentes × 31 días, última versión
    assert pu["conceptos"]["DIRGT"]["v"][0] == pytest.approx(total, abs=0.01)
    assert pu["residuo"][0] == pytest.approx(4.0 - 1.0 - total, abs=0.01)


# ---------------------------------------------------------------- proyección de demanda: Sinergox + SIMEM (c10ec7)
def test_upme_extiende_el_escenario_medio_con_simem(base):
    d, _, sm = base
    u = d["demanda"]["upme"]
    assert "c10ec7" in sm.llamadas
    assert u["x"][-1] == "oct-31"                                  # 60 meses de SIMEM
    i_sin, i_sim = u["x"].index("dic-26"), u["x"].index("ene-27")
    assert u["fuente_medio"][i_sin] == "Sinergox" and u["fuente_medio"][i_sim] == "SIMEM"
    assert u["medio"][i_sin] == pytest.approx(7.6e9 * 1e-6, abs=1)   # Sinergox manda donde publica
    assert u["medio"][i_sim] == 7620.0                              # SIMEM: última proyección (sin el +50 de la anterior)
    assert u["bajo"][i_sim] is None and u["alto"][i_sim] is None    # alto y bajo solo donde Sinergox los publica
    assert u["publicacion_simem"] == "1 de octubre de 2026"


def test_titular_upme_con_los_proximos_12_meses(base):
    d, _, _ = base
    t = d["titulares"]["upme"]
    assert "próximos 12 meses (nov-26 a oct-27)" in t and "TWh" in t


# ---------------------------------------------------------------- mes cerrado estable y series diarias al día
def test_mes_cerrado_no_retrocede_por_debajo_del_publicado():
    fake_xm.HUECOS["CompBolsNaciEner"] = [date(2026, 10, 15)]
    d = A.construir(fake_xm.FakeXM(), fake_xm.FakeSIMEM(), None, piso=date(2026, 10, 31))
    assert d["meta"]["mes"] == "oct-26" and d["meta"]["mes_sostenido"] is True
    assert {"mes": "oct-26", "metrica": "CompBolsNaciEner", "fechas_faltantes": ["2026-10-15"]} in d["meta"]["revision_tx"]
    assert d["titulares"]["bolsa"].startswith("XM aún no publica")          # la serie afectada queda sin dato, con aviso
    A.validar(d)


def test_piso_no_frena_un_mes_mas_reciente_completo():
    d = A.construir(fake_xm.FakeXM(), fake_xm.FakeSIMEM(), None, piso=date(2026, 9, 30))
    assert d["meta"]["mes"] == "oct-26" and d["meta"]["mes_sostenido"] is False


def test_mes_incompleto_se_vuelve_a_consultar_antes_de_retroceder():
    class Intermitente(fake_xm.FakeXM):          # la primera respuesta de octubre llega a medias, la segunda completa
        n = 0
        def horaria(self, metrica, entidad, ini, fin, agregacion="sum"):
            out = super().horaria(metrica, entidad, ini, fin, agregacion)
            if metrica == "CompBolsNaciEner" and entidad == "Sistema" and ini == date(2026, 10, 1) and Intermitente.n == 0:
                Intermitente.n += 1
                return out[out["Date"] != "2026-10-20"]
            return out
    d = A.construir(Intermitente(), fake_xm.FakeSIMEM(), None)
    assert d["meta"]["mes"] == "oct-26" and d["meta"]["revision_tx"] == []


def test_demanda_real_diaria_llega_al_ultimo_dia_publicado(base):
    d, _, _ = base
    assert d["demanda_real"]["diario"]["x"][-1] == d["meta"]["corte_diario_iso"]


def test_piso_publicado_lee_el_json_anterior(tmp_path):
    f = tmp_path / "mem.json"
    assert A.piso_publicado(f) is None
    f.write_text(json.dumps({"meta": {"corte_tx_iso": "2026-11-30"}}), encoding="utf-8")
    assert A.piso_publicado(f) == date(2026, 11, 30)


def test_cache_guarda_solo_tramos_antiguos_y_completos_de_sistema(monkeypatch, tmp_path):
    llamadas = []
    def post(self, ruta, cuerpo):
        llamadas.append(cuerpo["StartDate"])
        a, b = date.fromisoformat(cuerpo["StartDate"]), date.fromisoformat(cuerpo["EndDate"])
        dias = [a + xm_api.timedelta(days=i) for i in range((b - a).days + 1)]
        if a.year == 2020 and a.month == 2:
            dias = dias[:-1]                                     # respuesta incompleta: no se guarda
        return {"Items": [{"Date": str(d), "HourlyEntities": [{"Values": {"code": "Sistema", "Hour01": "1"}}]} for d in dias]}
    monkeypatch.setattr(xm_api.XM, "_post", post)
    xm = xm_api.XM(hilos=1, cache=tmp_path)
    for _ in range(2):
        xm.horaria("PrecBolsNaci", "Sistema", date(2020, 1, 1), date(2020, 2, 29))
    assert llamadas.count("2020-01-01") == 1 and llamadas.count("2020-02-01") == 2
    hoy = date.today().replace(day=1)
    xm.horaria("PrecBolsNaci", "Sistema", hoy, hoy)
    xm.horaria("PrecBolsNaci", "Recurso", date(2020, 1, 1), date(2020, 1, 31))
    assert len(list(tmp_path.iterdir())) == 1                    # ni el mes en curso ni otras entidades


def test_espera_corta_al_inicio_y_larga_en_los_ultimos_reintentos(monkeypatch):
    esperas = []
    class Respuesta:
        def raise_for_status(self): pass
        def json(self): return {"Items": [1]}
    def post(url, json, timeout):
        esperas.append(timeout)
        if timeout < 180:
            raise requests.ReadTimeout("sin respuesta")          # consulta colgada, o válida pero lenta
        return Respuesta()
    monkeypatch.setattr(xm_api.time, "sleep", lambda s: None)
    xm = xm_api.XM(hilos=1)
    monkeypatch.setattr(xm.s, "post", post)
    assert xm._post("hourly", {"MetricId": "Gene"}) == {"Items": [1]}
    assert esperas == [60, 60, 180] and xm.fallas == []          # una respuesta lenta no se pierde


# ---------------------------------------------------------------- bloques nuevos: comparativos, bolsa por agente, CND mensual, proyecciones
import pandas as pd  # noqa: E402
import secciones as SEC  # noqa: E402


def test_comparar_por_fecha_y_por_dia_de_la_semana():
    idx = pd.date_range("2025-11-01", "2026-12-12", freq="D")
    s = pd.Series(range(len(idx)), index=idx, dtype=float)
    c = SEC.comparar(s, 0)
    assert c["d"] == {"f": "2026-12-12", "v": float(len(idx) - 1)}
    assert [c["fecha"][k]["f"] for k in ("d1", "m1", "a1")] == ["2026-12-11", "2026-11-12", "2025-12-12"]
    assert [c["semana"][k]["f"] for k in ("d1", "m1", "a1")] == ["2026-12-05", "2026-11-14", "2025-12-13"]


def test_comparar_deja_sin_dato_lo_que_xm_no_publico():
    s = pd.Series([10.0, 12.0], index=pd.to_datetime(["2026-12-10", "2026-12-12"]))
    c = SEC.comparar(s, 1)
    assert c["fecha"]["d1"]["v"] is None and c["fecha"]["a1"]["v"] is None


def test_bolsa_por_agente_solo_dias_publicados_en_ambas_metricas():
    f = pd.to_datetime(["2026-12-09", "2026-12-10"])
    cb = pd.DataFrame({"Date": [f[0], f[1], f[1]], "codigo": ["abcc", "ABCC", "XYZC"], "valor": [1e6, 2e6, 3e6]})
    vb = pd.DataFrame({"Date": [f[1]], "codigo": ["GENG"], "valor": [5e6]})
    out = SEC.bolsa_agentes(cb, vb, {"ABCC": "Comercializadora Abc"}, {"ABC": "Abc"}, pd.Series({"ABCC": "COMERCIALIZACION", "GENG": "GENERACION"}))
    assert out["x"] == ["2026-12-10"]                       # el 9 no tiene ventas publicadas
    a = {x["c"]: x for x in out["agentes"]}
    assert a["ABCC"]["cb"] == [2.0] and a["ABCC"]["a"] == "Comercialización" and a["GENG"]["vb"] == [5.0] and a["GENG"]["cb"] == [0.0]


def test_cnd_mensual_compara_el_ultimo_mes_publicado():
    h = pd.date_range("2026-11-01", "2026-11-30 23:00", freq="h")
    pron = pd.DataFrame({"FechaPublicacion": "2026-12-01", "FechaHora": h.astype(str), "PronDem": 1_100_000.0, "CodigoAreaOperativa": "Are0002"})
    real = pd.Series(1000.0, index=h)                       # MWh
    k = SEC.cnd_mensual(pron, real)
    assert k["mes"] == "2026-11" and k["publicacion"] == "2026-12-01" and len(k["dias"]) == 30
    assert k["mape_h"] == 10.0 and k["pron_total"] == 792.0 and k["real_total"] == 720.0


def test_proyecciones_usan_el_area_del_sin_y_la_ultima_publicacion():
    base = {"Caso": "Estocastico", "Etapa": 1, "FechaInicio": "2026-12-14", "FechaFin": "2026-12-20"}
    cmg = pd.DataFrame([
        {**base, "FechaPublicacion": "2026-12-07", "NombreCaso": "Promedio", "CodigoAreaOperativa": "Are0010", "CostoMarginal": 9.0},
        {**base, "FechaPublicacion": "2026-12-14", "NombreCaso": "Promedio", "CodigoAreaOperativa": "Are0010", "CostoMarginal": 0.2},
        {**base, "FechaPublicacion": "2026-12-14", "NombreCaso": "Promedio", "CodigoAreaOperativa": "Are0002", "CostoMarginal": 5.0}])
    dem = pd.DataFrame([{"FechaPublicacion": "2026-12-14", "FechaInicio": "2026-12-14", "CodigoAreaOperativa": a, "DemandaSIN": v}
                        for a, v in (("Are0010", 249e6), ("Are0002", 31e6))])
    mp = SEC.mediano_plazo(cmg, pd.DataFrame(), pd.DataFrame(), dem)
    assert mp["costo_marginal"]["casos"] == {"Promedio": [0.2]} and mp["costo_marginal"]["publicacion"] == "2026-12-14"
    assert mp["demanda"]["casos"]["SIN"] == [249.0]
    emb = pd.DataFrame([{"FechaEjecucion": e, "FechaHora": f, "NombreCaso": "Det_80", "CodigoVariable": "VolumenUtilPorcentaje", "AreaOperativa": "Are0010", "Valor": v}
                        for e, f, v in (("2026-12-06", "2026-12-16 23:00", 0.70), ("2026-12-13", "2026-12-16 22:00", 0.74), ("2026-12-13", "2026-12-16 23:00", 0.75))])
    cp = SEC.corto_plazo(pd.DataFrame(), emb)
    assert cp["embalse"]["ejecucion"] == "2026-12-13" and cp["embalse"]["casos"]["Det_80"] == [75.0]


def test_json_trae_los_bloques_de_la_nueva_estructura(base):
    d, _, _ = base
    assert {"comparativo", "operacion", "bolsa_dia", "proyecciones"} <= set(d)
    assert [f["k"] for f in d["comparativo"]["comercial"]][:2] == ["precio", "ppp"]
    assert d["cnd"]["mes"] == "2026-11"

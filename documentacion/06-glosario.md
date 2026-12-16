# 6. Glosario

## Mercado eléctrico

| Término | Significado |
|---|---|
| **MEM** | Mercado de Energía Mayorista: donde generadores y comercializadores compran y venden energía en Colombia |
| **SIN** | Sistema Interconectado Nacional |
| **XM** | Empresa que opera el sistema (como CND) y administra el mercado (como ASIC) |
| **CND** | Centro Nacional de Despacho: planea y opera el sistema; publica pronósticos y proyecciones |
| **ASIC** | Administrador del Sistema de Intercambios Comerciales: liquida las transacciones del mercado |
| **Sinergox** | API de XM con métricas por hora, día o mes (`servapibi.xm.com.co`) |
| **SIMEM** | Sistema de Información del Mercado de Energía Mayorista; publica conjuntos de datos identificados por un código de 6 caracteres |
| **Precio de bolsa** | Precio de la energía transada en la bolsa en cada hora. El portal muestra el promedio aritmético de las 24 horas |
| **PPP** | Precio de bolsa promedio ponderado por la energía |
| **Precio de escasez de activación** | Umbral a partir del cual se hacen exigibles las obligaciones de energía firme |
| **OEF** | Obligaciones de Energía Firme del Cargo por Confiabilidad |
| **ENFICC** | Energía Firme para el Cargo por Confiabilidad que puede entregar una planta |
| **Despacho económico (ideal)** | Programa de generación al menor costo, sin restricciones de la red |
| **Redespacho** | Ajuste del despacho durante el día |
| **Costo marginal** | Costo de la última unidad de energía despachada |
| **Generación fuera de mérito** | La que se despacha aunque no esté en el despacho ideal, por restricciones de la red |
| **Generación de seguridad** | La que se programa para mantener la seguridad del sistema |
| **Restricciones aliviadas** | Costo de las restricciones a cargo de la demanda, después de los alivios regulatorios |
| **AGC** | Control Automático de Generación (regulación secundaria de frecuencia) |
| **Demanda comercial** | Demanda que atienden los comercializadores, usada en la liquidación |
| **DemaSIN** | Demanda de energía del SIN calculada con la generación neta |
| **Cobertura** | Parte de la demanda comercial que no se compra en bolsa (100% − compras en bolsa de comercializadores ÷ demanda comercial) |
| **TX1, TX2, TXF** | Versiones de la liquidación del ASIC; las posteriores corrigen las anteriores (reliquidación) |
| **TIE** | Transacciones Internacionales de Electricidad (intercambios con Ecuador) |
| **SICEP** | Sistema de convocatorias públicas para contratar energía del mercado regulado |
| **UNR** | Usuarios no regulados |
| **Estatuto de desabastecimiento** | Regla que clasifica la condición del sistema (por ejemplo, normal o riesgo) según embalses y aportes |
| **UPME** | Unidad de Planeación Minero Energética; publica los escenarios de demanda |
| **HHI y CR3** | Índices de concentración del mercado: suma de los cuadrados de las participaciones, y participación de los tres mayores |
| **D-1, M-1, A-1** | Día anterior, mismo día del mes anterior y mismo día del año anterior |

## Nombres que usa el código

| Nombre | Dónde | Qué es |
|---|---|---|
| `corte_d` | `actualizar_datos.py` | Último día con precio de bolsa publicado; corte de la banda diaria |
| `fin`, `corte_tx`, `mf` | `actualizar_datos.py` | Último día, fecha y periodo del mes cerrado |
| `piso` | `actualizar_datos.py` | Mes cerrado que ya está publicado; el automático no baja de él |
| `TX_CLAVE` | `actualizar_datos.py` | Las cuatro series que deben estar completas para cerrar un mes |
| `ini`, `ext`, `hist` | `actualizar_datos.py` | Inicio de los últimos 12 meses, de los últimos 24 meses y de los últimos 5 años |
| `d_ini`, `DIAS_RECIENTES` | `actualizar_datos.py` | Inicio y largo (45 días) de la ventana diaria |
| `GWH`, `MILMILL` | `actualizar_datos.py` | Factores para pasar de kWh a GWh y de COP a miles de millones |
| `CONTROL["incompletos"]` | `actualizar_datos.py` | Meses cerrados con días faltantes; se publican en la metodología |
| `SIN = "Are0010"` | `secciones.py` | Código de área operativa del SIN completo en SIMEM |
| `XM_CACHE`, `MESES_SIN_CACHE` | `xm_api.py` | Carpeta de la caché y meses recientes que no se guardan en ella |
| `D` | `app.js` | El JSON cargado |
| `S` | `app.js` | Estado de la página: ventana de días, meses, día elegido, modo de comparación |
| `G` | `graficos.js` | Funciones de gráficos: `dibujar`, `horizontal`, `tabla`, `vacio`, `csv` |
| `paleta()` | `app.js` | Lee los colores de `estilo.css` para los gráficos |

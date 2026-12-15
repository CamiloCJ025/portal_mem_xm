# Portal del Mercado de Energía Mayorista

Portal web público con el seguimiento del Mercado de Energía Mayorista (MEM) de Colombia: precio de bolsa,
contratos, demanda, embalses, aportes, generación, transacciones y costos del sistema.

**Sitio:** https://camilocj025.github.io/portal_mem_xm/

## Documentación

Instructivos para modificar, ajustar y mantener el portal, escritos para quien llega nuevo al proyecto, en
[`documentacion/`](documentacion/README.md):

1. [Cómo funciona](documentacion/01-como-funciona.md)
2. [Trabajar en su computador](documentacion/02-trabajar-en-local.md)
3. [Cambios frecuentes](documentacion/03-cambios-frecuentes.md)
4. [Mantenimiento](documentacion/04-mantenimiento.md)
5. [Solución de problemas](documentacion/05-solucion-de-problemas.md)
6. [Glosario](documentacion/06-glosario.md)

## Cómo funciona

```
GitHub Actions (todos los días, 06:17 hora de Colombia)
  └─ scripts/actualizar_datos.py ── API XM Sinergox (servapibi.xm.com.co) + SIMEM (simem.co)
       └─ docs/data/mem.json ── se guarda en el repositorio
            └─ GitHub Pages publica docs/ (HTML, CSS y gráficos SVG propios; la fuente Urbanist se carga de Google Fonts)
```

Todo es gratuito: las API de XM no piden credenciales y GitHub Pages y GitHub Actions no tienen costo en
repositorios públicos. No depende de ningún equipo ni servidor propio.

## Archivos

| Archivo | Qué hace |
|---|---|
| `scripts/xm_api.py` | Clientes de Sinergox (POST por tramos mensuales, mismo protocolo que pydataxm) y SIMEM |
| `scripts/actualizar_datos.py` | Descarga, calcula los indicadores y escribe `docs/data/mem.json` |
| `scripts/secciones.py` | Comparativos del último día, compras y ventas en bolsa por agente, operación en SIMEM, pronóstico mensual del CND y proyecciones de corto y mediano plazo |
| `docs/index.html`, `docs/assets/` | Portal: estructura, estilos, gráficos y carga de datos |
| `tests/` | Pruebas de los cálculos con datos sintéticos (sin conexión a XM): `python -m pytest tests` |
| `.github/workflows/actualizar.yml` | Tarea programada: corre las pruebas, actualiza los datos y publica el sitio. Si falta una serie clave, no publica y queda el JSON anterior. Guarda en caché de Actions los meses antiguos de Sinergox para no descargarlos cada día |

## Actualizar a mano

En GitHub: **Actions → Actualizar portal del MEM → Run workflow**. El campo opcional *fin* (AAAA-MM-DD) fija el mes cerrado a mano. En local:

```bash
pip install -r requirements.txt
python scripts/actualizar_datos.py                # último mes completo publicado por XM
python scripts/actualizar_datos.py --fin 2026-10-31
python -m http.server -d docs 8000                # ver el portal en http://localhost:8000
```

## Indicadores

Mismas definiciones del informe mensual del MEM: precio de bolsa como promedio de los precios horarios, comparado con
el precio de escasez de activación; embalses al cierre del mes del informe (y aparte, al último día publicado), con la
condición del Estatuto de Riesgo de Desabastecimiento (SIMEM ebc2d1); cobertura de la demanda = 100% − compras en bolsa
de comercializadores / demanda comercial; HHI y participación de los 3 mayores por prefijo de código SIC. Fuente: XM.

## Mes cerrado

El mes cerrado es el último mes con `CompBolsNaciEner`, `CompBolsaNacMoneda`, `DemaCome` y `RestAliv` completos en Sinergox.
Un mes incompleto se vuelve a consultar dos veces antes de descartarlo, y las fechas que faltan quedan en `meta.revision_tx`.
La página no vuelve a un mes anterior al que ya publicó: si XM vuelve a publicar con días faltantes un mes ya mostrado
(por ejemplo, mientras carga una reliquidación), ese mes se mantiene (`meta.mes_sostenido`) y las series afectadas quedan
sin dato mensual hasta que XM las complete. Con `--fin` la fecha se fija a mano y no se aplica esta regla.

# 4. Mantenimiento

## Revisión diaria (2 minutos)

1. Abra el portal. En el encabezado, "Operación diaria al …" debe mostrar una fecha de hace 1 a 4 días.
2. En GitHub, pestaña **Actions**, la última ejecución de **Actualizar portal del MEM** debe tener un chulo verde.
3. Si hay una ❌, abra la ejecución, entre al paso que falló y lea las últimas líneas. Busque el mensaje en la
   [guía 5](05-solucion-de-problemas.md).

Cuando la tarea falla, **el portal sigue mostrando los datos del día anterior**: el script no publica nada si falta una
serie clave (función `validar()`). No es una emergencia, pero hay que revisarlo el mismo día.

## Actualizar a mano

En GitHub: **Actions → Actualizar portal del MEM → Run workflow → Run workflow**.

- Deje el campo **fin** vacío para que el script decida el mes cerrado.
- Escriba una fecha (por ejemplo `2026-11-30`) solo para forzar el mes cerrado. Úselo cuando XM ya publicó el mes
  completo y el portal sigue en el anterior. Las corridas siguientes mantienen ese mes como piso.

La corrida tarda entre 15 y 40 minutos y el sitio se publica al final.

## Revisión mensual (primera quincena de cada mes)

| Qué revisar | Dónde | Qué esperar |
|---|---|---|
| Avance del mes cerrado | Encabezado, "Mes cerrado" | Durante los primeros días hábiles del mes, XM liquida el mes anterior. El portal avanza solo cuando las cuatro series de transacciones están completas |
| Pronóstico del CND | Bloque "Desempeño del pronóstico oficial de demanda del CND" | Desde el día 1 o 2 aparece el mes anterior |
| Meses incompletos | Metodología, "Datos incompletos" | Idealmente vacío. Si aparece un mes con días faltantes, ver la guía 5 |
| Embalses sin agente | Metodología | Vacío. Si aparece uno, ver la receta 3.9 |
| Duración de la tarea | Actions, tiempo de cada ejecución | Menos de 40 minutos. El límite es 90 (`timeout-minutes` en el flujo) |

## Revisión cada seis meses o una vez al año

- **Librerías de Python** (`requirements.txt`): actualícelas en una rama, corra las pruebas y una descarga completa
  antes de fusionar.

  ```bash
  pip install -U pandas numpy requests
  python -m pytest tests
  python scripts/actualizar_datos.py
  ```

  Si todo funciona, deje los rangos de `requirements.txt` como están o súbalos al rango nuevo.
- **Acciones de GitHub** (`actions/checkout`, `actions/setup-python`, `actions/cache`, `actions/upload-pages-artifact`,
  `actions/deploy-pages`): si GitHub muestra avisos de versión obsoleta en Actions, suba el número de versión (`@v5`
  a `@v6`, por ejemplo) en `.github/workflows/actualizar.yml`.
- **Nombres de agentes y embalses:** revise `NOMBRES_CORTOS` y `EMBALSE_CENTRAL` si hubo fusiones, ventas o plantas
  nuevas.
- **Catálogo de SIMEM:** XM retira conjuntos (los marca como *Deprecated*) y publica nuevos. Si un bloque de SIMEM queda
  vacío por varios días, revise si el conjunto cambió de código.

## La caché de la historia de XM

Para no descargar cada día cinco años de historia, la tarea guarda en una caché de GitHub Actions los meses de la
entidad `Sistema` que tienen más de 4 meses de antigüedad y llegaron completos (`MESES_SIN_CACHE` en
`scripts/xm_api.py`). Los meses recientes, que XM puede reliquidar, se descargan siempre.

Si sospecha que la caché tiene un dato viejo (por ejemplo, XM corrigió un mes antiguo), bórrela: **Actions → Caches**,
borre las entradas que empiezan por `xm-` y corra la tarea a mano. La siguiente corrida descarga todo de nuevo y
tarda más.

## Lo que no se debe hacer

- Editar `docs/data/mem.json` a mano: la próxima actualización lo sobrescribe.
- Subir cambios directo a `main` sin pull request.
- Desactivar las pruebas o la validación para que "pase" la tarea: si una serie clave llega vacía, publicar sería
  mostrar datos incompletos.
- Completar, interpolar o estimar datos que XM no publicó.

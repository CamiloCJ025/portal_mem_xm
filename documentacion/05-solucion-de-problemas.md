# 5. Solución de problemas

Para ver qué pasó en una ejecución: **Actions → la ejecución → el paso con ❌**. Lea las últimas 20 líneas: el error
casi siempre está al final.

## La tarea diaria falla

| Síntoma (dónde y qué dice) | Causa probable | Qué hacer |
|---|---|---|
| Falla el paso **Pruebas** | Un cambio reciente rompió un cálculo | Lea qué prueba falló (`FAILED tests/test_portal.py::nombre_de_la_prueba`) y el valor que esperaba. Corrija en una rama y suba un pull request. Mientras tanto el portal sigue con los datos anteriores |
| Paso **Descargar datos de XM**: `DatosIncompletos: Series clave sin datos: …` | XM no publicó, o la API respondió vacía | Espere unas horas y use **Run workflow**. Si se repite varios días con la misma serie, revise en Sinergox si la métrica cambió de nombre |
| La ejecución se cancela a los 90 minutos | XM respondió muy lento (en el registro se ven muchos `Read timed out`) | Use **Run workflow** más tarde. Si pasa seguido, revise en el registro qué métricas se repiten y la espera por intento (`ESPERAS_XM` en `scripts/xm_api.py`) |
| Paso **Guardar los datos**: `rejected` o `failed to push` | Otro cambio se subió a `main` mientras corría la tarea | Use **Run workflow** otra vez |
| Falla el paso de publicación (**publicar**) | GitHub Pages desactivado o mal configurado | En **Settings → Pages**, la fuente debe ser **GitHub Actions** |

## El portal muestra algo raro

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| **El mes cerrado no avanza** | XM aún no publica completas las transacciones del mes (`CompBolsNaciEner`, `CompBolsaNacMoneda`, `DemaCome`, `RestAliv`) | En el registro de la tarea busque `incompleto en AAAA-MM`: dice qué serie y qué fechas faltan. Es normal en los primeros días del mes. Si XM ya publicó el mes y el portal no avanza, use **Run workflow** con **fin** = último día de ese mes |
| La metodología dice "XM volvió a publicar con días faltantes el mes…" | XM está cargando una reliquidación y el portal sostiene el mes que ya había mostrado | No hay que hacer nada. Cuando XM complete los días, el aviso desaparece solo |
| Un mes aparece "sin dato" y se lista en "Datos incompletos" | XM publicó ese mes con días faltantes | El portal no completa datos. Si XM lo corrige, se arregla solo en la siguiente corrida. Si el mes es antiguo, puede estar en la caché: ver la guía 4, "La caché de la historia de XM" |
| Un gráfico dice **"Este dato aparecerá con la próxima actualización."** | La clave no está en el JSON: es un bloque nuevo que aún no ha corrido, o la fuente (normalmente SIMEM) llegó vacía | Si persiste más de dos días, revise en el JSON (`docs/data/mem.json`) la clave del bloque y en el registro si hubo `SIMEM sin respuesta` |
| Días vacíos en un gráfico diario | XM no publicó esos días | Es correcto: el portal no rellena |
| Una fila del comparativo dice "sin dato del …" | XM no publicó ese día de referencia | Es correcto. Pruebe el selector "El mismo día de la semana" |
| El portal no cambia aunque la tarea salió bien | El navegador guardó la versión anterior | Recargue con `Ctrl + F5`. Revise la fecha "Actualizado automáticamente el…" al pie de la página |
| **"No se pudieron cargar los datos"** o la página queda en blanco | El JSON está dañado o hay un error de JavaScript | Presione `F12`, pestaña *Console*, y lea el error en rojo. Si empezó después de un cambio, reviértalo con un pull request |
| La tipografía se ve distinta | La red bloquea Google Fonts | No afecta los datos; el navegador usa una fuente de respaldo |

## Antes de pedir ayuda

Tenga a mano:

1. El enlace a la ejecución de Actions que falló.
2. Las últimas 20 líneas del paso con error.
3. Desde cuándo pasa y si hubo un cambio reciente (pull request) antes de que empezara.

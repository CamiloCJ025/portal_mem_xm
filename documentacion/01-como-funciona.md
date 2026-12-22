# 1. Cómo funciona

## El recorrido de los datos

```
                 todos los días (06:17 hora de Colombia) o con "Run workflow"
                                       │
             GitHub Actions: .github/workflows/actualizar.yml
                                       │
   1. corre las pruebas (tests/)       │   si fallan, se detiene y no publica nada
   2. restaura la caché de la historia de XM
   3. python scripts/actualizar_datos.py
        ├─ descarga de Sinergox (servapibi.xm.com.co)   ← scripts/xm_api.py, clase XM
        ├─ descarga de SIMEM (simem.co)                  ← scripts/xm_api.py, clase SIMEM
        ├─ calcula indicadores, titulares y bloques      ← scripts/actualizar_datos.py y scripts/secciones.py
        └─ escribe docs/data/mem.json
   4. guarda docs/data/mem.json en el repositorio (commit "Datos de XM al AAAA-MM-DD")
   5. publica la carpeta docs/ en GitHub Pages
                                       │
                 la página (docs/index.html) lee data/mem.json y dibuja todo en el navegador
```

No hay servidor ni base de datos: **todo el contenido de la página sale de un solo archivo, `docs/data/mem.json`**.
Si el JSON está bien, la página está bien.

## Qué hace cada archivo

| Archivo | Qué contiene | Cuándo se toca |
|---|---|---|
| `scripts/xm_api.py` | Cómo se habla con las API de XM: consultas por tramos mensuales, reintentos, caché | Casi nunca. Solo si XM cambia su API |
| `scripts/actualizar_datos.py` | El proceso completo: qué se descarga, los cálculos, los titulares y la estructura del JSON (función `construir`) | Para agregar o cambiar una variable, un indicador o un titular |
| `scripts/secciones.py` | Bloques que se arman con series ya descargadas: comparativos del último día, compras y ventas por agente, operación en SIMEM, pronóstico del CND y proyecciones | Para cambiar esos bloques |
| `docs/index.html` | La estructura de la página: bandas, secciones, títulos, textos de propósito, fuentes y los contenedores de cada gráfico | Para cambiar textos o agregar un bloque |
| `docs/assets/app.js` | Lee el JSON y llena la página: titulares calculados, tablas, filtros y llamadas a los gráficos | Para mostrar un dato nuevo o cambiar cómo se ve un gráfico |
| `docs/assets/graficos.js` | La librería propia de gráficos (líneas, barras, áreas, barras horizontales, tablas, CSV) | Casi nunca |
| `docs/assets/estilo.css` | Colores, tipografía y diseño (modo claro y oscuro) | Para cambiar la apariencia |
| `docs/data/mem.json` | Los datos que muestra la página | **No se edita a mano**: lo genera el script |
| `tests/` | Pruebas automáticas con datos inventados (`fake_xm.py`), sin conexión a XM | Cada vez que se cambia un cálculo |
| `.github/workflows/actualizar.yml` | La tarea programada | Para cambiar la hora o los pasos de la actualización |

## Las tres bandas de tiempo

XM publica cada variable con un rezago distinto, así que la página se ordena por tiempo:

| Banda | Qué muestra | Hasta qué fecha llega |
|---|---|---|
| **Operación diaria** | Información operativa (hidrología, demanda, generación, disponibilidad, despacho) e información comercial (precios, restricciones, compras y ventas en bolsa) | El último día publicado de cada variable, normalmente entre 1 y 5 días atrás |
| **Mes cerrado** | Transacciones liquidadas del último mes completo, frente al año anterior | El último mes con todas sus transacciones publicadas |
| **Proyecciones** | Corto plazo del CND, planeamiento de mediano plazo, contratos futuros, UPME | Desde la próxima semana hasta 2031 |

### Cómo se decide el "mes cerrado"

En `construir()` el mes cerrado es el último mes en que XM publicó **completas** las cuatro series de `TX_CLAVE`
(`CompBolsNaciEner`, `CompBolsaNacMoneda`, `DemaCome`, `RestAliv`):

1. Si a una le falta un día, se vuelve a consultar dos veces (Sinergox a veces responde a medias sin dar error).
2. Si sigue incompleta, el mes cerrado pasa al mes anterior.
3. **Piso:** el portal nunca vuelve a un mes anterior al que ya publicó. Si XM vuelve a publicar con huecos un mes que
   ya se mostró (por ejemplo, mientras carga una reliquidación), ese mes se mantiene, las series afectadas quedan sin
   dato y la metodología lo avisa (`meta.mes_sostenido` y `meta.revision_tx` en el JSON).

### Cómo se decide la fecha de la operación diaria

`corte_d` es el último día con precio de bolsa (`PrecBolsNaci`) publicado. Casi todas las series diarias se
descargan hasta esa fecha. Los comparativos y los bloques de SIMEM usan, cada uno, su propio último día publicado.

## El JSON por dentro

Claves principales de `docs/data/mem.json` (las mismas que devuelve `construir()`):

| Clave | Contenido | La usa en app.js |
|---|---|---|
| `meta` | Fechas de corte, mes cerrado, fallas de descarga, meses incompletos | `bandas()`, `textos()` |
| `ultimo_dia` | Precio, embalse y estatuto del último día | `textos()` (portada) |
| `titulares` | Frases ya armadas en Python para cada bloque del mes cerrado | elementos con `data-titular="…"` |
| `kpis` | Indicadores del mes cerrado | `graficos()` |
| `comparativo` | Último día frente a D-1, M-1 y A-1 (operativa y comercial) | `comparativos()` |
| `reciente`, `termicas`, `pruebas` | Series diarias de los últimos 45 días | `reciente()`, `termicas()`, `pruebas()` |
| `operacion` | Costo marginal, intercambios con Ecuador, demanda no atendida | `operacion()` |
| `bolsa_dia`, `agentes` | Compras y ventas en bolsa por agente (diario y mensual) | `bolsaAgentes()`, `agentes()` |
| `precio`, `demanda`, `embalses`, `aportes`, `generacion`, `disponibilidad`, `restricciones`… | Series mensuales del mes cerrado | `graficos()` |
| `cnd` | Pronóstico mensual del CND frente a la demanda real | `cnd()` |
| `proyecciones` | Corto y mediano plazo del CND | `cortoPlazo()`, `medianoPlazo()` |
| `sicep` | Contratos con entrega futura | `sicep()` |

Regla del JSON: un número que no existe se guarda como `null` (en Python, `None`). La página muestra "sin dato".

## Cómo está armada la página

```
<header class="encabezado">                     ← fijo arriba
  <nav class="regla">                           ← 1.er nivel: las tres bandas con su fecha de corte
  <nav class="navegacion">                      ← 2.º nivel: solo las secciones de la banda visible
    <li data-banda="diario|mes|futuro">         ← app.js marca body[data-banda] según la banda en pantalla
<section id="inicio" class="portada">           ← resumen (cifras), gráfico principal y horizontes del informe
<div class="banda" id="diario">                 ← banda (Operación diaria, Mes cerrado o Proyecciones)
  <div class="banda__cabeza">                   ← barra fija mientras se recorre la banda: título, fecha y su control
  <p class="banda__alcance">                    ← alcance del control (no queda fijo)
  <div class="subbanda" id="operativa">         ← solo en Operación diaria: operativa o comercial
  <section id="reciente" class="seccion">       ← un módulo; su id es el ancla del menú
    <div class="marco"><div class="tarjeta">
      <h3>Título técnico del módulo</h3>
      <p class="hallazgo" id="…">               ← titular que sale de los datos (lo llena app.js)
      <p class="proposito">…</p>                ← para qué sirve el módulo
      <p class="corte">…</p>                    ← fecha de corte propia, si la tiene
      <form class="filtros">                    ← justo encima de lo que filtra; .filtros__alcance si no es obvio
      <dl class="cifras cifras--fila">          ← cifras del módulo
      <figure class="grafico">
        <div class="grafico__cabeza"><figcaption id="cap-…"> + "Descargar CSV" a la derecha
        <div class="vista">                     ← botones de vista del gráfico (GWh/%, mensual/diaria), si los tiene
        <div id="g-…" class="lienzo"></div>    ← aquí dibuja graficos.js
        <p class="fuente">Fuente: …</p>
```

Reglas para que la página siga ordenada:

- Todo módulo sigue el mismo orden: título, titular, propósito, corte, filtros, cifras, gráficos, tabla y fuente.
- Un filtro va justo encima de lo que filtra. Si filtra solo una tabla, va dentro de la figura de esa tabla
  (`filtros filtros--compacto`). Si alcanza otros módulos, dígalo en `<p class="filtros__alcance">`.
- Un bloque dentro de un módulo (como "Detalle del día" o el puente de restricciones) se separa con una regla
  (`.bloque`), no con otra caja.
- Los tamaños de letra y los espacios salen de las variables `--t-…` y `--e…` al comienzo de `estilo.css`;
  no escriba tamaños sueltos.

`app.js` arranca así: descarga `data/mem.json` → `textos()` (portada y titulares) → `bandas()` (fechas de cada banda)
→ `graficos()`, que llama a una función por bloque (`reciente()`, `termicas()`, `comparativos()`, `bolsaAgentes()`…).
Mientras llega el JSON, `body.cargando` muestra "Cargando datos de XM…" en los contenedores vacíos.

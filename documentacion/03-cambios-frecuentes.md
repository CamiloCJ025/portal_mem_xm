# 3. Cambios frecuentes

Cada receta dice qué archivo tocar y cómo comprobar el cambio. En todas, siga el ciclo de la
[guía 2](02-trabajar-en-local.md): rama nueva, cambio, `python -m pytest tests`, revisión en
http://localhost:8000 y pull request.

Para encontrar dónde está algo, busque en todo el proyecto el texto que ve en la página. En Visual Studio Code:
`Ctrl + Shift + F`.

---

## 3.1 Cambiar un texto fijo (título, propósito, fuente, menú)

Los textos fijos están en `docs/index.html`.

| Lo que quiere cambiar | Qué buscar |
|---|---|
| Título de un bloque | `<h3>` dentro de la sección, por ejemplo `<h3>Hidrología, demanda y generación diaria</h3>` |
| Texto de propósito | `<p class="proposito">` debajo del título |
| Nombre de un gráfico | `<figcaption>` (si tiene `id="cap-…"`, `app.js` puede sobrescribirlo: busque ese id en `app.js`) |
| Fuente de un gráfico | `<p class="fuente">` |
| Menú superior | `<nav class="marco navegacion">`, al comienzo del archivo. Cada `<li>` lleva `data-banda="diario"`, `"mes"` o `"futuro"`: el menú solo muestra los de la banda que está en pantalla. Una sección nueva necesita su `<li>` con la banda correcta |
| Metodología | `<dl>` dentro de `<section id="metodologia">`, al final |

Comprobación: recargue http://localhost:8000. No hace falta correr el script de datos.

## 3.2 Cambiar un titular que sale de los datos

Los titulares (las frases en negrita con cifras) se arman en dos lugares:

- **Mes cerrado:** en Python, en el diccionario `tit` de `scripts/actualizar_datos.py` (busque `tit = {`). Cada clave
  corresponde a un `data-titular="…"` en `index.html`. Ejemplo:

  ```python
  "demanda": f"La demanda del SIN sumó {fnum(DEM.get(mf, np.nan))} GWh en {mtxt}, {signo(vm(DEM)[2])} frente al año anterior",
  ```

  `fnum(valor, decimales)` da formato colombiano (1.234,5) y escribe "n.d." si no hay dato. Si el titular queda con
  algún "n.d.", el código lo cambia completo por "XM aún no publica completo…" (diccionario `FALTA`). Si agrega un titular
  nuevo, agregue también su entrada en `FALTA`.

- **Operación diaria y proyecciones:** en JavaScript, en `docs/assets/app.js`, dentro de la función del bloque. Busque
  `$("hallazgo-` seguido del id del bloque. Ejemplo: `$("hallazgo-bolsa-agentes")` está en `bolsaAgentes()`.

Un titular describe lo que muestran los datos (subió, bajó, cuánto, frente a qué). No atribuye causas.

Comprobación: para titulares en Python, corra las pruebas. La prueba `test_titulares_nunca_muestran_nd…` verifica que
ningún titular quede con "n.d.".

## 3.3 Agregar una variable al comparativo del último día (D-1, M-1, A-1)

Es el cambio de datos más sencillo: la tabla se arma sola.

1. Asegúrese de que la serie diaria ya se descarga en `construir()` (busque su nombre de Sinergox, por ejemplo
   `"DemaSIN"`). Si no, agregue la descarga (ver 3.5).
2. En `scripts/actualizar_datos.py`, busque `"operativa": SEC.bloque_comparativo([` (o `"comercial"`) y agregue una
   tupla:

   ```python
   ("vertimientos", "Vertimientos", "GWh", "pct", 2, "VertEner", dia_s(vert, esc=GWH)),
   #  clave         nombre visible  unidad  tipo   decimales  fuente   serie diaria (índice = fecha)
   ```

   - `tipo`: `"pct"` muestra la variación en %; `"pp"` en puntos porcentuales (para series que ya son porcentajes,
     como el volumen útil).
   - `dia_s(df, esc=GWH)` suma por día y pasa de kWh a GWh. Para precios use `dia_s(df, how="mean")`.
3. Corra `python -m pytest tests`.

La referencia "año anterior" solo tiene dato si la serie se descarga con al menos 13 meses de historia. Las que se
descargan desde `ext` (24 meses) o desde `hist` (5 años) cumplen.

## 3.4 Agregar un gráfico nuevo (ejemplo completo: vertimientos diarios)

Cuatro pasos: descargar, ponerlo en el JSON, crear el contenedor en la página y dibujarlo.

**Paso 1. Descargar** (`scripts/actualizar_datos.py`, dentro de `construir()`, junto a las demás descargas del
sistema):

```python
vert = xm.diaria("VertEner", "Sistema", d_ini, corte_d)       # kWh por día
```

**Paso 2. Ponerlo en el JSON.** Busque el diccionario `reciente = {` y agregue una clave. `por_dia()` ya alinea la
serie con los días de la ventana y deja `None` en los días sin publicación:

```python
"vertimientos": por_dia(vert, esc=GWH, dec=2),
```

**Paso 3. Crear el contenedor** (`docs/index.html`, dentro de la sección donde quiere el gráfico, por ejemplo
`<section id="reciente">`):

```html
<figure class="grafico">
  <div class="grafico__cabeza"><figcaption>Vertimientos diarios del SIN (GWh)</figcaption><button type="button" class="enlace" data-csv="g-r-vert">Descargar CSV</button></div>
  <div id="g-r-vert" class="lienzo"></div>
  <p class="fuente">Fuente: XM Sinergox: VertEner del sistema, energía de cada día.</p>
</figure>
```

El botón "Descargar CSV" funciona solo, con el mismo id del contenedor (`data-csv="g-r-vert"`).

**Paso 4. Dibujarlo** (`docs/assets/app.js`, dentro de la función del bloque, aquí `reciente()`, después de los
demás `G.dibujar`):

```js
G.dibujar($("g-r-vert"), { x, fechas: true, dec: 2, suf: " GWh", series: [
  B("Vertimientos", R.vertimientos, C.celeste)] });
```

Dentro de `reciente()`, `B(…)` (barras) y `L(…)` (líneas) ya recortan la serie a la ventana de 15, 30 o 45 días.

Opciones de `G.dibujar` más usadas:

| Opción | Para qué |
|---|---|
| `x` | Etiquetas del eje horizontal (fechas `AAAA-MM-DD` o meses `nov-26`) |
| `fechas: true` | El eje horizontal son días |
| `series` | Lista de series: `{ n: nombre, v: valores, c: color, tipo: "linea" \| "barra" \| "area" }` |
| `dec`, `suf` | Decimales y unidad del eje izquierdo |
| `eje: 2` (en una serie), `dec2`, `suf2` | Usar el eje derecho para una serie |
| `apiladas: true` | Barras apiladas |
| `cero: false` | El eje no empieza en cero (útil para precios o porcentajes altos) |
| `marca: i` | Línea vertical en la posición `i` (se usa para marcar el cierre del mes) |
| `dash: "6 3"`, `grosor: 2` (en una serie) | Línea punteada o más gruesa |

Si no hay datos, dibuje un aviso en lugar del gráfico:
`G.vacio($("g-r-vert"), "Este dato aparecerá con la próxima actualización.");`

**Comprobación:** corra `python scripts/actualizar_datos.py` (o espere a que corra en GitHub) y revise la página.
Agregue una prueba en `tests/test_portal.py` que verifique la clave nueva, por ejemplo:

```python
def test_reciente_trae_vertimientos(base):
    d, _, _ = base
    assert len(d["reciente"]["vertimientos"]) == len(d["reciente"]["x"])
```

Si la métrica es nueva para las pruebas, `tests/fake_xm.py` devuelve datos inventados para cualquier métrica de
Sinergox, así que normalmente no hay que tocarlo.

## 3.5 Usar una métrica de Sinergox

`scripts/xm_api.py` tiene cuatro funciones. Use la que corresponda a cómo publica XM la métrica:

| Función | Para métricas | Devuelve |
|---|---|---|
| `xm.horaria(metrica, entidad, inicio, fin)` | Horarias (24 valores por día) | Una fila por día y código: `Date`, `codigo`, `valor` (suma de las 24 horas; con `"mean"` como quinto argumento, promedio), `max_h`, `min_h` |
| `xm.horas(metrica, entidad, inicio, fin)` | Horarias, cuando necesita cada hora | `Date`, `codigo`, `h01` … `h24` |
| `xm.diaria(metrica, entidad, inicio, fin)` | Diarias | `Date`, `codigo`, `valor` |
| `xm.mensual(metrica, entidad, inicio, fin)` | Mensuales | `Date`, `codigo`, `valor` |

- `entidad` es `"Sistema"`, `"Recurso"`, `"Agente"`, `"Embalse"`, etc.
- Si no sabe si una métrica es horaria o diaria, consulte el listado de métricas de XM: la métrica `ListadoMetricas`
  dice para cada una su ruta (`hourly`, `daily`, `monthly`) y su unidad.
- Las unidades de XM casi siempre son kWh y COP: use `GWH` (1e-6) y `MILMILL` (1e-9) para pasarlas a GWh y a miles de
  millones.

## 3.6 Usar un conjunto de datos de SIMEM

```python
df = sm.dataset("7f16cb", fecha_inicio, fecha_fin)      # devuelve una tabla de pandas
```

1. **Encontrar el código del conjunto.** En https://www.simem.co, sección de datos, cada conjunto tiene un código de 6
   caracteres. El catálogo completo es el conjunto `e007fb`, y el inventario de variables, `a5a6c4`.
2. **Ver sus columnas antes de programar:** descargue unos días y mire `df.columns` y `df.head()`.
3. **Cuidados que ya nos han pasado:**
   - Muchos conjuntos tienen **varias publicaciones o versiones** de la misma fecha. Quédese con la última
     (`FechaPublicacion`, `FechaEjecucion` o `Version` más reciente). Vea `_ultima()` en `scripts/secciones.py`.
   - Las proyecciones vienen **por área operativa**. El área `Are0010` es el SIN completo (`SIN` en
     `scripts/secciones.py`); no sume todas las áreas o contará doble.
   - **Revise las unidades con los datos.** En el balance de corto plazo (`06b8bc`), la demanda viene en MWh y la
     generación en kWh. Se detectó porque, sin convertir, la demanda daba mil veces menos que la generación.
   - Algunos conjuntos se publican **una vez al mes** (por ejemplo, el pronóstico del CND, `a016ba`, el día 1 para el
     mes anterior). No los ponga en la banda diaria.
4. Ponga el procesamiento en una función de `scripts/secciones.py` y agregue una prueba en `tests/test_portal.py` con
   una tabla pequeña inventada (vea `test_proyecciones_usan_el_area_del_sin_y_la_ultima_publicacion`).

## 3.7 Cambiar colores o tipografía

Todo está en `docs/assets/estilo.css`, en variables al comienzo del archivo:

- `:root, [data-tema="claro"]` → colores del modo claro.
- `[data-tema="oscuro"]` → los mismos nombres para el modo oscuro.
- Más abajo, `--banda-mes`, `--banda-diario` y `--banda-futuro` son los colores de cada banda.

Cambie siempre el color en **los dos modos**. Los gráficos leen estos mismos colores (función `paleta()` en
`app.js`), así que no hay que tocar los gráficos.

Revise el contraste: el texto gris sobre blanco debe seguir leyéndose bien (contraste de al menos 4,5:1).

## 3.8 Cambiar el nombre de un agente o de un grupo empresarial

Los nombres salen de `ListadoAgentes` de XM y se acortan solos. Para fijar el nombre de un grupo (las tres primeras
letras del código SIC), edite `NOMBRES_CORTOS` en `scripts/actualizar_datos.py`:

```python
NOMBRES_CORTOS = {
    "EPM": "EPM", "END": "Enel Colombia", "ISG": "ISAGEN", ...
    "XYZ": "Nombre corto del grupo",      # nuevo
}
```

## 3.9 Asignar un embalse nuevo a su agente

Si XM agrega un embalse, aparece en `meta.embalses_sin_agente` del JSON y en la metodología. Agréguelo a
`EMBALSE_CENTRAL` en `scripts/actualizar_datos.py` con el nombre de la central que lo usa, tal como aparece en
`ListadoRecursos`:

```python
EMBALSE_CENTRAL = { ..., "NOMBRE DEL EMBALSE": "NOMBRE DE LA CENTRAL" }
```

## 3.10 Cambiar la ventana de días o de meses

- **Ventana diaria (15, 30 o 45 días):** el máximo que se descarga es `DIAS_RECIENTES = 45` en
  `scripts/actualizar_datos.py`. Los botones están en `index.html` (`data-ventana="15"` …) y la validación en `app.js`
  (`if (![15, 30, 45].includes(S.ventana))`). Si agrega un botón de 60 días, suba `DIAS_RECIENTES` a 60 y actualice
  la validación.
- **Meses del mes cerrado (3, 6 o 12):** botones `data-periodo` y validación `[3, 6, 12]`. Los datos traen 12 meses.
- **Años de historia de la estacionalidad:** `ANIOS_HISTORIA = 5`.

## 3.11 Cambiar la hora de la actualización diaria

En `.github/workflows/actualizar.yml`:

```yaml
- cron: "17 11 * * *"     # minuto 17, hora 11 UTC = 06:17 en Colombia (UTC−5)
```

Para Colombia, sume 5 horas a la hora local. GitHub puede retrasar las tareas programadas varias horas cuando tiene
mucha carga; eso no se puede controlar desde el proyecto.

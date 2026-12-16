# 2. Trabajar en su computador

## Lo que necesita instalar (una sola vez)

1. **Python 3.12** (https://www.python.org/downloads/). En Windows, marque la casilla *Add Python to PATH* al instalar.
2. **Git** (https://git-scm.com/downloads).
3. Un editor de código, por ejemplo **Visual Studio Code**.

Compruebe en una terminal (en Windows, *PowerShell*):

```bash
python --version      # debe decir Python 3.12.x
git --version
```

## Descargar el proyecto (una sola vez)

```bash
git clone https://github.com/CamiloCJ025/portal_mem_xm.git
cd portal_mem_xm
python -m venv .venv
```

Active el entorno virtual cada vez que abra una terminal nueva:

```bash
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS o Linux
source .venv/bin/activate
```

E instale las librerías:

```bash
pip install -r requirements.txt pytest
```

## El ciclo de trabajo para cualquier cambio

Siga siempre estos pasos, en este orden.

### 1. Traer lo último y crear una rama

```bash
git checkout main
git pull
git checkout -b nombre-corto-del-cambio      # por ejemplo: titulo-hidrologia
```

Nunca trabaje directo sobre `main`: la tarea diaria escribe ahí y además publica el sitio.

### 2. Hacer el cambio

Use las recetas de la [guía 3](03-cambios-frecuentes.md).

### 3. Correr las pruebas

```bash
python -m pytest tests
```

Todas deben pasar (al final dice `NN passed`). Las pruebas usan datos inventados de `tests/fake_xm.py`, no se
conectan a XM y tardan unos segundos. Si una falla, lea el mensaje: dice qué prueba falló y qué valor esperaba.

### 4. Ver la página con los datos publicados

No necesita descargar datos de XM para revisar un cambio de textos o de diseño: use el JSON que ya está en el
repositorio.

```bash
python -m http.server -d docs 8000
```

Abra http://localhost:8000 en el navegador. Para detener el servidor, presione `Ctrl + C` en la terminal.

Revise también:

- **Celular:** en el navegador, presione `F12` y active la vista de dispositivo móvil (ícono de celular).
- **Modo oscuro:** botón "Modo oscuro" arriba a la derecha.
- **Errores:** en `F12`, pestaña *Console*. No debe haber mensajes en rojo.

### 5. (Solo si cambió cálculos) Descargar datos reales

```bash
python scripts/actualizar_datos.py
```

- Tarda entre 15 y 40 minutos porque descarga 5 años de historia. Para que las siguientes corridas sean más rápidas,
  use la caché local:

  ```bash
  # Windows (PowerShell)
  $env:XM_CACHE = ".cache/xm"; python scripts/actualizar_datos.py
  # macOS o Linux
  XM_CACHE=.cache/xm python scripts/actualizar_datos.py
  ```

- Para fijar el mes cerrado a mano: `python scripts/actualizar_datos.py --fin 2026-11-30`.
- El resultado queda en `docs/data/mem.json`. Revíselo con el servidor del paso 4.
- **No suba ese `mem.json` en su pull request:** déjelo como estaba con `git checkout docs/data/mem.json`. La tarea
  diaria lo regenera; si lo sube, puede chocar con la actualización del día.

### 6. Guardar y subir

```bash
git status                               # revise qué archivos cambió
git add archivo1 archivo2                # agregue solo lo que corresponde
git commit -m "Descripción corta en español de lo que cambió"
git push -u origin nombre-corto-del-cambio
```

### 7. Abrir el pull request

En GitHub aparece el botón **Compare & pull request**. En la descripción explique qué cambia y cómo lo revisó.
Cuando esté aprobado, use **Squash and merge**. Al fusionarlo, GitHub Actions corre la actualización y publica el
sitio en unos 20 minutos.

## Si algo sale mal en su computador

| Mensaje | Qué hacer |
|---|---|
| `python no se reconoce como un comando` | Reinstale Python marcando *Add Python to PATH*, o use `py` en lugar de `python` |
| `Activate.ps1 no se puede cargar porque la ejecución de scripts está deshabilitada` | Ejecute una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` en PowerShell |
| `ModuleNotFoundError: No module named 'pandas'` | El entorno virtual no está activo: actívelo e instale de nuevo las librerías |
| La página muestra "No se pudieron cargar los datos" | Abrió `index.html` con doble clic. Use el servidor del paso 4 |
| `actualizar_datos.py` muestra muchos `WARNING … Read timed out` | XM está lento. Espere: reintenta solo. Si falla del todo, inténtelo más tarde |

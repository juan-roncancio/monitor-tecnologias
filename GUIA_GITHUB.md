# Cómo subir el monitor de tecnologías a GitHub, paso a paso

Esta guía usa solo el navegador. No tienes que instalar nada en tu computador.
Al final el proyecto se ejecuta solo todos los días y publica el reporte en una página web.

---

## Paso 0. Descomprime el proyecto

1. Descarga `monitor-tecnologias.zip` y descomprímelo.
2. Te queda una carpeta `monitor-tecnologias` con esto adentro:
   `.github`, `config`, `data`, `docs`, `excel`, `plantillas`, `scripts`, `src`, `tests`, `main.py`, `README.md`, `requirements.txt`, `.gitignore`.

> La carpeta `.github` y el archivo `.gitignore` empiezan con punto, así que tu computador
> puede ocultarlos. Para verlos: en **Windows**, Explorador → Vista → marca "Elementos ocultos".
> En **Mac**, abre la carpeta en Finder y presiona `Cmd + Shift + .`

---

## Paso 1. Crea el repositorio

1. Entra a [github.com](https://github.com) e inicia sesión. Si no tienes cuenta, créala, es gratis.
2. Arriba a la derecha haz clic en **+** → **New repository**.
3. Llena el formulario así:
   - **Repository name:** `monitor-tecnologias`
   - **Public** (con una cuenta gratis, GitHub Pages solo funciona en repos públicos y las Actions no tienen límite de minutos).
   - **No** marques "Add a README file" (el proyecto ya trae uno).
4. Clic en **Create repository**.

---

## Paso 2. Sube los archivos

1. En la página del repo vacío, haz clic en el enlace **uploading an existing file**.
2. Abre la carpeta `monitor-tecnologias` en tu computador, selecciona **todo lo que tiene adentro**
   (no la carpeta en sí) y arrástralo a la ventana de GitHub.
3. Espera a que termine de cargar. Abajo, en "Commit changes", escribe `Primera versión` y clic en **Commit changes**.
4. Revisa que en el repo aparezcan las carpetas `config`, `scripts`, `src` y `tests` y el archivo `main.py`.

---

## Paso 3. Revisa que hayan subido los workflows (importante)

Los workflows son los archivos que hacen que el proyecto corra solo. Están en `.github/workflows/`
y a veces el navegador no los sube porque son carpetas ocultas.

1. En tu repo, busca la carpeta `.github`. Si está y adentro de `workflows` hay dos archivos
   (`actualizar_diario.yml` y `backfill_manual.yml`), pasa al Paso 4.
2. Si **no** está, créalos a mano:
   1. Clic en **Add file** → **Create new file**.
   2. En el nombre escribe exactamente `.github/workflows/actualizar_diario.yml`
      (al escribir cada `/` GitHub crea la carpeta).
   3. En tu computador abre `monitor-tecnologias/.github/workflows/actualizar_diario.yml` con el Bloc
      de notas o VS Code, copia todo el contenido y pégalo en GitHub.
   4. Clic en **Commit changes** → **Commit changes**.
   5. Repite lo mismo con `.github/workflows/backfill_manual.yml`.

---

## Paso 4. Dale permiso al robot para guardar datos

Todos los días el proyecto guarda los datos nuevos en el mismo repo. Para eso necesita permiso de escritura.

1. En tu repo: **Settings** (la pestaña con el engranaje).
2. Menú izquierdo: **Actions** → **General**.
3. Baja hasta **Workflow permissions** y marca **Read and write permissions**.
4. Clic en **Save**.

---

## Paso 5. Haz la primera prueba

1. Ve a la pestaña **Actions**. Si aparece un botón verde que dice
   "I understand my workflows, go ahead and enable them", haz clic en él.
2. En el menú izquierdo elige **Actualización diaria**.
3. A la derecha, clic en **Run workflow** → **Run workflow** (el botón verde).
4. Refresca la página. Aparece una corrida con un círculo amarillo (corriendo).
   Tarda unos minutos.
5. Resultado:
   - ✅ **Check verde:** funcionó. La carpeta `data/` ya tiene los datos de los últimos 7 días y `docs/` el reporte.
   - ❌ **X roja:** haz clic en la corrida, luego en el paso que tiene la X, copia el texto del error y pégamelo en el chat.

---

## Paso 6. Carga el histórico

Esto baja todos los datos desde el año 2000. Lo mejor es hacerlo en dos tramos, porque cada corrida tiene un límite de 6 horas.

1. **Actions** → en el menú izquierdo elige **Backfill histórico (manual)**.
2. **Run workflow**. En los campos pon:
   - Año inicial: `2000`
   - Año final: `2012`
   - Deja "Re-descargar años ya guardados" sin marcar.
3. Clic en **Run workflow**.
4. Cuando termine (puede tardar un par de horas), repite con Año inicial `2013` y Año final `2026`.

> El primer paso de esta corrida, **"Verificar fuentes de XM"**, revisa todas las métricas.
> Ábrelo y copia lo que imprime: trae la clasificación de cada planta por tecnología y, en la
> sección 3, los códigos de SIMEM para las curvas NEP y NPV. Pégamelo en el chat y dejo las
> curvas amarradas en la configuración.

Si un mes falla, la corrida igual guarda lo que sí bajó. Para repetir un año, vuelve a correrlo
con "Re-descargar años ya guardados" marcado.

---

## Paso 7. Publica el reporte en una página web

Puedes hacerlo cuando quieras; el reporte aparece después de la primera corrida del Paso 5.

1. **Settings** → menú izquierdo **Pages**.
2. En **Source** elige **Deploy from a branch**.
3. En **Branch** elige `main` y al lado la carpeta `/docs`. Clic en **Save**.
4. Espera unos minutos y refresca. Arriba aparece la dirección del reporte, algo como:
   `https://TU-USUARIO.github.io/monitor-tecnologias/`

Guárdala en favoritos: ese es tu reporte diario.

---

## Paso 8. Sube tus Excel

1. Descarga la plantilla: en el repo entra a `plantillas/plantilla_monitor.xlsx` → botón de descarga.
2. Llénala siguiendo la hoja LEEME (borra las hojas de ejemplo, que tienen datos ficticios).
3. Para revisarla antes: abre `https://TU-USUARIO.github.io/monitor-tecnologias/cargar_excel.html`
   y arrastra el archivo. Nada se publica.
4. Para publicarla: en el repo entra a la carpeta `excel/` → **Add file** → **Upload files** →
   arrastra el Excel → **Commit changes**. En unos minutos aparece una sección nueva al final del reporte.
5. Para actualizarla, sube otra vez el archivo con el mismo nombre. Para quitarla, borra el archivo de `excel/`.

---

## Paso 9. Ya quedó

- Todos los días a las **7:00 a.m. hora Colombia** el proyecto baja los datos de XM, los guarda y actualiza la página.
- Para verlo correr, entra a la pestaña **Actions**.
- Si una mañana quieres forzar la actualización, haz lo mismo que en el Paso 5.
- Si quieres que GitHub te avise cuando algo falle: arriba a la derecha en tu foto → **Settings** →
  **Notifications** → en **Actions** marca "Only notify for failed workflows".

---

## Opcional: si ya usas git en tu computador

En vez de los pasos 2 y 3 puedes hacer esto desde una terminal adentro de la carpeta `monitor-tecnologias`
(así los archivos ocultos siempre suben):

```bash
git init
git add .
git commit -m "Primera versión"
git branch -M main
git remote add origin https://github.com/TU-USUARIO/monitor-tecnologias.git
git push -u origin main
```

Después sigue desde el Paso 4.

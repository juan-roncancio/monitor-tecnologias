# Monitor de tecnologías de generación · Colombia

Reporte diario de la generación eléctrica del SIN por tecnología, con datos oficiales de
XM (API SINERGOX vía `pydataxm` y SIMEM). Corre solo en GitHub Actions todos los días a
las 7:00 a.m. y publica el reporte en GitHub Pages. Además, muestra las gráficas de los
Excel que subas a la carpeta `excel/`.

## Qué muestra

| Indicador | Unidad | Fuente XM | Estado |
|---|---|---|---|
| Capacidad efectiva neta por tecnología | MW y % | `CapEfecNeta` / Recurso | PLAUSIBLE |
| Generación por tecnología | GWh y % | `Gene` / Recurso | CONFIRMADO |
| Emisiones por tecnología | t CO2e | `EmisionesCO2` + `EmisionesCH4` + `EmisionesN2O` / RecursoComb (CH4 ×28, N2O ×265) | CO2 CONFIRMADO, CH4/N2O PLAUSIBLE |
| Factor de planta (día y promedio 30 días) | % | calculado: GWh ÷ (MW × 24 h) | – |
| Intensidad de emisiones del SIN | g CO2e/kWh | `factorEmisionCO2e` / Sistema (y emisiones ÷ generación) | PLAUSIBLE |
| Nivel del embalse agregado | % vol. útil | `PorcVoluUtilDiar` / Sistema | PLAUSIBLE |
| Curvas NEP y NPV | % vol. útil | SIMEM (código a confirmar con el verificador) | PENDIENTE |
| Tecnología de cada planta | – | `ListadoRecursos` / Sistema | CONFIRMADO |

CONFIRMADO = aparece en los notebooks oficiales de XM. PLAUSIBLE = está en el listado
oficial de métricas pero sin ejemplo; `scripts/verificar_fuentes.py` lo prueba en vivo.
Las métricas opcionales que fallen dejan su columna vacía y el resto sigue funcionando.

**Tecnologías y colores** (en `config/tecnologias.py`): Hidro #1C75BC, Solar #FFC843,
Viento #92278F, Carbón #333333, Gas #EF4136, Biomasa #47B978, Líquidos #F7941D, Otros #00A79D.
Cada planta se clasifica por el combustible que reporta XM (`Values_EnerSource`), con las
reglas de `REGLAS` en ese mismo archivo.

## Curvas NEP y NPV

1. Corre `python scripts/verificar_fuentes.py` (o el workflow de backfill, que lo corre primero).
   La sección 3 lista las variables y datasets de SIMEM que mencionan NEP o vertimiento.
2. Copia el código en `config/tecnologias.py` → `CURVAS_EMBALSE` (`cod_variable` o `dataset_id`).
3. Mientras tanto, puedes llenar `config/curvas_embalse.csv` (fecha, nep, npv, en %). Cada valor
   se mantiene hasta la siguiente fecha, así que basta con un valor por mes.

## Cargar datos desde Excel

- Descarga `plantillas/plantilla_monitor.xlsx`; la hoja LEEME explica las reglas.
- Cada hoja de datos es una gráfica: fila 1 = encabezados, columna A = eje, demás columnas = series.
- La hoja `config` define título, tipo (linea, barras, barras_apiladas, area, torta, tabla), unidad y nota.
- **Publicar**: sube el archivo a `excel/`. El workflow se dispara solo y agrega la sección al reporte.
- **Revisar sin publicar**: abre `cargar_excel.html` en la página del reporte y arrastra el archivo.
  Se lee en el navegador y no se guarda en ningún lado.

## Estructura

```
config/tecnologias.py        tecnologías, colores, reglas, métricas, NEP/NPV
config/curvas_embalse.csv    respaldo manual de NEP/NPV
src/xm.py                    descarga XM y agregación por tecnología
src/storage.py               Parquet por año + DuckDB
src/excel.py                 lectura de excel/*.xlsx
src/reporte.py               reporte HTML (Plotly)
main.py                      actualización diaria
scripts/verificar_fuentes.py validación en vivo (correr primero)
scripts/backfill_historico.py histórico desde 2000
docs/                        página publicada (index.html, cargar_excel.html, reportes/, datos/)
data/                        tecnologia_diario/, sistema_diario/, embalse_diario/, excel/
excel/                       aquí van tus Excel
plantillas/                  plantilla de Excel
```

## Correr en tu computador

```bash
pip install -r requirements.txt
python scripts/verificar_fuentes.py
python main.py                        # últimos 7 días + reporte en docs/index.html
python main.py --solo-reporte         # solo regenera (por ejemplo tras cambiar un Excel)
python scripts/backfill_historico.py --desde 2000
python tests/test_pipeline.py         # prueba completa con datos simulados, sin red
```

Consultas libres con SQL:

```python
from src.storage import consulta
consulta("SELECT year(fecha) a, tecnologia, sum(gen_gwh)/1000 twh FROM tecnologia_diario GROUP BY 1,2 ORDER BY 1")
```

## Limitaciones conocidas

- La tecnología de cada planta sale del `ListadoRecursos` actual. Una planta retirada que ya
  no aparezca en el listado queda como "Otros" en el histórico (el log lo avisa).
- La unidad de capacidad (kW/MW) se deduce por magnitud. Cuando el verificador la confirme,
  fíjala en `UNIDAD_CAPACIDAD`.
- `EmisionesCO2Eq` por recurso es una intensidad (g/kWh), no masa; por eso las emisiones
  se calculan con `EmisionesCO2/CH4/N2O` por planta y combustible.
- Las emisiones por planta solo existen desde que XM empezó a publicarlas; antes quedan vacías.

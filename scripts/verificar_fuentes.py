"""
Corre esto primero. Valida contra XM en vivo:
  1. Que cada MetricId/Entity exista y responda; muestra columnas y magnitudes (para unidades).
  2. Cómo quedan clasificadas las plantas por tecnología (revisa la columna 'tecnologia').
  3. Busca en el catálogo de SIMEM las variables/datasets de NEP y NPV, para que pongas
     el código en config/tecnologias.py -> CURVAS_EMBALSE.

    python scripts/verificar_fuentes.py
"""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from config.tecnologias import CURVAS_EMBALSE, METRICAS  # noqa: E402
from src import xm  # noqa: E402

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)
pd.set_option("display.max_colwidth", 60)


def main():
    api = xm.api()
    inv = api.get_collections()
    dia = dt.date.today() - dt.timedelta(days=3)
    ok = True
    print(f"== 1. Métricas SINERGOX (prueba con {dia})\n")
    for clave, m in METRICAS.items():
        existe = not inv.query("MetricId == @m['metric_id'] and Entity == @m['entity']").empty
        print(f"[{'OK' if existe else 'NO'}] {clave:15s} {m['metric_id']}/{m['entity']} ({m['estado']})")
        if not existe:
            ok = ok and not m.get("obligatoria", False)
            continue
        try:
            df = xm.numerico(api.request_data(m["metric_id"], m["entity"], dia, dia))
            print(f"     {len(df)} filas. Columnas: {list(df.columns)[:10]}")
            horas = [c for c in df.columns if c.startswith("Values_Hour")]
            if horas:
                print(f"     Suma del día (todas las filas): {df[horas].sum().sum():,.1f}")
            elif clave != "listado":
                print(f"     Suma del día: {xm._valor_diario(df).sum():,.1f}  (muestra: {xm._valor_diario(df).head(3).tolist()})")
        except Exception as e:  # noqa: BLE001
            print(f"     consulta falló: {e}")
            ok = ok and not m.get("obligatoria", False)

    print("\n== 2. Clasificación de plantas\n")
    cat = xm.listado_plantas()
    res = cat.groupby(["tecnologia", "tipo_xm", "fuente_xm"], dropna=False).size().rename("plantas")
    print(res.to_string())

    print("\n== 3. Curvas NEP / NPV en SIMEM\n")
    try:
        from pydataxm.pydatasimem import CatalogSIMEM, VariableSIMEM
        variables = VariableSIMEM.get_collection()
        datasets = CatalogSIMEM("Datasets").get_data()
        for nombre, cfg in CURVAS_EMBALSE.items():
            print(f"-- {nombre.upper()} (configurado: variable={cfg['cod_variable']}, dataset={cfg['dataset_id']})")
            for etiqueta, df in (("Variables", variables), ("Datasets", datasets)):
                texto = df.astype(str).agg(" ".join, axis=1).map(xm.norm)
                hits = df[texto.apply(lambda t: any(xm.norm(b) in t for b in cfg["buscar"]))]
                if len(hits):
                    print(f"   {etiqueta} candidatos:\n{hits.head(10).to_string(index=False)}")
                else:
                    print(f"   {etiqueta}: sin coincidencias")
    except Exception as e:  # noqa: BLE001
        print(f"   No se pudo leer el catálogo de SIMEM: {e}")

    print("\nTodo listo." if ok else "\nFalló una métrica obligatoria.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

"""Parquet particionado por año (data/<tabla>/anio=YYYY.parquet) + consultas DuckDB."""
from pathlib import Path

import duckdb
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"

LLAVES = {
    "tecnologia_diario": ["fecha", "tecnologia"],
    "sistema_diario": ["fecha"],
    "embalse_diario": ["fecha"],
}


def _ruta(tabla, anio):
    return DATA / tabla / f"anio={anio}.parquet"


def upsert(tabla, df):
    """Inserta o reemplaza por llave. Solo reescribe los años que llegan."""
    if df is None or df.empty:
        return 0
    df = df.copy()
    df["fecha"] = pd.to_datetime(df["fecha"])
    llaves = LLAVES[tabla]
    for anio, nuevo in df.groupby(df["fecha"].dt.year):
        ruta = _ruta(tabla, anio)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        if ruta.exists():
            viejo = pd.read_parquet(ruta)
            viejo["fecha"] = pd.to_datetime(viejo["fecha"])
            # Las columnas que llegan vacías no borran un valor que ya existía
            nuevo = nuevo.set_index(llaves).combine_first(
                viejo.set_index(llaves).reindex(nuevo.set_index(llaves).index)).reset_index()
            combinado = pd.concat([viejo, nuevo], ignore_index=True).drop_duplicates(llaves, keep="last")
        else:
            combinado = nuevo
        combinado.sort_values(llaves).to_parquet(ruta, index=False)
    return len(df)


def anios_guardados(tabla):
    carpeta = DATA / tabla
    if not carpeta.exists():
        return set()
    return {int(p.stem.split("=")[1]) for p in carpeta.glob("anio=*.parquet")}


def conexion():
    con = duckdb.connect()
    for tabla in LLAVES:
        if list((DATA / tabla).glob("anio=*.parquet")):
            patron = (DATA / tabla / "anio=*.parquet").as_posix()
            con.execute(f"CREATE VIEW {tabla} AS SELECT * FROM read_parquet('{patron}', union_by_name=true)")
    return con


def consulta(sql):
    """SQL sobre todas las particiones: tecnologia_diario, sistema_diario, embalse_diario."""
    return conexion().execute(sql).df()


def existe(tabla):
    return bool(anios_guardados(tabla))

"""Descarga de XM (SINERGOX vía pydataxm.ReadDB y SIMEM vía pydatasimem) y agregación por tecnología."""
import datetime as dt
import logging
import time
import unicodedata
from pathlib import Path

import pandas as pd

from config.tecnologias import (
    EMBALSES_SIN, METRICAS, REGLAS, TECNOLOGIAS, UNIDAD_CAPACIDAD,
)

log = logging.getLogger(__name__)
RAIZ = Path(__file__).resolve().parent.parent
SIMEM_RESERVAS = "c51127"   # CONFIRMADO: notebook oficial de aportes y reservas
_api = None


# --- utilidades -----------------------------------------------------------------
def api():
    global _api
    if _api is None:
        from pydataxm import pydataxm
        _api = pydataxm.ReadDB()
    return _api


def reintentar(fn, *args, intentos=4, **kw):
    for i in range(1, intentos + 1):
        try:
            return fn(*args, **kw)
        except Exception as e:  # noqa: BLE001
            if i == intentos:
                raise
            log.warning("Intento %d/%d falló (%s); reintento en %ds", i, intentos, e, 2 ** i)
            time.sleep(2 ** i)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return s.upper().strip()


def clasificar(fuente, tipo=None):
    """Tecnología a partir de Values_EnerSource (y Values_Type como respaldo)."""
    for texto in (norm(fuente), norm(tipo)):
        if not texto:
            continue
        for tec, claves in REGLAS:
            if any(c in texto for c in claves):
                return tec
    return "otros"


def pedir(clave, inicio, fin):
    m = METRICAS[clave]
    df = reintentar(api().request_data, m["metric_id"], m["entity"], inicio, fin)
    return numerico(df) if df is not None else pd.DataFrame()


def numerico(df):
    """XM a veces entrega los valores como texto: se convierten a número."""
    for c in df.columns:
        if c.startswith("Values_Hour") or c in ("Values_Value", "Value"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def _codigo(df):
    # Horarias: Values_code. Diarias (CapEfecNeta, PorcVoluUtilDiar): Code. Listas: Values_Code.
    for col in ("Values_code", "Values_Code", "Code", "code"):
        if col in df.columns:
            return df[col].astype(str).str.strip()
    raise RuntimeError(f"No encuentro columna de código en {list(df.columns)}")


def _horas(df):
    cols = [c for c in df.columns if c.startswith("Values_Hour")]
    if not cols:
        raise RuntimeError(f"Respuesta sin columnas horarias: {list(df.columns)}")
    return sorted(cols)


def _valor_diario(df):
    """Columna de valor de una métrica diaria (normalmente Values_Value)."""
    for col in ("Values_Value", "Value"):
        if col in df.columns:
            return pd.to_numeric(df[col], errors="coerce")
    excluir = {"Values_code", "Values_Code", "Code", "code", "Id", "Date"}
    num = [c for c in df.columns if c not in excluir
           and pd.api.types.is_numeric_dtype(df[c])]
    if not num:
        raise RuntimeError(f"No encuentro columna de valor en {list(df.columns)}")
    return pd.to_numeric(df[num[0]], errors="coerce")


def _fecha(df):
    return pd.to_datetime(df["Date"]).dt.date


# --- catálogo de plantas --------------------------------------------------------
def listado_plantas():
    hoy = dt.date.today()
    df = pedir("listado", hoy, hoy)
    if df.empty:
        raise RuntimeError("ListadoRecursos vino vacío")
    cat = pd.DataFrame({
        "codigo": df["Values_Code"].astype(str).str.strip(),
        "planta": df.get("Values_Name"),
        "tipo_xm": df.get("Values_Type"),
        "fuente_xm": df.get("Values_EnerSource"),
        "agente": df.get("Values_CompanyCode"),
    })
    cat["tecnologia"] = [clasificar(f, t) for f, t in zip(cat["fuente_xm"], cat["tipo_xm"])]
    return cat.drop_duplicates("codigo", keep="last").reset_index(drop=True)


# --- detección de unidades ------------------------------------------------------
def _factor_capacidad(total_dia):
    """Capacidad del SIN ~ 20.000 MW. Si el total diario supera 1e6 viene en kW."""
    if UNIDAD_CAPACIDAD == "MW":
        return 1
    if UNIDAD_CAPACIDAD == "kW":
        return 1 / 1000
    f = 1 / 1000 if total_dia > 1e6 else 1
    log.info("Capacidad: total %.0f -> se asume %s", total_dia, "kW" if f != 1 else "MW")
    return f


# --- descarga de un rango -------------------------------------------------------
def _opcional(clave, inicio, fin):
    try:
        df = pedir(clave, inicio, fin)
        if df.empty:
            log.warning("%s sin datos entre %s y %s", METRICAS[clave]["metric_id"], inicio, fin)
        return df
    except Exception as e:  # noqa: BLE001
        log.warning("%s no disponible: %s", METRICAS[clave]["metric_id"], e)
        return pd.DataFrame()


def descargar_rango(inicio, fin, catalogo):
    """
    Devuelve (por_tecnologia, sistema):
      por_tecnologia: fecha, tecnologia, gen_gwh, cap_mw, emis_tco2e
      sistema: fecha, gen_gwh, cap_mw, emis_tco2e, intensidad_xm, intensidad_calc, renovable_pct
    """
    tec_de = catalogo.set_index("codigo")["tecnologia"]

    # Generación (kWh por hora -> GWh por día)
    g = pedir("generacion", inicio, fin)
    if g.empty:
        return pd.DataFrame(), pd.DataFrame()
    horas = _horas(g)
    g = g.assign(fecha=_fecha(g), codigo=_codigo(g))
    g["tecnologia"] = g["codigo"].map(tec_de)
    sin_cat = g.loc[g["tecnologia"].isna(), "codigo"].unique()
    if len(sin_cat):
        log.warning("%d recursos sin ListadoRecursos, van a 'otros': %s",
                    len(sin_cat), ", ".join(sorted(sin_cat)[:20]))
    g["tecnologia"] = g["tecnologia"].fillna("otros")
    g["gen_gwh"] = g[horas].sum(axis=1, min_count=1) / 1e6
    gen = g.groupby(["fecha", "tecnologia"], as_index=False)["gen_gwh"].sum()
    gen_hora = g.groupby("fecha")[horas].sum()  # kWh del SIN por hora (para ponderar)

    # Capacidad efectiva neta (diaria por recurso)
    c = _opcional("capacidad", inicio, fin)
    if not c.empty:
        c = pd.DataFrame({"fecha": _fecha(c), "codigo": _codigo(c), "v": _valor_diario(c)})
        c["tecnologia"] = c["codigo"].map(tec_de).fillna("otros")
        f = _factor_capacidad(c.groupby("fecha")["v"].sum().median())
        cap = c.groupby(["fecha", "tecnologia"], as_index=False)["v"].sum()
        cap["cap_mw"] = cap.pop("v") * f
    else:
        cap = pd.DataFrame(columns=["fecha", "tecnologia", "cap_mw"])

    # Emisiones (t por hora, por planta y combustible) -> t CO2e por tecnología
    # El recurso puede venir como código o como nombre de planta: se aceptan ambos
    por_nombre = catalogo.assign(n=catalogo["planta"].map(norm)).drop_duplicates("n").set_index("n")["tecnologia"]
    emis = _emisiones(inicio, fin, tec_de, por_nombre)

    # Malla completa fecha x tecnología, para que todas aparezcan aunque sea en 0
    fechas = sorted(gen["fecha"].unique())
    malla = pd.MultiIndex.from_product([fechas, TECNOLOGIAS],
                                       names=["fecha", "tecnologia"]).to_frame(index=False)
    tec = (malla.merge(gen, how="left").merge(cap, how="left").merge(emis, how="left"))
    tec["gen_gwh"] = tec["gen_gwh"].fillna(0.0)
    # En los días con datos de emisiones, las tecnologías sin fila emiten 0 (no "sin dato")
    con_emis = tec["fecha"].isin(set(emis["fecha"]))
    tec.loc[con_emis, "emis_tco2e"] = tec.loc[con_emis, "emis_tco2e"].fillna(0.0)

    # Totales del sistema
    sis = tec.groupby("fecha").agg(gen_gwh=("gen_gwh", "sum"),
                                   cap_mw=("cap_mw", lambda s: s.sum(min_count=1)),
                                   emis_tco2e=("emis_tco2e", lambda s: s.sum(min_count=1)))
    ren = tec[tec["tecnologia"].isin(["hidro", "solar", "viento", "biomasa"])]
    sis["renovable_pct"] = ren.groupby("fecha")["gen_gwh"].sum() / sis["gen_gwh"] * 100
    # g CO2e/kWh = t / GWh
    sis["intensidad_calc"] = sis["emis_tco2e"] / sis["gen_gwh"]
    sis["intensidad_xm"] = _intensidad_xm(inicio, fin, gen_hora)
    return tec, sis.reset_index()


def _emisiones(inicio, fin, tec_de, por_nombre):
    """Suma CO2 + CH4 + N2O (con su GWP) por tecnología. Si CH4/N2O no están, queda solo CO2."""
    partes = []
    for clave in ("emisiones_co2", "emisiones_ch4", "emisiones_n2o"):
        e = _opcional(clave, inicio, fin)
        if e.empty:
            continue
        he = _horas(e)
        # En RecursoComb el recurso viene en Values_Name y el combustible en Values_code
        col_rec = "Values_Name" if "Values_Name" in e.columns else "Values_code"
        partes.append(pd.DataFrame({
            "fecha": _fecha(e), "codigo": e[col_rec].astype(str).str.strip(),
            "v": e[he].sum(axis=1, min_count=1) * METRICAS[clave]["gwp"]}))
    if not partes:
        return pd.DataFrame(columns=["fecha", "tecnologia", "emis_tco2e"])
    e = pd.concat(partes)
    e["tecnologia"] = e["codigo"].map(tec_de).fillna(e["codigo"].map(norm).map(por_nombre))
    sin = e.loc[e["tecnologia"].isna(), "codigo"].unique()
    if len(sin):
        log.warning("Emisiones de %d recursos sin tecnología, van a 'otros': %s", len(sin), ", ".join(sorted(sin)[:15]))
    e["tecnologia"] = e["tecnologia"].fillna("otros")
    emis = e.groupby(["fecha", "tecnologia"], as_index=False)["v"].sum()
    return emis.rename(columns={"v": "emis_tco2e"})


def _intensidad_xm(inicio, fin, gen_hora):
    """factorEmisionCO2e horario del SIN, promediado ponderando por la generación de cada hora."""
    f = _opcional("factor_emision", inicio, fin)
    if f.empty:
        return pd.Series(dtype=float)
    hf = _horas(f)
    f = f.assign(fecha=_fecha(f)).groupby("fecha")[hf].mean()
    if f.stack().median() < 5:      # viene en kg/kWh (= t/MWh): pasar a g/kWh
        f = f * 1000
    pesos = gen_hora.reindex(index=f.index, columns=hf)
    return (f * pesos).sum(axis=1) / pesos.sum(axis=1)


# --- embalses -------------------------------------------------------------------
def nivel_embalse(inicio, fin):
    """
    % de volumen útil del embalse agregado del SIN.
    1) SINERGOX PorcVoluUtilDiar/Sistema. 2) Si viene vacío (XM migró la hidrología a
    SIMEM), SIMEM dataset c51127: suma VolumenUtilDiarioEnergia / suma CapacidadUtilEnergia.
    """
    df = _opcional("nivel_embalse", inicio, fin)
    if not df.empty:
        out = pd.DataFrame({"fecha": _fecha(df), "nivel_pct": _valor_diario(df)})
        out = out.groupby("fecha", as_index=False)["nivel_pct"].mean().dropna()
        if not out.empty:
            if out["nivel_pct"].max() <= 1.5:   # viene como fracción
                out["nivel_pct"] *= 100
            return out
    try:
        out = _nivel_embalses_sin(inicio, fin)
        if not out.empty:
            return out
    except Exception as e:  # noqa: BLE001
        log.warning("Nivel desde embalses-sin no disponible: %s", e)
    try:
        return _nivel_simem(inicio, fin)
    except Exception as e:  # noqa: BLE001
        log.warning("Nivel de embalse desde SIMEM no disponible: %s", e)
        return pd.DataFrame(columns=["fecha", "nivel_pct"])


def _nivel_simem(inicio, fin):
    from pydataxm.pydatasimem import ReadSIMEM
    df = reintentar(lambda: ReadSIMEM(SIMEM_RESERVAS, str(inicio), str(fin)).main())
    if df is None or df.empty:
        log.warning("SIMEM %s sin datos entre %s y %s", SIMEM_RESERVAS, inicio, fin)
        return pd.DataFrame(columns=["fecha", "nivel_pct"])
    # Se quitan filas agregadas para no contar doble
    emb = df["CodigoEmbalse"].astype(str).map(norm)
    df = df[~emb.str.contains("AGREG|TOTAL|^SIN$", regex=True)].copy()
    for c in ("VolumenUtilDiarioEnergia", "CapacidadUtilEnergia"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["fecha"] = pd.to_datetime(df["Fecha"]).dt.date
    # Si hay varias versiones publicadas del mismo día, se usa la más reciente
    if "FechaPublicacion" in df.columns:
        df = df.sort_values("FechaPublicacion").drop_duplicates(["fecha", "CodigoEmbalse"], keep="last")
    g = df.groupby("fecha")[["VolumenUtilDiarioEnergia", "CapacidadUtilEnergia"]].sum()
    out = (g["VolumenUtilDiarioEnergia"] / g["CapacidadUtilEnergia"] * 100).rename("nivel_pct")
    log.info("Nivel de embalse tomado de SIMEM (%d días)", out.notna().sum())
    return out.dropna().reset_index()


def _nivel_embalses_sin(inicio, fin):
    df = pd.read_csv(EMBALSES_SIN["sistema_diario"], parse_dates=["fecha"])
    df["fecha"] = df["fecha"].dt.date
    df = df[(df["fecha"] >= inicio) & (df["fecha"] <= fin)]
    log.info("Nivel de embalse tomado de embalses-sin (%d días)", len(df))
    return df.rename(columns={"pct_util": "nivel_pct"})[["fecha", "nivel_pct"]]


def curvas_embalse(inicio, fin):
    """NEP y NPV del SIN (% del volumen útil), un valor por mes que se aplica a cada día."""
    dias = pd.date_range(inicio, fin)
    try:
        ref = pd.read_csv(EMBALSES_SIN["referencia_nep_npv"])
        ref = ref[ref["tipo"] == "sistema"].set_index("mes")
        if ref.empty:
            raise RuntimeError("sin filas tipo 'sistema'")
        return pd.DataFrame({"fecha": dias.date,
                             "nep_pct": dias.month.map(ref["nep_pct"]).astype(float),
                             "npv_pct": dias.month.map(ref["npv_pct"]).astype(float)})
    except Exception as e:  # noqa: BLE001
        log.warning("NEP/NPV desde embalses-sin no disponibles (%s); se usa config/curvas_embalse.csv", e)
    respaldo = RAIZ / "config" / "curvas_embalse.csv"
    if not respaldo.exists():
        return pd.DataFrame(columns=["fecha", "nep_pct", "npv_pct"])
    csv = pd.read_csv(respaldo, parse_dates=["fecha"]).dropna(how="all", subset=["nep", "npv"])
    if csv.empty:
        return pd.DataFrame(columns=["fecha", "nep_pct", "npv_pct"])
    csv = csv.set_index("fecha").sort_index()
    csv = csv.reindex(csv.index.union(dias)).ffill().reindex(dias)
    return pd.DataFrame({"fecha": dias.date, "nep_pct": csv["nep"].values, "npv_pct": csv["npv"].values})


def embalse(inicio, fin):
    n = nivel_embalse(inicio, fin)
    c = curvas_embalse(inicio, fin)
    if n.empty and c.empty:
        return pd.DataFrame()
    return n.merge(c, on="fecha", how="outer")

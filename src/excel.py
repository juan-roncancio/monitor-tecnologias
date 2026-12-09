"""
Lee los Excel de la carpeta excel/ y los convierte en gráficas para el reporte.

Reglas (ver plantillas/plantilla_monitor.xlsx):
  * Cada hoja de datos es una gráfica.
  * Fila 1 = encabezados. Columna A = eje (año, fecha o categoría). Demás columnas = series.
  * Se grafican los valores tal como vienen calculados en el Excel.
  * Hoja opcional "config" con columnas: hoja | titulo | tipo | unidad | nota | colores
      tipo: linea, barras, barras_apiladas, area, torta, tabla   (por defecto: linea)
      colores: lista de hex separada por comas, en el orden de las series (opcional)
  * Se ignoran las hojas "LEEME", "config" y las que empiecen por "_".
  * Si una serie se llama como una tecnología (Hidro, Solar, Gas...) toma su color.
"""
import logging
import re
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

from config.tecnologias import COLORES, NOMBRES
from src.xm import norm

log = logging.getLogger(__name__)
RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "excel"

IGNORAR = {"LEEME", "CONFIG", "INSTRUCCIONES"}
TIPOS = {"linea", "barras", "barras_apiladas", "area", "torta", "tabla"}
PALETA = ["#1C75BC", "#EF4136", "#47B978", "#F7941D", "#92278F", "#00A79D",
          "#FFC843", "#333333", "#8C6D31", "#6B6ECF"]
_COLOR_TEC = {norm(v): COLORES[k] for k, v in NOMBRES.items()} | {norm(k): c for k, c in COLORES.items()}


def _config(libro):
    hoja = next((h for h in libro if norm(h) == "CONFIG"), None)
    if hoja is None:
        return {}
    cfg = libro[hoja].copy()
    cfg.columns = [norm(c).lower() for c in cfg.columns]
    if "hoja" not in cfg:
        log.warning("La hoja config no tiene columna 'hoja'; se ignora")
        return {}
    out = {}
    for r in cfg.dropna(subset=["hoja"]).to_dict("records"):
        out[str(r["hoja"]).strip()] = {k: (None if pd.isna(v) else v) for k, v in r.items()}
    return out


def _limpiar(df):
    df = df.dropna(how="all").dropna(axis=1, how="all")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _colores(series, cfg):
    propios = [c.strip() for c in str(cfg.get("colores") or "").split(",") if c.strip()]
    out, j = [], 0
    for i, s in enumerate(series):
        if i < len(propios) and re.fullmatch(r"#[0-9A-Fa-f]{6}", propios[i]):
            out.append(propios[i])
        elif norm(s) in _COLOR_TEC:
            out.append(_COLOR_TEC[norm(s)])
        else:
            out.append(PALETA[j % len(PALETA)])
            j += 1
    return out


def figura(df, cfg):
    """Figura Plotly para una hoja (o None si es tipo tabla)."""
    tipo = str(cfg.get("tipo") or "linea").strip().lower()
    if tipo not in TIPOS:
        log.warning("Tipo '%s' no reconocido, se usa 'linea'", tipo)
        tipo = "linea"
    if tipo == "tabla":
        return None
    eje, series = df.columns[0], list(df.columns[1:])
    colores = _colores(series, cfg)
    x = df[eje]
    fig = go.Figure()
    if tipo == "torta":
        # Torta: usa la última fila (o la única) de cada serie
        ult = df.iloc[-1]
        fig.add_trace(go.Pie(labels=series, values=[ult[s] for s in series], hole=0.45,
                             marker_colors=colores, sort=False))
    else:
        for s, c in zip(series, colores):
            y = pd.to_numeric(df[s], errors="coerce")
            if tipo in ("barras", "barras_apiladas"):
                fig.add_trace(go.Bar(x=x, y=y, name=s, marker_color=c))
            elif tipo == "area":
                fig.add_trace(go.Scatter(x=x, y=y, name=s, stackgroup="a", line=dict(color=c, width=0.5)))
            else:
                fig.add_trace(go.Scatter(x=x, y=y, name=s, mode="lines+markers", line=dict(color=c)))
        if tipo == "barras_apiladas":
            fig.update_layout(barmode="stack")
        fig.update_yaxes(title_text=cfg.get("unidad") or "")
        fig.update_xaxes(title_text=eje)
    fig.update_layout(template="plotly_white", height=420, hovermode="x unified",
                      margin=dict(l=10, r=10, t=30, b=40), legend=dict(orientation="h", y=-0.2))
    return fig


def leer_libro(ruta):
    """Lista de gráficas de un archivo: [{hoja, titulo, unidad, nota, tipo, df, fig}]."""
    libro = pd.read_excel(ruta, sheet_name=None)
    cfg = _config(libro)
    graficas = []
    for hoja, df in libro.items():
        if norm(hoja) in IGNORAR or hoja.startswith("_"):
            continue
        df = _limpiar(df)
        if df.shape[1] < 2 or df.empty:
            log.warning("%s / %s: necesita al menos una columna de eje y una de datos", ruta.name, hoja)
            continue
        c = cfg.get(hoja, {})
        graficas.append({
            "hoja": hoja, "titulo": c.get("titulo") or hoja.replace("_", " "),
            "unidad": c.get("unidad") or "", "nota": c.get("nota") or "",
            "tipo": str(c.get("tipo") or "linea").lower(), "df": df, "fig": figura(df, c),
        })
    return graficas


def leer_todos(guardar_en=None):
    """Lee excel/*.xlsx. Si guardar_en es una carpeta, guarda cada hoja en Parquet."""
    libros = []
    for ruta in sorted(CARPETA.glob("*.xls*")):
        if ruta.name.startswith("~$"):
            continue
        try:
            graficas = leer_libro(ruta)
        except Exception as e:  # noqa: BLE001
            log.error("No se pudo leer %s: %s", ruta.name, e)
            continue
        if guardar_en:
            dest = Path(guardar_en) / ruta.stem
            dest.mkdir(parents=True, exist_ok=True)
            for g in graficas:
                g["df"].astype({g["df"].columns[0]: str}).to_parquet(dest / f"{g['hoja']}.parquet", index=False)
        libros.append({"archivo": ruta.name, "titulo": ruta.stem.replace("_", " "), "graficas": graficas})
        log.info("Excel %s: %d gráficas", ruta.name, len(graficas))
    return libros

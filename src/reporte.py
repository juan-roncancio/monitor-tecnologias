"""Reporte diario HTML (Plotly) del monitor de tecnologías de generación."""
import datetime as dt
import html
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

from config.tecnologias import COLORES, DIAS_TENDENCIA, NOMBRES, TECNOLOGIAS
from src import excel, storage

DOCS = storage.RAIZ / "docs"
_LAYOUT = dict(template="plotly_white", margin=dict(l=10, r=10, t=50, b=40),
               legend=dict(orientation="h", y=-0.15), font=dict(family="system-ui, sans-serif"))


def _n(x, dec=1):
    if x is None or pd.isna(x):
        return "–"
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _ts(f):
    return f"TIMESTAMP '{pd.Timestamp(f)}'"


# --- datos ----------------------------------------------------------------------
def _datos():
    ultima = storage.consulta("SELECT max(fecha) f FROM sistema_diario")["f"].iloc[0]
    if pd.isna(ultima):
        raise RuntimeError("No hay datos. Corre main.py o el backfill.")
    ultima = pd.Timestamp(ultima)
    desde = ultima - pd.Timedelta(days=DIAS_TENDENCIA)
    tec = storage.consulta(f"SELECT * FROM tecnologia_diario WHERE fecha > {_ts(desde)} ORDER BY fecha")
    sis = storage.consulta(f"SELECT * FROM sistema_diario WHERE fecha > {_ts(desde)} ORDER BY fecha")
    emb = pd.DataFrame()
    if storage.existe("embalse_diario"):
        emb = storage.consulta(f"""SELECT * FROM embalse_diario
            WHERE fecha > {_ts(ultima - pd.Timedelta(days=365))} ORDER BY fecha""")
    return ultima, tec, sis, emb


def _resumen_dia(tec, ultima):
    d = tec[tec["fecha"] == ultima].set_index("tecnologia").reindex(TECNOLOGIAS)
    d["gen_pct"] = d["gen_gwh"] / d["gen_gwh"].sum() * 100
    d["cap_pct"] = d["cap_mw"] / d["cap_mw"].sum(min_count=1) * 100
    d["fp_pct"] = d["gen_gwh"] * 1000 / (d["cap_mw"] * 24) * 100
    # Factor de planta promedio de los últimos 30 días
    t30 = tec[tec["fecha"] > ultima - pd.Timedelta(days=30)]
    g = t30.groupby("tecnologia").agg(gen=("gen_gwh", "sum"), cap=("cap_mw", "mean"),
                                      dias=("fecha", "nunique"))
    d["fp30_pct"] = g["gen"] * 1000 / (g["cap"] * 24 * g["dias"]) * 100
    return d


# --- gráficas -------------------------------------------------------------------
def _torta(valores, titulo, unidad):
    v = valores.fillna(0)
    v = v[v > 0]
    fig = go.Figure(go.Pie(
        labels=[NOMBRES[t] for t in v.index], values=v.values, hole=0.5, sort=False,
        marker_colors=[COLORES[t] for t in v.index], textinfo="percent",
        hovertemplate="%{label}: %{value:,.1f} " + unidad + " (%{percent})<extra></extra>"))
    fig.update_layout(title=titulo, height=380, **_LAYOUT)
    return fig


def _tendencia(tec):
    piv = tec.pivot_table(index="fecha", columns="tecnologia", values="gen_gwh", aggfunc="sum")
    fig = go.Figure()
    for t in TECNOLOGIAS:
        if t in piv and piv[t].fillna(0).sum() > 0:
            fig.add_trace(go.Scatter(x=piv.index, y=piv[t], name=NOMBRES[t], stackgroup="g",
                                     line=dict(color=COLORES[t], width=0.5), fillcolor=COLORES[t],
                                     hovertemplate=f"{NOMBRES[t]}: %{{y:,.1f}} GWh<extra></extra>"))
    fig.update_layout(title=f"Generación diaria por tecnología (GWh), últimos {DIAS_TENDENCIA} días",
                      height=430, hovermode="x unified", **_LAYOUT)
    fig.update_yaxes(title_text="GWh")
    return fig


def _factor_planta(d):
    d = d[d["cap_mw"].fillna(0) > 0]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=[NOMBRES[t] for t in d.index], y=d["fp_pct"], name="Día",
                         marker_color=[COLORES[t] for t in d.index],
                         hovertemplate="%{x}: %{y:.1f}%<extra>Día</extra>"))
    fig.add_trace(go.Scatter(x=[NOMBRES[t] for t in d.index], y=d["fp30_pct"], name="Promedio 30 días",
                             mode="markers", marker=dict(symbol="line-ew-open", size=28, color="#111",
                                                         line=dict(width=3)),
                             hovertemplate="%{x}: %{y:.1f}%<extra>Prom. 30 días</extra>"))
    fig.update_layout(title="Factor de planta por tecnología (%)", height=380, **_LAYOUT)
    fig.update_yaxes(title_text="%", rangemode="tozero")
    return fig


def _intensidad(sis):
    fig = go.Figure()
    if sis["intensidad_xm"].notna().any():
        fig.add_trace(go.Scatter(x=sis["fecha"], y=sis["intensidad_xm"], name="Factor XM",
                                 line=dict(color="#333333"),
                                 hovertemplate="%{y:.0f} g CO2e/kWh<extra>XM</extra>"))
    if sis["intensidad_calc"].notna().any():
        fig.add_trace(go.Scatter(x=sis["fecha"], y=sis["intensidad_calc"], name="Emisiones ÷ generación",
                                 line=dict(color="#EF4136", dash="dot"),
                                 hovertemplate="%{y:.0f} g CO2e/kWh<extra>Calculado</extra>"))
    fig.update_layout(title="Intensidad de emisiones del SIN (g CO2e/kWh)", height=380,
                      hovermode="x unified", **_LAYOUT)
    fig.update_yaxes(rangemode="tozero")
    return fig


def _embalse(emb):
    fig = go.Figure()
    estilos = [("nivel_pct", "Nivel reportado por XM", dict(color="#1C75BC", width=3)),
               ("nep_pct", "NEP", dict(color="#EF4136", dash="dash")),
               ("npv_pct", "NPV", dict(color="#47B978", dash="dash"))]
    for col, nombre, linea in estilos:
        if col in emb and emb[col].notna().any():
            fig.add_trace(go.Scatter(x=emb["fecha"], y=emb[col], name=nombre, line=linea,
                                     hovertemplate=f"{nombre}: %{{y:.1f}}%<extra></extra>"))
    fig.update_layout(title="Nivel del embalse agregado del SIN (% del volumen útil)", height=400,
                      hovermode="x unified", **_LAYOUT)
    fig.update_yaxes(title_text="%", range=[0, 100])
    return fig


def _html(fig, primera=False, plotlyjs="cdn"):
    return fig.to_html(full_html=False, include_plotlyjs=plotlyjs if primera else False,
                       config={"displayModeBar": False, "locale": "es"})


# --- tabla ----------------------------------------------------------------------
def _tabla(d):
    filas = []
    for t, r in d.iterrows():
        filas.append(
            f"<tr><td><span class='dot' style='background:{COLORES[t]}'></span>{NOMBRES[t]}</td>"
            f"<td class='n'>{_n(r.cap_mw, 0)}</td><td class='n'>{_n(r.cap_pct)}%</td>"
            f"<td class='n'>{_n(r.gen_gwh, 2)}</td><td class='n'>{_n(r.gen_pct)}%</td>"
            f"<td class='n'>{_n(r.fp_pct)}%</td><td class='n'>{_n(r.emis_tco2e, 0)}</td></tr>")
    tot = d.sum(numeric_only=True, min_count=1)
    filas.append(f"<tr class='tot'><td>Total</td><td class='n'>{_n(tot.cap_mw, 0)}</td><td class='n'>100%</td>"
                 f"<td class='n'>{_n(tot.gen_gwh, 2)}</td><td class='n'>100%</td><td></td>"
                 f"<td class='n'>{_n(tot.emis_tco2e, 0)}</td></tr>")
    return "\n".join(filas)


def _seccion_excel(libros, plotlyjs_puesto):
    if not libros:
        return ""
    partes = ["<h2>Datos cargados desde Excel</h2>"]
    for lib in libros:
        partes.append(f"<h3>{html.escape(lib['titulo'])}</h3>")
        for g in lib["graficas"]:
            nota = f"<div class='nota'>{html.escape(str(g['nota']))}</div>" if g["nota"] else ""
            if g["fig"] is None:
                cuerpo = g["df"].to_html(index=False, classes="tabla-excel", na_rep="–", border=0)
            else:
                g["fig"].update_layout(title=g["titulo"] + (f" ({g['unidad']})" if g["unidad"] else ""))
                cuerpo = _html(g["fig"], primera=not plotlyjs_puesto)
                plotlyjs_puesto = True
            partes.append(f"<div class='card'>{cuerpo}{nota}</div>")
    return "\n".join(partes)


# --- generar --------------------------------------------------------------------
def generar(plotlyjs="cdn"):
    ultima, tec, sis, emb = _datos()
    d = _resumen_dia(tec, ultima)
    s = sis[sis["fecha"] == ultima].iloc[0]
    intensidad = s["intensidad_xm"] if pd.notna(s["intensidad_xm"]) else s["intensidad_calc"]
    nivel = emb.dropna(subset=["nivel_pct"])["nivel_pct"].iloc[-1] if (
        not emb.empty and "nivel_pct" in emb and emb["nivel_pct"].notna().any()) else None

    kpis = [
        ("Generación", f"{_n(s.gen_gwh, 1)} GWh"),
        ("Renovable", f"{_n(s.renovable_pct)} %"),
        ("Capacidad efectiva neta", f"{_n(s.cap_mw, 0)} MW"),
        ("Emisiones", f"{_n(s.emis_tco2e, 0)} t CO2e"),
        ("Intensidad", f"{_n(intensidad, 0)} g/kWh"),
        ("Nivel embalse", f"{_n(nivel)} %"),
    ]
    kpi_html = "".join(f"<div class='kpi'><div class='k'>{k}</div><div class='v'>{v}</div></div>"
                       for k, v in kpis)

    graf = {
        "torta_gen": _html(_torta(d["gen_gwh"], "Participación en la generación", "GWh"), True, plotlyjs),
        "torta_cap": _html(_torta(d["cap_mw"], "Participación en la capacidad", "MW")),
        "tendencia": _html(_tendencia(tec)),
        "fp": _html(_factor_planta(d)),
        "intensidad": _html(_intensidad(sis)),
        "embalse": _html(_embalse(emb)) if not emb.empty else
        "<p class='nota'>Aún no hay datos de embalses.</p>",
    }
    libros = excel.leer_todos(guardar_en=storage.DATA / "excel")

    fecha = ultima.date().isoformat()
    pagina = PLANTILLA.format(
        fecha=fecha, kpis=kpi_html, filas=_tabla(d), excel=_seccion_excel(libros, True),
        generado=dt.datetime.now().strftime("%Y-%m-%d %H:%M"), **graf)

    (DOCS / "reportes").mkdir(parents=True, exist_ok=True)
    (DOCS / "datos").mkdir(parents=True, exist_ok=True)
    (DOCS / "index.html").write_text(pagina, encoding="utf-8")
    (DOCS / "reportes" / f"reporte_{fecha}.html").write_text(
        pagina.replace('href="datos/', 'href="../datos/').replace('href="cargar_excel.html', 'href="../cargar_excel.html'),
        encoding="utf-8")
    d.reset_index().assign(fecha=fecha).to_csv(DOCS / "datos" / f"tecnologias_{fecha}.csv", index=False)
    return DOCS / "index.html"


PLANTILLA = """<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Generación por tecnología {fecha}</title>
<style>
 body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#f5f6f8;color:#1d1d1f}}
 main{{max-width:1150px;margin:0 auto;padding:16px}}
 h1{{font-size:1.45rem;margin:8px 0 4px}} h2{{font-size:1.15rem;margin:28px 0 10px}} h3{{font-size:1rem;margin:18px 0 8px;color:#444}}
 .sub{{color:#666;margin-bottom:16px}} .sub a{{color:#1C75BC}}
 .kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-bottom:16px}}
 .kpi{{background:#fff;border-radius:10px;padding:12px 14px;box-shadow:0 1px 2px #0001}}
 .k{{font-size:.8rem;color:#666}} .v{{font-size:1.3rem;font-weight:600;margin-top:4px}}
 .card{{background:#fff;border-radius:10px;padding:8px;margin-bottom:16px;box-shadow:0 1px 2px #0001;overflow-x:auto}}
 .dos{{display:grid;grid-template-columns:1fr 1fr;gap:16px}} @media(max-width:800px){{.dos{{grid-template-columns:1fr}}}}
 .dos .card{{margin-bottom:0}}
 table{{border-collapse:collapse;width:100%;font-size:.88rem}}
 th,td{{padding:7px 9px;border-bottom:1px solid #eee;text-align:left;white-space:nowrap}}
 th{{background:#fafafa}} td.n,th.n{{text-align:right;font-variant-numeric:tabular-nums}}
 tr.tot td{{font-weight:600;border-top:2px solid #ddd}}
 .dot{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:7px}}
 .nota{{color:#666;font-size:.8rem;padding:4px 8px}}
 footer{{color:#888;font-size:.75rem;margin:16px 0}}
</style></head><body><main>
<h1>Generación de energía por tecnología · {fecha}</h1>
<div class="sub">Sistema Interconectado Nacional de Colombia. Fuente: XM (SINERGOX y SIMEM).
 · <a href="cargar_excel.html">Ver un Excel sin publicarlo</a></div>
<div class="kpis">{kpis}</div>
<div class="card"><table>
<thead><tr><th>Tecnología</th><th class="n">Capacidad MW</th><th class="n">% capacidad</th>
<th class="n">Generación GWh</th><th class="n">% generación</th><th class="n">Factor de planta</th>
<th class="n">Emisiones t CO2e</th></tr></thead>
<tbody>{filas}</tbody></table></div>
<div class="dos"><div class="card">{torta_gen}</div><div class="card">{torta_cap}</div></div>
<!--
<h2>Tendencia</h2>
<div class="card">{tendencia}</div>
<div class="dos"><div class="card">{fp}</div><div class="card">{intensidad}</div></div>
<h2>Embalses</h2>
<div class="card">{embalse}</div>
-->
{excel}
<footer>Generado {generado}. Tabla del día en <a href="datos/tecnologias_{fecha}.csv">CSV</a>;
histórico en data/ (Parquet por año).</footer>
</main></body></html>
"""

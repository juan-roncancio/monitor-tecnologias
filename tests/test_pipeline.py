"""
Prueba de punta a punta sin red: simula respuestas de pydataxm con la forma de los
notebooks oficiales de XM, y lee la plantilla de Excel.

    python tests/test_pipeline.py
"""
import datetime as dt
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src import excel, reporte, storage, xm  # noqa: E402

PLANTAS = [  # codigo, nombre, tipo, fuente, kWh por hora, capacidad kW
    ("GUAT", "GUATAPE", "HIDRAULICA", "AGUA", 400_000, 560_000),
    ("ITUA", "ITUANGO", "HIDRAULICA", "AGUA", 1_200_000, 1_200_000),
    ("SLR1", "PARQUE SOLAR", "SOLAR", "RAD SOLAR", 60_000, 200_000),
    ("EOL1", "PARQUE EOLICO", "EOLICA", "VIENTO", 10_000, 18_000),
    ("GVA1", "GUAJIRA 1", "TERMICA", "CARBÓN", 120_000, 145_000),
    ("TSJ1", "TERMOSIERRA", "TERMICA", "GAS", 300_000, 460_000),
    ("TCB1", "TERMOCANDELARIA", "TERMICA", "MEZCLA GAS - JET-A1", 50_000, 300_000),
    ("BAG1", "INGENIO", "COGENERADOR", "BAGAZO", 20_000, 40_000),
    ("BIO1", "RELLENO", "TERMICA", "BIOGAS", 2_000, 3_000),
    ("TEM1", "TERMOEMCALI", "TERMICA", "ACPM", 30_000, 220_000),
    ("GLP1", "PLANTA GLP", "TERMICA", "GLP", 1_000, 5_000),
    ("XXX1", "RARA", "TERMICA", "OTRA COSA", 1_000, 2_000),
]
EMIS_KG_POR_KWH = {"CARBÓN": 1.0, "GAS": 0.45, "MEZCLA GAS - JET-A1": 0.55, "ACPM": 0.75, "GLP": 0.6}


def _horario(inicio, fin, fn, entidad="Recurso"):
    filas = []
    for fecha in pd.date_range(inicio, fin):
        for p in (PLANTAS if entidad == "Recurso" else [("_SIS",)]):
            fila = {"Id": entidad, "Values_code": p[0], "Date": fecha}
            fila.update({f"Values_Hour{h:02d}": fn(p, fecha, h) for h in range(1, 25)})
            filas.append(fila)
    return pd.DataFrame(filas)


class FakeReadDB:
    def get_collections(self):
        return pd.DataFrame()

    def request_data(self, metric, entity, inicio, fin):
        if metric == "ListadoRecursos":
            return pd.DataFrame({
                "Id": "Sistema", "Values_Code": [p[0] for p in PLANTAS],
                "Values_Name": [p[1] for p in PLANTAS], "Values_Type": [p[2] for p in PLANTAS],
                "Values_EnerSource": [p[3] for p in PLANTAS], "Values_CompanyCode": "AGTG",
                "Date": pd.Timestamp(fin)})
        if metric == "Gene":
            # Solar solo de día; una hora faltante (NaN) en Guatapé
            return _horario(inicio, fin, lambda p, f, h: (
                np.nan if (p[0] == "GUAT" and h == 3) else
                (p[4] * 2 if 7 <= h <= 17 else 0) if p[0] == "SLR1" else p[4] * (1 + 0.03 * (f.day % 5))))
        if metric == "CapEfecNeta":
            return pd.DataFrame([{"Id": "Recurso", "Values_code": p[0], "Values_Value": p[5], "Date": f}
                                 for f in pd.date_range(inicio, fin) for p in PLANTAS])
        if metric in ("EmisionesCO2", "EmisionesCH4", "EmisionesN2O"):
            # RecursoComb: Values_Name = recurso, Values_code = combustible; toneladas.
            # Termosierra viene con su nombre en vez del código (debe resolverse igual).
            esc = {"EmisionesCO2": 1, "EmisionesCH4": 1e-4, "EmisionesN2O": 1e-5}[metric]
            filas = []
            for fecha in pd.date_range(inicio, fin):
                for p in PLANTAS:
                    if p[3] not in EMIS_KG_POR_KWH:
                        continue
                    fila = {"Id": "RecursoComb", "Values_Name": p[1] if p[0] == "TSJ1" else p[0],
                            "Values_code": p[3], "Date": fecha}
                    fila.update({f"Values_Hour{h:02d}": p[4] * EMIS_KG_POR_KWH[p[3]] / 1000 * esc
                                 for h in range(1, 25)})
                    filas.append(fila)
            return pd.DataFrame(filas)
        if metric == "factorEmisionCO2e":
            return _horario(inicio, fin, lambda p, f, h: 0.12 + 0.01 * (h % 3), entidad="Sistema")
        if metric == "PorcVoluUtilDiar":
            return pd.DataFrame([{"Id": "Sistema", "Values_code": "Sistema",
                                  "Values_Value": 0.55 + 0.2 * np.sin(i / 40), "Date": f}
                                 for i, f in enumerate(pd.date_range(inicio, fin))])
        raise RuntimeError(f"métrica no simulada {metric}")


def test_pipeline():
    tmp = Path(tempfile.mkdtemp())
    storage.DATA = tmp / "data"
    reporte.DOCS = tmp / "docs"
    excel.CARPETA = tmp / "excel"
    excel.CARPETA.mkdir()
    shutil.copy(RAIZ / "plantillas" / "plantilla_monitor.xlsx",
                excel.CARPETA / "Electrificacion_usos_finales.xlsx")
    xm.RAIZ = tmp
    (tmp / "config").mkdir()
    (tmp / "config" / "curvas_embalse.csv").write_text(
        "fecha,nep,npv\n2025-12-01,30,85\n2026-03-01,35,88\n2026-06-01,28,90\n2026-09-01,32,86\n")
    xm._api = FakeReadDB()

    assert xm.clasificar("Carbón") == "carbon"
    assert xm.clasificar("MEZCLA GAS - JET-A1") == "gas"
    assert xm.clasificar("BIOGAS") == "biomasa"
    assert xm.clasificar("GLP") == "liquidos"
    assert xm.clasificar(None, "EOLICA") == "viento"
    assert xm.clasificar("OTRA COSA", "TERMICA") == "otros"

    cat = xm.listado_plantas()
    tec, sis = xm.descargar_rango(dt.date(2026, 9, 1), dt.date(2026, 12, 7), cat)
    assert set(tec["tecnologia"]) == set(xm.TECNOLOGIAS)
    d = tec[tec["fecha"] == dt.date(2026, 12, 7)].set_index("tecnologia")
    # Capacidad en kW -> MW detectada sola
    assert abs(d.loc["hidro", "cap_mw"] - 1760) < 1e-6
    # Emisiones: hidro sin emisiones; carbón = CO2 + CH4*28 + N2O*265 (t)
    assert d.loc["hidro", "emis_tco2e"] == 0
    esperado = 120_000 * 24 * 1.0 / 1000 * (1 + 1e-4 * 28 + 1e-5 * 265)
    assert abs(d.loc["carbon", "emis_tco2e"] - esperado) < 1e-6
    assert d.loc["gas", "emis_tco2e"] > 0  # incluye Termosierra, que llegó por nombre
    # Hora faltante en Guatapé no rompe la suma
    g = tec[(tec["fecha"] == dt.date(2026, 9, 5)) & (tec["tecnologia"] == "hidro")]["gen_gwh"].iloc[0]
    assert abs(g - (23 * 400_000 + 24 * 1_200_000) * 1.0 / 1e6) < 1e-9
    s = sis.set_index("fecha").loc[dt.date(2026, 12, 7)]
    assert 100 < s["intensidad_xm"] < 140          # kg/kWh -> g/kWh
    assert abs(s["intensidad_calc"] - s["emis_tco2e"] / s["gen_gwh"]) < 1e-9

    storage.upsert("tecnologia_diario", tec)
    storage.upsert("sistema_diario", sis)
    emb = xm.embalse(dt.date(2025, 12, 7), dt.date(2026, 12, 7))
    assert emb["nivel_pct"].between(0, 100).all() and emb["nep_pct"].notna().any()
    storage.upsert("embalse_diario", emb)

    # Re-subir sin capacidad no borra la capacidad ya guardada
    parcial = tec.tail(8).drop(columns=["cap_mw"]).assign(cap_mw=np.nan)
    storage.upsert("tecnologia_diario", parcial)
    assert storage.consulta("SELECT count(*) n FROM tecnologia_diario WHERE cap_mw IS NULL")["n"].iloc[0] == 0

    libros = excel.leer_todos()
    assert len(libros) == 1 and len(libros[0]["graficas"]) == 4

    salida = reporte.generar(plotlyjs=True)
    texto = salida.read_text(encoding="utf-8")
    assert "2026-12-07" in texto and "Electrificacion usos finales" in texto
    return salida


if __name__ == "__main__":
    print("OK", test_pipeline())

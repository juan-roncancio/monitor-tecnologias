"""
Carga histórica mes a mes. Reanudable: salta los años ya guardados (el año en curso
siempre se vuelve a bajar).

    python scripts/backfill_historico.py                 # desde 2000
    python scripts/backfill_historico.py --desde 2015 --hasta 2020 --forzar
"""
import argparse
import datetime as dt
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from config.tecnologias import ANIO_INICIO_HISTORICO  # noqa: E402
from src import storage, xm  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("backfill")


def main():
    hoy = dt.date.today()
    p = argparse.ArgumentParser()
    p.add_argument("--desde", type=int, default=ANIO_INICIO_HISTORICO)
    p.add_argument("--hasta", type=int, default=hoy.year)
    p.add_argument("--forzar", action="store_true")
    a = p.parse_args()

    storage.DATA.mkdir(exist_ok=True)
    catalogo = xm.listado_plantas()
    catalogo.to_parquet(storage.DATA / "catalogo_plantas.parquet", index=False)
    hechos = storage.anios_guardados("sistema_diario")
    fallidos = []
    for anio in range(a.desde, a.hasta + 1):
        if anio in hechos and anio != hoy.year and not a.forzar:
            log.info("%d ya está, se salta", anio)
            continue
        for mes in range(1, 13):
            ini = dt.date(anio, mes, 1)
            if ini >= hoy:
                break
            fin = min((pd.Timestamp(ini) + pd.offsets.MonthEnd(0)).date(), hoy - dt.timedelta(days=1))
            try:
                tec, sis = xm.descargar_rango(ini, fin, catalogo)
                storage.upsert("tecnologia_diario", tec)
                storage.upsert("sistema_diario", sis)
                storage.upsert("embalse_diario", xm.embalse(ini, fin))
                log.info("%s: %d filas", ini.strftime("%Y-%m"), len(tec))
            except Exception as e:  # noqa: BLE001
                log.error("%s falló: %s", ini.strftime("%Y-%m"), e)
                fallidos.append(ini.strftime("%Y-%m"))
    if fallidos:
        log.warning("Meses con error (repite esos años con --forzar): %s", ", ".join(fallidos))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

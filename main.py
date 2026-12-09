"""
Actualización diaria: re-descarga los últimos días de XM (publica con rezago y corrige),
guarda en Parquet, lee los Excel de excel/ y regenera el reporte en docs/.

    python main.py                 # últimos 7 días
    python main.py --dias 30
    python main.py --solo-reporte  # no descarga; solo regenera (p. ej. al subir un Excel)
"""
import argparse
import datetime as dt
import logging
import sys

from config.tecnologias import DIAS_VENTANA_DIARIA
from src import reporte, storage, xm

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("main")


def actualizar(dias):
    fin = dt.date.today() - dt.timedelta(days=1)
    inicio = fin - dt.timedelta(days=dias - 1)
    log.info("Descargando %s a %s", inicio, fin)
    catalogo = xm.listado_plantas()
    catalogo.to_parquet(storage.DATA / "catalogo_plantas.parquet", index=False)
    log.info("Plantas por tecnología: %s", catalogo["tecnologia"].value_counts().to_dict())

    tec, sis = xm.descargar_rango(inicio, fin, catalogo)
    if tec.empty:
        log.warning("XM aún no publica generación para %s - %s", inicio, fin)
    storage.upsert("tecnologia_diario", tec)
    storage.upsert("sistema_diario", sis)
    # Embalse: un año hacia atrás la primera vez, luego solo la ventana
    ini_emb = inicio if storage.existe("embalse_diario") else fin - dt.timedelta(days=365)
    storage.upsert("embalse_diario", xm.embalse(ini_emb, fin))
    log.info("Listo: %d filas tecnología-día", len(tec))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dias", type=int, default=DIAS_VENTANA_DIARIA)
    p.add_argument("--solo-reporte", action="store_true")
    a = p.parse_args()
    storage.DATA.mkdir(exist_ok=True)
    if not a.solo_reporte:
        try:
            actualizar(a.dias)
        except Exception:
            log.exception("Falló la descarga de XM")
            if not storage.existe("sistema_diario"):
                return 1
    log.info("Reporte: %s", reporte.generar())
    return 0


if __name__ == "__main__":
    sys.exit(main())

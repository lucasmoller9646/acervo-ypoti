"""Uso: python -m acervo [completo|catalogar|inventario]

completo   : prepara la estructura, inventaria y copia lo nuevo de Megusta y cataloga todo lo pendiente.
catalogar  : solo cataloga lo que haya en 00_ENTRADA y en la importación.
inventario : solo recorre la carpeta de Megusta y escribe la pestaña Inventario (no copia nada).
"""
import datetime as dt
import logging
import os
import sys
import time

from . import config, ia, pipeline, planilla

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("acervo")


def main():
    modo = (sys.argv[1] if len(sys.argv) > 1 else "completo").strip().lower()
    t0 = time.time()
    ctx = planilla.preparar()
    log.info("Planilla: https://docs.google.com/spreadsheets/d/%s", ctx["planilla"])
    copiados, stats = 0, {"clasificados": 0, "heredados": 0}
    sincronizar = os.environ.get("ACERVO_SINCRONIZAR_MEGUSTA", "1") == "1"
    try:
        if sincronizar and modo in ("completo", "inventario"):
            try:
                pipeline.inventario(ctx)
                if modo == "completo":
                    copiados = pipeline.copiar(ctx)
            except Exception:
                # si la carpeta de Megusta deja de estar accesible, igual se cataloga lo que ya está en el Drive
                log.exception("No se pudo sincronizar con la carpeta de Megusta")
        if modo in ("completo", "catalogar"):
            stats = pipeline.catalogar(ctx)
    finally:
        planilla.registrar_uso(ctx, [
            dt.datetime.now().strftime("%Y-%m-%d %H:%M"), modo, copiados, stats["clasificados"], stats["heredados"],
            ia.uso["llamadas"], ia.uso["entrada"], ia.uso["salida"], ia.uso["errores"],
            round((time.time() - t0) / 60, 1),
        ])
        log.info("Fin. Uso IA: %s", ia.uso)


if __name__ == "__main__":
    main()

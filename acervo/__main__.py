"""Uso: python -m acervo [completo|catalogar|inventario]

completo   : prepara la estructura, inventaria y copia lo nuevo de Megusta y cataloga todo lo pendiente.
catalogar  : solo cataloga lo que haya en 00_ENTRADA y en la importación.
inventario : solo recorre la carpeta de Megusta y escribe la pestaña Inventario (no copia nada).
"""
import datetime as dt
import logging
import os
import sys
import threading
import time
import traceback

from . import config, google, ia, pipeline, planilla

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("acervo")


class RegistroEnPlanilla(logging.Handler):
    """Copia el log a la pestaña 'Log' de la planilla cada minuto (para seguir el progreso sin abrir GitHub)."""

    def __init__(self, ctx):
        super().__init__(level=logging.INFO)
        self.ctx, self.buf, self._mutex = ctx, [], threading.Lock()
        self.activo = True
        if "Log" not in ctx["sheet_ids"]:
            google.batch_update(ctx["planilla"], [{"addSheet": {"properties": {"title": "Log"}}}])
            google.escribir(ctx["planilla"], "Log!A1", [["hora (UTC)", "nivel", "mensaje"]])
        threading.Thread(target=self._bucle, daemon=True).start()

    def vigilar(self, minutos=25):
        """Si no hay ninguna línea de log en 'minutos', algo quedó colgado: registra y termina el proceso
        para que la próxima ejecución programada continúe."""
        self.ultimo = time.time()

        def bucle():
            while self.activo:
                time.sleep(30)
                if time.time() - self.ultimo > minutos * 60:
                    log.error("Sin progreso durante %d minutos; se termina la ejecución para reintentar", minutos)
                    self.volcar()
                    os._exit(3)
        threading.Thread(target=bucle, daemon=True).start()

    def emit(self, record):
        self.ultimo = time.time()
        msg = record.getMessage()
        if record.exc_info:
            msg += "\n" + "".join(traceback.format_exception(*record.exc_info))[-1500:]
        with self._mutex:
            self.buf.append([dt.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"), record.levelname, msg[:2000]])

    def volcar(self):
        with self._mutex:
            filas, self.buf = self.buf, []
        if filas:
            try:
                google.agregar(self.ctx["planilla"], "Log!A1", filas, formulas=False)
            except Exception:
                pass

    def _bucle(self):
        while self.activo:
            time.sleep(60)
            self.volcar()


def main():
    modo = (sys.argv[1] if len(sys.argv) > 1 else "completo").strip().lower()
    t0 = time.time()
    ctx = planilla.preparar()
    reg = RegistroEnPlanilla(ctx)
    logging.getLogger("acervo").addHandler(reg)
    reg.vigilar()
    log.info("Inicio (%s). Planilla: https://docs.google.com/spreadsheets/d/%s", modo, ctx["planilla"])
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
    except Exception:
        log.exception("La ejecución terminó con error")
        raise
    finally:
        planilla.registrar_uso(ctx, [
            dt.datetime.now().strftime("%Y-%m-%d %H:%M"), modo, copiados, stats["clasificados"], stats["heredados"],
            ia.uso["llamadas"], ia.uso["entrada"], ia.uso["salida"], ia.uso["errores"],
            round((time.time() - t0) / 60, 1),
        ])
        log.info("Fin. Uso IA: %s", ia.uso)
        reg.activo = False
        reg.volcar()


if __name__ == "__main__":
    main()

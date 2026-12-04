"""Clasificación con Claude Haiku: recibe una miniatura (foto) o un mosaico de 4 cuadros (video)."""
import base64
import os
import threading
import time

import anthropic

from . import config, vocab

SISTEMA = """Sos el catalogador del acervo de fotos y videos de Ypoti Ganadería, empresa familiar paraguaya \
de ganadería de gran escala (recría, confinamiento, agricultura y servicio de engorde a terceros \
—hotelería bovina—). El acervo se usa para elegir material para Instagram, el sitio web y presentaciones.

Tu tarea: mirar la imagen y registrar la clasificación con la herramienta "clasificar", usando SOLO los \
valores permitidos. Reglas:
- Describí únicamente lo que se ve. No inventes lugares, nombres de personas, fechas ni eventos.
- Si un video llega como mosaico de 4 cuadros (de izquierda a derecha y de arriba abajo, a lo largo del \
video), clasificá el video completo considerando todos los cuadros.
- Ante la duda en raza o categoría animal, preferí "indefinido" o la categoría más general.
- La "ruta de carpeta original" es una pista de quien organizó antes el material; puede estar mal o \
ser genérica (ej.: WhatsApp). Usala solo si coincide con lo que ves.
- La nota de calidad juzga la imagen como material para redes de una marca premium: sé exigente."""

_cliente = None
_lock = threading.Lock()
uso = {"entrada": 0, "salida": 0, "llamadas": 0, "errores": 0}


def cliente():
    global _cliente
    if _cliente is None:
        _cliente = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], max_retries=4, timeout=120.0)
    return _cliente


def clasificar(jpeg_bytes, es_video, ruta_original, duracion=None):
    contexto = [f"Tipo: {'video (mosaico de 4 cuadros)' if es_video else 'foto'}."]
    if es_video and duracion:
        contexto.append(f"Duración: {int(round(duracion))} s.")
    if ruta_original:
        contexto.append(f"Ruta de carpeta original: {ruta_original}")
    contenido = [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                     "data": base64.b64encode(jpeg_bytes).decode()}},
        {"type": "text", "text": "\n".join(contexto)},
    ]
    herramienta = vocab.esquema_herramienta()
    for intento in range(3):
        try:
            r = cliente().messages.create(
                model=config.MODELO_IA,
                max_tokens=700,
                system=[{"type": "text", "text": SISTEMA, "cache_control": {"type": "ephemeral"}}],
                tools=[herramienta],
                tool_choice={"type": "tool", "name": "clasificar"},
                messages=[{"role": "user", "content": contenido}],
            )
            with _lock:
                uso["llamadas"] += 1
                uso["entrada"] += (r.usage.input_tokens or 0) + (getattr(r.usage, "cache_read_input_tokens", 0) or 0) \
                    + (getattr(r.usage, "cache_creation_input_tokens", 0) or 0)
                uso["salida"] += r.usage.output_tokens or 0
            bloque = next((b for b in r.content if b.type == "tool_use"), None)
            if bloque is None:
                raise ValueError("sin respuesta de herramienta")
            return vocab.validar(bloque.input)
        except (anthropic.APIConnectionError, anthropic.RateLimitError, anthropic.InternalServerError, ValueError):
            if intento == 2:
                with _lock:
                    uso["errores"] += 1
                raise
            time.sleep(5 * (intento + 1))

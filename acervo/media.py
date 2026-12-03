"""Miniaturas, cuadros de video, pHash y GPS. Nada se descarga entero salvo fotos sin miniatura."""
import io
import json
import re
import subprocess

from PIL import Image, ImageOps
import imagehash

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:  # pragma: no cover
    pass

from . import config


def a_jpeg(img, lado):
    img = ImageOps.exif_transpose(img)
    img = img.convert("RGB")
    img.thumbnail((lado, lado), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82, optimize=True)
    return buf.getvalue(), img


def imagen_desde_bytes(data, lado):
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        img = imagen_raw(data)  # DNG / CR2 sin miniatura de Drive
    return a_jpeg(img, lado)


def imagen_raw(data):
    """Abre un RAW (DNG, CR2): usa la vista previa JPEG incrustada; si no hay, revela a media resolución."""
    import rawpy
    with rawpy.imread(io.BytesIO(data)) as raw:
        try:
            th = raw.extract_thumb()
            if th.format == rawpy.ThumbFormat.JPEG:
                return Image.open(io.BytesIO(th.data))
            return Image.fromarray(th.data)
        except Exception:
            return Image.fromarray(raw.postprocess(half_size=True, use_camera_wb=True, no_auto_bright=False))


def phash(img):
    return str(imagehash.phash(img))


def distancia(h1, h2):
    try:
        return imagehash.hex_to_hash(h1) - imagehash.hex_to_hash(h2)
    except Exception:
        return 999


# ---------- video ----------

def _ffmpeg_headers(token):
    return f"Authorization: Bearer {token}\r\n"


RED = ["-rw_timeout", "30000000"]  # 30 s sin respuesta de red = error (evita que un video trabe el lote)


def sondear_video(url, token, timeout=60):
    """ffprobe por HTTP (lee solo cabeceras/índice). Devuelve dict con duración, tamaño, tags."""
    cmd = ["ffprobe", "-v", "error", *RED, "-headers", _ffmpeg_headers(token), "-print_format", "json",
           "-show_format", "-show_streams", url]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe: {r.stderr.strip()[:300]}")
    return json.loads(r.stdout)


def info_video(probe):
    fmt = probe.get("format", {})
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    v = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
    for k, val in (v.get("tags") or {}).items():
        tags.setdefault(k.lower(), val)
    ancho, alto = v.get("width"), v.get("height")
    rot = 0
    try:
        rot = int(float((v.get("tags") or {}).get("rotate", 0)))
    except ValueError:
        pass
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            try:
                rot = int(float(sd["rotation"]))
            except ValueError:
                pass
    if ancho and alto and abs(rot) % 180 == 90:
        ancho, alto = alto, ancho
    try:
        dur = float(fmt.get("duration") or v.get("duration") or 0)
    except ValueError:
        dur = 0.0
    return {
        "duracion": dur,
        "ancho": ancho,
        "alto": alto,
        "fecha": tags.get("com.apple.quicktime.creationdate") or tags.get("creation_time") or "",
        "gps": gps_iso6709(tags.get("com.apple.quicktime.location.iso6709") or tags.get("location") or ""),
        "marca": tags.get("com.apple.quicktime.make") or tags.get("make") or "",
        "modelo": tags.get("com.apple.quicktime.model") or tags.get("model") or "",
        "encoder": tags.get("encoder") or tags.get("handler_name") or "",
    }


def gps_iso6709(s):
    m = re.match(r"^([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)", s or "")
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    if lat == 0 and lon == 0:
        return None
    return lat, lon


def cuadro(url, token, segundo, lado, timeout=75):
    """Extrae un cuadro en 'segundo' usando búsqueda por rangos HTTP (no descarga el video)."""
    cmd = ["ffmpeg", "-v", "error", *RED, "-headers", _ffmpeg_headers(token), "-ss", f"{segundo:.2f}", "-i", url,
           "-frames:v", "1", "-vf", f"scale='if(gt(iw,ih),{lado},-2)':'if(gt(iw,ih),-2,{lado})'",
           "-f", "image2", "-vcodec", "mjpeg", "-q:v", "4", "pipe:1"]
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError(f"ffmpeg: {r.stderr.decode(errors='ignore').strip()[:300]}")
    return Image.open(io.BytesIO(r.stdout)).convert("RGB")


def mosaico(cuadros):
    """Une hasta 4 cuadros en una grilla 2x2 (una sola imagen para la IA = menos tokens)."""
    cuadros = [c for c in cuadros if c is not None]
    if not cuadros:
        return None
    w = max(c.width for c in cuadros)
    h = max(c.height for c in cuadros)
    cols = 2 if len(cuadros) > 1 else 1
    filas = (len(cuadros) + 1) // 2 if len(cuadros) > 1 else 1
    pad = 6
    lienzo = Image.new("RGB", (cols * w + (cols - 1) * pad, filas * h + (filas - 1) * pad), (255, 255, 255))
    for i, c in enumerate(cuadros):
        x = (i % cols) * (w + pad) + (w - c.width) // 2
        y = (i // cols) * (h + pad) + (h - c.height) // 2
        lienzo.paste(c, (x, y))
    buf = io.BytesIO()
    lienzo.save(buf, "JPEG", quality=80, optimize=True)
    return buf.getvalue()


def cuadros_video(url, token, duracion):
    lado = config.LADO_CUADRO_VIDEO
    if not duracion or duracion < 1:
        posiciones = [0.0]
    else:
        posiciones = [max(0.0, min(duracion - 0.3, duracion * p)) for p in config.POSICIONES_VIDEO]
    imgs = []
    for s in posiciones:
        try:
            imgs.append(cuadro(url, token, s, lado))
        except Exception:
            continue
    return imgs


def bytes_jpeg(img, calidad=80):
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=calidad, optimize=True)
    return buf.getvalue()

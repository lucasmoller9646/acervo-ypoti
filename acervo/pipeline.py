"""Inventario y copia del acervo de Megusta, y catalogación de todo lo que entra al Drive compartido."""
import datetime as dt
import logging
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from . import config, estancias, google, ia, media, planilla, vocab

log = logging.getLogger("acervo")
INICIO = time.time()


def queda_tiempo(margen=600):
    return time.time() - INICIO < config.PRESUPUESTO_SEG - margen


def es_media(mime):
    return any((mime or "").startswith(p) for p in config.MIME_MEDIA)


# =====================================================================
# 1. Inventario de la carpeta de Megusta
# =====================================================================

def inventario(ctx):
    """Recorre la carpeta original completa. Deduplica por MD5. Conserva copias ya hechas."""
    sid = ctx["planilla"]
    previo = {}
    for f in google.leer(sid, "Inventario!A2:J"):
        f = f + [""] * (10 - len(f))
        previo[f[0]] = f
    filas, por_md5 = [], {}
    pila = [(config.ORIGEN_MEGUSTA_ID, "")]
    carpetas = 0
    otros = 0
    while pila:
        fid, ruta = pila.pop()
        carpetas += 1
        for f in google.hijos(fid):
            if f["mimeType"] == google.FOLDER:
                pila.append((f["id"], f"{ruta} › {f['name'].strip()}" if ruta else f["name"].strip()))
                continue
            if not es_media(f["mimeType"]):
                otros += 1
                continue
            ant = previo.get(f["id"], [""] * 10)
            md5 = f.get("md5Checksum", "")
            dup = ""
            if md5 and md5 in por_md5:
                dup = por_md5[md5]
            elif md5:
                por_md5[md5] = f["id"]
            filas.append([f["id"], ruta, f["name"], f["mimeType"], round(int(f.get("size", 0)) / 1e6, 2), md5,
                          f.get("createdTime", "")[:10], dup, ant[8], ant[9] or ("duplicado" if dup else "pendiente")])
    filas.sort(key=lambda r: (r[1], r[2]))
    if not filas and previo:
        log.warning("La carpeta de Megusta no devolvió archivos; se conserva el inventario anterior")
        return list(previo.values())
    google.reintentar(lambda: google.sheets().spreadsheets().values().clear(
        spreadsheetId=sid, range="Inventario!A2:J").execute())
    for i in range(0, len(filas), 5000):
        # append agrega filas a la grilla (update no la amplía más allá de las 1000/5000 iniciales)
        google.agregar(sid, "Inventario!A1", filas[i:i + 5000], formulas=False)
    unicos = [r for r in filas if not r[7]]
    gb = sum(r[4] for r in unicos) / 1000
    fotos = sum(1 for r in unicos if r[3].startswith("image/"))
    videos = sum(1 for r in unicos if r[3].startswith("video/"))
    log.info("Inventario: %d carpetas, %d archivos de media (%d únicos: %d fotos, %d videos, %.1f GB), "
             "%d duplicados exactos, %d archivos no multimedia ignorados",
             carpetas, len(filas), len(unicos), fotos, videos, gb, len(filas) - len(unicos), otros)
    return filas


def mapa_rutas(ctx):
    """origen_id -> (ruta, nombre, creado) incluyendo las rutas de los duplicados exactos."""
    filas = google.leer(ctx["planilla"], "Inventario!A2:J")
    info, extra = {}, {}
    for f in filas:
        f = [str(x) for x in f] + [""] * (10 - len(f))
        info[f[0]] = {"ruta": f[1], "nombre": f[2], "creado": f[6], "copia": f[8]}
        if f[7]:
            extra.setdefault(f[7], []).append(f[1])
    for k, rutas in extra.items():
        if k in info:
            todas = [info[k]["ruta"]] + [r for r in rutas if r != info[k]["ruta"]]
            info[k]["ruta"] = " | ".join(dict.fromkeys(todas))
    return info


# =====================================================================
# 2. Copia al Drive compartido (dentro de Google, sin descargar)
# =====================================================================

def copiar(ctx):
    sid = ctx["planilla"]
    filas = google.leer(sid, "Inventario!A2:J")
    pendientes = []
    for i, f in enumerate(filas):
        f = [str(x) for x in f] + [""] * (10 - len(f))
        if not f[7] and not f[8]:
            pendientes.append((i + 2, f))
    log.info("Copia: %d archivos pendientes", len(pendientes))
    hechos = 0

    def uno(item):
        fila, f = item
        try:
            c = google.copiar(f[0], ctx["importacion"], f[2], {"origen_id": f[0]})
            return fila, c["id"], "copiado"
        except Exception as e:  # el archivo puede haber desaparecido o no tener permiso de copia
            log.warning("No se pudo copiar %s (%s): %s", f[2], f[0], str(e)[:200])
            return fila, "", f"error: {str(e)[:80]}"

    with ThreadPoolExecutor(max_workers=config.TRABAJADORES) as ex:
        for i in range(0, len(pendientes), 100):
            # la copia usa como máximo el 40 % de la ejecución; el resto queda para catalogar
            if time.time() - INICIO > config.PRESUPUESTO_SEG * 0.4 or not queda_tiempo(margen=1800):
                log.info("Copia pausada para dejar tiempo a la catalogación; sigue en la próxima ejecución")
                break
            res = list(ex.map(uno, pendientes[i:i + 100]))
            data = [{"range": f"Inventario!I{fila}:J{fila}", "values": [[cid, est]]} for fila, cid, est in res]
            google.reintentar(lambda: google.sheets().spreadsheets().values().batchUpdate(
                spreadsheetId=sid, body={"valueInputOption": "RAW", "data": data}).execute())
            hechos += sum(1 for _, cid, _ in res if cid)
    log.info("Copia: %d archivos copiados en esta ejecución", hechos)
    return hechos


# =====================================================================
# 3. Catalogación
# =====================================================================

RE_FECHA_NOMBRE = [
    re.compile(r"(20\d{2})(\d{2})(\d{2})"),                 # IMG-20240512-WA0003, VID_20240512_...
    re.compile(r"(20\d{2})-(\d{2})-(\d{2})"),               # WhatsApp Image 2024-05-12 at ...
]


def fecha_desde_nombre(nombre):
    for rx in RE_FECHA_NOMBRE:
        m = rx.search(nombre or "")
        if m:
            try:
                return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
            except ValueError:
                pass
    return ""


def normalizar_fecha(s):
    if not s:
        return ""
    s = str(s).strip()
    m = re.match(r"(\d{4})[:\-](\d{2})[:\-](\d{2})", s)
    if m:
        try:
            d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if 1995 <= d.year <= dt.date.today().year + 1:
                return d.isoformat()
        except ValueError:
            return ""
    return ""


def origen_camara(marca, modelo, nombre, ruta, encoder=""):
    t = f"{marca} {modelo} {encoder}".lower()
    n = (nombre or "").lower()
    r = (ruta or "").lower()
    if "dji" in t or n.startswith("dji_") or "drone" in r or "dron" in r:
        return "dron"
    if "blackmagic" in t or re.match(r"^a\d{3}_\d{8}_c\d{3}", n) or re.search(r"(^|›)\s*bm\s*(›|$)", r):
        return "cámara profesional"
    if any(x in t for x in ("canon", "nikon", "sony", "fujifilm", "panasonic", "olympus", "leica", "gopro")):
        return "cámara profesional"
    if any(x in t for x in ("apple", "iphone", "samsung", "motorola", "xiaomi", "redmi", "huawei", "oppo",
                            "realme", "google", "pixel", "lg", "oneplus", "vivo")):
        return "celular"
    if "-wa" in n or "whatsapp" in n or "whatsapp" in r:
        return "WhatsApp"
    return "sin datos"


def tema_y_evento_carpeta(ruta):
    if not ruta:
        return "", ""
    rutas = [x.strip() for x in ruta.split("|")]
    partes = [p.strip() for p in rutas[0].split("›") if p.strip()]
    tema = ""
    for seg in reversed(partes):
        if seg in config.CARPETAS_SIN_INFO:
            continue
        S = seg.upper()
        for frag, t in config.TEMA_POR_CARPETA:
            if frag in S:
                tema = t
                break
        if tema:
            break
    evento = ""
    for i, seg in enumerate(partes):
        if seg.startswith("09_SESION"):
            evento = "Sesión de fotos agosto 2025"
            break
        # el evento más profundo gana: 05_SOCIAL/EQUIPO/CAPACITACIÓN NUTRICIÓN -> "CAPACITACIÓN NUTRICIÓN"
        if seg in config.CARPETAS_DE_EVENTOS and i + 1 < len(partes) and partes[i + 1] not in config.CARPETAS_SIN_INFO:
            evento = re.sub(r"^\d{2}_\s*", "", partes[i + 1]).strip()
    return tema, evento


def slug(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s[:30]


def si_no(v):
    if v is None or v == "":
        return ""
    return "sí" if v else "no"


def texto(v):
    """Evita que la planilla interprete texto como fórmula o número."""
    s = "" if v is None else str(v)
    if s and (s[0] in "=+-@'" or s[0].isdigit()):
        return "'" + s
    return s


def preparar_item(f, rutas):
    """Metadatos + imagen para la IA. Corre en paralelo. No escribe nada."""
    it = {"archivo": f, "id": f["id"], "error": ""}
    es_video = f["mimeType"].startswith("video/")
    it["tipo"] = "video" if es_video else "foto"
    it["formato"] = (f.get("fileExtension") or f["name"].rsplit(".", 1)[-1]).lower()
    it["tamano_mb"] = round(int(f.get("size", 0)) / 1e6, 1)
    origen_id = (f.get("appProperties") or {}).get("origen_id")
    r = rutas.get(origen_id, {}) if origen_id else {}
    it["ruta"] = r.get("ruta", "")
    it["nombre_original"] = r.get("nombre") or (f.get("appProperties") or {}).get("nombre_original") or f["name"]
    creado = r.get("creado") or f.get("createdTime", "")[:10]
    fecha, gps, ancho, alto, marca, modelo, encoder, dur = "", None, None, None, "", "", "", None
    jpeg = None
    try:
        if es_video:
            tok = google.token()
            url = google.url_contenido(f["id"])
            vm = f.get("videoMediaMetadata") or {}
            try:
                info = media.info_video(media.sondear_video(url, tok))
            except Exception as e:
                info = {"duracion": (vm.get("durationMillis") and int(vm["durationMillis"]) / 1000) or 0,
                        "ancho": vm.get("width"), "alto": vm.get("height"), "fecha": "", "gps": None,
                        "marca": "", "modelo": "", "encoder": ""}
                it["error"] = f"ffprobe: {str(e)[:80]}"
            dur = info["duracion"]
            ancho, alto = info["ancho"] or vm.get("width"), info["alto"] or vm.get("height")
            fecha = normalizar_fecha(info["fecha"])
            gps, marca, modelo, encoder = info["gps"], info["marca"], info["modelo"], info["encoder"]
            cuadros = media.cuadros_video(url, tok, dur)
            if cuadros:
                jpeg = media.mosaico(cuadros)
                it["phash"] = media.phash(cuadros[len(cuadros) // 2])
            else:
                mini = google.descargar_miniatura(f, config.LADO_MINIATURA)
                if mini:
                    jpeg, img = media.imagen_desde_bytes(mini, config.LADO_MINIATURA)
                    it["phash"] = media.phash(img)
                    it["error"] = (it["error"] + " | solo miniatura de Drive").strip(" |")
        else:
            im = f.get("imageMediaMetadata") or {}
            ancho, alto = im.get("width"), im.get("height")
            if im.get("rotation") in (1, 3) and ancho and alto:
                ancho, alto = alto, ancho
            fecha = normalizar_fecha(im.get("time"))
            loc = im.get("location") or {}
            if loc.get("latitude") is not None and loc.get("longitude") is not None:
                if not (loc["latitude"] == 0 and loc["longitude"] == 0):
                    gps = (loc["latitude"], loc["longitude"])
            marca, modelo = im.get("cameraMake", ""), im.get("cameraModel", "")
            mini = google.descargar_miniatura(f, config.LADO_MINIATURA)
            if mini is None and int(f.get("size", 0)) < 120e6:
                mini = google.descargar(f["id"])
            if mini:
                jpeg, img = media.imagen_desde_bytes(mini, config.LADO_MINIATURA)
                it["phash"] = media.phash(img)
                if not ancho:
                    ancho, alto = img.width, img.height  # proporción correcta aunque sea miniatura
    except Exception as e:
        it["error"] = (it["error"] + f" | {str(e)[:120]}").strip(" |")
    it["jpeg"] = jpeg
    it["duracion"] = dur
    it["fecha"] = fecha or fecha_desde_nombre(it["nombre_original"]) or normalizar_fecha(creado)
    it["fecha_fuente"] = "metadatos" if fecha else ("nombre" if fecha_desde_nombre(it["nombre_original"]) else "subida")
    it["gps"] = gps
    it["estancia"] = estancias.estancia(*gps) if gps else ""
    if ancho and alto:
        it["orientacion"] = "vertical" if alto > ancho * 1.05 else ("horizontal" if ancho > alto * 1.05 else "cuadrada")
        it["resolucion"] = f"{ancho}x{alto}"
        lado = max(int(ancho), int(alto))
        it["apta"] = "sí" if (lado >= 3000 if not es_video else lado >= 1920) else "no"
    else:
        it["orientacion"] = it["resolucion"] = it["apta"] = ""
    it["origen_camara"] = origen_camara(marca, modelo, it["nombre_original"], it["ruta"], encoder)
    it["tema_carpeta"], it["evento_carpeta"] = tema_y_evento_carpeta(it["ruta"])
    return it


def clasificar_item(it):
    if not it.get("jpeg"):
        it["ia"] = None
        it["error"] = (it["error"] + " | sin imagen para la IA").strip(" |")
        return it
    try:
        it["ia"] = ia.clasificar(it["jpeg"], it["tipo"] == "video", it["ruta"], it.get("duracion"))
    except Exception as e:
        it["ia"] = None
        it["error"] = (it["error"] + f" | IA: {str(e)[:120]}").strip(" |")
    return it


def fila_catalogo(it, sep):
    a = it.get("ia") or {}
    fecha = it["fecha"]
    url = f"https://drive.google.com/file/d/{it['id']}/view"
    nota = a.get("calidad_nota")
    estado = "clasificado" if a else f"pendiente de revisión (intento {it.get('intento', 1)})"
    if it.get("heredado_de"):
        estado = "clasificado (similar)"
    reg = {
        "codigo": it["codigo"],
        "enlace": f'=HYPERLINK("{url}"{sep}"abrir")',
        "tipo": it["tipo"],
        "formato": it["formato"],
        "fecha_captura": fecha,
        "anio": fecha[:4] if fecha else "",
        "mes": fecha[5:7] if fecha else "",
        "orientacion": it["orientacion"],
        "resolucion": texto(it["resolucion"]),
        "apta_impresion_sitio": it["apta"],
        "duracion_s": round(it["duracion"]) if it.get("duracion") else "",
        "tamano_mb": it["tamano_mb"],
        "origen_camara": it["origen_camara"],
        "estancia": it["estancia"] or ("sin GPS" if not it.get("gps") else "fuera de las estancias"),
        "tema_carpeta": it["tema_carpeta"],
        "evento_carpeta": texto(it["evento_carpeta"]),
        "tema_principal": a.get("tema_principal", ""),
        "temas_secundarios": ", ".join(a.get("temas_secundarios", [])),
        "animales_categoria": ", ".join(a.get("animales_categoria", [])),
        "raza": a.get("raza", ""),
        "cantidad_animales": a.get("cantidad_animales", ""),
        "personas": a.get("personas", ""),
        "rostro_reconocible": si_no(a.get("rostro_reconocible")),
        "plano": a.get("plano", ""),
        "escenario": a.get("escenario", ""),
        "luz": a.get("luz", ""),
        "logo_ypoti": si_no(a.get("logo_ypoti")),
        "marca_terceros": si_no(a.get("marca_terceros")),
        "tipo_material": a.get("tipo_material", ""),
        "espacio_para_texto": si_no(a.get("espacio_para_texto")),
        "calidad_nota": nota if nota is not None else "",
        "calidad": vocab.calidad_desde_nota(nota),
        "descripcion": texto(a.get("descripcion", "")),
        "palabras_clave": texto(", ".join(a.get("palabras_clave", []))),
        "grupo_similares": it.get("grupo", ""),
        "clasificacion_heredada_de": it.get("heredado_de", ""),
        "ruta_original": texto(it["ruta"]),
        "nombre_original": texto(it["nombre_original"]),
        "estado": estado + (f" — {it['error']}" if it.get("error") else ""),
        "clasificado_el": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "notas": "",
        "phash": f"h{it['phash']}" if it.get("phash") else "",
        "file_id": it["id"],
    }
    return [reg[k] for k in planilla.CLAVES]


def descripcion_drive(it):
    """Texto que va al campo 'descripción' del archivo: la búsqueda normal del Drive lo encuentra."""
    a = it.get("ia") or {}
    partes = [it["codigo"], a.get("descripcion", ""), a.get("tema_principal", ""),
              ", ".join(a.get("temas_secundarios", [])), ", ".join(a.get("animales_categoria", [])),
              a.get("raza", ""), a.get("plano", ""), a.get("escenario", ""), a.get("luz", ""),
              vocab.calidad_desde_nota(a.get("calidad_nota")), it["orientacion"], it["estancia"],
              it["evento_carpeta"], ", ".join(a.get("palabras_clave", []))]
    return " · ".join(p for p in partes if p)[:4000]


def nombre_nuevo(it):
    a = it.get("ia") or {}
    partes = [it["codigo"], slug(a.get("tema_principal", "")), slug(a.get("plano", ""))]
    ext = it["formato"] or "bin"
    return "_".join(p for p in partes if p) + f".{ext}"


def catalogar(ctx):
    rutas = mapa_rutas(ctx)
    por_id, lideres = planilla.leer_catalogo(ctx)
    origenes = [ctx["entrada"], ctx["importacion"]]
    pendientes = []
    for carpeta_id in origenes:
        for f in google.hijos(carpeta_id, drive_id=config.DRIVE_ID):
            if f["mimeType"] == google.FOLDER or not es_media(f["mimeType"]):
                continue
            pendientes.append((carpeta_id, f))
    # fotos primero (rápidas); los videos después
    pendientes.sort(key=lambda cf: (cf[1]["mimeType"].startswith("video/"), cf[1].get("name", "")))
    log.info("Catalogación: %d archivos por procesar (%d videos)", len(pendientes),
             sum(1 for _, f in pendientes if f["mimeType"].startswith("video/")))
    # ya registrados: si quedaron "pendiente de revisión" se reintentan (actualizando su fila);
    # si ya estaban clasificados (falló solo el movimiento) se mueven
    nuevos = []
    for c, f in pendientes:
        if f["id"] in por_id:
            fila, estado, reg = por_id[f["id"]]
            if estado.startswith("pendiente") and "intento 3" not in estado:
                nuevos.append((c, f, fila, estado))
            elif estado.startswith("pendiente"):
                pass  # tres intentos fallidos: queda en su carpeta para revisión manual
            else:
                _mover_ya_catalogado(ctx, c, f, reg)
        else:
            nuevos.append((c, f, None, ""))

    # lideres de similitud por fecha
    lider_por_fecha = {}
    for reg in lideres:
        lider_por_fecha.setdefault(str(reg["fecha_captura"])[:10], []).append(
            (str(reg["phash"]).lstrip("h"), reg["codigo"], reg))

    numero = planilla.ultimo_numero(ctx)
    stats = {"clasificados": 0, "heredados": 0}
    with ThreadPoolExecutor(max_workers=config.TRABAJADORES) as ex:
        for i in range(0, len(nuevos), config.LOTE):
            if not queda_tiempo():
                log.info("Catalogación pausada por tiempo; sigue en la próxima ejecución")
                break
            lote = nuevos[i:i + config.LOTE]
            t_lote = time.time()
            items = list(ex.map(lambda cf: preparar_item(cf[1], rutas), lote))
            log.info("Lote %d-%d: preparado en %.0f s (%d videos)", i + 1, i + len(lote), time.time() - t_lote,
                     sum(1 for it in items if it["tipo"] == "video"))
            for (c, _, fila, estado), it in zip(lote, items):
                it["carpeta_actual"] = c
                it["fila"] = fila
                m = re.search(r"intento (\d)", estado)
                it["intento"] = (int(m.group(1)) if m else 1) + 1 if fila else 1
            # códigos (los reutiliza si el archivo ya tenía uno de una ejecución interrumpida)
            items.sort(key=lambda it: (it["fecha"] or "9999", it["nombre_original"]))
            for it in items:
                cod = (it["archivo"].get("appProperties") or {}).get("codigo")
                if not cod:
                    numero += 1
                    anio = it["fecha"][:4] if it["fecha"] else "0000"
                    cod = f"{config.PREFIJO_CODIGO}-{anio}-{numero:05d}"
                it["codigo"] = cod
            planilla.guardar_numero(ctx, numero)
            for it in items:
                # Drive limita cada appProperty a 124 bytes (clave + valor)
                nom = it["nombre_original"].encode("utf-8")[:100].decode("utf-8", "ignore")
                google.actualizar(it["id"], {"appProperties": {"codigo": it["codigo"], "nombre_original": nom}})
            # agrupar fotos casi iguales del mismo día: solo el primero va a la IA
            a_ia = []
            for it in items:
                if it["tipo"] != "foto" or not it.get("phash"):
                    a_ia.append(it)
                    continue
                clave = it["fecha"][:10]
                cand = lider_por_fecha.get(clave, [])
                match = next(((h, cod, reg) for h, cod, reg in cand
                              if media.distancia(h, it["phash"]) <= config.HAMMING_SIMILARES), None)
                if match:
                    it["grupo"] = match[1]
                    it["heredado_de"] = match[1]
                    it["lider"] = match[2]
                else:
                    it["grupo"] = it["codigo"]
                    lider_por_fecha.setdefault(clave, []).append((it["phash"], it["codigo"], it))
                    a_ia.append(it)
            list(ex.map(clasificar_item, a_ia))
            for it in items:
                if it.get("heredado_de"):
                    lid = it.pop("lider")
                    it["ia"] = lid.get("ia") if isinstance(lid, dict) and "ia" in lid else _ia_desde_fila(lid)
            nuevas = [fila_catalogo(it, ctx["sep"]) for it in items if not it["fila"]]
            google.agregar(ctx["planilla"], "Catalogo!A1", nuevas, formulas=True)
            data = [{"range": f"Catalogo!A{it['fila']}:{planilla.ULTIMA}{it['fila']}",
                     "values": [fila_catalogo(it, ctx["sep"])]} for it in items if it["fila"]]
            if data:
                google.reintentar(lambda: google.sheets().spreadsheets().values().batchUpdate(
                    spreadsheetId=ctx["planilla"],
                    body={"valueInputOption": "USER_ENTERED", "data": data}).execute())
            list(ex.map(lambda it: _renombrar_mover(ctx, it), items))
            stats["clasificados"] += sum(1 for it in items if it.get("ia") and not it.get("heredado_de"))
            stats["heredados"] += sum(1 for it in items if it.get("heredado_de"))
            log.info("Lote %d-%d listo (%d IA, %d similares). Uso IA acumulado: %s",
                     i + 1, i + len(lote), sum(1 for it in items if it.get("ia") and not it.get("heredado_de")),
                     sum(1 for it in items if it.get("heredado_de")), ia.uso)
    return stats


def _ia_desde_fila(reg):
    """Reconstruye la clasificación de un líder ya guardado en la planilla."""
    if not reg:
        return None
    lista = lambda s: [x.strip() for x in str(s or "").split(",") if x.strip()]
    bool_ = lambda s: True if s == "sí" else (False if s == "no" else None)
    try:
        nota = int(reg.get("calidad_nota"))
    except (TypeError, ValueError):
        nota = None
    return {
        "tema_principal": reg.get("tema_principal", ""), "temas_secundarios": lista(reg.get("temas_secundarios")),
        "animales_categoria": lista(reg.get("animales_categoria")), "raza": reg.get("raza", ""),
        "cantidad_animales": reg.get("cantidad_animales", ""), "personas": reg.get("personas", ""),
        "rostro_reconocible": bool_(reg.get("rostro_reconocible")), "plano": reg.get("plano", ""),
        "escenario": reg.get("escenario", ""), "luz": reg.get("luz", ""),
        "logo_ypoti": bool_(reg.get("logo_ypoti")), "marca_terceros": bool_(reg.get("marca_terceros")),
        "tipo_material": reg.get("tipo_material", ""), "espacio_para_texto": bool_(reg.get("espacio_para_texto")),
        "calidad_nota": nota, "descripcion": str(reg.get("descripcion", "")).lstrip("'"),
        "palabras_clave": lista(str(reg.get("palabras_clave", "")).lstrip("'")),
    }


def _renombrar_mover(ctx, it):
    a = it.get("ia")
    if not a:
        return  # queda donde está (ENTRADA/importación) para revisión; la fila ya está en la planilla
    destino = ctx["descarte"] if vocab.calidad_desde_nota(a.get("calidad_nota")) == "descartar" \
        else planilla.carpeta_anio(ctx, it["fecha"][:4] if it["fecha"] else "")
    try:
        google.actualizar(it["id"], {"name": nombre_nuevo(it), "description": descripcion_drive(it)},
                          agregar_padre=destino, quitar_padre=it["carpeta_actual"])
    except Exception as e:
        log.warning("No se pudo mover %s: %s", it["codigo"], str(e)[:200])


def _mover_ya_catalogado(ctx, carpeta_id, f, reg):
    """Archivo con fila 'clasificado' que quedó en ENTRADA/importación (falló el movimiento): lo renombra,
    le pone la descripción y lo mueve según su fila de la planilla."""
    try:
        ia_ = _ia_desde_fila(reg)
        fecha = str(reg.get("fecha_captura") or "")
        it = {"codigo": reg["codigo"], "ia": ia_, "formato": str(reg.get("formato") or ""),
              "orientacion": reg.get("orientacion", ""), "estancia": reg.get("estancia", ""),
              "evento_carpeta": str(reg.get("evento_carpeta", "")).lstrip("'")}
        destino = ctx["descarte"] if reg.get("calidad") == "descartar" else planilla.carpeta_anio(ctx, fecha[:4])
        google.actualizar(f["id"], {"name": nombre_nuevo(it), "description": descripcion_drive(it)},
                          agregar_padre=destino, quitar_padre=carpeta_id)
    except Exception as e:
        log.warning("No se pudo mover %s: %s", f.get("name"), str(e)[:200])

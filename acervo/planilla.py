"""Estructura del Drive compartido y de la planilla 'Catálogo Acervo Ypoti'."""
from . import config, google, vocab

PESTANAS = ["Catalogo", "Inventario", "Resumen", "Vocabulario", "Uso", "Config"]

COLUMNAS = [
    # (clave, encabezado visible, origen)
    ("codigo", "Código", "auto"),
    ("enlace", "Archivo", "auto"),
    ("tipo", "Tipo", "auto"),
    ("formato", "Formato", "auto"),
    ("fecha_captura", "Fecha de captura", "auto"),
    ("anio", "Año", "auto"),
    ("mes", "Mes", "auto"),
    ("orientacion", "Orientación", "auto"),
    ("resolucion", "Resolución (px)", "auto"),
    ("apta_impresion_sitio", "Apta impresión/sitio", "auto"),
    ("duracion_s", "Duración (s)", "auto"),
    ("tamano_mb", "Tamaño (MB)", "auto"),
    ("origen_camara", "Origen / cámara", "auto"),
    ("estancia", "Estancia (GPS)", "auto"),
    ("tema_carpeta", "Tema según carpeta", "auto"),
    ("evento_carpeta", "Evento según carpeta", "auto"),
    ("tema_principal", "Tema principal", "ia"),
    ("temas_secundarios", "Temas secundarios", "ia"),
    ("animales_categoria", "Animales (categoría)", "ia"),
    ("raza", "Raza", "ia"),
    ("cantidad_animales", "Cantidad de animales", "ia"),
    ("personas", "Personas", "ia"),
    ("rostro_reconocible", "Rostro reconocible", "ia"),
    ("plano", "Plano", "ia"),
    ("escenario", "Escenario", "ia"),
    ("luz", "Luz", "ia"),
    ("logo_ypoti", "Logo Ypoti", "ia"),
    ("marca_terceros", "Marca de terceros", "ia"),
    ("tipo_material", "Material", "ia"),
    ("espacio_para_texto", "Espacio para texto", "ia"),
    ("calidad_nota", "Nota de calidad (1-5)", "ia"),
    ("calidad", "Calidad", "ia"),
    ("descripcion", "Descripción", "ia"),
    ("palabras_clave", "Palabras clave", "ia"),
    ("grupo_similares", "Grupo de similares", "auto"),
    ("clasificacion_heredada_de", "Clasificación heredada de", "auto"),
    ("ruta_original", "Ruta original (Megusta)", "auto"),
    ("nombre_original", "Nombre original", "auto"),
    ("estado", "Estado", "auto"),
    ("clasificado_el", "Clasificado el", "auto"),
    ("notas", "Notas (manual)", "manual"),
    ("phash", "pHash", "auto"),
    ("file_id", "ID Drive", "auto"),
]
CLAVES = [c[0] for c in COLUMNAS]
IDX = {c: i for i, c in enumerate(CLAVES)}

COLUMNAS_INVENTARIO = ["origen_id", "ruta", "nombre", "mime", "tamano_mb", "md5", "creado_origen",
                       "duplicado_de", "copia_id", "estado"]


def letra(n):
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


ULTIMA = letra(len(COLUMNAS) - 1)


def preparar():
    """Crea (si faltan) las carpetas y la planilla. Devuelve un contexto con los ids."""
    d = config.DRIVE_ID
    ctx = {
        "entrada": google.carpeta(config.CARPETA_ENTRADA, d, d),
        "acervo": google.carpeta(config.CARPETA_ACERVO, d, d),
        "descarte": google.carpeta(config.CARPETA_DESCARTE, d, d),
        "sistema": google.carpeta(config.CARPETA_SISTEMA, d, d),
    }
    ctx["importacion"] = google.carpeta(config.CARPETA_IMPORTACION, ctx["sistema"], d)
    ctx["anios"] = {}

    nombre_q = config.NOMBRE_PLANILLA.replace("'", "\\'")
    sid = None
    for f in google.listar(f"'{ctx['sistema']}' in parents and name = '{nombre_q}' and "
                           f"mimeType = '{google.SHEET}' and trashed = false", campos="id", drive_id=d):
        sid = f["id"]
        break
    nueva = sid is None
    if nueva:
        sid = google.crear_planilla(config.NOMBRE_PLANILLA, ctx["sistema"], PESTANAS)
    ctx["planilla"] = sid
    info = google.info_planilla(sid)
    ctx["sheet_ids"] = {s["properties"]["title"]: s["properties"]["sheetId"] for s in info["sheets"]}
    loc = google.reintentar(lambda: google.sheets().spreadsheets().get(
        spreadsheetId=sid, fields="properties.locale").execute())["properties"].get("locale", "en_US")
    ctx["sep"] = "," if loc.startswith("en") else ";"
    if nueva:
        _inicializar(ctx)
    else:
        _asegurar_encabezados(ctx)
    return ctx


def carpeta_anio(ctx, anio):
    anio = str(anio or "sin fecha")
    if anio not in ctx["anios"]:
        ctx["anios"][anio] = google.carpeta(anio, ctx["acervo"], config.DRIVE_ID)
    return ctx["anios"][anio]


def _asegurar_encabezados(ctx):
    sid = ctx["planilla"]
    enc = google.leer(sid, "Catalogo!1:1")
    if not enc or enc[0][: len(COLUMNAS)] != [c[1] for c in COLUMNAS]:
        actual = enc[0] if enc else []
        if not actual:
            google.escribir(sid, "Catalogo!A1", [[c[1] for c in COLUMNAS]])
        elif len(actual) < len(COLUMNAS) and actual == [c[1] for c in COLUMNAS][: len(actual)]:
            google.escribir(sid, "Catalogo!A1", [[c[1] for c in COLUMNAS]])
        else:
            raise RuntimeError("Los encabezados de la pestaña Catalogo no coinciden con el esquema del script. "
                               "No muevas ni renombres columnas; agregá columnas nuevas solo a la derecha.")


def _inicializar(ctx):
    sid, sep = ctx["planilla"], ctx["sep"]
    google.escribir(sid, "Catalogo!A1", [[c[1] for c in COLUMNAS]])
    google.escribir(sid, "Inventario!A1", [COLUMNAS_INVENTARIO])
    google.escribir(sid, "Config!A1", [["clave", "valor"], ["ultimo_numero", 0],
                                         ["nota", "No editar. El script usa esta pestaña para numerar los códigos."]])
    google.escribir(sid, "Uso!A1", [["fecha", "modo", "copiados", "clasificados", "heredados_similares",
                                      "llamadas_ia", "tokens_entrada", "tokens_salida", "errores", "minutos"]])
    # Vocabulario: documentación de lo que la IA puede responder
    filas = [["Dimensión (columna)", "Origen", "Valores permitidos", "Criterio"]]
    for c in COLUMNAS:
        dim = next((d for d in vocab.DIMENSIONES if d["clave"] == c[0]), None)
        if dim:
            vals = ", ".join(dim.get("valores", [])) or {"bool": "sí / no", "int": "1 a 5", "texto": "texto libre",
                                                           "lista_libre": "hasta 5 palabras"}.get(dim["tipo"], "")
            filas.append([c[1], "IA", vals, dim["desc"]])
        elif c[0] == "calidad":
            filas.append([c[1], "IA (derivada de la nota)", "destacada (5), usable (3-4), floja (2), descartar (1)", ""])
        else:
            filas.append([c[1], "automático" if c[2] == "auto" else "manual", "", ""])
    google.escribir(sid, "Vocabulario!A1", filas)
    # Resumen con fórmulas
    col = lambda k: f"Catalogo!{letra(IDX[k])}:{letra(IDX[k])}"
    s = sep
    resumen = [
        ["Indicador", "Valor"],
        ["Archivos catalogados", f"=COUNTA({col('codigo')})-1"],
        ["Fotos", f'=COUNTIF({col("tipo")}{s}"foto")'],
        ["Videos", f'=COUNTIF({col("tipo")}{s}"video")'],
        ["Destacadas", f'=COUNTIF({col("calidad")}{s}"destacada")'],
        ["Usables", f'=COUNTIF({col("calidad")}{s}"usable")'],
        ["Para descartar", f'=COUNTIF({col("calidad")}{s}"descartar")'],
        ["Verticales (reels/stories)", f'=COUNTIF({col("orientacion")}{s}"vertical")'],
        ["Con logo Ypoti", f'=COUNTIF({col("logo_ypoti")}{s}"sí")'],
        ["Con rostro reconocible", f'=COUNTIF({col("rostro_reconocible")}{s}"sí")'],
        [],
        ["Tema principal", "Cantidad"],
    ]
    google.escribir(sid, "Resumen!A1", resumen, formulas=True)
    q = (f'=QUERY(Catalogo!A:{ULTIMA}{s}"select {letra(IDX["tema_principal"])}, count({letra(IDX["codigo"])}) '
         f'where {letra(IDX["tema_principal"])} is not null group by {letra(IDX["tema_principal"])} '
         f'order by count({letra(IDX["codigo"])}) desc label count({letra(IDX["codigo"])}) \'\'"{s}1)')
    google.escribir(sid, "Resumen!A13", [[q]], formulas=True)
    q2 = q.replace(f'select {letra(IDX["tema_principal"])}', f'select {letra(IDX["estancia"])}') \
          .replace(f'where {letra(IDX["tema_principal"])}', f'where {letra(IDX["estancia"])}') \
          .replace(f'group by {letra(IDX["tema_principal"])}', f'group by {letra(IDX["estancia"])}')
    google.escribir(sid, "Resumen!D12", [["Estancia", "Cantidad"]])
    google.escribir(sid, "Resumen!D13", [[q2]], formulas=True)

    ids = ctx["sheet_ids"]
    reqs = []
    for nombre in ("Catalogo", "Inventario", "Uso", "Vocabulario"):
        reqs.append({"updateSheetProperties": {"properties": {"sheetId": ids[nombre],
                     "gridProperties": {"frozenRowCount": 1}}, "fields": "gridProperties.frozenRowCount"}})
        reqs.append({"repeatCell": {"range": {"sheetId": ids[nombre], "startRowIndex": 0, "endRowIndex": 1},
                     "cell": {"userEnteredFormat": {"textFormat": {"bold": True},
                              "backgroundColor": {"red": 0.88, "green": 0.93, "blue": 0.88}}},
                     "fields": "userEnteredFormat(textFormat,backgroundColor)"}})
    reqs.append({"updateSheetProperties": {"properties": {"sheetId": ids["Catalogo"],
                 "gridProperties": {"frozenColumnCount": 2}}, "fields": "gridProperties.frozenColumnCount"}})
    reqs.append({"setBasicFilter": {"filter": {"range": {"sheetId": ids["Catalogo"], "startRowIndex": 0,
                 "startColumnIndex": 0, "endColumnIndex": len(COLUMNAS)}}}})
    # columnas técnicas más angostas y la descripción más ancha
    for k, px in (("descripcion", 360), ("ruta_original", 260), ("palabras_clave", 220), ("phash", 60), ("file_id", 60)):
        reqs.append({"updateDimensionProperties": {"range": {"sheetId": ids["Catalogo"], "dimension": "COLUMNS",
                     "startIndex": IDX[k], "endIndex": IDX[k] + 1}, "properties": {"pixelSize": px},
                     "fields": "pixelSize"}})
    google.batch_update(sid, reqs)


# ---------- lectura del estado ----------

def leer_catalogo(ctx):
    import datetime as dt
    filas = google.leer(ctx["planilla"], f"Catalogo!A2:{ULTIMA}")
    por_id, lideres = {}, []
    for i, f in enumerate(filas):
        f = f + [""] * (len(CLAVES) - len(f))
        reg = dict(zip(CLAVES, f))
        if isinstance(reg["fecha_captura"], (int, float)) and reg["fecha_captura"]:
            # la planilla devuelve fechas como número de serie
            reg["fecha_captura"] = (dt.date(1899, 12, 30) + dt.timedelta(days=int(reg["fecha_captura"]))).isoformat()
        if reg["file_id"]:
            por_id[reg["file_id"]] = (i + 2, str(reg["estado"]), reg)
        if reg["phash"] and not reg["clasificacion_heredada_de"] and reg["tipo"] == "foto" and reg["tema_principal"]:
            lideres.append(reg)
    return por_id, lideres


def ultimo_numero(ctx):
    v = google.leer(ctx["planilla"], "Config!B2")
    try:
        return int(v[0][0])
    except (IndexError, ValueError, TypeError):
        return 0


def guardar_numero(ctx, n):
    google.escribir(ctx["planilla"], "Config!B2", [[n]])


def registrar_uso(ctx, fila):
    google.agregar(ctx["planilla"], "Uso!A1", [fila], formulas=False)

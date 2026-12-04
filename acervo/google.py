"""Acceso a Google Drive y Sheets con la cuenta lucasmoller@ypoti.com (token de refresco en secrets)."""
import os
import time
import random
import socket
import ssl
import threading

import requests
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
]

FOLDER = "application/vnd.google-apps.folder"
SHEET = "application/vnd.google-apps.spreadsheet"

CAMPOS_ARCHIVO = (
    "id,name,mimeType,size,md5Checksum,createdTime,modifiedTime,parents,description,appProperties,"
    "thumbnailLink,hasThumbnail,imageMediaMetadata,videoMediaMetadata,fileExtension,webViewLink"
)

# ninguna llamada de red puede quedar colgada para siempre (httplib2 no trae timeout por defecto)
socket.setdefaulttimeout(180)

_lock = threading.Lock()
_creds = None


def credenciales():
    global _creds
    with _lock:
        if _creds is None:
            _creds = Credentials(
                token=None,
                refresh_token=os.environ["GOOGLE_REFRESH_TOKEN"],
                client_id=os.environ["GOOGLE_CLIENT_ID"],
                client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
                token_uri="https://oauth2.googleapis.com/token",
                # sin 'scopes': al renovar se usan exactamente los alcances concedidos en el Playground
                # (pedir otros distintos devuelve invalid_scope). El alcance 'drive' también sirve para Sheets.
            )
        if not _creds.valid:  # google-auth ya considera un margen antes del vencimiento
            _creds.refresh(Request())
        return _creds


def token():
    return credenciales().token


_local = threading.local()


def drive():
    # googleapiclient no es thread-safe: un cliente por hilo
    if not hasattr(_local, "drive"):
        _local.drive = build("drive", "v3", credentials=credenciales(), cache_discovery=False)
    return _local.drive


def sheets():
    if not hasattr(_local, "sheets"):
        _local.sheets = build("sheets", "v4", credentials=credenciales(), cache_discovery=False)
    return _local.sheets


def reintentar(fn, intentos=6):
    """Ejecuta una llamada a la API con reintentos ante límites de cuota y errores temporales."""
    for i in range(intentos):
        try:
            return fn()
        except HttpError as e:
            code = e.resp.status if e.resp is not None else 0
            if code in (403, 429, 500, 502, 503, 504) and i < intentos - 1:
                msg = str(e)
                if code == 403 and not any(s in msg for s in ("rateLimit", "userRateLimit", "quota", "backendError")):
                    raise
                time.sleep(min(60, (2 ** i) + random.random()))
                continue
            raise
        except (requests.ConnectionError, requests.Timeout, OSError, ssl.SSLError):
            # Broken pipe / SSL EOF: la conexión keep-alive quedó vieja; se descarta el cliente del hilo
            for attr in ("drive", "sheets"):
                if hasattr(_local, attr):
                    delattr(_local, attr)
            if i < intentos - 1:
                time.sleep(min(60, (2 ** i) + random.random()))
                continue
            raise


# ---------- Drive ----------

def listar(q, campos=CAMPOS_ARCHIVO, drive_id=None):
    """Itera todos los archivos que cumplen la consulta (incluye unidades compartidas)."""
    token_pag = None
    while True:
        kw = dict(q=q, fields=f"nextPageToken,files({campos})", pageSize=1000,
                  supportsAllDrives=True, includeItemsFromAllDrives=True, pageToken=token_pag)
        if drive_id:
            kw.update(corpora="drive", driveId=drive_id)
        else:
            kw.update(corpora="allDrives")
        res = reintentar(lambda: drive().files().list(**kw).execute())
        for f in res.get("files", []):
            yield f
        token_pag = res.get("nextPageToken")
        if not token_pag:
            return


def hijos(carpeta_id, drive_id=None, solo_carpetas=False):
    q = f"'{carpeta_id}' in parents and trashed = false"
    if solo_carpetas:
        q += f" and mimeType = '{FOLDER}'"
    return listar(q, drive_id=drive_id)


def obtener(file_id, campos=CAMPOS_ARCHIVO):
    return reintentar(lambda: drive().files().get(fileId=file_id, fields=campos, supportsAllDrives=True).execute())


def carpeta(nombre, padre_id, drive_id=None):
    """Devuelve el id de la subcarpeta 'nombre' dentro de padre_id, creándola si no existe."""
    nombre_q = nombre.replace("'", "\\'")
    q = f"'{padre_id}' in parents and name = '{nombre_q}' and mimeType = '{FOLDER}' and trashed = false"
    for f in listar(q, campos="id,name", drive_id=drive_id):
        return f["id"]
    meta = {"name": nombre, "mimeType": FOLDER, "parents": [padre_id]}
    return reintentar(lambda: drive().files().create(body=meta, fields="id", supportsAllDrives=True).execute())["id"]


def copiar(file_id, destino_id, nombre, app_props):
    body = {"name": nombre, "parents": [destino_id], "appProperties": app_props}
    return reintentar(lambda: drive().files().copy(fileId=file_id, body=body, fields="id,name",
                                                   supportsAllDrives=True).execute())


def actualizar(file_id, body=None, agregar_padre=None, quitar_padre=None):
    kw = dict(fileId=file_id, body=body or {}, fields="id,name,parents", supportsAllDrives=True)
    if agregar_padre:
        kw["addParents"] = agregar_padre
    if quitar_padre:
        kw["removeParents"] = quitar_padre
    return reintentar(lambda: drive().files().update(**kw).execute())


def url_contenido(file_id):
    return f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media&supportsAllDrives=true"


def descargar(file_id, max_bytes=None):
    headers = {"Authorization": f"Bearer {token()}"}
    if max_bytes:
        headers["Range"] = f"bytes=0-{max_bytes - 1}"
    r = reintentar(lambda: requests.get(url_contenido(file_id), headers=headers, timeout=120))
    r.raise_for_status()
    return r.content


def descargar_miniatura(archivo, lado):
    """Descarga la miniatura que Drive ya genera, en el tamaño pedido. Devuelve bytes o None."""
    link = archivo.get("thumbnailLink")
    if not link:
        return None
    if "=s" in link:
        link = link.rsplit("=s", 1)[0] + f"=s{lado}"
    for headers in ({"Authorization": f"Bearer {token()}"}, {}):
        try:
            r = requests.get(link, headers=headers, timeout=60)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"):
                return r.content
        except requests.RequestException:
            pass
    return None


# ---------- Sheets ----------

def crear_planilla(nombre, carpeta_id, pestanas):
    body = {"properties": {"title": nombre, "locale": "es_ES"},
            "sheets": [{"properties": {"title": p}} for p in pestanas]}
    sh = reintentar(lambda: sheets().spreadsheets().create(body=body, fields="spreadsheetId").execute())
    sid = sh["spreadsheetId"]
    # moverla a la carpeta del sistema dentro de la unidad compartida
    f = obtener(sid, "id,parents")
    actualizar(sid, agregar_padre=carpeta_id, quitar_padre=",".join(f.get("parents", [])))
    return sid


def leer(sid, rango):
    res = reintentar(lambda: sheets().spreadsheets().values().get(
        spreadsheetId=sid, range=rango, valueRenderOption="UNFORMATTED_VALUE").execute())
    return res.get("values", [])


def escribir(sid, rango, filas, formulas=False):
    reintentar(lambda: sheets().spreadsheets().values().update(
        spreadsheetId=sid, range=rango, body={"values": filas},
        valueInputOption="USER_ENTERED" if formulas else "RAW").execute())


def agregar(sid, rango, filas, formulas=True):
    if not filas:
        return
    reintentar(lambda: sheets().spreadsheets().values().append(
        spreadsheetId=sid, range=rango, body={"values": filas}, insertDataOption="INSERT_ROWS",
        valueInputOption="USER_ENTERED" if formulas else "RAW").execute())


def batch_update(sid, requests_):
    if requests_:
        reintentar(lambda: sheets().spreadsheets().batchUpdate(spreadsheetId=sid, body={"requests": requests_}).execute())


def info_planilla(sid):
    return reintentar(lambda: sheets().spreadsheets().get(spreadsheetId=sid, fields="sheets.properties").execute())

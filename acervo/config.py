import os

# Unidad compartida "Marketing Ypoti"
DRIVE_ID = os.environ.get("ACERVO_DRIVE_ID", "0AH_1q2W1n6pjUk9PVA")
# Carpeta original de Megusta ("01_YPOTI// FOTOS Y VIDEOS"), solo lectura
ORIGEN_MEGUSTA_ID = os.environ.get("ACERVO_ORIGEN_ID", "1q0LWSa2J1G6MH7Jfv6h4LT0HTKV0jQ0Y")

CARPETA_ENTRADA = "00_ENTRADA"
CARPETA_ACERVO = "ACERVO"
CARPETA_DESCARTE = "DESCARTE"
CARPETA_SISTEMA = "_SISTEMA"
CARPETA_IMPORTACION = "_IMPORTACION_MEGUSTA"  # dentro de _SISTEMA
NOMBRE_PLANILLA = "Catálogo Acervo Ypoti"

PREFIJO_CODIGO = "YPT"

MODELO_IA = os.environ.get("ACERVO_MODELO", "claude-haiku-5-5")
LADO_MINIATURA = 640      # px del lado mayor de la imagen enviada a la IA (foto)
LADO_CUADRO_VIDEO = 400   # px del lado mayor de cada cuadro del mosaico de video
POSICIONES_VIDEO = [0.10, 0.35, 0.60, 0.85]

HAMMING_SIMILARES = 6     # distancia máxima de pHash para considerar "casi igual"
MARGEN_ESTANCIA_M = 1000  # margen alrededor del polígono para asignar estancia por GPS

TRABAJADORES = int(os.environ.get("ACERVO_TRABAJADORES", "6"))
LOTE = int(os.environ.get("ACERVO_LOTE", "60"))
# Presupuesto de tiempo por ejecución (GitHub corta a las 6 h)
PRESUPUESTO_SEG = int(os.environ.get("ACERVO_PRESUPUESTO_SEG", str(5 * 3600 + 20 * 60)))

MIME_MEDIA = ("image/", "video/")

# Tema y evento sugeridos por la carpeta de origen (Megusta). Coincidencia por fragmento en mayúsculas.
TEMA_POR_CARPETA = [
    ("CONFINAMIENTO", "confinamiento"),
    ("CUPOS LLENOS", "confinamiento"),
    ("VACA C/ TERNERA", "cría (vaca con ternero)"),
    ("CAMPO", "recría/pastoreo"),
    ("FRIGOR", "frigorífico/carcasa"),
    ("CARCASA", "frigorífico/carcasa"),
    ("TRANSPORTE", "transporte/embarque"),
    ("EMBARQUE", "transporte/embarque"),
    ("ALIMENTACI", "nutrición/trato (mixer, comederos)"),
    ("MATERIA SECA", "nutrición/trato (mixer, comederos)"),
    ("AGUA", "agua"),
    ("PILETAS", "agua"),
    ("MAÍZ", "maíz/agricultura"),
    ("MAIZ", "maíz/agricultura"),
    ("MOMBAZA", "maíz/agricultura"),
    ("PASTURA", "recría/pastoreo"),
    ("AGRICULTURA", "maíz/agricultura"),
    ("SILAJE", "silaje/cosecha"),
    ("COMPOST", "compost/economía circular"),
    ("ECONOMÍA CIRCULAR", "compost/economía circular"),
    ("MEDIOAMBIENTE", "medioambiente/fauna"),
    ("URUTAU", "medioambiente/fauna"),
    ("CAPACITACI", "capacitación"),
    ("ROKAKUA", "social/RSE"),
    ("SOCIAL", "social/RSE"),
    ("EQUIPO", "equipo trabajando"),
    ("FERIA", "feria/evento"),
    ("EVENTOS", "feria/evento"),
    ("VISITA", "visita/clientes"),
    ("CLIENTE", "visita/clientes"),
    ("LLUVIA", "paisaje institucional"),
    ("DRONE", "paisaje institucional"),
]

# Carpetas cuyo subnivel inmediato es un evento con nombre propio
CARPETAS_DE_EVENTOS = ("06_EVENTOS COBERTURAS", "08_VISITAS", "05_SOCIAL", "10_ALIADOS", "PARA ABC", "Videos",
                       "EQUIPO", "ROKAKUA'A")
CARPETAS_SIN_INFO = ("11_VARIADOS WHATSAPP", "07_GENÉRICO", "00_DESACTUALIZADAS", "Materiales", "Stills", "VIDEOS",
                     "Fotos", "Videos", "BM", "Drone", "2024", "2025", "2026")

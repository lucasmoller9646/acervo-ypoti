"""Vocabulario cerrado que la IA debe usar para clasificar el acervo de Ypoti.

Cada dimensión define: clave (columna en la planilla), descripción para la IA,
tipo (uno / varios / bool / int / texto) y, cuando corresponde, valores permitidos.
Cambiar un valor aquí cambia el esquema que recibe el modelo y la pestaña
"Vocabulario" de la planilla en la próxima ejecución.
"""

TEMAS = [
    "confinamiento",
    "recría/pastoreo",
    "cría (vaca con ternero)",
    "manejo en corral",
    "sanidad",
    "nutrición/trato (mixer, comederos)",
    "silaje/cosecha",
    "maíz/agricultura",
    "compost/economía circular",
    "agua",
    "maquinaria",
    "infraestructura",
    "transporte/embarque",
    "frigorífico/carcasa",
    "medioambiente/fauna",
    "equipo trabajando",
    "social/RSE",
    "capacitación",
    "feria/evento",
    "visita/clientes",
    "paisaje institucional",
]

CATEGORIAS_ANIMALES = [
    "sin animales",
    "terneros",
    "vacas",
    "vaca con cría",
    "novillos/toros en recría",
    "animal gordo listo para faena",
    "lote mixto",
]

DIMENSIONES = [
    {
        "clave": "tema_principal", "tipo": "uno", "valores": TEMAS,
        "desc": "El tema que mejor describe la imagen. Uno solo.",
    },
    {
        "clave": "temas_secundarios", "tipo": "varios", "valores": TEMAS, "max": 2,
        "desc": "Hasta dos temas adicionales claramente presentes. Lista vacía si no hay.",
    },
    {
        "clave": "animales_categoria", "tipo": "varios", "valores": CATEGORIAS_ANIMALES, "max": 3,
        "desc": (
            "Categorías de bovinos visibles. 'animal gordo listo para faena' = buena cobertura de grasa, "
            "costillas no visibles, contornos redondeados, típicamente en corrales de terminación. "
            "'novillos/toros en recría' = machos jóvenes o en desarrollo, todavía sin terminación. "
            "Si no hay bovinos, usar solo 'sin animales'."
        ),
    },
    {
        "clave": "raza", "tipo": "uno", "valores": ["cebú", "híbrido (cruza)", "indefinido"],
        "desc": (
            "Biotipo predominante del ganado. 'cebú' = giba prominente, orejas largas y caídas, papada, "
            "pelaje mayormente blanco o gris (Nelore, Brahman). 'híbrido (cruza)' = giba reducida o ausente, "
            "orejas más cortas, colores variados (negro, colorado, overo), como Brangus o Braford. "
            "'indefinido' si no hay animales o no se puede ver con seguridad (aérea alta, animales de espalda, lejos)."
        ),
    },
    {
        "clave": "cantidad_animales", "tipo": "uno", "valores": ["ninguno", "uno", "grupo pequeño", "lote/rebaño"],
        "desc": "Cuántos bovinos se ven. 'grupo pequeño' = 2 a 10.",
    },
    {
        "clave": "personas", "tipo": "uno", "valores": ["ninguna", "una", "grupo"],
        "desc": "Cuántas personas se ven.",
    },
    {
        "clave": "rostro_reconocible", "tipo": "bool",
        "desc": "true si hay al menos un rostro humano reconocible (de frente o perfil, nítido y cercano).",
    },
    {
        "clave": "plano", "tipo": "uno",
        "valores": ["aérea", "general/panorámica", "plano medio", "detalle", "retrato"],
        "desc": "Encuadre. 'aérea' = tomada desde dron o altura. 'retrato' = una persona o animal como protagonista cercano.",
    },
    {
        "clave": "escenario", "tipo": "uno",
        "valores": ["corral", "comederos/pista", "pastura", "monte/naturaleza", "galpón/fábrica",
                    "interior/oficina", "ruta/camión", "stand/feria", "cultivo/chacra", "otro"],
        "desc": "Dónde ocurre la escena.",
    },
    {
        "clave": "luz", "tipo": "uno",
        "valores": ["amanecer/atardecer", "día soleado", "nublado", "noche", "interior"],
        "desc": "Luz predominante. 'amanecer/atardecer' = luz dorada, sol bajo, sombras largas.",
    },
    {
        "clave": "logo_ypoti", "tipo": "bool",
        "desc": "true si se ve el logo o la marca YPOTI (bandera, gorra, camión, cartel, remera).",
    },
    {
        "clave": "marca_terceros", "tipo": "bool",
        "desc": "true si se ven marcas o logos de otras empresas de forma legible.",
    },
    {
        "clave": "tipo_material", "tipo": "uno", "valores": ["original", "pieza gráfica"],
        "desc": "'pieza gráfica' = ya tiene texto, logos superpuestos o diseño encima (un post ya editado). Si no, 'original'.",
    },
    {
        "clave": "espacio_para_texto", "tipo": "bool",
        "desc": "true si hay un área amplia y limpia (cielo, pasto uniforme, fondo liso) donde se podría poner un título.",
    },
    {
        "clave": "calidad_nota", "tipo": "int", "min": 1, "max": 5,
        "desc": (
            "Calidad técnica y estética: 5 = excelente (nítida, bien expuesta, composición fuerte, usable en campaña), "
            "4 = buena, 3 = aceptable, 2 = floja (algo movida, oscura o desprolija), 1 = descartable "
            "(muy desenfocada, muy oscura, accidental, pantalla negra)."
        ),
    },
    {
        "clave": "descripcion", "tipo": "texto",
        "desc": "Una frase en español (máximo 20 palabras) describiendo lo que se ve. Sin inventar lugares ni nombres.",
    },
    {
        "clave": "palabras_clave", "tipo": "lista_libre", "max": 5,
        "desc": "Hasta 5 objetos o elementos visibles en minúsculas y en español (ej.: mixer, tractor, caballo, bebedero, silo bolsa).",
    },
]


def calidad_desde_nota(nota):
    try:
        n = int(nota)
    except (TypeError, ValueError):
        return ""
    if n >= 5:
        return "destacada"
    if n >= 3:
        return "usable"
    if n == 2:
        return "floja"
    return "descartar"


def esquema_herramienta():
    """JSON schema de la herramienta 'clasificar' que la IA está obligada a usar."""
    props = {}
    for d in DIMENSIONES:
        t = d["tipo"]
        if t == "uno":
            p = {"type": "string", "enum": d["valores"]}
        elif t == "varios":
            p = {"type": "array", "items": {"type": "string", "enum": d["valores"]}, "maxItems": d.get("max", 3)}
        elif t == "bool":
            p = {"type": "boolean"}
        elif t == "int":
            p = {"type": "integer", "minimum": d["min"], "maximum": d["max"]}
        elif t == "lista_libre":
            p = {"type": "array", "items": {"type": "string"}, "maxItems": d.get("max", 5)}
        else:
            p = {"type": "string"}
        p["description"] = d["desc"]
        props[d["clave"]] = p
    return {
        "name": "clasificar",
        "description": "Registra la clasificación de la imagen del acervo de Ypoti.",
        "input_schema": {
            "type": "object",
            "properties": props,
            "required": [d["clave"] for d in DIMENSIONES],
        },
    }


def validar(resultado):
    """Normaliza la respuesta: descarta valores fuera del vocabulario en vez de confiar ciegamente."""
    out = {}
    for d in DIMENSIONES:
        k, t = d["clave"], d["tipo"]
        v = resultado.get(k)
        if t == "uno":
            out[k] = v if v in d["valores"] else ""
        elif t == "varios":
            vals = [x for x in (v or []) if x in d["valores"]]
            out[k] = vals[: d.get("max", 3)]
        elif t == "bool":
            out[k] = bool(v) if isinstance(v, bool) else None
        elif t == "int":
            try:
                n = int(v)
                out[k] = n if d["min"] <= n <= d["max"] else None
            except (TypeError, ValueError):
                out[k] = None
        elif t == "lista_libre":
            out[k] = [str(x).strip().lower() for x in (v or []) if str(x).strip()][: d.get("max", 5)]
        else:
            out[k] = str(v or "").strip()
    # coherencia mínima entre dimensiones
    if out.get("animales_categoria") and "sin animales" in out["animales_categoria"] and len(out["animales_categoria"]) > 1:
        out["animales_categoria"] = [x for x in out["animales_categoria"] if x != "sin animales"]
    if out.get("animales_categoria") == ["sin animales"]:
        out["raza"] = "indefinido"
        out["cantidad_animales"] = "ninguno"
    if out.get("tema_principal") and out["tema_principal"] in out.get("temas_secundarios", []):
        out["temas_secundarios"] = [x for x in out["temas_secundarios"] if x != out["tema_principal"]]
    return out

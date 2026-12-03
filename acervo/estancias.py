"""Asigna la estancia a partir del GPS de la foto/video usando los polígonos del repositorio NDVI."""
import json
import math
import os

from shapely.geometry import shape, Point
from shapely.ops import unary_union

from . import config

_RUTA = os.path.join(os.path.dirname(__file__), "..", "config", "fazendas.geojson")
_poligonos = None


def _cargar():
    global _poligonos
    if _poligonos is None:
        d = json.load(open(_RUTA, encoding="utf-8"))
        por_nombre = {}
        for ft in d["features"]:
            por_nombre.setdefault(ft["properties"]["estancia"], []).append(shape(ft["geometry"]).buffer(0))
        _poligonos = {n: unary_union(g) for n, g in por_nombre.items()}
    return _poligonos


def estancia(lat, lon):
    """Nombre de la estancia que contiene el punto (con margen), o '' si ninguna."""
    if lat is None or lon is None:
        return ""
    p = Point(lon, lat)
    # grados de margen aproximados a esta latitud
    margen = config.MARGEN_ESTANCIA_M / (111_320 * math.cos(math.radians(lat)))
    mejor, dist = "", float("inf")
    for nombre, geom in _cargar().items():
        if geom.contains(p):
            return nombre
        d = geom.distance(p)
        if d < margen and d < dist:
            mejor, dist = nombre, d
    return mejor

"""Detección de codificación y separador de archivos de texto."""

from __future__ import annotations

import csv
from collections import Counter

from agora import config


def decodificar(datos: bytes) -> tuple[str, str]:
    """Prueba UTF-8 con BOM, UTF-8 y cp1252. Devuelve (texto, codificación)."""
    for codificacion in config.CODIFICACIONES:
        try:
            return datos.decode(codificacion), codificacion
        except UnicodeDecodeError:
            continue
    # cp1252 tiene huecos; latin-1 decodifica cualquier byte.
    return datos.decode("latin-1"), "latin-1"


def detectar_separador(texto: str) -> str:
    """Gana el separador que da el mismo número de columnas (≥ 2) en más líneas.

    Empate: punto y coma, porque la coma puede ser decimal.
    """
    lineas = [ln for ln in texto.splitlines() if ln.strip()][: config.LINEAS_DETECCION_SEPARADOR]
    if not lineas:
        return ","
    puntajes: dict[str, int] = {}
    for sep in config.SEPARADORES_CANDIDATOS:
        anchos = [len(fila) for fila in csv.reader(lineas, delimiter=sep)]
        if not anchos:
            puntajes[sep] = 0
            continue
        moda, veces = Counter(anchos).most_common(1)[0]
        puntajes[sep] = veces if moda >= 2 else 0
    mejor = max(puntajes.values())
    if mejor == 0:
        return ","
    empatados = [s for s, p in puntajes.items() if p == mejor]
    for preferido in (";", ",", "\t", "|"):
        if preferido in empatados:
            return preferido
    return empatados[0]

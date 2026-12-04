"""Marcadores de vacío y utilidades de texto compartidas."""

from __future__ import annotations

import pandas as pd

from agora import config
from agora.ingesta.encabezados import sin_tildes


def clave_texto(valor: str) -> str:
    """Forma comparable de un texto: minúsculas, sin tildes, espacios colapsados."""
    return " ".join(sin_tildes(str(valor)).lower().split())


def es_marcador_vacio(valor) -> bool:
    if valor is None:
        return True
    if isinstance(valor, float) and pd.isna(valor):
        return True
    return clave_texto(valor) in config.MARCADORES_VACIO


def normalizar_vacios(serie: pd.Series) -> tuple[pd.Series, int]:
    """Convierte marcadores de vacío en None (no los celdas ya vacías).

    Devuelve la serie y cuántos marcadores explícitos (`N/A`, `sin dato`...) había,
    porque un "no aplica" no es lo mismo que una celda olvidada.
    """
    marcadores = 0
    salida = []
    for valor in serie.tolist():
        if valor is None or (isinstance(valor, float) and pd.isna(valor)):
            salida.append(None)
            continue
        texto = " ".join(str(valor).split())
        if clave_texto(texto) in config.MARCADORES_VACIO:
            if texto:
                marcadores += 1
            salida.append(None)
        else:
            salida.append(texto)
    return pd.Series(salida, index=serie.index, dtype=object), marcadores


def tiene_pista(clave: str, grupo: str) -> bool:
    """¿El nombre normalizado contiene una pista del grupo?

    Las pistas cortas se comparan por palabra completa ("id" no coincide con
    "humedad"); las largas también por prefijo ("venta" coincide con "ventas").
    """
    tokens = clave.split("_")
    for pista in config.PISTAS[grupo]:
        if pista == "n_":
            if clave.startswith("n_"):
                return True
        elif "_" in pista:
            if pista in clave:
                return True
        elif pista in tokens or len(pista) >= 5 and any(t.startswith(pista) for t in tokens):
            return True
    return False

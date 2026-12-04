"""Marca de dato personal y enmascarado (Ley 1581 de 2012).

Una columna marcada nunca llega a un agente ni aparece en un gráfico.
Dentro de textos libres se enmascaran correos, teléfonos y números largos.
"""

from __future__ import annotations

import re

import pandas as pd

from agora import config
from agora.perfilado.vacios import tiene_pista

CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
CELULAR = re.compile(r"(?<!\d)(?:\+?57[\s-]?)?3\d{2}[\s-]?\d{3}[\s-]?\d{4}(?!\d)")
NUMERO_LARGO = re.compile(r"(?<!\d)\d{6,11}(?!\d)")
IP = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
NUMERO_PUNTEADO = re.compile(r"(?<!\d)\d{1,3}(?:\.\d{3}){2,3}(?!\d)")  # 1.023.456.789
FIJO = re.compile(r"(?<!\d)\d{7}(?!\d)")
DIRECCION = re.compile(r"(?i)\b(calle|carrera|cra|cr|cl|kr|avenida|av|diagonal|transversal)\b\.?\s*\d|#\s*\d")

MARCAS = {
    "nombre": "[NOMBRE]", "correo": "[CORREO]", "telefono": "[TELEFONO]",
    "documento": "[DOCUMENTO]", "direccion": "[DIRECCION]",
}


def enmascarar_texto(texto: str | None) -> str | None:
    """Reemplaza correos, celulares y números de 6 a 11 dígitos dentro de un texto."""
    if texto is None:
        return None
    texto = CORREO.sub("[CORREO]", texto)
    texto = CELULAR.sub("[TELEFONO]", texto)
    texto = IP.sub("[IP]", texto)
    texto = NUMERO_PUNTEADO.sub("[NUMERO]", texto)
    texto = NUMERO_LARGO.sub("[NUMERO]", texto)
    return texto


def _proporcion(valores: list[str], patron: re.Pattern, completo: bool = True) -> float:
    if not valores:
        return 0.0
    if completo:
        aciertos = sum(1 for v in valores if patron.fullmatch(v.strip()))
    else:
        aciertos = sum(1 for v in valores if patron.search(v))
    return aciertos / len(valores)


def detectar(clave: str, serie: pd.Series, alta_cardinalidad: bool) -> str | None:
    """Devuelve el tipo de dato personal de la columna o None."""
    valores = [v for v in serie.tolist() if v is not None][:2000]
    if not valores:
        return None
    umbral = config.UMBRAL_PERSONAL
    if _proporcion(valores, CORREO) >= umbral:
        return "correo"
    if _proporcion(valores, CELULAR) >= umbral:
        return "telefono"
    if tiene_pista(clave, "telefono") and _proporcion(valores, FIJO) >= umbral:
        return "telefono"
    if tiene_pista(clave, "documento"):
        return "documento"
    if tiene_pista(clave, "direccion") or _proporcion(valores, DIRECCION, completo=False) >= umbral:
        return "direccion"
    if tiene_pista(clave, "nombre") and alta_cardinalidad:
        return "nombre"
    return None


def marca(tipo_personal: str) -> str:
    return MARCAS[tipo_personal]

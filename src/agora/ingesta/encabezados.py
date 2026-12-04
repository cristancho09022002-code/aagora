"""Detección de la fila de encabezado y normalización de nombres."""

from __future__ import annotations

import re
import unicodedata

from agora import config


def sin_tildes(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in texto if not unicodedata.combining(c))


def es_numero_suelto(valor: str) -> bool:
    limpio = re.sub(r"[\s$%.,()\-+]", "", valor)
    return limpio.isdigit()


def _es_anio(valor: str) -> bool:
    limpio = valor.strip().removesuffix(".0")
    return limpio.isdigit() and len(limpio) == 4 and 1900 <= int(limpio) <= 2100


def _parece_titulo(valor: str) -> bool:
    """Texto, o un año usado como título de columna (2023, 2024…)."""
    return not es_numero_suelto(valor) or _es_anio(valor)


def detectar_fila_encabezado(filas: list[list[str | None]], ancho: int) -> int | None:
    """Devuelve el índice de la fila de encabezado o None si no hay.

    Regla: la primera de las primeras 15 filas con ≥ 60 % de celdas llenas y,
    entre esas celdas, ≥ 80 % de títulos (texto o años) sin repetir. Si ninguna
    cumple, se acepta una fila con al menos la mitad en texto cuando debajo de
    sus títulos de texto vienen números (contraste título/dato).
    """
    if ancho == 0:
        return None
    candidatas = filas[: config.FILAS_BUSQUEDA_ENCABEZADO]
    for indice, fila in enumerate(candidatas):
        llenas = [str(v).strip() for v in fila if v is not None and str(v).strip()]
        if len(llenas) / ancho < config.ENCABEZADO_MIN_LLENAS:
            continue
        titulos = [v for v in llenas if _parece_titulo(v)]
        if len(titulos) / len(llenas) >= config.ENCABEZADO_MIN_TEXTO and len(set(llenas)) == len(llenas):
            return indice
    for indice, fila in enumerate(candidatas):
        llenas = [(j, str(v).strip()) for j, v in enumerate(fila) if v is not None and str(v).strip()]
        if len(llenas) / ancho < config.ENCABEZADO_MIN_LLENAS or len({v for _, v in llenas}) != len(llenas):
            continue
        textos = [(j, v) for j, v in llenas if not es_numero_suelto(v)]
        if len(textos) / len(llenas) < 0.5:
            continue
        debajo = filas[indice + 1: indice + 6]
        numericas = [j for j, v in llenas if es_numero_suelto(v)]
        contraste = all(
            sum(1 for f in debajo if j < len(f) and f[j] is not None and es_numero_suelto(str(f[j]))) >= 3
            for j in numericas) if numericas else False
        if contraste and debajo:
            return indice
    return None


def normalizar_nombre(nombre: str) -> str:
    texto = sin_tildes(str(nombre)).lower().strip()
    texto = re.sub(r"[^a-z0-9]+", "_", texto)
    return texto.strip("_")


def normalizar_encabezados(nombres: list[str | None]) -> tuple[list[str], list[str]]:
    """Devuelve (claves normalizadas únicas, nombres originales para mostrar)."""
    claves: list[str] = []
    originales: list[str] = []
    usados: dict[str, int] = {}
    for posicion, nombre in enumerate(nombres, start=1):
        original = "" if nombre is None else str(nombre).strip()
        sin_nombre = (not original) or re.fullmatch(r"unnamed:?\s*\d*", original.lower())
        clave = f"columna_{posicion}" if sin_nombre else normalizar_nombre(original)
        if not clave:
            clave = f"columna_{posicion}"
        base = clave
        while clave in usados:
            usados[base] = usados.get(base, 1) + 1
            clave = f"{base}_{usados[base]}"
        usados.setdefault(clave, 1)
        claves.append(clave)
        originales.append(original if not sin_nombre else f"Columna {posicion} (sin nombre)")
    return claves, originales

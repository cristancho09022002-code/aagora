"""Semántica de las medidas: aditiva (se suma) o no aditiva (se promedia)."""

from __future__ import annotations

from agora.contratos import TipoColumna
from agora.perfilado.vacios import tiene_pista


def decidir_aditiva(clave: str, tipo: TipoColumna) -> bool | None:
    if tipo in {TipoColumna.PORCENTAJE, TipoColumna.ORDINAL}:
        return False
    if tipo not in {TipoColumna.MONETARIO, TipoColumna.NUM_DISCRETO, TipoColumna.NUM_CONTINUO}:
        return None
    if tiene_pista(clave, "no_aditiva"):
        return False
    if tipo == TipoColumna.MONETARIO:
        return True
    if tiene_pista(clave, "aditiva"):
        return True
    return None

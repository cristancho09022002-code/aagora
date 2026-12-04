"""Conversión de textos a números con convención decidida por columna.

`1.250.000`, `$ 2.000`, `1.500,50`, `(1.200)` y `12.5` se interpretan bien
porque la convención de miles y decimales se decide para toda la columna,
no valor por valor.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import pandas as pd

PUNTO_DECIMAL = "punto_decimal"
COMA_DECIMAL = "coma_decimal"
PUNTO_MILES_SUPUESTO = "punto_miles_supuesto"

_MONEDA = re.compile(r"(?i)(cop|usd|eur|us\$|col\$|\$|€|pesos?)")
_NUMERO = re.compile(r"^-?\d+(\.\d+)?$")
_CIENTIFICO = re.compile(r"^-?\d+(\.\d+)?e[-+]?\d+$", re.IGNORECASE)


@dataclass
class InfoNumerica:
    valores: pd.Series  # float con NaN donde no se pudo convertir
    convertibles: int = 0
    no_vacios: int = 0
    convencion: str = PUNTO_MILES_SUPUESTO
    pct_moneda: float = 0.0
    pct_signo_porcentaje: float = 0.0
    fallidos: list[str] = field(default_factory=list)

    @property
    def proporcion(self) -> float:
        return self.convertibles / self.no_vacios if self.no_vacios else 0.0


def _preparar(valor: str) -> tuple[str, bool, bool, bool]:
    """Quita símbolos. Devuelve (texto, negativo, tenía moneda, tenía %)."""
    texto = valor.strip()
    moneda = bool(_MONEDA.search(texto))
    porcentaje = "%" in texto
    texto = _MONEDA.sub("", texto).replace("%", "")
    texto = texto.replace(" ", "").replace(" ", "").replace("'", "")
    negativo = False
    if texto.startswith("(") and texto.endswith(")"):
        negativo, texto = True, texto[1:-1]
    if texto.endswith("-") and len(texto) > 1:
        negativo, texto = True, texto[:-1]
    if texto.startswith("-"):
        negativo, texto = not negativo, texto[1:]
    texto = texto.removeprefix("+")
    return texto, negativo, moneda, porcentaje


def decidir_convencion(textos: list[str]) -> str:
    """Regla del diseño, en orden:

    1. Un punto seguido de 1, 2 o 4+ dígitos al final, o dos o más comas
       en un valor → el punto es decimal.
    2. Una coma seguida de 1, 2 o 4+ dígitos al final, o dos o más puntos
       en un valor → la coma es decimal.
    3. Sin evidencia → punto de miles (convención colombiana), como supuesto.
    """
    punto = any(re.search(r"\.(\d{1,2}|\d{4,})$", t) or t.count(",") >= 2 for t in textos)
    if punto:
        return PUNTO_DECIMAL
    coma = any(re.search(r",(\d{1,2}|\d{4,})$", t) or t.count(".") >= 2 for t in textos)
    if coma:
        return COMA_DECIMAL
    return PUNTO_MILES_SUPUESTO


def _a_float(texto: str, convencion: str) -> float | None:
    if not texto or not any(c.isdigit() for c in texto):
        return None
    if _CIENTIFICO.match(texto):
        return float(texto)
    if convencion == PUNTO_DECIMAL:
        candidato = texto.replace(",", "")
    else:
        candidato = texto.replace(".", "").replace(",", ".")
    if not _NUMERO.match(candidato):
        return None
    numero = float(candidato)
    return numero if math.isfinite(numero) else None


def convertir(serie: pd.Series, convencion: str | None = None) -> InfoNumerica:
    """Convierte una serie de textos (None = vacío) a float."""
    no_vacios = [v for v in serie.tolist() if v is not None]
    preparados = {v: _preparar(v) for v in set(no_vacios)}
    if convencion is None:
        convencion = decidir_convencion([p[0] for p in preparados.values()])
    convertidos: dict[str, float | None] = {}
    for original, (texto, negativo, _, _) in preparados.items():
        numero = _a_float(texto, convencion)
        convertidos[original] = (-numero if negativo else numero) if numero is not None else None
    valores = serie.map(lambda v: convertidos.get(v) if v is not None else None).astype(float)
    convertibles = int(valores.notna().sum())
    fallidos = sorted({v for v in no_vacios if convertidos.get(v) is None})[:5]
    n = len(no_vacios)
    con_moneda = sum(1 for v in no_vacios if preparados[v][2])
    con_pct = sum(1 for v in no_vacios if preparados[v][3])
    return InfoNumerica(
        valores=valores,
        convertibles=convertibles,
        no_vacios=n,
        convencion=convencion,
        pct_moneda=con_moneda / n if n else 0.0,
        pct_signo_porcentaje=con_pct / n if n else 0.0,
        fallidos=fallidos,
    )

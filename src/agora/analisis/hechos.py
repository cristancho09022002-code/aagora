"""Hechos: afirmaciones calculadas y comprobables que los agentes citan.

Ninguna cifra del informe final existe fuera de esta lista.
"""

from __future__ import annotations

import math

from agora.contratos import Hecho


def formato_numero(valor: float, decimales: int | None = None) -> str:
    """Formato colombiano: punto de miles y coma decimal (1.250.000,5)."""
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if valor is None or (isinstance(valor, float) and not math.isfinite(valor)):
        return "sin dato"
    if decimales is None:
        absoluto = abs(valor)
        if float(valor).is_integer() or absoluto >= 100:
            decimales = 0
        elif absoluto >= 1:
            decimales = 1
        elif absoluto == 0:
            decimales = 0
        else:
            decimales = min(8, max(3, -math.floor(math.log10(absoluto)) + 1))
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def formato_valor(valor, unidad: str) -> str:
    if isinstance(valor, str):
        return valor
    if unidad == "moneda":
        return "$" + formato_numero(round(valor) if abs(valor) >= 100 else valor)
    if unidad == "%":
        return formato_numero(valor, 1) + " %"
    texto = formato_numero(valor)
    return f"{texto} {unidad}".strip() if unidad and unidad not in {"valor", "puntos"} else texto


class Libreta:
    """Acumula hechos con identificadores consecutivos H-001, H-002…"""

    def __init__(self) -> None:
        self.hechos: list[Hecho] = []

    def agregar(self, categoria: str, columnas: list[str], valor, unidad: str, n: int,
                frase: str, relevancia: float, advertencias: list[str] | None = None,
                detalle: str = "") -> Hecho:
        if isinstance(valor, float) and not math.isfinite(valor):
            valor = "sin dato"
        if isinstance(valor, float) and valor.is_integer() and abs(valor) < 1e15:
            valor = int(valor)
        elif isinstance(valor, float):
            valor = round(valor, 6)
        hecho = Hecho(
            id=f"H-{len(self.hechos) + 1:03d}", categoria=categoria, columnas=columnas,
            valor=valor, unidad=unidad, n=int(n), frase=frase,
            relevancia=round(max(0.0, min(1.0, relevancia)), 3),
            advertencias=advertencias or [], detalle=detalle,
        )
        self.hechos.append(hecho)
        return hecho


def ordenar_por_relevancia(hechos: list[Hecho]) -> list[Hecho]:
    return sorted(hechos, key=lambda h: (-h.relevancia, h.id))

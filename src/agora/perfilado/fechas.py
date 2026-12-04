"""Detección y conversión de fechas.

Orden día/mes: si algún valor tiene el primer número > 12 → día primero;
si alguno tiene el segundo > 12 → mes primero; si aparecen ambos casos,
los formatos están mezclados; si ninguno pasa de 12 → día primero por
defecto (Colombia), marcado como ambiguo.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

import pandas as pd

from agora import config
from agora.ingesta.encabezados import sin_tildes

DIA_PRIMERO, MES_PRIMERO, MEZCLADO = "dia_primero", "mes_primero", "mezclado"

MESES = {
    "enero": 1, "ene": 1, "january": 1, "jan": 1,
    "febrero": 2, "feb": 2, "february": 2,
    "marzo": 3, "mar": 3, "march": 3,
    "abril": 4, "abr": 4, "april": 4, "apr": 4,
    "mayo": 5, "may": 5,
    "junio": 6, "jun": 6, "june": 6,
    "julio": 7, "jul": 7, "july": 7,
    "agosto": 8, "ago": 8, "august": 8, "aug": 8,
    "septiembre": 9, "setiembre": 9, "sep": 9, "sept": 9, "set": 9, "september": 9,
    "octubre": 10, "oct": 10, "october": 10,
    "noviembre": 11, "nov": 11, "november": 11,
    "diciembre": 12, "dic": 12, "december": 12, "dec": 12,
}

_HORA = r"(?:[ t](\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*([ap]\.?\s?m\.?)?)?"
_ISO = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})" + _HORA + r"\s*(?:z|[+-]\d{2}:?\d{2})?$")
_NUM = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})" + _HORA + r"$")
_TXT_DMY = re.compile(r"^(\d{1,2})\s*(?:de\s+)?([a-z]+)\.?\s*(?:de\s+|del\s+|[-/ ])?\s*(\d{4})$")
_TXT_MDY = re.compile(r"^([a-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})$")
_TXT_MY = re.compile(r"^([a-z]+)\.?\s*(?:de\s+|del\s+|[-/ ])\s*(\d{4})$")
_ENTERO = re.compile(r"^\d+(?:\.0+)?$")
_ANIO_MES = re.compile(r"^(\d{4})[-/.](\d{1,2})$")
_MES_ANIO = re.compile(r"^(\d{1,2})[-/.](\d{4})$")


@dataclass
class InfoFechas:
    valores: pd.Series  # datetime64 con NaT donde no se pudo interpretar
    convertibles: int = 0
    no_vacios: int = 0
    orden: str = DIA_PRIMERO
    ambiguo: bool = False
    pct_con_hora: float = 0.0
    fuera_de_rango: int = 0
    origen: str = "texto"  # texto | serial_excel | unix | anio
    fallidos: list[str] = field(default_factory=list)

    @property
    def proporcion(self) -> float:
        return self.convertibles / self.no_vacios if self.no_vacios else 0.0


def _anio(texto: str) -> int:
    anio = int(texto)
    if len(texto) == 2:
        anio += 2000 if anio <= 69 else 1900
    return anio


def _hora(partes: tuple) -> tuple[int, int, int, bool]:
    hora, minuto, segundo, ampm = partes
    if hora is None:
        return 0, 0, 0, False
    h, m, s = int(hora), int(minuto), int(segundo or 0)
    if ampm:
        marca = ampm.replace(".", "").replace(" ", "")
        if marca == "pm" and h < 12:
            h += 12
        if marca == "am" and h == 12:
            h = 0
    return h, m, s, True


def decidir_orden(textos: list[str]) -> tuple[str, bool]:
    primero_mayor = segundo_mayor = False
    for texto in textos:
        coincide = _NUM.match(texto)
        if not coincide:
            continue
        a, b = int(coincide.group(1)), int(coincide.group(2))
        primero_mayor |= a > 12
        segundo_mayor |= b > 12
    if primero_mayor and segundo_mayor:
        return MEZCLADO, False
    if primero_mayor:
        return DIA_PRIMERO, False
    if segundo_mayor:
        return MES_PRIMERO, False
    hay_numericas = any(_NUM.match(t) for t in textos)
    return DIA_PRIMERO, hay_numericas


def _interpretar(texto: str, orden: str) -> tuple[dt.datetime | None, bool]:
    """Devuelve (fecha, tenía hora)."""
    t = sin_tildes(texto).lower().strip()
    try:
        if m := _ISO.match(t):
            h, mi, s, con_hora = _hora(m.groups()[3:7])
            return dt.datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), h, mi, s), con_hora
        if m := _NUM.match(t):
            a, b, anio = int(m.group(1)), int(m.group(2)), _anio(m.group(3))
            if orden == MES_PRIMERO or (orden == MEZCLADO and b > 12):
                mes, dia = a, b
            else:
                dia, mes = a, b
            h, mi, s, con_hora = _hora(m.groups()[3:7])
            return dt.datetime(anio, mes, dia, h, mi, s), con_hora
        if m := _ANIO_MES.match(t):
            return dt.datetime(int(m.group(1)), int(m.group(2)), 1), False
        if m := _MES_ANIO.match(t):
            return dt.datetime(int(m.group(2)), int(m.group(1)), 1), False
        if m := _TXT_DMY.match(t):
            if m.group(2) in MESES:
                return dt.datetime(int(m.group(3)), MESES[m.group(2)], int(m.group(1))), False
        if m := _TXT_MDY.match(t):
            if m.group(1) in MESES:
                return dt.datetime(int(m.group(3)), MESES[m.group(1)], int(m.group(2))), False
        if m := _TXT_MY.match(t):
            if m.group(1) in MESES:
                return dt.datetime(int(m.group(2)), MESES[m.group(1)], 1), False
    except ValueError:  # 31 de febrero, mes 13...
        return None, False
    return None, False


def _en_rango(fecha: dt.datetime, hoy: dt.date) -> bool:
    return fecha.year >= config.ANIO_MIN and fecha.date() <= hoy.replace(year=hoy.year + 1)


def convertir(serie: pd.Series, orden: str | None = None, permitir_numeros: bool = False,
              es_anio: bool = False, hoy: dt.date | None = None) -> InfoFechas:
    """Interpreta una serie de textos como fechas.

    `permitir_numeros` habilita seriales de Excel y marcas Unix (solo con pista
    de nombre); `es_anio` trata enteros 1900–2100 como periodo anual.
    """
    hoy = hoy or dt.date.today()
    no_vacios = [v for v in serie.tolist() if v is not None]
    unicos = list(dict.fromkeys(no_vacios))
    info = InfoFechas(valores=pd.Series(pd.NaT, index=serie.index, dtype="datetime64[ns]"),
                      no_vacios=len(no_vacios))
    if not unicos:
        return info

    resultado: dict[str, dt.datetime | None] = {}
    con_hora: dict[str, bool] = {}
    todos_enteros = all(_ENTERO.match(v.strip()) for v in unicos)

    if todos_enteros and (permitir_numeros or es_anio):
        for v in unicos:
            n = int(float(v))
            fecha = None
            if es_anio and config.ANIO_MIN <= n <= config.ANIO_MAX:
                fecha, info.origen = dt.datetime(n, 1, 1), "anio"
            elif permitir_numeros and config.SERIAL_EXCEL_MIN <= n <= config.SERIAL_EXCEL_MAX:
                fecha, info.origen = dt.datetime(1899, 12, 30) + dt.timedelta(days=n), "serial_excel"
            elif permitir_numeros and len(v.strip()) == 8 and 19000101 <= n <= 21001231:
                try:  # AAAAMMDD, común en registros públicos (20240315)
                    fecha, info.origen = dt.datetime(n // 10000, n // 100 % 100, n % 100), "aaaammdd"
                except ValueError:
                    fecha = None
            elif permitir_numeros and 10**9 <= n < 10**10:
                fecha, info.origen = dt.datetime.fromtimestamp(n, dt.UTC).replace(tzinfo=None), "unix"
            resultado[v], con_hora[v] = fecha, info.origen == "unix"
    else:
        if orden is None:
            orden, info.ambiguo = decidir_orden(unicos)
        info.orden = orden
        for v in unicos:
            resultado[v], con_hora[v] = _interpretar(v, orden)

    fuera = {v for v, f in resultado.items() if f is not None and not _en_rango(f, hoy)}
    for v in fuera:
        resultado[v] = None
    info.fuera_de_rango = sum(1 for v in no_vacios if v in fuera)
    info.valores = pd.to_datetime(
        serie.map(lambda v: resultado.get(v) if v is not None else None), errors="coerce"
    )
    info.convertibles = int(info.valores.notna().sum())
    validos = [v for v in no_vacios if resultado.get(v) is not None]
    info.pct_con_hora = (sum(1 for v in validos if con_hora.get(v)) / len(validos)) if validos else 0.0
    info.fallidos = [v for v in unicos if resultado.get(v) is None and v not in fuera][:5]
    return info

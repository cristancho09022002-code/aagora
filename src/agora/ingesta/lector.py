"""Lectura de CSV, Excel y JSON a una tabla de textos, sin interpretar tipos.

Leer todo como texto evita que pandas adivine y pierda información
(por ejemplo, los ceros a la izquierda de un código 00123).
"""

from __future__ import annotations

import csv
import datetime
import io
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from agora import config
from agora.contratos import CambioRegistro
from agora.ingesta.encabezados import (
    detectar_fila_encabezado,
    normalizar_encabezados,
    sin_tildes,
)
from agora.ingesta.separador import decodificar, detectar_separador

EXTENSIONES = {".csv", ".txt", ".tsv", ".xlsx", ".xlsm", ".xls", ".json"}


class ErrorIngesta(ValueError):
    """Error con un mensaje pensado para mostrarse al usuario."""


@dataclass
class ResultadoIngesta:
    datos: pd.DataFrame  # columnas = claves normalizadas, celdas = str o None
    nombres_originales: dict[str, str]
    formato: str
    codificacion: str | None = None
    separador: str | None = None
    hoja: str | None = None
    hojas: list[str] = field(default_factory=list)
    filas_originales: int = 0
    muestreado: bool = False
    registro: list[CambioRegistro] = field(default_factory=list)


def _a_texto(valor) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, float):
        if pd.isna(valor):
            return None
        if valor.is_integer():
            return str(int(valor))
        return repr(valor)
    if isinstance(valor, datetime.datetime):
        if pd.isna(valor):
            return None
        if valor.hour == valor.minute == valor.second == 0:
            return valor.strftime("%Y-%m-%d")
        return valor.strftime("%Y-%m-%d %H:%M:%S")
    if hasattr(valor, "isoformat") and not isinstance(valor, str):
        return valor.isoformat()
    texto = str(valor)
    return texto


def _filas_csv(texto: str, separador: str, registro: list[CambioRegistro]) -> list[list[str]]:
    lector = csv.reader(io.StringIO(texto), delimiter=separador, quotechar='"')
    filas = [fila for fila in lector]
    anchos = Counter(len(f) for f in filas if any(c.strip() for c in f))
    if not anchos:
        return []
    ancho = max((a for a, _ in anchos.most_common(3)), key=lambda a: (anchos[a], a))
    buenas, malas = [], 0
    for fila in filas:
        if len(fila) > ancho:
            if any(c.strip() for c in fila[ancho:]):
                malas += 1
                continue
            fila = fila[:ancho]
        buenas.append(fila + [""] * (ancho - len(fila)))
    if malas:
        registro.append(CambioRegistro(
            etapa="ingesta", regla="filas_mal_formadas", filas=malas,
            ejemplos=[f"Se apartaron {malas} filas con más columnas que el resto"],
        ))
    return buenas


def _hojas_visibles(ruta: Path) -> list[str] | None:
    try:
        if ruta.suffix.lower() == ".xls":
            import xlrd

            libro = xlrd.open_workbook(str(ruta), on_demand=True)
            return [h.name for h in libro.sheets() if getattr(h, "visibility", 0) == 0]
        from openpyxl import load_workbook

        libro = load_workbook(ruta, read_only=True)
        visibles = [h.title for h in libro.worksheets if h.sheet_state == "visible"]
        libro.close()
        return visibles
    except Exception:  # noqa: BLE001 - si falla, se usan todas las hojas
        return None


def _leer_excel(ruta: Path, hoja: str | None) -> tuple[list[list], str, list[str]]:
    motor = "xlrd" if ruta.suffix.lower() == ".xls" else "openpyxl"
    try:
        libro = pd.read_excel(ruta, sheet_name=None, header=None, dtype=object, engine=motor)
    except Exception as error:
        raise ErrorIngesta(f"No se pudo abrir el archivo de Excel: {error}") from error
    visibles = _hojas_visibles(ruta)
    nombres = [n for n in libro if visibles is None or n in visibles] or list(libro)
    if hoja is None:
        hoja = max(nombres, key=lambda n: int(libro[n].notna().sum().sum()))
    elif hoja not in libro:
        raise ErrorIngesta(f"La hoja '{hoja}' no existe. Hojas: {', '.join(nombres)}")
    tabla = libro[hoja]
    filas = [[_a_texto(v) for v in fila] for fila in tabla.itertuples(index=False, name=None)]
    return filas, hoja, nombres


def _buscar_lista(objeto, profundidad: int = 0):
    if isinstance(objeto, list):
        if len(objeto) >= 1 and all(isinstance(e, dict) for e in objeto):
            return objeto
    if isinstance(objeto, dict) and profundidad < 4:
        for valor in objeto.values():
            if isinstance(valor, list) and len(valor) >= 2 and all(isinstance(e, dict) for e in valor):
                return valor
        for valor in objeto.values():
            encontrado = _buscar_lista(valor, profundidad + 1)
            if encontrado is not None:
                return encontrado
    return None


def _leer_json(texto: str) -> pd.DataFrame:
    try:
        contenido = json.loads(texto)
    except json.JSONDecodeError:
        # JSON por líneas (un objeto por línea)
        try:
            contenido = [json.loads(ln) for ln in texto.splitlines() if ln.strip()]
        except json.JSONDecodeError as error:
            raise ErrorIngesta(f"El JSON no es válido: {error}") from error
    registros = _buscar_lista(contenido)
    if registros is None:
        if isinstance(contenido, dict):
            registros = [contenido]
        else:
            raise ErrorIngesta("El JSON no contiene una lista de objetos para analizar.")
    planos = []
    for registro in registros:
        copia = {}
        for clave, valor in registro.items():
            if isinstance(valor, list):
                copia[f"n_{clave}"] = len(valor)
            else:
                copia[clave] = valor
        planos.append(copia)
    tabla = pd.json_normalize(planos, max_level=1)
    for columna in tabla.columns:
        if tabla[columna].map(lambda v: isinstance(v, (dict, list))).any():
            tabla[columna] = tabla[columna].map(
                lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
            )
    return tabla


def _quitar_fila_total(filas: list[list], registro: list[CambioRegistro]) -> list[list]:
    if len(filas) < 3:
        return filas
    ultima = filas[-1]
    for celda in ultima:
        if celda is None or not str(celda).strip():
            continue
        texto = sin_tildes(str(celda)).lower().strip()
        if re.sub(r"[^a-z ]", "", texto).strip() in config.PALABRAS_TOTAL or texto.startswith("total"):
            registro.append(CambioRegistro(
                etapa="ingesta", regla="fila_de_totales", filas=1,
                ejemplos=[" | ".join(str(c) for c in ultima if c is not None)[:120]],
            ))
            return filas[:-1]
        if not re.fullmatch(r"[\d\s$.,%()\-+]+", str(celda)):
            break
    return filas


def leer_archivo(ruta: str | Path, hoja: str | None = None,
                 nombre: str | None = None) -> ResultadoIngesta:
    """Lee un archivo aceptado y devuelve una tabla de textos con claves limpias."""
    ruta = Path(ruta)
    nombre = nombre or ruta.name
    if not ruta.exists():
        raise ErrorIngesta(f"No se encontró el archivo: {nombre}")
    extension = Path(nombre).suffix.lower() or ruta.suffix.lower()
    if extension not in EXTENSIONES:
        raise ErrorIngesta("Formato no compatible. Usa CSV, Excel (.xlsx, .xls) o JSON.")
    tamano_mb = ruta.stat().st_size / 1_048_576
    if tamano_mb > config.MAX_MB_ARCHIVO:
        raise ErrorIngesta(
            f"El archivo pesa {tamano_mb:.0f} MB; el límite es {config.MAX_MB_ARCHIVO} MB."
        )

    registro: list[CambioRegistro] = []
    resultado = ResultadoIngesta(datos=pd.DataFrame(), nombres_originales={}, formato=extension)

    if extension == ".json":
        texto, resultado.codificacion = decodificar(ruta.read_bytes())
        tabla = _leer_json(texto)
        encabezado = list(tabla.columns)
        filas = [[_a_texto(v) for v in fila] for fila in tabla.itertuples(index=False, name=None)]
    else:
        if extension in {".xlsx", ".xlsm", ".xls"}:
            filas, resultado.hoja, resultado.hojas = _leer_excel(ruta, hoja)
        else:
            texto, resultado.codificacion = decodificar(ruta.read_bytes())
            resultado.separador = "\t" if extension == ".tsv" else detectar_separador(texto)
            filas = _filas_csv(texto, resultado.separador, registro)
        filas = [f for f in filas]
        ancho = max((len(f) for f in filas), default=0)
        filas = [list(f) + [None] * (ancho - len(f)) for f in filas]
        indice = detectar_fila_encabezado(filas, ancho)
        if indice is None:
            encabezado = [None] * ancho
            registro.append(CambioRegistro(
                etapa="ingesta", regla="sin_encabezado",
                ejemplos=["No se encontró una fila de encabezado; se nombraron las columnas"],
            ))
        else:
            if indice > 0:
                descartadas = [" ".join(str(c) for c in f if c) for f in filas[:indice]]
                registro.append(CambioRegistro(
                    etapa="ingesta", regla="filas_de_titulo", filas=indice,
                    ejemplos=[d[:100] for d in descartadas if d][:3],
                ))
            encabezado = filas[indice]
            filas = filas[indice + 1:]
        filas = _quitar_fila_total(filas, registro)

    if not filas:
        raise ErrorIngesta("El archivo no tiene filas de datos para analizar.")

    claves, originales = normalizar_encabezados(encabezado)
    datos = pd.DataFrame(filas, columns=claves, dtype=object)
    datos = datos.map(lambda v: None if v is None else str(v))
    resultado.filas_originales = len(datos)

    if len(datos) > config.MAX_FILAS:
        datos = datos.sample(n=config.FILAS_MUESTRA_GRANDE, random_state=config.SEMILLA)
        datos = datos.sort_index().reset_index(drop=True)
        resultado.muestreado = True
        registro.append(CambioRegistro(
            etapa="ingesta", regla="muestreo", filas=config.FILAS_MUESTRA_GRANDE,
            ejemplos=[f"Se analizó una muestra aleatoria de {config.FILAS_MUESTRA_GRANDE:,} "
                      f"de {resultado.filas_originales:,} filas".replace(",", ".")],
        ))

    renombradas = [(o, c) for o, c in zip(originales, claves) if o != c]
    if renombradas:
        registro.append(CambioRegistro(
            etapa="ingesta", regla="encabezados_normalizados", filas=0,
            ejemplos=[f"{o} → {c}" for o, c in renombradas[:3]],
        ))

    resultado.datos = datos
    resultado.nombres_originales = dict(zip(claves, originales))
    resultado.registro = registro
    return resultado

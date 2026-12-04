"""Hechos de calidad, descriptivos por columna y de concentración."""

from __future__ import annotations

import numpy as np
import pandas as pd

from agora import config
from agora.analisis.hechos import Libreta, formato_valor
from agora.contratos import PerfilColumna, TipoColumna
from agora.ingesta.lector import ResultadoIngesta
from agora.limpieza.reglas import ResultadoLimpieza

T = TipoColumna


def unidad_de(perfil: PerfilColumna) -> str:
    if perfil.tipo == T.MONETARIO:
        return "moneda"
    if perfil.tipo == T.PORCENTAJE:
        return "%"
    return "valor"


def analizable(perfil: PerfilColumna) -> bool:
    return perfil.personal is None and perfil.tipo not in {T.VACIA, T.CONSTANTE, T.MIXTA}


def wilson(exitos: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = exitos / n
    centro = (p + z * z / (2 * n)) / (1 + z * z / n)
    margen = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centro - margen), min(1.0, centro + margen)


def hechos_calidad(libreta: Libreta, ingesta: ResultadoIngesta, perfiles: list[PerfilColumna],
                   limpieza: ResultadoLimpieza) -> None:
    filas = len(limpieza.datos)
    utiles = [p for p in perfiles if p.tipo not in {T.VACIA, T.CONSTANTE}]
    libreta.agregar("calidad", [], filas, "registros", filas,
                    f"El archivo tiene {formato_valor(filas, 'registros')} analizables "
                    f"y {len(utiles)} columnas útiles de {len(perfiles)}.", 0.75,
                    ["Se analizó una muestra del archivo"] if ingesta.muestreado else [])
    libreta.agregar("calidad", [], limpieza.calidad_archivo, "puntos", filas,
                    f"La calidad de los datos es de {formato_valor(limpieza.calidad_archivo, 'puntos')} "
                    "sobre 100 (qué tan completos y bien escritos están).", 0.6)
    for perfil in perfiles:
        if perfil.tipo == T.VACIA:
            libreta.agregar("calidad", [perfil.clave], 100.0, "%", 0,
                            f"La columna «{perfil.nombre_original}» está vacía y se excluyó.", 0.45)
        elif perfil.tipo == T.CONSTANTE:
            libreta.agregar("calidad", [perfil.clave], perfil.ejemplos[0] if perfil.ejemplos else "",
                            "", filas, f"La columna «{perfil.nombre_original}» tiene el mismo valor "
                            "en todas las filas y se excluyó.", 0.35)
        elif perfil.pct_vacios >= 5:
            libreta.agregar("calidad", [perfil.clave], perfil.pct_vacios, "%", filas,
                            f"La columna «{perfil.nombre_original}» tiene "
                            f"{formato_valor(perfil.pct_vacios, '%')} de valores vacíos.",
                            0.4 + perfil.pct_vacios / 200)
        if perfil.tipo == T.MIXTA:
            libreta.agregar("calidad", [perfil.clave], perfil.pct_convertible, "%", filas,
                            f"La columna «{perfil.nombre_original}» mezcla números "
                            f"({formato_valor(perfil.pct_convertible, '%')}) y texto; no se analizó.",
                            0.55)
    for clave, cantidad in limpieza.no_convertibles.items():
        libreta.agregar("calidad", [clave], cantidad, "registros", filas,
                        f"{formato_valor(cantidad, 'registros')} de «{_nombre(perfiles, clave)}» "
                        "no se pudieron convertir y quedaron como vacíos.", 0.5)
    if limpieza.duplicados_exactos:
        accion = "se eliminaron" if limpieza.duplicados_eliminados else "se conservaron"
        libreta.agregar("calidad", [], limpieza.duplicados_exactos, "registros", filas,
                        f"Hay {formato_valor(limpieza.duplicados_exactos, 'registros')} duplicados "
                        f"exactos; {accion}.", 0.55)
    for clave, cantidad in limpieza.ids_repetidos.items():
        libreta.agregar("calidad", [clave], cantidad, "registros", filas,
                        f"{formato_valor(cantidad, 'registros')} comparten identificador en "
                        f"«{_nombre(perfiles, clave)}» con datos distintos.", 0.65)
    for clave, cantidad in limpieza.imposibles.items():
        libreta.agregar("calidad", [clave], cantidad, "registros", filas,
                        f"{formato_valor(cantidad, 'registros')} de «{_nombre(perfiles, clave)}» "
                        "tienen valores imposibles y se excluyeron de los cálculos.", 0.55)
    personales_ = [p.nombre_original for p in perfiles if p.personal]
    if personales_:
        libreta.agregar("calidad", [p.clave for p in perfiles if p.personal], len(personales_),
                        "columnas", filas, (f"{len(personales_)} columnas contienen datos personales y se "
                                            "excluyeron" if len(personales_) > 1 else
                                            "1 columna contiene datos personales y se excluyó")
                        + " del análisis de IA.", 0.3)


def _nombre(perfiles: list[PerfilColumna], clave: str) -> str:
    return next((p.nombre_original for p in perfiles if p.clave == clave), clave)


def atipicos(valores: pd.Series) -> tuple[pd.Series, str]:
    valores = valores.dropna()
    if len(valores) < 8:
        return valores.iloc[0:0], "insuficiente"
    asimetria = float(valores.skew()) if len(valores) > 2 else 0.0
    if abs(asimetria) <= config.ASIMETRIA_FUERTE:
        q1, q3 = valores.quantile(0.25), valores.quantile(0.75)
        rango = q3 - q1
        mascara = (valores < q1 - 1.5 * rango) | (valores > q3 + 1.5 * rango)
        return valores[mascara], "rango intercuartílico"
    mediana = valores.median()
    mad = (valores - mediana).abs().median()
    if mad == 0:
        return valores.iloc[0:0], "z robusta"
    z = 0.6745 * (valores - mediana) / mad
    return valores[z.abs() > config.Z_ROBUSTA], "z robusta"


def hechos_columnas(libreta: Libreta, datos: pd.DataFrame, perfiles: list[PerfilColumna]) -> None:
    for perfil in perfiles:
        if not analizable(perfil) or perfil.clave not in datos:
            continue
        nombre, columna = perfil.nombre_original, datos[perfil.clave]
        tipo = perfil.tipo
        if tipo in {T.MONETARIO, T.NUM_DISCRETO, T.NUM_CONTINUO, T.PORCENTAJE} or (
                tipo == T.ORDINAL and pd.api.types.is_numeric_dtype(columna)):
            _numerica(libreta, perfil, columna.astype(float))
        elif tipo in {T.CATEGORICO, T.ORDINAL} and not perfil.alta_cardinalidad:
            _categorica(libreta, perfil, columna)
        elif tipo == T.CATEGORICO:
            n = int(columna.notna().sum())
            libreta.agregar("descriptivo", [perfil.clave], int(columna.nunique()), "valores", n,
                            f"«{nombre}» tiene {formato_valor(int(columna.nunique()), 'valores')} "
                            "distintos.", 0.2)
        elif tipo == T.BOOLEANO:
            validos = columna.dropna()
            if len(validos):
                si = int(validos.sum())
                bajo, alto = wilson(si, len(validos))
                libreta.agregar("descriptivo", [perfil.clave], round(100 * si / len(validos), 2), "%",
                                len(validos), f"El {formato_valor(100 * si / len(validos), '%')} de "
                                f"«{nombre}» dice «sí».", 0.5,
                                detalle=f"Intervalo de confianza 95 %: {formato_valor(100 * bajo, '%')} a "
                                        f"{formato_valor(100 * alto, '%')}")
        elif tipo in {T.FECHA, T.FECHA_HORA}:
            fechas_ = columna.dropna()
            if len(fechas_):
                desde, hasta = fechas_.min(), fechas_.max()
                dias = (hasta - desde).days + 1
                libreta.agregar("descriptivo", [perfil.clave],
                                f"{desde:%Y-%m-%d} a {hasta:%Y-%m-%d}", "", len(fechas_),
                                f"«{nombre}» va del {desde:%Y-%m-%d} al {hasta:%Y-%m-%d} "
                                f"({formato_valor(dias, 'días')}).", 0.55)
        elif tipo == T.IDENTIFICADOR:
            n = int(columna.notna().sum())
            libreta.agregar("descriptivo", [perfil.clave], int(columna.nunique()), "registros", n,
                            f"«{nombre}» identifica {formato_valor(int(columna.nunique()), 'registros')} "
                            "distintos.", 0.35)


def _numerica(libreta: Libreta, perfil: PerfilColumna, valores: pd.Series) -> None:
    validos = valores.dropna()
    n = len(validos)
    if n == 0:
        return
    nombre, clave, unidad = perfil.nombre_original, perfil.clave, unidad_de(perfil)
    advert = ["Pocos registros"] if n < 30 else []
    base = 0.7 if perfil.tipo == T.MONETARIO else 0.55
    sumar = perfil.aditiva is True or (perfil.aditiva is None and perfil.tipo == T.MONETARIO)
    if sumar:
        total = float(validos.sum())
        libreta.agregar("descriptivo", [clave], total, unidad, n,
                        f"«{nombre}» suma {formato_valor(total, unidad)} en "
                        f"{formato_valor(n, 'registros')}.", base + 0.2, advert)
    if perfil.aditiva is None and perfil.tipo != T.MONETARIO:
        advert = advert + ["No se sabe si esta medida se puede sumar; se reporta el promedio"]
    media, mediana = float(validos.mean()), float(validos.median())
    libreta.agregar("descriptivo", [clave], media, unidad, n,
                    f"El promedio de «{nombre}» es {formato_valor(media, unidad)}.", base + 0.1, advert)
    libreta.agregar("descriptivo", [clave], mediana, unidad, n,
                    f"La mitad de los registros de «{nombre}» está por debajo de "
                    f"{formato_valor(mediana, unidad)}.", base, advert, detalle="Mediana")
    libreta.agregar("descriptivo", [clave], float(validos.min()), unidad, n,
                    f"El mínimo de «{nombre}» es {formato_valor(float(validos.min()), unidad)}.", 0.3)
    libreta.agregar("descriptivo", [clave], float(validos.max()), unidad, n,
                    f"El máximo de «{nombre}» es {formato_valor(float(validos.max()), unidad)}.", 0.35)
    raros, metodo = atipicos(validos)
    if len(raros):
        pct = 100 * len(raros) / n
        libreta.agregar("descriptivo", [clave], len(raros), "registros", n,
                        f"«{nombre}» tiene {formato_valor(len(raros), 'registros')} con valores fuera de lo "
                        f"normal ({formato_valor(pct, '%')}), muy altos o muy bajos; no se borraron.",
                        0.4 + min(0.3, pct / 50), detalle=f"Valores atípicos según {metodo}")


def _categorica(libreta: Libreta, perfil: PerfilColumna, columna: pd.Series) -> None:
    validos = columna.dropna()
    n = len(validos)
    if n == 0:
        return
    nombre, clave = perfil.nombre_original, perfil.clave
    conteo = validos.astype(str).value_counts()
    if perfil.tipo == T.ORDINAL and hasattr(columna, "cat"):
        conteo = validos.value_counts().reindex(columna.cat.categories).dropna()
        conteo = conteo[conteo > 0]
        conteo.index = conteo.index.astype(str)
    libreta.agregar("descriptivo", [clave], len(conteo), "categorías", n,
                    f"«{nombre}» tiene {formato_valor(len(conteo), 'categorías')}.", 0.3)
    principales = conteo.sort_values(ascending=False).head(5)
    for posicion, (categoria, cantidad) in enumerate(principales.items()):
        pct = 100 * cantidad / n
        libreta.agregar("descriptivo", [clave], round(pct, 2), "%", n,
                        f"«{categoria}» representa el {formato_valor(pct, '%')} de «{nombre}» "
                        f"({formato_valor(int(cantidad), 'registros')}).",
                        0.6 - 0.08 * posicion + (0.1 if pct >= 40 else 0))
    if perfil.tipo == T.ORDINAL and hasattr(columna, "cat"):
        codigos = validos.cat.codes
        mediana = columna.cat.categories[int(np.median(codigos))]
        libreta.agregar("descriptivo", [clave], str(mediana), "", n,
                        f"El nivel mediano de «{nombre}» es «{mediana}».", 0.55)


def hechos_concentracion(libreta: Libreta, datos: pd.DataFrame,
                         perfiles: list[PerfilColumna]) -> None:
    montos = [p for p in perfiles if analizable(p) and p.tipo == T.MONETARIO and p.aditiva is not False]
    grupos = [p for p in perfiles if analizable(p) and p.tipo == T.CATEGORICO
              and not p.alta_cardinalidad]
    for monto in montos[:3]:
        for grupo in grupos:
            tabla = datos[[grupo.clave, monto.clave]].dropna()
            if tabla.empty:
                continue
            totales = tabla.groupby(grupo.clave, observed=True)[monto.clave].sum().sort_values(ascending=False)
            if len(totales) < 5 or totales.sum() <= 0:
                continue
            k = max(1, int(np.ceil(0.2 * len(totales))))
            participacion = 100 * float(totales.head(k).sum() / totales.sum())
            libreta.agregar(
                "concentracion", [grupo.clave, monto.clave], round(participacion, 2), "%", len(tabla),
                f"Solo {k} de los {len(totales)} valores de «{grupo.nombre_original}» reúnen el "
                f"{formato_valor(participacion, '%')} de «{monto.nombre_original}».",
                0.45 + min(0.4, max(0.0, participacion - 20) / 150))
            lider = totales.index[0]
            libreta.agregar(
                "concentracion", [grupo.clave, monto.clave], float(totales.iloc[0]), "moneda",
                len(tabla), f"«{lider}» es el que más aporta a «{monto.nombre_original}», con "
                f"{formato_valor(float(totales.iloc[0]), 'moneda')} "
                f"({formato_valor(100 * float(totales.iloc[0] / totales.sum()), '%')} del total).",
                0.6)

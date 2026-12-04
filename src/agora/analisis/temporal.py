"""Análisis temporal automático.

Frecuencia elegida por el rango de fechas; medidas agregadas según su
semántica; periodos sin registros como huecos (nunca 0); último periodo
incompleto excluido de la tendencia; Mann-Kendall con pendiente de Theil-Sen.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats

from agora import config
from agora.analisis.hechos import Libreta, formato_valor
from agora.analisis.univariado import analizable, unidad_de
from agora.contratos import FECHAS, PerfilColumna, TipoColumna
from agora.perfilado.vacios import tiene_pista

T = TipoColumna
NOMBRE_FRECUENCIA = {"D": "día", "W-MON": "semana", "MS": "mes", "QS": "trimestre", "YS": "año"}


@dataclass
class SerieTemporal:
    fecha: str
    frecuencia: str
    conteo: pd.Series
    medidas: dict[str, pd.Series] = field(default_factory=dict)
    agregacion: dict[str, str] = field(default_factory=dict)
    ultimo_incompleto: bool = False
    huecos: int = 0


def elegir_fecha(perfiles: list[PerfilColumna], datos: pd.DataFrame) -> PerfilColumna | None:
    candidatas = [p for p in perfiles if p.tipo in FECHAS and p.clave in datos
                  and (100 - p.pct_vacios) * p.pct_convertible / 100 >= 100 * config.COBERTURA_FECHA_MIN]
    if not candidatas:
        return None
    return max(candidatas, key=lambda p: (round(100 - p.pct_vacios), tiene_pista(p.clave, "fecha")))


def elegir_frecuencia(desde: pd.Timestamp, hasta: pd.Timestamp) -> str:
    dias = (hasta - desde).days + 1
    if dias <= 62:
        return "D"
    if dias <= 26 * 7:
        return "W-MON"
    meses = (hasta.year - desde.year) * 12 + hasta.month - desde.month + 1
    if meses <= 36:
        return "MS"
    if meses <= 8 * 12:
        return "QS"
    return "YS"


def etiqueta(periodo: pd.Timestamp, frecuencia: str) -> str:
    if frecuencia == "MS":
        return f"{periodo:%Y-%m}"
    if frecuencia == "QS":
        return f"{periodo.year}-T{(periodo.month - 1) // 3 + 1}"
    if frecuencia == "YS":
        return f"{periodo.year}"
    if frecuencia == "W-MON":
        return f"semana del {periodo:%Y-%m-%d}"
    return f"{periodo:%Y-%m-%d}"


def construir_serie(datos: pd.DataFrame, perfiles: list[PerfilColumna]) -> SerieTemporal | None:
    fecha = elegir_fecha(perfiles, datos)
    if fecha is None:
        return None
    tabla = datos[datos[fecha.clave].notna()].copy()
    if tabla.empty:
        return None
    fechas_ = tabla[fecha.clave]
    frecuencia = elegir_frecuencia(fechas_.min(), fechas_.max())
    remuestreo = tabla.set_index(fecha.clave).resample(frecuencia, label="left", closed="left")
    conteo = remuestreo.size()
    serie = SerieTemporal(fecha=fecha.clave, frecuencia=frecuencia, conteo=conteo)
    medidas = [p for p in perfiles if analizable(p) and p.clave in datos and (
        p.tipo in {T.MONETARIO, T.NUM_DISCRETO, T.NUM_CONTINUO, T.PORCENTAJE}
        or (p.tipo == T.ORDINAL and pd.api.types.is_numeric_dtype(datos[p.clave])))]
    medidas = sorted(medidas, key=lambda p: (p.tipo != T.MONETARIO, p.pct_vacios))[:5]
    for medida in medidas:
        columna = remuestreo[medida.clave]
        sumar = medida.aditiva is True or (medida.aditiva is None and medida.tipo == T.MONETARIO)
        serie.medidas[medida.clave] = columna.sum(min_count=1) if sumar else columna.mean()
        serie.agregacion[medida.clave] = "suma" if sumar else "promedio"
    serie.huecos = int((conteo == 0).sum())
    if frecuencia != "D" and len(conteo) >= 2:
        inicio = conteo.index[-1]
        fin = inicio + pd.tseries.frequencies.to_offset(frecuencia)
        cubierto = (fechas_.max() - inicio) / (fin - inicio)
        serie.ultimo_incompleto = bool(cubierto < 0.5)
    return serie


def tendencia(valores: pd.Series) -> tuple[str, float | None, float | None]:
    """Devuelve (etiqueta, pendiente por periodo, valor p)."""
    validos = valores.dropna()
    if len(validos) < config.MIN_PERIODOS or validos.nunique() < 2:
        return "sin datos suficientes", None, None
    x = np.arange(len(valores))[valores.notna().to_numpy()]
    tau, p = stats.kendalltau(x, validos.to_numpy())
    pendiente = stats.theilslopes(validos.to_numpy(), x)[0]
    if p is None or np.isnan(p) or p >= config.ALFA:
        return "sin tendencia significativa", float(pendiente), float(p) if p == p else None
    return ("creciente" if tau > 0 else "decreciente"), float(pendiente), float(p)


def hechos_temporales(libreta: Libreta, serie: SerieTemporal | None,
                      perfiles: list[PerfilColumna]) -> list[str]:
    """Agrega los hechos temporales. Devuelve advertencias si se omite."""
    if serie is None:
        return [f"No hay una columna de fecha con al menos {config.COBERTURA_FECHA_MIN:.0%} de cobertura"]
    if len(serie.conteo) < config.MIN_PERIODOS:
        return [(f"Solo hay {len(serie.conteo)} periodos; se necesitan {config.MIN_PERIODOS} "
                 "para analizar tendencias")]
    nombre = {p.clave: p.nombre_original for p in perfiles}
    unidad_tiempo = NOMBRE_FRECUENCIA[serie.frecuencia]
    advert = []
    if serie.ultimo_incompleto:
        advert.append(f"El último {unidad_tiempo} está incompleto y no cuenta para la tendencia")
    completos = slice(None, -1) if serie.ultimo_incompleto else slice(None)
    conteo = serie.conteo
    libreta.agregar("temporal", [serie.fecha], len(conteo), "periodos", int(conteo.sum()),
                    f"Los datos cubren {len(conteo)} periodos de un {unidad_tiempo} según "
                    f"«{nombre[serie.fecha]}».", 0.55, advert)
    if serie.huecos:
        libreta.agregar("temporal", [serie.fecha], serie.huecos, "periodos", int(conteo.sum()),
                        (f"{serie.huecos} periodos no tienen registros" if serie.huecos > 1
                         else "1 periodo no tiene registros") + "; se muestran como huecos, no como cero.",
                        0.6)
    series = {"__conteo__": conteo.astype(float).where(conteo > 0)} | serie.medidas
    for clave, valores in series.items():
        es_conteo = clave == "__conteo__"
        forma = "" if es_conteo else ("total" if serie.agregacion[clave] == "suma" else "promedio")
        titulo = (f"la cantidad de registros por {unidad_tiempo}" if es_conteo
                  else f"el {forma} de «{nombre[clave]}» por {unidad_tiempo}")
        perfil = next((p for p in perfiles if p.clave == clave), None)
        unidad = "registros" if es_conteo else unidad_de(perfil)
        columnas = [serie.fecha] + ([] if es_conteo else [clave])
        base = valores.iloc[completos].dropna() if len(valores) > 1 else valores.dropna()
        if len(base) < config.MIN_PERIODOS:
            continue
        etiqueta_, pendiente, p = tendencia(valores.iloc[completos])
        if pendiente is not None:
            frases = {"creciente": "viene subiendo de forma sostenida",
                      "decreciente": "viene bajando de forma sostenida",
                      "sin tendencia significativa": "no muestra una subida ni una bajada clara"}
            libreta.agregar("temporal", columnas, etiqueta_, "", len(base),
                            f"{titulo[0].upper() + titulo[1:]} {frases[etiqueta_]}.",
                            0.85 if etiqueta_ in {"creciente", "decreciente"} else 0.5, advert,
                            detalle=f"Mann-Kendall, p = {formato_valor(p, '') if p is not None else 'sin dato'}")
            if etiqueta_ in {"creciente", "decreciente"}:
                verbo = "sube" if pendiente > 0 else "baja"
                libreta.agregar("temporal", columnas, abs(pendiente), unidad, len(base),
                                f"En promedio, {titulo} {verbo} unos {formato_valor(abs(pendiente), unidad)} "
                                f"cada {unidad_tiempo}.", 0.7, detalle="Pendiente de Theil-Sen")
        primero, ultimo = base.iloc[0], base.iloc[-1]
        if primero != 0:
            cambio = 100 * (ultimo - primero) / abs(primero)
            libreta.agregar("temporal", columnas, round(float(cambio), 2), "%", len(base),
                            f"{titulo[0].upper() + titulo[1:]} pasó de {formato_valor(float(primero), unidad)} "
                            f"({etiqueta(base.index[0], serie.frecuencia)}) a "
                            f"{formato_valor(float(ultimo), unidad)} "
                            f"({etiqueta(base.index[-1], serie.frecuencia)}): "
                            f"{formato_valor(float(cambio), '%')}.",
                            0.6 + min(0.3, abs(cambio) / 300))
        mejor, peor = base.idxmax(), base.idxmin()
        libreta.agregar("temporal", columnas, float(base.max()), unidad, len(base),
                        f"El periodo más alto de {titulo} fue {etiqueta(mejor, serie.frecuencia)} con "
                        f"{formato_valor(float(base.max()), unidad)}.", 0.55)
        libreta.agregar("temporal", columnas, float(base.min()), unidad, len(base),
                        f"El periodo más bajo de {titulo} fue {etiqueta(peor, serie.frecuencia)} con "
                        f"{formato_valor(float(base.min()), unidad)}.", 0.5)
    _estacionalidad(libreta, serie, nombre)
    return []


def _estacionalidad(libreta: Libreta, serie: SerieTemporal, nombre: dict[str, str]) -> None:
    if serie.frecuencia != "MS" or len(serie.conteo) < 24:
        return
    conteo = serie.conteo.astype(float)
    por_mes = conteo.groupby(conteo.index.month).mean()
    if por_mes.mean() == 0:
        return
    mes_alto = int(por_mes.idxmax())
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
             "septiembre", "octubre", "noviembre", "diciembre"]
    exceso = 100 * (por_mes.max() / por_mes.mean() - 1)
    libreta.agregar("temporal", [serie.fecha], round(float(exceso), 2), "%", int(conteo.sum()),
                    f"{meses[mes_alto - 1].capitalize()} suele tener {formato_valor(float(exceso), '%')} "
                    "más registros que el mes promedio.", 0.5)

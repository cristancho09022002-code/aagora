"""Relaciones entre columnas, solo con evidencia suficiente y nunca como causa."""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats

from agora import config
from agora.analisis.hechos import Libreta, formato_valor
from agora.analisis.temporal import SerieTemporal, etiqueta
from agora.analisis.univariado import analizable, unidad_de
from agora.contratos import NUMERICOS, PerfilColumna, TipoColumna

T = TipoColumna
NO_CAUSA = "Que vayan juntas no significa que una cause la otra"


def _numericas(perfiles, datos):
    return [p for p in perfiles if analizable(p) and p.clave in datos and (
        p.tipo in NUMERICOS or (p.tipo == T.ORDINAL and pd.api.types.is_numeric_dtype(datos[p.clave])))]


def _categoricas(perfiles, datos):
    return [p for p in perfiles if analizable(p) and p.clave in datos and not p.alta_cardinalidad
            and p.tipo in {T.CATEGORICO, T.BOOLEANO, T.ORDINAL}
            and not pd.api.types.is_numeric_dtype(datos[p.clave])]


def hechos_relaciones(libreta: Libreta, datos: pd.DataFrame, perfiles: list[PerfilColumna],
                      serie: SerieTemporal | None) -> None:
    _num_num(libreta, datos, _numericas(perfiles, datos))
    _cat_num(libreta, datos, _categoricas(perfiles, datos), _numericas(perfiles, datos))
    _cat_cat(libreta, datos, _categoricas(perfiles, datos))
    if serie is not None:
        _fecha_cat(libreta, datos, _categoricas(perfiles, datos), serie, perfiles)


def _num_num(libreta, datos, numericas) -> None:
    pares = []
    for a, b in combinations(numericas, 2):
        tabla = datos[[a.clave, b.clave]].dropna()
        if len(tabla) < config.SPEARMAN_MIN_N or tabla.nunique().min() < 3:
            continue
        rho, p = stats.spearmanr(tabla[a.clave], tabla[b.clave])
        if np.isnan(rho) or abs(rho) < config.SPEARMAN_MIN or p >= config.ALFA:
            continue
        pares.append((abs(rho), rho, p, a, b, len(tabla)))
    for _, rho, p, a, b, n in sorted(pares, key=lambda t: -t[0])[: config.MAX_PARES]:
        fuerza = "muy clara" if abs(rho) >= 0.7 else "clara" if abs(rho) >= 0.5 else "leve"
        sentido = "también suele subir" if rho > 0 else "suele bajar"
        libreta.agregar("relacion", [a.clave, b.clave], fuerza, "", n,
                        f"Cuando «{a.nombre_original}» sube, «{b.nombre_original}» {sentido} "
                        f"(relación {fuerza}).", 0.45 + min(0.4, abs(rho) / 2), [NO_CAUSA],
                        detalle=f"Correlación de Spearman ρ = {formato_valor(float(rho), '')}, "
                                f"p = {p:.2g}, n = {n}")


def _grupos(datos, categorica, numerica):
    tabla = datos[[categorica.clave, numerica.clave]].dropna()
    tabla = tabla.assign(**{categorica.clave: tabla[categorica.clave].astype(str)})
    frecuentes = tabla[categorica.clave].value_counts()
    frecuentes = frecuentes[frecuentes >= config.MIN_POR_GRUPO].head(config.MAX_GRUPOS)
    tabla = tabla[tabla[categorica.clave].isin(frecuentes.index)]
    return tabla, list(frecuentes.index)


def _cat_num(libreta, datos, categoricas, numericas) -> None:
    hallados = []
    for c in categoricas:
        for m in numericas:
            tabla, grupos = _grupos(datos, c, m)
            if len(grupos) < 2:
                continue
            muestras = [tabla.loc[tabla[c.clave] == g, m.clave].to_numpy() for g in grupos]
            if all(np.ptp(x) == 0 for x in muestras) and len({x[0] for x in muestras}) == 1:
                continue
            try:
                h, p = stats.kruskal(*muestras)
            except ValueError:
                continue
            n, k = len(tabla), len(grupos)
            epsilon2 = (h - k + 1) / (n - k) if n > k else 0.0
            if p < config.ALFA and epsilon2 >= config.EPSILON2_MIN:
                hallados.append((epsilon2, p, c, m, tabla))
    for epsilon2, p, c, m, tabla in sorted(hallados, key=lambda t: -t[0])[: config.MAX_PARES]:
        medias = tabla.groupby(c.clave)[m.clave].mean().sort_values(ascending=False)
        unidad = unidad_de(m)
        cuanto = "mucho" if epsilon2 >= 0.26 else "bastante" if epsilon2 >= 0.14 else "algo"
        libreta.agregar("relacion", [c.clave, m.clave], cuanto, "", len(tabla),
                        f"«{m.nombre_original}» cambia {cuanto} según «{c.nombre_original}».",
                        0.5 + min(0.35, epsilon2), [NO_CAUSA],
                        detalle=f"Kruskal-Wallis, ε² = {formato_valor(float(epsilon2), '')}, p = {p:.2g}")
        libreta.agregar("relacion", [c.clave, m.clave], float(medias.iloc[0]), unidad, len(tabla),
                        f"«{medias.index[0]}» tiene el promedio más alto de «{m.nombre_original}»: "
                        f"{formato_valor(float(medias.iloc[0]), unidad)}.", 0.55, [NO_CAUSA])
        libreta.agregar("relacion", [c.clave, m.clave], float(medias.iloc[-1]), unidad, len(tabla),
                        f"«{medias.index[-1]}» tiene el promedio más bajo de «{m.nombre_original}»: "
                        f"{formato_valor(float(medias.iloc[-1]), unidad)}.", 0.5, [NO_CAUSA])


def _cat_cat(libreta, datos, categoricas) -> None:
    hallados = []
    for a, b in combinations(categoricas, 2):
        tabla = datos[[a.clave, b.clave]].dropna().astype(str)
        if len(tabla) < 30:
            continue
        cruce = pd.crosstab(tabla[a.clave], tabla[b.clave])
        if cruce.shape[0] < 2 or cruce.shape[1] < 2 or cruce.shape[0] > 20 or cruce.shape[1] > 20:
            continue
        chi2, p, _, esperadas = stats.chi2_contingency(cruce)
        if (esperadas >= 5).mean() < 0.8 or p >= config.ALFA:
            continue
        v = float(np.sqrt(chi2 / (len(tabla) * (min(cruce.shape) - 1))))
        if v >= config.CRAMER_MIN:
            hallados.append((v, a, b, len(tabla)))
    for v, a, b, n in sorted(hallados, key=lambda t: -t[0])[:3]:
        fuerza = "muy relacionadas" if v >= 0.5 else "relacionadas"
        libreta.agregar("relacion", [a.clave, b.clave], fuerza, "", n,
                        f"«{a.nombre_original}» y «{b.nombre_original}» están {fuerza}: ciertos "
                        "valores de una suelen aparecer con ciertos valores de la otra.",
                        0.45 + min(0.35, v / 2), [NO_CAUSA],
                        detalle=f"V de Cramér = {formato_valor(v, '')}")


def _fecha_cat(libreta, datos, categoricas, serie: SerieTemporal, perfiles) -> None:
    hallados = []
    periodos = datos[serie.fecha].dt.to_period(
        {"D": "D", "W-MON": "W-SUN", "MS": "M", "QS": "Q", "YS": "Y"}[serie.frecuencia])
    for c in categoricas:
        tabla = pd.DataFrame({"periodo": periodos, "cat": datos[c.clave].astype("string")}).dropna()
        orden = sorted(tabla["periodo"].unique())
        if serie.ultimo_incompleto and len(orden) > 1:
            orden = orden[:-1]
        if len(orden) < 2:
            continue
        primero = tabla[tabla["periodo"] == orden[0]]["cat"].value_counts(normalize=True)
        ultimo = tabla[tabla["periodo"] == orden[-1]]["cat"].value_counts(normalize=True)
        n_primero = int((tabla["periodo"] == orden[0]).sum())
        n_ultimo = int((tabla["periodo"] == orden[-1]).sum())
        if n_primero < 20 or n_ultimo < 20:
            continue
        for categoria in primero.index.union(ultimo.index)[:10]:
            cambio = 100 * (ultimo.get(categoria, 0.0) - primero.get(categoria, 0.0))
            if abs(cambio) >= config.CAMBIO_PARTICIPACION_MIN:
                hallados.append((abs(cambio), cambio, c, categoria, orden[0], orden[-1],
                                 n_primero + n_ultimo, 100 * primero.get(categoria, 0.0),
                                 100 * ultimo.get(categoria, 0.0)))
    for _, cambio, c, categoria, p0, p1, n, antes, despues in sorted(hallados, key=lambda t: -t[0])[:3]:
        libreta.agregar("relacion", [serie.fecha, c.clave], round(float(cambio), 2), "puntos", n,
                        f"La participación de «{categoria}» en «{c.nombre_original}» pasó de "
                        f"{formato_valor(antes, '%')} ({etiqueta(p0.start_time, serie.frecuencia)}) a "
                        f"{formato_valor(despues, '%')} ({etiqueta(p1.start_time, serie.frecuencia)}).",
                        0.55 + min(0.3, abs(cambio) / 100))

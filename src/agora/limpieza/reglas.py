"""Limpieza no destructiva: tabla nueva con tipos correctos y registro de cambios.

Nunca imputa valores, nunca descarta filas por un valor que no se convirtió
y solo elimina duplicados exactos cuando un identificador lo confirma.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

from agora.contratos import CambioRegistro, PerfilColumna, TipoColumna
from agora.perfilado import fechas, numeros
from agora.perfilado.tipos import BOOLEANOS
from agora.perfilado.vacios import clave_texto, normalizar_vacios, tiene_pista

T = TipoColumna
VERDADEROS = {"si", "s", "x", "true", "verdadero", "1", "yes", "y"}


@dataclass
class ResultadoLimpieza:
    datos: pd.DataFrame
    registro: list[CambioRegistro] = field(default_factory=list)
    calidad_columnas: dict[str, float] = field(default_factory=dict)
    calidad_archivo: float = 0.0
    duplicados_exactos: int = 0
    duplicados_eliminados: int = 0
    ids_repetidos: dict[str, int] = field(default_factory=dict)
    filas_vacias: int = 0
    no_convertibles: dict[str, int] = field(default_factory=dict)
    imposibles: dict[str, int] = field(default_factory=dict)
    agrupaciones: dict[str, int] = field(default_factory=dict)


def _agrupar_equivalentes(serie: pd.Series) -> tuple[pd.Series, int, list[str]]:
    """Agrupa variantes que solo difieren en mayúsculas, tildes o espacios."""
    conteo = Counter(v for v in serie.tolist() if v is not None)
    grupos: dict[str, list[str]] = {}
    for valor in conteo:
        grupos.setdefault(clave_texto(valor), []).append(valor)
    canonico = {}
    ejemplos = []
    afectadas = 0
    for variantes in grupos.values():
        # La forma más frecuente; en empate, la que parece escrita con cuidado:
        # inicial mayúscula, no todo en mayúsculas y con tildes ("Bogotá").
        forma = max(variantes, key=lambda v: (conteo[v], v[:1].isupper(), not v.isupper(),
                                              sum(ord(c) > 127 for c in v), v))
        for v in variantes:
            canonico[v] = forma
            if v != forma:
                afectadas += conteo[v]
                if len(ejemplos) < 3:
                    ejemplos.append(f"'{v}' → '{forma}'")
    return serie.map(lambda v: canonico.get(v) if v is not None else None), afectadas, ejemplos


def _calidad(perfil: PerfilColumna, columna: pd.Series) -> float:
    completitud = 100 - perfil.pct_vacios
    validez = perfil.pct_convertible
    componentes = [completitud, validez]
    if perfil.tipo == T.IDENTIFICADOR:
        no_nulos = columna.dropna()
        componentes.append(100 * no_nulos.nunique() / len(no_nulos) if len(no_nulos) else 0)
    return round(sum(componentes) / len(componentes), 1)


def limpiar(texto: pd.DataFrame, perfiles: list[PerfilColumna]) -> ResultadoLimpieza:
    resultado = ResultadoLimpieza(datos=pd.DataFrame())
    registro = resultado.registro
    datos = pd.DataFrame(index=texto.index)
    marcadores_total = 0

    for perfil in perfiles:
        serie, marcadores = normalizar_vacios(texto[perfil.clave])
        marcadores_total += marcadores
        tipo = perfil.tipo
        detalle = perfil.detalle

        if tipo in {T.MONETARIO, T.NUM_DISCRETO, T.NUM_CONTINUO, T.PORCENTAJE}:
            info = numeros.convertir(serie, convencion=detalle.get("convencion"))
            datos[perfil.clave] = info.valores
            fallidos = info.no_vacios - info.convertibles
            if fallidos:
                resultado.no_convertibles[perfil.clave] = fallidos
                registro.append(CambioRegistro(
                    etapa="limpieza", regla="no_convertible_a_numero", columna=perfil.clave,
                    filas=fallidos, ejemplos=info.fallidos[:3]))
        elif tipo in {T.FECHA, T.FECHA_HORA}:
            orden = detalle.get("orden_fecha")
            info_f = fechas.convertir(
                serie, orden=orden if detalle.get("origen_fecha", "texto") == "texto" else None,
                permitir_numeros=detalle.get("origen_fecha") in {"serial_excel", "unix", "aaaammdd"}
                or tiene_pista(perfil.clave, "fecha"),
                es_anio=detalle.get("origen_fecha") == "anio" or tiene_pista(perfil.clave, "anio"))
            datos[perfil.clave] = info_f.valores
            fallidos = info_f.no_vacios - info_f.convertibles
            if fallidos:
                resultado.no_convertibles[perfil.clave] = fallidos
                registro.append(CambioRegistro(
                    etapa="limpieza", regla="no_convertible_a_fecha", columna=perfil.clave,
                    filas=fallidos, ejemplos=info_f.fallidos[:3]))
            if info_f.fuera_de_rango:
                resultado.imposibles[perfil.clave] = info_f.fuera_de_rango
        elif tipo == T.BOOLEANO:
            datos[perfil.clave] = serie.map(
                lambda v: None if v is None else clave_texto(v) in VERDADEROS
                if clave_texto(v) in BOOLEANOS else None).astype("boolean")
        elif tipo == T.ORDINAL:
            escala = detalle.get("escala", "numerica")
            if escala == "numerica":
                datos[perfil.clave] = numeros.convertir(serie).valores
            else:
                # Se conserva la forma original más frecuente de cada nivel ("Media", no "media").
                conteo = Counter(v for v in serie.tolist() if v is not None)
                forma: dict[str, str] = {}
                for valor, _ in conteo.most_common():
                    forma.setdefault(clave_texto(valor), valor)
                niveles = [forma[n] for n in escala.split("|") if n in forma]
                datos[perfil.clave] = pd.Categorical(
                    serie.map(lambda v, f=forma: f.get(clave_texto(v)) if v is not None else None),
                    categories=niveles, ordered=True)
        elif tipo == T.CATEGORICO and not perfil.alta_cardinalidad:
            agrupada, afectadas, ejemplos = _agrupar_equivalentes(serie)
            datos[perfil.clave] = agrupada
            if afectadas:
                resultado.agrupaciones[perfil.clave] = afectadas
                registro.append(CambioRegistro(
                    etapa="limpieza", regla="categorias_equivalentes", columna=perfil.clave,
                    filas=afectadas, ejemplos=ejemplos))
        else:
            datos[perfil.clave] = serie

    if marcadores_total:
        registro.append(CambioRegistro(
            etapa="limpieza", regla="marcadores_de_vacio", filas=marcadores_total,
            ejemplos=["Valores como N/A, '-' o 'sin dato' se trataron como vacíos"]))

    # Filas totalmente vacías
    vacias = datos.isna().all(axis=1)
    resultado.filas_vacias = int(vacias.sum())
    if resultado.filas_vacias:
        datos = datos[~vacias]
        registro.append(CambioRegistro(etapa="limpieza", regla="filas_vacias",
                                       filas=resultado.filas_vacias))

    # Valores imposibles: se cuentan y se excluyen de los cálculos
    for perfil in perfiles:
        columna = perfil.clave
        if columna not in datos or perfil.tipo not in {T.MONETARIO, T.NUM_DISCRETO,
                                                         T.NUM_CONTINUO, T.PORCENTAJE}:
            continue
        valores = datos[columna]
        mascara = pd.Series(False, index=valores.index)
        if perfil.tipo == T.PORCENTAJE:
            mascara = valores > 100
        elif (tiene_pista(columna, "discreto") or "precio" in columna or "edad" in columna):
            mascara = valores < 0
        cantidad = int(mascara.sum())
        if cantidad:
            ejemplos = [str(v) for v in valores[mascara].head(3).tolist()]
            datos.loc[mascara, columna] = float("nan")
            resultado.imposibles[columna] = resultado.imposibles.get(columna, 0) + cantidad
            registro.append(CambioRegistro(
                etapa="limpieza", regla="valores_imposibles", columna=columna, filas=cantidad,
                ejemplos=ejemplos + ["Excluidos de los cálculos"]))

    # Duplicados exactos
    duplicados = datos.duplicated(keep="first")
    resultado.duplicados_exactos = int(duplicados.sum())
    ids = [p.clave for p in perfiles if p.tipo == T.IDENTIFICADOR and p.clave in datos]
    if resultado.duplicados_exactos:
        if ids:
            datos = datos[~duplicados]
            resultado.duplicados_eliminados = resultado.duplicados_exactos
            registro.append(CambioRegistro(
                etapa="limpieza", regla="duplicados_eliminados", filas=resultado.duplicados_exactos,
                ejemplos=[f"Filas idénticas con el mismo {ids[0]}"]))
        else:
            registro.append(CambioRegistro(
                etapa="limpieza", regla="duplicados_reportados", filas=resultado.duplicados_exactos,
                ejemplos=[("Sin identificador no se puede saber si son repeticiones o registros "
                           "legítimos; se conservaron")]))

    # Identificadores repetidos con datos distintos
    for columna in ids:
        repetidos = datos[columna].dropna()
        cantidad = int(repetidos.duplicated(keep=False).sum())
        if cantidad:
            resultado.ids_repetidos[columna] = cantidad
            ejemplos = repetidos[repetidos.duplicated()].astype(str).head(3).tolist()
            registro.append(CambioRegistro(
                etapa="limpieza", regla="identificador_repetido", columna=columna, filas=cantidad,
                ejemplos=ejemplos))

    for perfil in perfiles:
        if perfil.clave in datos:
            resultado.calidad_columnas[perfil.clave] = _calidad(perfil, datos[perfil.clave])
    utiles = [resultado.calidad_columnas[p.clave] for p in perfiles
              if p.tipo not in {T.VACIA, T.CONSTANTE} and p.clave in resultado.calidad_columnas]
    resultado.calidad_archivo = round(sum(utiles) / len(utiles), 1) if utiles else 0.0
    resultado.datos = datos.reset_index(drop=True)
    return resultado

"""Ejecución segura de consultas sobre los datos limpios.

Una consulta es un objeto declarativo (qué medir, cómo agrupar, qué filtrar);
nunca se ejecuta código escrito por la IA. Cada resultado se convierte en
hechos verificables que el agente puede citar.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from agora.analisis.hechos import Libreta, formato_valor
from agora.analisis.univariado import analizable, unidad_de
from agora.contratos import FECHAS, NUMERICOS, Consulta, Hecho, PerfilColumna, TipoColumna
from agora.perfilado.vacios import clave_texto

T = TipoColumna
FRECUENCIA = {"dia": "D", "semana": "W-MON", "mes": "MS", "trimestre": "QS", "anio": "YS"}
PERIODO = {"dia": "día", "semana": "semana", "mes": "mes", "trimestre": "trimestre", "anio": "año"}
AGREGACION = {"conteo": "Cantidad de registros", "suma": "Total", "promedio": "Promedio",
              "mediana": "Valor del medio", "minimo": "Mínimo", "maximo": "Máximo"}


class ErrorConsulta(ValueError):
    """La consulta no se puede ejecutar con estos datos; el mensaje explica por qué."""


@dataclass
class ResultadoConsulta:
    consulta: Consulta
    titulo: str
    tabla: pd.DataFrame  # columnas: grupos… + "valor"
    total: float | None
    registros: int
    hechos: list[Hecho]
    unidad: str


def _perfil(perfiles: list[PerfilColumna], clave: str) -> PerfilColumna:
    perfil = next((p for p in perfiles if p.clave == clave), None)
    if perfil is None:
        raise ErrorConsulta(f"La columna «{clave}» no existe")
    if perfil.personal:
        raise ErrorConsulta(f"«{perfil.nombre_original}» tiene datos personales y no se consulta")
    return perfil


def _es_numerica(perfil: PerfilColumna, datos: pd.DataFrame) -> bool:
    return perfil.tipo in NUMERICOS or (
        perfil.tipo == T.ORDINAL and pd.api.types.is_numeric_dtype(datos[perfil.clave]))


def _filtrar(datos: pd.DataFrame, consulta: Consulta, perfiles) -> tuple[pd.DataFrame, list[str]]:
    textos = []
    for filtro in consulta.filtros:
        perfil = _perfil(perfiles, filtro.columna)
        columna = datos[filtro.columna]
        nombre = perfil.nombre_original
        if filtro.operador in {"mayor", "menor", "entre"}:
            if perfil.tipo in FECHAS:
                limites = [pd.to_datetime(str(v), errors="coerce", dayfirst=False) for v in filtro.valores]
            elif _es_numerica(perfil, datos):
                limites = [float(v) for v in filtro.valores]
            else:
                raise ErrorConsulta(f"«{nombre}» no es un número ni una fecha")
            if any(pd.isna(x) for x in limites):
                raise ErrorConsulta(f"Valor no válido para filtrar «{nombre}»")
            if filtro.operador == "mayor":
                mascara, texto = columna > limites[0], f"«{nombre}» mayor que {filtro.valores[0]}"
            elif filtro.operador == "menor":
                mascara, texto = columna < limites[0], f"«{nombre}» menor que {filtro.valores[0]}"
            else:
                if len(limites) < 2:
                    raise ErrorConsulta("El filtro «entre» necesita dos valores")
                mascara = columna.between(min(limites[:2]), max(limites[:2]))
                texto = f"«{nombre}» entre {filtro.valores[0]} y {filtro.valores[1]}"
        else:
            buscados = {clave_texto(str(v)) for v in filtro.valores}
            claves = columna.map(lambda v: clave_texto(str(v)) if pd.notna(v) else None)
            if filtro.operador == "contiene":
                mascara = claves.map(lambda v, bs=buscados: v is not None and any(b in v for b in bs))
                texto = f"«{nombre}» contiene {', '.join(map(str, filtro.valores))}"
            else:
                mascara = claves.isin(buscados)
                if filtro.operador == "distinto":
                    mascara = ~mascara & claves.notna()
                igual = "es" if filtro.operador == "igual" else "no es"
                texto = f"«{nombre}» {igual} {' o '.join(map(str, filtro.valores))}"
                if filtro.operador == "igual" and not mascara.any():
                    disponibles = ", ".join(map(str, columna.dropna().astype(str).value_counts().index[:8]))
                    raise ErrorConsulta(f"«{nombre}» no tiene el valor {filtro.valores}. "
                                        f"Valores disponibles: {disponibles}")
        datos = datos[mascara.fillna(False).astype(bool)]
        textos.append(texto)
    return datos, textos


def ejecutar(consulta: Consulta, datos: pd.DataFrame, perfiles: list[PerfilColumna],
             fecha_principal: str | None, libreta: Libreta | None = None) -> ResultadoConsulta:
    medida = None
    if consulta.medida:
        medida = _perfil(perfiles, consulta.medida)
        if not _es_numerica(medida, datos):
            raise ErrorConsulta(f"«{medida.nombre_original}» no es numérica: solo se puede contar")
    agregacion = consulta.agregacion if medida else "conteo"
    grupos = []
    for clave in consulta.agrupar_por:
        perfil = _perfil(perfiles, clave)
        if not analizable(perfil) or perfil.tipo in {T.TEXTO_LIBRE} or (
                perfil.tipo == T.CATEGORICO and perfil.alta_cardinalidad):
            raise ErrorConsulta(f"No se puede agrupar por «{perfil.nombre_original}»")
        grupos.append(perfil)

    filtrados, textos_filtro = _filtrar(datos, consulta, perfiles)
    n = len(filtrados)
    if n == 0:
        raise ErrorConsulta("Ningún registro cumple esos filtros")

    columnas_grupo: list[str] = []
    tabla = filtrados.copy()
    if consulta.por_periodo:
        fecha = next((g.clave for g in grupos if g.tipo in FECHAS), fecha_principal)
        if fecha is None:
            raise ErrorConsulta("El archivo no tiene una columna de fecha para agrupar por periodo")
        grupos = [g for g in grupos if g.clave != fecha]
        tabla["periodo"] = tabla[fecha].dt.to_period(
            {"dia": "D", "semana": "W-SUN", "mes": "M", "trimestre": "Q", "anio": "Y"}[consulta.por_periodo]
        ).astype(str)
        columnas_grupo.append("periodo")
    columnas_grupo += [g.clave for g in grupos if g.tipo not in FECHAS]

    funcion = {"conteo": "size", "suma": "sum", "promedio": "mean", "mediana": "median",
               "minimo": "min", "maximo": "max"}[agregacion]
    if columnas_grupo:
        agrupado = tabla.groupby(columnas_grupo, observed=True, dropna=True)
        valores = agrupado.size() if agregacion == "conteo" else agrupado[medida.clave].agg(funcion)
        resultado = valores.rename("valor").reset_index()
        if consulta.por_periodo:
            resultado = resultado.sort_values("periodo").tail(consulta.limite) if len(columnas_grupo) == 1 \
                else resultado.sort_values("valor", ascending=consulta.orden == "asc").head(consulta.limite)
        else:
            resultado = resultado.sort_values("valor", ascending=consulta.orden == "asc").head(consulta.limite)
    else:
        resultado = pd.DataFrame({"valor": [n if agregacion == "conteo"
                                            else getattr(tabla[medida.clave].dropna(), funcion)()]})
    total = None
    if medida is not None and agregacion in {"suma", "promedio", "mediana", "minimo", "maximo"}:
        total = float(getattr(tabla[medida.clave].dropna(), funcion)())
    elif agregacion == "conteo":
        total = float(n)

    unidad = "registros" if agregacion == "conteo" else unidad_de(medida)
    nombres = {p.clave: p.nombre_original for p in perfiles} | {"periodo": PERIODO.get(consulta.por_periodo or "", "")}
    que = AGREGACION[agregacion] + (f" de «{medida.nombre_original}»" if medida else "")
    por = [f"«{nombres[c]}»" if c != "periodo" else PERIODO[consulta.por_periodo] for c in columnas_grupo]
    titulo = que + (f" por {' y '.join(por)}" if por else "") + (
        f" (solo {'; '.join(textos_filtro)})" if textos_filtro else "")

    hechos: list[Hecho] = []
    if libreta is not None:
        columnas = [c for c in [consulta.medida, *consulta.agrupar_por] if c] + [f.columna for f in consulta.filtros]
        if total is not None:
            hechos.append(libreta.agregar(
                "descriptivo", columnas, total, unidad, n,
                f"{que}{' (solo ' + '; '.join(textos_filtro) + ')' if textos_filtro else ''}: "
                f"{formato_valor(total, unidad)}"
                + ("." if agregacion == "conteo" else f" en {formato_valor(n, 'registros')}."), 0.7,
                detalle="Calculado para una pregunta"))
        if columnas_grupo:
            for _, fila in resultado.iterrows():
                etiqueta = " · ".join(str(fila[c]) for c in columnas_grupo)
                hechos.append(libreta.agregar(
                    "descriptivo", columnas, float(fila["valor"]), unidad, n,
                    f"{titulo} — {etiqueta}: {formato_valor(float(fila['valor']), unidad)}.", 0.6,
                    detalle="Calculado para una pregunta"))
    for c in columnas_grupo:
        if c != "periodo":
            resultado[c] = resultado[c].astype(str)
    resultado = resultado.rename(columns={c: nombres.get(c, c).capitalize() for c in columnas_grupo})
    return ResultadoConsulta(consulta=consulta, titulo=titulo, tabla=resultado, total=total,
                             registros=n, hechos=hechos, unidad=unidad)


def catalogo_para_preguntas(perfiles: list[PerfilColumna], datos: pd.DataFrame) -> list[dict]:
    """Columnas consultables con sus valores más comunes, para que el agente filtre bien."""
    salida = []
    for p in perfiles:
        if not analizable(p) or p.clave not in datos:
            continue
        item = {"clave": p.clave, "nombre": p.nombre_original, "tipo": p.tipo.value}
        if p.tipo in {T.CATEGORICO, T.ORDINAL, T.BOOLEANO} and not p.alta_cardinalidad:
            item["valores"] = datos[p.clave].dropna().astype(str).value_counts().index[:15].tolist()
        if p.tipo in FECHAS:
            columna = datos[p.clave].dropna()
            if len(columna):
                item["rango"] = f"{columna.min():%Y-%m-%d} a {columna.max():%Y-%m-%d}"
        if _es_numerica(p, datos):
            item["se_suma"] = p.aditiva
        salida.append(item)
    return salida

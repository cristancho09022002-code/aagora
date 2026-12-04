"""Directivas de gráfico → figuras Plotly.

Reglas fijas: título = conclusión; ejes con el nombre original; montos con
separador de miles colombiano; barras ordenadas, máximo 10 + "Otros"; líneas
temporales con huecos visibles; sin tortas.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from agora.analisis.temporal import SerieTemporal, etiqueta
from agora.analisis.texto import MuestraTexto
from agora.analisis.univariado import analizable
from agora.contratos import FECHAS, NUMERICOS, Grafico, Hecho, PerfilColumna, TipoColumna

T = TipoColumna
PREFIJO_IA = ("categoria_ia:", "sentimiento_ia:")
COLOR = "#2F5D8A"
PALETA = ["#2F5D8A", "#D98E04", "#3C8D5A", "#B5473A", "#6E5B9A", "#4E8C99", "#8C6D46"]


def _es_numerica(perfil: PerfilColumna, datos: pd.DataFrame) -> bool:
    return perfil.tipo in NUMERICOS or (
        perfil.tipo == T.ORDINAL and pd.api.types.is_numeric_dtype(datos[perfil.clave]))


def _es_categorica(perfil: PerfilColumna) -> bool:
    return perfil.tipo in {T.CATEGORICO, T.ORDINAL, T.BOOLEANO} and not perfil.alta_cardinalidad


def columnas_graficables(perfiles: list[PerfilColumna], muestras: list[MuestraTexto]) -> list[dict]:
    salida = [{"clave": p.clave, "nombre": p.nombre_original, "tipo": p.tipo.value}
              for p in perfiles if analizable(p) and p.tipo not in {T.IDENTIFICADOR, T.TEXTO_LIBRE}
              and not (p.tipo == T.CATEGORICO and p.alta_cardinalidad)]
    for m in muestras:
        if m.clasificacion:
            salida.append({"clave": f"categoria_ia:{m.columna}", "nombre": f"Categoría de {m.nombre}",
                           "tipo": "categorico"})
            salida.append({"clave": f"sentimiento_ia:{m.columna}", "nombre": f"Sentimiento de {m.nombre}",
                           "tipo": "categorico"})
    return salida


def validar(grafico: Grafico, perfiles: list[PerfilColumna], datos: pd.DataFrame,
            muestras: list[MuestraTexto]) -> str | None:
    """Devuelve el motivo de rechazo o None si la directiva es válida."""
    por_clave = {p.clave: p for p in perfiles}
    virtuales = {c["clave"] for c in columnas_graficables(perfiles, muestras) if ":" in c["clave"]}

    def tipo_de(clave: str | None) -> str | None:
        if clave is None:
            return None
        if clave in virtuales:
            return "categorico_ia"
        perfil = por_clave.get(clave)
        if perfil is None or not analizable(perfil) or clave not in datos:
            return "invalida"
        if perfil.tipo in FECHAS:
            return "fecha"
        if _es_numerica(perfil, datos):
            return "numerica"
        if _es_categorica(perfil):
            return "categorica"
        return "invalida"

    tx, ty, tc = tipo_de(grafico.x), tipo_de(grafico.y), tipo_de(grafico.color)
    if "invalida" in (tx, ty, tc):
        return "Usa una columna que no existe, es personal o no se puede graficar"
    if "categorico_ia" in (ty, tc) or (tx == "categorico_ia" and (grafico.y or grafico.color)):
        return "Las categorías de texto solo se grafican solas, como conteo en barras"
    categoricas = {"categorica", "categorico_ia"}
    reglas = {
        "linea": tx == "fecha" and ty in {None, "numerica"},
        "barra": tx in categoricas and ty in {None, "numerica"},
        "histograma": tx == "numerica",
        "caja": (tx in categoricas and ty == "numerica") or (tx == "numerica" and ty is None),
        "dispersion": tx == "numerica" and ty == "numerica",
        "mapa_calor": tx in categoricas and ty in categoricas,
        "barras_apiladas": tx in categoricas and tc in categoricas and ty in {None, "numerica"},
    }
    if not reglas[grafico.tipo]:
        return f"Las columnas no son compatibles con un gráfico de tipo {grafico.tipo}"
    if grafico.agregacion != "conteo" and grafico.y is None and grafico.tipo in {"linea", "barra"}:
        return "Falta la columna y para esa agregación"
    return None


def _nombre(clave: str | None, perfiles: list[PerfilColumna], muestras: list[MuestraTexto]) -> str:
    if clave is None:
        return "Registros"
    for m in muestras:
        if clave == f"categoria_ia:{m.columna}":
            return f"Categoría de {m.nombre}"
        if clave == f"sentimiento_ia:{m.columna}":
            return f"Sentimiento de {m.nombre}"
    return next((p.nombre_original for p in perfiles if p.clave == clave), clave)


def _serie_virtual(clave: str, muestras: list[MuestraTexto]) -> pd.Series:
    tipo, columna = clave.split(":", 1)
    muestra = next(m for m in muestras if m.columna == columna)
    posicion = 0 if tipo == "categoria_ia" else 1
    return pd.Series([v[posicion] for v in muestra.clasificacion.values()], name=clave)


def _agregar(tabla: pd.DataFrame, por: list[str], y: str | None, agregacion: str) -> pd.Series:
    if y is None or agregacion == "conteo":
        return tabla.groupby(por, observed=True).size()
    funcion = {"suma": "sum", "promedio": "mean", "mediana": "median", "ninguna": "sum"}[agregacion]
    return tabla.groupby(por, observed=True)[y].agg(funcion)


def _top(serie: pd.Series, n: int = 10, sumable: bool = True) -> pd.Series:
    serie = serie.sort_values(ascending=False)
    if len(serie) <= n:
        return serie
    principales = serie.head(n)
    if sumable:
        principales.loc["Otros"] = serie.iloc[n:].sum()
    return principales


def _estilo(figura: go.Figure, titulo: str, x: str, y: str, moneda: bool = False) -> go.Figure:
    figura.update_layout(
        title={"text": titulo, "x": 0.01, "xanchor": "left", "font": {"size": 16}},
        separators=",.", template="simple_white", height=420,
        margin={"l": 60, "r": 24, "t": 64, "b": 56}, font={"family": "Inter, Arial", "size": 13},
        xaxis_title=x, yaxis_title=y, showlegend=figura.layout.showlegend,
    )
    if moneda:
        figura.update_yaxes(tickprefix="$", tickformat=",.0f")
    return figura


def dibujar(grafico: Grafico, perfiles: list[PerfilColumna], datos: pd.DataFrame,
            serie: SerieTemporal | None, muestras: list[MuestraTexto]) -> go.Figure:
    por_clave = {p.clave: p for p in perfiles}
    nx = _nombre(grafico.x, perfiles, muestras)
    ny = _nombre(grafico.y, perfiles, muestras)
    moneda = grafico.y is not None and grafico.y in por_clave and por_clave[grafico.y].tipo == T.MONETARIO
    agregacion = grafico.agregacion if grafico.y else "conteo"
    etiqueta_y = ny if agregacion in {"ninguna", "conteo"} and grafico.y else (
        f"{ny} ({agregacion})" if grafico.y else "Registros")

    if grafico.x.startswith(PREFIJO_IA):
        tabla = pd.DataFrame({grafico.x: _serie_virtual(grafico.x, muestras)})
    else:
        columnas = [c for c in {grafico.x, grafico.y, grafico.color} if c and not c.startswith(PREFIJO_IA)]
        tabla = datos[columnas].copy()

    if grafico.tipo == "linea":
        frecuencia = serie.frecuencia if serie and serie.fecha == grafico.x else "MS"
        tabla = tabla.dropna(subset=[grafico.x])
        remuestreo = tabla.set_index(grafico.x).resample(frecuencia)
        if grafico.y is None or agregacion == "conteo":
            valores = remuestreo.size().astype(float)
            valores = valores.where(valores > 0)
        elif agregacion == "suma":
            valores = remuestreo[grafico.y].sum(min_count=1)
        elif agregacion == "mediana":
            valores = remuestreo[grafico.y].median()
        else:
            valores = remuestreo[grafico.y].mean()
        etiquetas = [etiqueta(i, frecuencia) for i in valores.index]
        figura = go.Figure(go.Scatter(x=etiquetas, y=valores.tolist(), mode="lines+markers",
                                      line={"color": COLOR, "width": 2.5}, connectgaps=False))
        figura.update_xaxes(type="category")
        return _estilo(figura, grafico.titulo, nx, etiqueta_y, moneda)

    if grafico.tipo == "barra":
        valores = _top(_agregar(tabla.dropna(subset=[grafico.x]), [grafico.x], grafico.y, agregacion),
                       sumable=agregacion in {"conteo", "suma"})
        figura = go.Figure(go.Bar(x=[str(i) for i in valores.index], y=valores.tolist(),
                                  marker_color=COLOR))
        return _estilo(figura, grafico.titulo, nx, etiqueta_y, moneda)

    if grafico.tipo == "histograma":
        figura = go.Figure(go.Histogram(x=tabla[grafico.x].dropna(), marker_color=COLOR, nbinsx=30))
        moneda_x = por_clave[grafico.x].tipo == T.MONETARIO
        figura = _estilo(figura, grafico.titulo, nx, "Registros")
        if moneda_x:
            figura.update_xaxes(tickprefix="$", tickformat=",.0f")
        return figura

    if grafico.tipo == "caja":
        if grafico.y is None:
            figura = go.Figure(go.Box(y=tabla[grafico.x].dropna(), marker_color=COLOR, name=nx))
            return _estilo(figura, grafico.titulo, "", nx, por_clave[grafico.x].tipo == T.MONETARIO)
        tabla = tabla.dropna(subset=[grafico.x, grafico.y])
        orden = tabla[grafico.x].astype(str).value_counts().head(10).index
        figura = go.Figure([go.Box(y=tabla.loc[tabla[grafico.x].astype(str) == g, grafico.y],
                                   name=str(g), marker_color=COLOR) for g in orden])
        figura.update_layout(showlegend=False)
        return _estilo(figura, grafico.titulo, nx, ny, moneda)

    if grafico.tipo == "dispersion":
        tabla = tabla.dropna(subset=[grafico.x, grafico.y])
        if len(tabla) > 5000:
            tabla = tabla.sample(5000, random_state=1)
        figura = go.Figure(go.Scattergl(x=tabla[grafico.x], y=tabla[grafico.y], mode="markers",
                                        marker={"color": COLOR, "opacity": 0.5, "size": 6}))
        return _estilo(figura, grafico.titulo, nx, ny, moneda)

    if grafico.tipo == "mapa_calor":
        tabla = tabla.dropna(subset=[grafico.x, grafico.y]).astype(str)
        cruce = pd.crosstab(tabla[grafico.y], tabla[grafico.x])
        cruce = cruce.loc[cruce.sum(axis=1).nlargest(10).index, cruce.sum().nlargest(10).index]
        figura = go.Figure(go.Heatmap(z=cruce.values, x=list(cruce.columns), y=list(cruce.index),
                                      colorscale="Blues", hovertemplate="%{y} · %{x}: %{z}<extra></extra>"))
        return _estilo(figura, grafico.titulo, nx, ny)

    # barras_apiladas
    tabla = tabla.dropna(subset=[grafico.x, grafico.color])
    valores = _agregar(tabla, [grafico.x, grafico.color], grafico.y, agregacion).unstack(fill_value=0)
    valores = valores.loc[valores.sum(axis=1).nlargest(10).index]
    colores = valores.sum().nlargest(7).index
    figura = go.Figure([go.Bar(x=[str(i) for i in valores.index], y=valores[c].tolist(), name=str(c),
                               marker_color=PALETA[i % len(PALETA)]) for i, c in enumerate(colores)])
    figura.update_layout(barmode="stack", showlegend=True)
    return _estilo(figura, grafico.titulo, nx, etiqueta_y, moneda)


def _titulo_desde(hecho: Hecho | None, defecto: str) -> str:
    if hecho is not None and len(hecho.frase) <= 90:
        return hecho.frase.rstrip(".")
    return defecto[:90]


def automaticos(perfiles: list[PerfilColumna], datos: pd.DataFrame, serie: SerieTemporal | None,
                hechos: list[Hecho], muestras: list[MuestraTexto]) -> list[Grafico]:
    """Gráficos de respaldo: serie temporal, medida por categoría, distribución y texto."""
    graficos: list[Grafico] = []
    medidas = [p for p in perfiles if analizable(p) and p.clave in datos and _es_numerica(p, datos)]
    medidas.sort(key=lambda p: (p.tipo != T.MONETARIO, p.pct_vacios))
    categorias = [p for p in perfiles if analizable(p) and _es_categorica(p) and p.clave in datos
                  and 2 <= p.n_distintos <= 40]
    categorias.sort(key=lambda p: (p.tipo != T.CATEGORICO, not 3 <= p.n_distintos <= 12, p.pct_vacios))

    def hecho(categoria: str, columnas: set[str]) -> Hecho | None:
        candidatos = [h for h in hechos if h.categoria == categoria and columnas <= set(h.columnas)]
        return max(candidatos, key=lambda h: h.relevancia) if candidatos else None

    if serie is not None and len(serie.conteo) >= 2:
        medida = medidas[0] if medidas else None
        agregacion = serie.agregacion.get(medida.clave, "promedio") if medida else "conteo"
        h = hecho("temporal", {serie.fecha} | ({medida.clave} if medida else set()))
        defecto = f"Evolución de {'«' + medida.nombre_original + '»' if medida else 'los registros'}"
        graficos.append(Grafico(tipo="linea", x=serie.fecha, y=medida.clave if medida else None,
                                color=None, agregacion=agregacion if medida else "conteo",
                                titulo=_titulo_desde(h, defecto), hechos=[h.id] if h else []))
    if categorias:
        medida = next((m for m in medidas if m.tipo == T.MONETARIO and m.aditiva is not False), None)
        if medida is not None:
            con_hecho = [c for c in categorias if hecho("concentracion", {c.clave, medida.clave})]
            cat = con_hecho[0] if con_hecho else categorias[0]
            h = hecho("concentracion", {cat.clave, medida.clave})
            defecto = f"«{medida.nombre_original}» por «{cat.nombre_original}»"
        else:
            cat = categorias[0]
            h = hecho("descriptivo", {cat.clave})
            defecto = f"Registros por «{cat.nombre_original}»"
        graficos.append(Grafico(tipo="barra", x=cat.clave, y=medida.clave if medida else None,
                                color=None, agregacion="suma" if medida else "conteo",
                                titulo=_titulo_desde(h, defecto), hechos=[h.id] if h else []))
    if medidas:
        medida = medidas[0]
        h = hecho("descriptivo", {medida.clave})
        graficos.append(Grafico(tipo="histograma", x=medida.clave, y=None, color=None,
                                agregacion="ninguna",
                                titulo=f"Distribución de «{medida.nombre_original}»"[:90],
                                hechos=[h.id] if h else []))
    for m in muestras:
        if m.clasificacion:
            h = next((x for x in hechos if x.categoria == "texto" and m.columna in x.columnas
                      and "categoría" in x.frase), None)
            graficos.append(Grafico(tipo="barra", x=f"categoria_ia:{m.columna}", y=None, color=None,
                                    agregacion="conteo", titulo=_titulo_desde(h, f"Temas de «{m.nombre}»"),
                                    hechos=[h.id] if h else []))
    if len(graficos) < 2 and len(categorias) >= 2:
        a, b = categorias[0], categorias[1]
        graficos.append(Grafico(tipo="mapa_calor", x=a.clave, y=b.clave, color=None,
                                agregacion="conteo",
                                titulo=f"Cruce de «{a.nombre_original}» y «{b.nombre_original}»"[:90],
                                hechos=[]))
    return graficos[:6]

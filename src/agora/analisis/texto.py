"""Texto libre: Python mide, la IA clasifica y Python agrega con intervalos."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from agora import config
from agora.analisis.hechos import Libreta, formato_valor
from agora.analisis.univariado import wilson
from agora.contratos import (
    EsquemaTexto,
    PerfilColumna,
    SalidaClasificacion,
    TipoColumna,
)
from agora.ingesta.encabezados import sin_tildes
from agora.perfilado.personales import enmascarar_texto

T = TipoColumna
PALABRAS_VACIAS = set(["a", "al", "algo", "algun", "alguna", "algunas", "alguno", "algunos", "ante", "antes", "aqui", "asi", "aun", "bien", "cada", "como", "con", "contra", "cual", "cuando", "de", "del", "desde", "donde", "dos", "el", "ella", "ellas", "ellos", "en", "entre", "era", "eran", "es", "esa", "esas", "ese", "eso", "esos", "esta", "estaba", "estan", "estar", "este", "esto", "estos", "fue", "fueron", "ha", "habia", "han", "hasta", "hay", "la", "las", "le", "les", "lo", "los", "mas", "me", "mi", "mis", "mucho", "muy", "nada", "ni", "no", "nos", "nuestra", "nuestro", "o", "otra", "otro", "para", "pero", "poco", "por", "porque", "que", "quien", "se", "sea", "ser", "si", "sin", "sobre", "son", "su", "sus", "tambien", "tan", "te", "tengo", "tiene", "tienen", "todo", "todos", "tu", "un", "una", "uno", "unos", "usted", "ustedes", "y", "ya", "yo", "les", "fue", "the", "and", "of", "to", "in", "is"])


@dataclass
class MuestraTexto:
    columna: str
    nombre: str
    ids: list[int]
    textos: list[str]
    total_no_vacios: int
    estrato: str | None = None
    es_censo: bool = False
    esquema: EsquemaTexto | None = None
    clasificacion: dict[int, tuple[str, str]] = field(default_factory=dict)
    estabilidad: float | None = None


def columnas_texto(perfiles: list[PerfilColumna]) -> list[PerfilColumna]:
    return [p for p in perfiles if p.tipo == T.TEXTO_LIBRE and p.personal is None]


def hechos_metricas(libreta: Libreta, datos: pd.DataFrame, perfil: PerfilColumna) -> None:
    textos = datos[perfil.clave].dropna().astype(str)
    n = len(textos)
    if n == 0:
        return
    nombre = perfil.nombre_original
    palabras_por_texto = textos.map(lambda t: len(t.split()))
    libreta.agregar("texto", [perfil.clave], round(float(palabras_por_texto.mean()), 1), "palabras", n,
                    f"Los textos de «{nombre}» tienen en promedio "
                    f"{formato_valor(float(palabras_por_texto.mean()), 'palabras')}.", 0.35)
    cortos = int((palabras_por_texto <= 1).sum())
    if cortos:
        libreta.agregar("texto", [perfil.clave], round(100 * cortos / n, 2), "%", n,
                        f"El {formato_valor(100 * cortos / n, '%')} de los textos de «{nombre}» "
                        "tiene una sola palabra o menos.", 0.35)
    repetidos = int(textos.duplicated().sum())
    if repetidos:
        libreta.agregar("texto", [perfil.clave], repetidos, "registros", n,
                        f"{formato_valor(repetidos, 'registros')} de «{nombre}» repiten un texto anterior.",
                        0.3)
    contador: Counter = Counter()
    for texto in textos.head(20_000):
        limpio = sin_tildes(enmascarar_texto(texto) or "").lower()
        tokens = [t for t in re.findall(r"[a-zñ]{3,}", limpio) if t not in PALABRAS_VACIAS]
        contador.update(tokens)
    frecuentes = ", ".join(p for p, _ in contador.most_common(8))
    if frecuentes:
        libreta.agregar("texto", [perfil.clave], frecuentes, "", n,
                        f"Las palabras más frecuentes en «{nombre}» son: {frecuentes}.", 0.45)


def preparar_muestra(datos: pd.DataFrame, perfil: PerfilColumna,
                     perfiles: list[PerfilColumna]) -> MuestraTexto | None:
    serie = datos[perfil.clave]
    validos = serie[serie.notna() & (serie.astype(str).str.strip() != "")]
    total = len(validos)
    if total == 0:
        return None
    estrato = next((p for p in perfiles if p.tipo == T.CATEGORICO and not p.alta_cardinalidad
                    and p.personal is None and p.clave in datos and 2 <= p.n_distintos <= 12), None)
    if total <= config.TEXTO_MUESTRA:
        indices = list(validos.index)
    elif estrato is not None:
        grupos = datos.loc[validos.index, estrato.clave].fillna("(vacío)").astype(str)
        cuotas = (grupos.value_counts(normalize=True) * config.TEXTO_MUESTRA).round().astype(int)
        indices = []
        for grupo, cuota in cuotas.items():
            miembros = grupos[grupos == grupo].index
            if cuota > 0:
                indices += list(pd.Series(miembros).sample(min(cuota, len(miembros)),
                                                           random_state=config.SEMILLA))
        indices = sorted(indices)[: config.TEXTO_MUESTRA]
    else:
        indices = sorted(validos.sample(config.TEXTO_MUESTRA, random_state=config.SEMILLA).index)
    textos = [(enmascarar_texto(str(serie.loc[i])) or "")[: config.TEXTO_CARACTERES] for i in indices]
    return MuestraTexto(columna=perfil.clave, nombre=perfil.nombre_original,
                        ids=list(range(1, len(indices) + 1)), textos=textos,
                        total_no_vacios=total, estrato=estrato.clave if estrato else None,
                        es_censo=total <= config.TEXTO_MUESTRA)


def lotes(muestra: MuestraTexto, tamano: int = config.TEXTO_LOTE) -> list[list[tuple[int, str]]]:
    pares = list(zip(muestra.ids, muestra.textos))
    return [pares[i:i + tamano] for i in range(0, len(pares), tamano)]


def lote_control(muestra: MuestraTexto) -> list[tuple[int, str]]:
    rng = np.random.default_rng(config.SEMILLA)
    elegidos = sorted(rng.choice(len(muestra.ids), size=min(config.TEXTO_CONTROL, len(muestra.ids)),
                                 replace=False))
    return [(muestra.ids[i], muestra.textos[i]) for i in elegidos]


def validar_clasificacion(salida: SalidaClasificacion, enviados: list[tuple[int, str]],
                          esquema: EsquemaTexto) -> list[str]:
    """Problemas de una clasificación: ids faltantes o categorías fuera del esquema."""
    validas = {c.nombre for c in esquema.categorias} | {"Otro", "Sin contenido"}
    problemas = []
    recibidos = {t.id for t in salida.textos}
    faltan = [i for i, _ in enviados if i not in recibidos]
    if faltan:
        problemas.append(f"Faltan los textos con id {faltan[:10]}")
    fuera = sorted({t.categoria for t in salida.textos if t.categoria not in validas})
    if fuera:
        problemas.append(f"Categorías fuera del esquema: {fuera}")
    return problemas


def hechos_clasificacion(libreta: Libreta, muestra: MuestraTexto) -> None:
    if not muestra.clasificacion:
        return
    n = len(muestra.clasificacion)
    categorias = Counter(c for c, _ in muestra.clasificacion.values())
    sentimientos = Counter(s for _, s in muestra.clasificacion.values())
    advert = [] if muestra.es_censo else [
        f"Estimado sobre una muestra de {n} de {muestra.total_no_vacios} textos"]
    if muestra.estabilidad is not None and muestra.estabilidad < config.TEXTO_ESTABILIDAD_MIN:
        advert.append(f"Categorización inestable: solo {muestra.estabilidad:.0%} de coincidencia "
                      "al clasificar dos veces")
    advert.append("Categorías asignadas por IA")
    for etiqueta, origen, base in (("categoría", categorias, 0.75), ("sentimiento", sentimientos, 0.7)):
        for posicion, (valor, cantidad) in enumerate(origen.most_common(6)):
            pct = 100 * cantidad / n
            que = f"habla de «{valor}»" if etiqueta == "categoría" else f"tiene un tono {valor}"
            if muestra.es_censo:
                frase = f"El {formato_valor(pct, '%')} de los textos de «{muestra.nombre}» {que} ({cantidad} de {n})."
                detalle = "Conteo de todos los textos"
            else:
                bajo, alto = wilson(cantidad, n)
                frase = (f"Cerca del {formato_valor(pct, '%')} de los textos de «{muestra.nombre}» {que} "
                         f"(según una muestra de {n}).")
                detalle = (f"Intervalo de confianza 95 %: {formato_valor(100 * bajo, '%')} a "
                           f"{formato_valor(100 * alto, '%')}")
            libreta.agregar("texto", [muestra.columna], round(pct, 2), "%", n, frase,
                            base - 0.07 * posicion, advert, detalle=detalle)

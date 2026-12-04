"""Textos y datos de presentación en lenguaje sencillo (interfaz y exportación)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from agora.analisis.hechos import formato_valor
from agora.analisis.univariado import analizable
from agora.contratos import (
    FECHAS,
    NUMERICOS,
    SECCIONES_INFORME,
    EstadoEtapa,
    Hecho,
    SalidaRedactor,
    TipoColumna,
)

T = TipoColumna
CITA = re.compile(r"\s*\[(H-\d{3,4}(?:\s*[,;]\s*H-\d{3,4})*)\]")
UNA_CITA = re.compile(r"H-\d{3,4}")

NOMBRE_TIPO = {
    T.FECHA: "📅 Fecha", T.FECHA_HORA: "🕒 Fecha y hora", T.IDENTIFICADOR: "🔖 Código o ID",
    T.MONETARIO: "💲 Dinero", T.NUM_DISCRETO: "🔢 Cantidad (número entero)",
    T.NUM_CONTINUO: "📏 Medida (número con decimales)", T.PORCENTAJE: "％ Porcentaje",
    T.ORDINAL: "📶 Escala (de menos a más)", T.BOOLEANO: "✔️ Sí / No", T.CATEGORICO: "🏷️ Categoría",
    T.TEXTO_LIBRE: "💬 Texto libre (comentarios)", T.VACIA: "⬜ Vacía", T.CONSTANTE: "➖ Siempre igual",
    T.MIXTA: "⚠️ Mezclada (números y texto)",
}
QUE_ES = {
    T.FECHA: "Días del calendario. Sirven para ver cómo cambian las cosas en el tiempo.",
    T.FECHA_HORA: "Días con hora. Sirven para ver cambios en el tiempo y en qué horas pasan las cosas.",
    T.IDENTIFICADOR: "Un código que distingue cada registro. Se cuenta, nunca se suma ni se promedia.",
    T.MONETARIO: "Valores en dinero. Se suman y se promedian.",
    T.NUM_DISCRETO: "Números enteros, como cantidades o edades.",
    T.NUM_CONTINUO: "Medidas con decimales, como tiempos, puntajes o temperaturas.",
    T.PORCENTAJE: "Porcentajes. Se promedian, nunca se suman.",
    T.ORDINAL: "Niveles con orden, como bajo, medio y alto, o calificaciones de 1 a 5.",
    T.BOOLEANO: "Respuestas de sí o no.",
    T.CATEGORICO: "Grupos o etiquetas, como ciudades, productos o áreas.",
    T.TEXTO_LIBRE: "Frases escritas por personas. La IA las agrupa por tema y por tono.",
    T.VACIA: "No tiene datos. No se usa.",
    T.CONSTANTE: "Dice lo mismo en todas las filas. No aporta y no se usa.",
    T.MIXTA: "Mezcla números y textos. No se puede analizar hasta corregirla.",
}
TIPO_DESDE_NOMBRE = {v: k for k, v in NOMBRE_TIPO.items()}
PERSONAL = {"nombre": "Nombre de persona", "correo": "Correo", "telefono": "Teléfono",
            "documento": "Documento de identidad", "direccion": "Dirección"}
ETAPA = {
    "ingesta": "Leer tu archivo", "tipificacion": "Entender cada columna",
    "agente_1": "Agente 1 revisa la calidad", "limpieza": "Ordenar los datos",
    "motor": "Hacer los cálculos", "agente_2": "Agente 2 busca lo importante",
    "agente_3": "Agente 3 explica qué significa", "agente_4": "Agente 4 escribe el informe",
    "verificacion": "Comprobar cada cifra",
}
ICONO = {EstadoEtapa.OK: "✅", EstadoEtapa.PARCIAL: "🟡", EstadoEtapa.OMITIDA: "⚪", EstadoEtapa.ERROR: "🔴"}
CONFIANZA = {"alta": "seguro", "media": "bastante probable", "baja": "no es seguro"}


def nombre_etapa(etapa: str) -> str:
    if etapa.startswith("texto:"):
        return f"Agente 2 lee los comentarios de «{etapa.split(':', 1)[1]}»"
    return ETAPA.get(etapa, etapa)


def quitar_citas(texto: str) -> str:
    return CITA.sub("", texto).strip()


def secciones_ordenadas(informe: SalidaRedactor) -> list:
    """Secciones en el orden del informe; las que el agente nombró distinto van al final."""
    por_titulo = {s.titulo.strip().lower(): s for s in informe.secciones}
    ordenadas = [por_titulo.pop(t.lower()) for t in SECCIONES_INFORME if t.lower() in por_titulo]
    return ordenadas + list(por_titulo.values())


@dataclass
class Dato:
    etiqueta: str
    valor: str
    ayuda: str = ""


def identificacion(resultado) -> list[Dato]:
    datos = resultado.limpieza.datos
    filas = f"{len(datos):,}".replace(",", ".")
    utiles = sum(1 for p in resultado.perfiles if p.tipo not in {T.VACIA, T.CONSTANTE})
    salida = [Dato("Archivo", resultado.archivo),
              Dato("Tamaño", f"{filas} registros y {len(resultado.perfiles)} columnas ({utiles} útiles)")]
    if resultado.interprete is not None:
        dominio = resultado.interprete.salida.dominio
        salida.append(Dato("De qué trata", f"{dominio.nombre[:1].upper()}{dominio.nombre[1:]} "
                                           f"({CONFIANZA[dominio.confianza]})"))
    fechas = [p for p in resultado.perfiles if p.tipo in FECHAS and p.clave in datos]
    if fechas:
        columna = datos[fechas[0].clave].dropna()
        if len(columna):
            salida.append(Dato("Periodo", f"del {columna.min():%d/%m/%Y} al {columna.max():%d/%m/%Y}"))
    if resultado.limpieza is not None:
        salida.append(Dato("Calidad de los datos", f"{formato_valor(resultado.limpieza.calidad_archivo, '')} de 100"))
    metodo = ("4 agentes de IA (Gemini) con verificación de cifras" if resultado.modo not in {"sin_ia"}
              else "Cálculos automáticos sin IA (informe por plantilla)")
    salida.append(Dato("Cómo se hizo", metodo))
    return salida


def indicadores_clave(resultado) -> list[tuple[Dato, Hecho]]:
    """Hasta 4 cifras para las tarjetas de arriba del informe."""
    hechos = resultado.hechos
    elegidos: list[tuple[Dato, Hecho]] = []

    def agregar(hecho: Hecho | None, etiqueta: str) -> None:
        if hecho is not None and all(h.id != hecho.id for _, h in elegidos) and len(elegidos) < 4:
            elegidos.append((Dato(etiqueta, formato_valor(hecho.valor, hecho.unidad)
                                  if not isinstance(hecho.valor, str) else hecho.valor,
                                  quitar_citas(hecho.frase)), hecho))

    nombres = {p.clave: p.nombre_original for p in resultado.perfiles}
    agregar(next((h for h in hechos if h.id == "H-001"), None), "Registros analizados")
    sumas = [h for h in hechos if h.categoria == "descriptivo" and " suma " in h.frase and h.unidad == "moneda"]
    if sumas:
        agregar(max(sumas, key=lambda h: h.relevancia), f"Total de {nombres.get(sumas[0].columnas[0], '')}")
    promedios = [h for h in hechos if h.categoria == "descriptivo" and h.frase.startswith("El promedio")]
    for h in sorted(promedios, key=lambda h: -h.relevancia)[:2]:
        agregar(h, f"Promedio de {nombres.get(h.columnas[0], '')}")
    tendencias = [h for h in hechos if h.categoria == "temporal" and h.valor in {"creciente", "decreciente"}]
    if tendencias:
        agregar(max(tendencias, key=lambda h: h.relevancia), "Tendencia")
    if len(elegidos) < 4:
        for h in sorted((h for h in hechos if h.categoria == "descriptivo" and h.unidad == "%"
                         and " representa el " in h.frase), key=lambda h: -h.relevancia):
            categoria = re.search(r"«([^»]+)»", h.frase)
            if categoria and len(elegidos) < 4 and all(x.id != h.id for _, x in elegidos):
                elegidos.append((Dato(f"Lo más común en {nombres.get(h.columnas[0], '')}",
                                      f"{categoria.group(1)} ({formato_valor(h.valor, '%')})",
                                      quitar_citas(h.frase)), h))
    return elegidos


def sugerencias(resultado) -> list[str]:
    """Solo preguntas que los datos sí pueden responder (todas se resuelven con un cálculo)."""
    datos = resultado.limpieza.datos
    perfiles = [p for p in resultado.perfiles if analizable(p) and p.clave in datos]
    categorias = [p for p in perfiles if p.tipo.value in {"categorico", "ordinal"} and not p.alta_cardinalidad
                  and 2 <= datos[p.clave].nunique() <= 15]
    categorias.sort(key=lambda p: datos[p.clave].nunique())
    medidas = [p for p in perfiles if p.tipo in NUMERICOS]
    salida = []
    if len(categorias) >= 2:
        filtro, grupo = categorias[0], categorias[-1]
        valor = datos[filtro.clave].dropna().astype(str).value_counts().index[-1]
        salida.append(f"¿Qué {grupo.nombre_original} tiene más registros de «{valor}»?")
    if categorias:
        salida.append(f"¿Cuántos registros hay por {categorias[-1].nombre_original}?")
    if medidas and categorias:
        salida.append(f"¿Cuál es el promedio de {medidas[0].nombre_original} por {categorias[0].nombre_original}?")
    if resultado.motor.serie is not None:
        salida.append("¿Cómo cambia la cantidad de registros mes a mes?")
    if len(categorias) >= 2:
        salida.append(f"¿Cuántos registros hay por {categorias[0].nombre_original} "
                      f"y {categorias[1].nombre_original}?")
    if medidas and len(medidas) > 1 and categorias:
        salida.append(f"¿Cuál es el promedio de {medidas[1].nombre_original} por {categorias[-1].nombre_original}?")
    return salida[:6]

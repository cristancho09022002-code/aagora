"""Las 14 reglas de tipificación semántica, evaluadas en orden.

Gana la primera regla que se cumple sobre los valores no vacíos.
"""

from __future__ import annotations

import datetime as dt
import re
from statistics import mean

import pandas as pd

from agora import config
from agora.contratos import PerfilColumna, TipoColumna
from agora.perfilado import fechas, numeros, personales
from agora.perfilado.semantica import decidir_aditiva
from agora.perfilado.vacios import clave_texto, normalizar_vacios, tiene_pista

T = TipoColumna
BOOLEANOS = {"si", "no", "s", "n", "x", "true", "false", "verdadero", "falso", "1", "0",
             "yes", "y"}
_ALFANUM = re.compile(r"^(?=.*[a-z])(?=.*\d)[a-z0-9\-_/.#]+$", re.IGNORECASE)
_ENTERO = re.compile(r"^-?\d+$")


def escala_de(valores_clave: set[str]) -> list[str] | None:
    """Devuelve la escala ordinal conocida que contiene todos los valores."""
    if len(valores_clave) < 2:
        return None
    for escala in config.ESCALAS_ORDINALES:
        if valores_clave <= set(escala):
            return escala
    return None


def _consecutivos(valores: list[str]) -> bool:
    if not valores or not all(_ENTERO.match(v) for v in valores):
        return False
    numeros_ = sorted({int(v) for v in valores})
    if len(numeros_) < 3:
        return False
    pasos = sum(1 for a, b in zip(numeros_, numeros_[1:]) if b - a == 1)
    return pasos / (len(numeros_) - 1) >= config.UMBRAL_CONSECUTIVOS


def _es_identificador(clave: str, valores: list[str], unicos: float) -> bool:
    if unicos < config.UMBRAL_IDENTIFICADOR_UNICOS or len(valores) < 3:
        return False
    alfanumericos = sum(1 for v in valores if _ALFANUM.match(v)) / len(valores)
    ceros = sum(1 for v in valores if len(v) > 1 and v.startswith("0") and v.isdigit()) / len(valores)
    if alfanumericos >= 0.9 or ceros >= 0.5:
        return True
    if tiene_pista(clave, "identificador") and not tiene_pista(clave, "monetario"):
        return True
    return _consecutivos(valores)


def _ejemplos(valores: list[str], personal: str | None) -> list[str]:
    if personal:
        return [personales.marca(personal)]
    vistos: list[str] = []
    for v in valores:
        if v not in vistos:
            vistos.append(v)
        if len(vistos) == 5:
            break
    return [personales.enmascarar_texto(v)[:80] for v in vistos]


def tipificar_columna(serie: pd.Series, clave: str, nombre_original: str,
                      hoy: dt.date | None = None) -> PerfilColumna:
    serie, marcadores = normalizar_vacios(serie)
    total = len(serie)
    valores = [v for v in serie.tolist() if v is not None]
    n = len(valores)
    pct_vacios = round(100 * (total - n) / total, 2) if total else 100.0
    detalle: dict = {"marcadores_vacio": marcadores}
    advertencias: list[str] = []
    claves_norm = {clave_texto(v) for v in valores}
    distintos = len(set(valores))
    unicos = distintos / n if n else 0.0

    def perfil(tipo: TipoColumna, pct: float = 100.0, personal: str | None = None,
               alta: bool = False) -> PerfilColumna:
        if personal is None and tipo not in {T.VACIA, T.BOOLEANO, T.FECHA, T.FECHA_HORA,
                                             T.ORDINAL, T.PORCENTAJE}:
            personal = personales.detectar(clave, serie, alta)
        return PerfilColumna(
            clave=clave, nombre_original=nombre_original, tipo=tipo, personal=personal,
            aditiva=decidir_aditiva(clave, tipo), alta_cardinalidad=alta,
            pct_vacios=pct_vacios, pct_convertible=round(min(100.0, pct), 2),
            n_distintos=distintos, ejemplos=_ejemplos(valores, personal),
            advertencias=advertencias, detalle=detalle,
        )

    # 1-2. vacía y constante
    if n == 0:
        return perfil(T.VACIA, 0.0)
    if len(claves_norm) == 1:
        return perfil(T.CONSTANTE)
    if pct_vacios >= 95:
        advertencias.append(f"Columna casi vacía: {pct_vacios:.0f} % de vacíos")

    # 3. booleano
    if len(claves_norm) <= 2 and claves_norm <= BOOLEANOS:
        return perfil(T.BOOLEANO)

    # 4-5. fecha y fecha con hora
    pista_fecha = tiene_pista(clave, "fecha")
    es_anio = tiene_pista(clave, "anio")
    info_f = fechas.convertir(serie, permitir_numeros=pista_fecha, es_anio=es_anio, hoy=hoy)
    umbral_f = config.UMBRAL_FECHA_CON_PISTA if (pista_fecha or es_anio) else config.UMBRAL_FECHA
    if info_f.no_vacios and (info_f.convertibles + info_f.fuera_de_rango) / n >= umbral_f:
        detalle.update(orden_fecha=info_f.orden, origen_fecha=info_f.origen,
                       ambiguo=info_f.ambiguo, fuera_de_rango=info_f.fuera_de_rango)
        if info_f.ambiguo:
            advertencias.append("Fechas ambiguas (ningún día pasa de 12): se leyeron con el día primero")
        if info_f.orden == fechas.MEZCLADO:
            advertencias.append("Fechas con día y mes en distinto orden según la fila")
        if info_f.fuera_de_rango:
            advertencias.append(f"{info_f.fuera_de_rango} fechas fuera de rango (antes de 1900 o futuras)")
        if info_f.fallidos:
            advertencias.append("Valores que no son fecha: " + ", ".join(info_f.fallidos[:3]))
        tipo = T.FECHA_HORA if info_f.pct_con_hora >= config.UMBRAL_FECHA_HORA else T.FECHA
        return perfil(tipo, 100 * info_f.proporcion)

    # 6. identificador
    if _es_identificador(clave, valores, unicos):
        return perfil(T.IDENTIFICADOR, 100 * unicos)

    # Teléfonos y documentos numéricos son identificadores personales, no medidas.
    personal_previo = personales.detectar(clave, serie, False)
    if personal_previo in {"telefono", "documento"}:
        return perfil(T.IDENTIFICADOR, 100 * unicos, personal=personal_previo)

    info_n = numeros.convertir(serie)
    prop_n = info_n.proporcion
    detalle["convencion"] = info_n.convencion
    if info_n.fallidos and prop_n >= config.UMBRAL_CONVERTIBLE:
        advertencias.append(
            f"{info_n.no_vacios - info_n.convertibles} valores no convertibles a número, "
            f"por ejemplo: {', '.join(info_n.fallidos[:3])}"
        )
    if prop_n >= config.UMBRAL_CONVERTIBLE and info_n.convencion == numeros.PUNTO_MILES_SUPUESTO:
        if any("." in v or "," in v for v in valores[:500]):
            advertencias.append("Se asumió el punto como separador de miles (convención colombiana)")
    numericos = info_n.valores.dropna()

    # 7. porcentaje
    if info_n.pct_signo_porcentaje >= config.UMBRAL_CONVERTIBLE and prop_n >= config.UMBRAL_CONVERTIBLE:
        return perfil(T.PORCENTAJE, 100 * prop_n)
    if (tiene_pista(clave, "porcentaje") and prop_n >= config.UMBRAL_CONVERTIBLE
            and numericos.between(0, 100).all()):
        return perfil(T.PORCENTAJE, 100 * prop_n)

    # 8. ordinal
    escala = escala_de(claves_norm)
    if escala:
        detalle["escala"] = "|".join(escala)
        return perfil(T.ORDINAL)
    if (tiene_pista(clave, "ordinal") and prop_n == 1.0 and len(numericos)
            and (numericos % 1 == 0).all() and numericos.between(0, 10).all()):
        detalle["escala"] = "numerica"
        return perfil(T.ORDINAL)

    if prop_n >= config.UMBRAL_CONVERTIBLE:
        # 9. monetario
        if info_n.pct_moneda >= config.UMBRAL_SIMBOLO_MONEDA or tiene_pista(clave, "monetario"):
            return perfil(T.MONETARIO, 100 * prop_n)
        enteros = bool(len(numericos)) and bool((numericos % 1 == 0).all())
        # 10. discreto: enteros con nombre de cantidad. Enteros con pocos valores distintos y
        # sin nombre de medida son códigos (tipo de sociedad, municipio…): se tratan como
        # categoría, porque promediarlos no tiene sentido.
        if enteros and tiene_pista(clave, "discreto"):
            return perfil(T.NUM_DISCRETO, 100 * prop_n)
        if (enteros and numericos.nunique() <= config.MAX_DISTINTOS_DISCRETO
                and not tiene_pista(clave, "no_aditiva")):
            advertencias.append("Números enteros con pocos valores distintos: se tratan como códigos")
            return perfil(T.CATEGORICO)
        # 11. continuo
        return perfil(T.NUM_CONTINUO, 100 * prop_n)

    # 14 (antes que texto): mezcla sustancial de números y texto
    if 0.30 <= prop_n < config.UMBRAL_CONVERTIBLE:
        detalle["composicion"] = f"{prop_n:.0%} números, {1 - prop_n:.0%} texto"
        advertencias.append(
            f"Mezcla de números ({prop_n:.0%}) y texto ({1 - prop_n:.0%}); "
            f"ejemplos de texto: {', '.join(info_n.fallidos[:3])}"
        )
        return perfil(T.MIXTA, 100 * prop_n)

    # 12. texto libre
    muestra = valores[:5000]
    largo = mean(len(v) for v in muestra)
    palabras = mean(len(v.split()) for v in muestra)
    if ((largo >= config.TEXTO_LIBRE_MIN_CARACTERES or palabras >= config.TEXTO_LIBRE_MIN_PALABRAS)
            and unicos >= config.TEXTO_LIBRE_MIN_UNICOS):
        detalle.update(largo_medio=round(largo, 1), palabras_medias=round(palabras, 1))
        return perfil(T.TEXTO_LIBRE)

    # 13. categórico (con marca de alta cardinalidad si > 50 % únicos). Las variantes que
    # solo difieren en mayúsculas, tildes o espacios cuentan como un mismo valor.
    alta = len(claves_norm) / n > config.CATEGORICO_MAX_UNICOS
    if alta:
        advertencias.append("Muchos valores distintos: solo se cuentan, no se envían a la IA")
    return perfil(T.CATEGORICO, alta=alta)


def perfilar(datos: pd.DataFrame, nombres: dict[str, str],
             hoy: dt.date | None = None) -> list[PerfilColumna]:
    return [tipificar_columna(datos[c], c, nombres.get(c, c), hoy=hoy) for c in datos.columns]


# ------------------------------------------------------ validar al Agente 1
_UMBRAL_TIPO = {
    T.FECHA: config.UMBRAL_FECHA, T.FECHA_HORA: config.UMBRAL_FECHA,
    T.IDENTIFICADOR: config.UMBRAL_IDENTIFICADOR_UNICOS, T.PORCENTAJE: config.UMBRAL_CONVERTIBLE,
    T.MONETARIO: config.UMBRAL_CONVERTIBLE, T.NUM_DISCRETO: config.UMBRAL_CONVERTIBLE,
    T.NUM_CONTINUO: config.UMBRAL_CONVERTIBLE, T.BOOLEANO: 1.0, T.ORDINAL: 1.0,
}


def proporcion_para_tipo(serie: pd.Series, clave: str, tipo: TipoColumna) -> float:
    serie, _ = normalizar_vacios(serie)
    valores = [v for v in serie.tolist() if v is not None]
    if not valores:
        return 0.0
    if tipo in {T.FECHA, T.FECHA_HORA}:
        return fechas.convertir(serie, permitir_numeros=True, es_anio=tiene_pista(clave, "anio")).proporcion
    if tipo in {T.PORCENTAJE, T.MONETARIO, T.NUM_CONTINUO}:
        return numeros.convertir(serie).proporcion
    if tipo == T.NUM_DISCRETO:
        info = numeros.convertir(serie)
        return float((info.valores.dropna() % 1 == 0).sum() / len(valores))
    if tipo == T.IDENTIFICADOR:
        return len(set(valores)) / len(valores)
    if tipo == T.BOOLEANO:
        return sum(1 for v in valores if clave_texto(v) in BOOLEANOS) / len(valores)
    if tipo == T.ORDINAL:
        claves = {clave_texto(v) for v in valores}
        if escala_de(claves):
            return 1.0
        info = numeros.convertir(serie)
        enteros = info.valores.dropna()
        return float(((enteros % 1 == 0) & enteros.between(0, 10)).sum() / len(valores))
    if tipo in {T.TEXTO_LIBRE, T.CATEGORICO}:
        return 1.0
    return 0.0


def validar_ajuste(serie: pd.Series, perfil_actual: PerfilColumna,
                   tipo_propuesto: TipoColumna) -> tuple[bool, str, float]:
    """Acepta un cambio de tipo del Agente 1 si su regla no falla por más de 20 puntos."""
    if tipo_propuesto in {T.VACIA, T.CONSTANTE, T.MIXTA}:
        return False, "Ese tipo solo lo asignan las reglas", 0.0
    if tipo_propuesto == perfil_actual.tipo:
        return False, "El tipo propuesto es el mismo", 100.0
    pct = 100 * proporcion_para_tipo(serie, perfil_actual.clave, tipo_propuesto)
    requerido = 100 * _UMBRAL_TIPO.get(tipo_propuesto, 0.0) - config.TOLERANCIA_AJUSTE_AGENTE
    if pct < requerido:
        return False, f"Solo el {pct:.0f} % de los valores cumple (mínimo {requerido:.0f} %)", pct
    return True, f"El {pct:.0f} % de los valores cumple", pct


def forzar_tipo(serie: pd.Series, perfil_actual: PerfilColumna, tipo: TipoColumna,
                pct: float | None = None) -> PerfilColumna:
    """Aplica un tipo aceptado (del Agente 1 o del usuario) recalculando su detalle."""
    serie_n, _ = normalizar_vacios(serie)
    detalle = dict(perfil_actual.detalle)
    clave = perfil_actual.clave
    if tipo in {T.FECHA, T.FECHA_HORA}:
        info = fechas.convertir(serie_n, permitir_numeros=True, es_anio=tiene_pista(clave, "anio"))
        detalle.update(orden_fecha=info.orden, origen_fecha=info.origen, ambiguo=info.ambiguo)
        pct = 100 * info.proporcion if pct is None else pct
    elif tipo in {T.MONETARIO, T.NUM_DISCRETO, T.NUM_CONTINUO, T.PORCENTAJE}:
        info_n = numeros.convertir(serie_n)
        detalle["convencion"] = info_n.convencion
        pct = 100 * info_n.proporcion if pct is None else pct
    elif tipo == T.ORDINAL:
        escala = escala_de({clave_texto(v) for v in serie_n.dropna().tolist()})
        detalle["escala"] = "|".join(escala) if escala else "numerica"
    pct = 100.0 if pct is None else pct
    advertencias = perfil_actual.advertencias + [
        f"Tipo cambiado de {perfil_actual.tipo.value} a {tipo.value}"]
    return perfil_actual.model_copy(update={
        "tipo": tipo, "pct_convertible": round(min(100.0, pct), 2),
        "aditiva": decidir_aditiva(clave, tipo), "detalle": detalle,
        "alta_cardinalidad": perfil_actual.alta_cardinalidad if tipo == T.CATEGORICO else False,
        "advertencias": advertencias,
    })

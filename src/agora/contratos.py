"""Contratos de datos entre etapas y agentes (Pydantic v2).

Todos usan extra="forbid": un campo inventado por el modelo hace fallar la
validación. Los Enums se comparten entre el motor y la interfaz.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TipoColumna(str, Enum):
    VACIA = "vacia"
    CONSTANTE = "constante"
    BOOLEANO = "booleano"
    FECHA = "fecha"
    FECHA_HORA = "fecha_hora"
    IDENTIFICADOR = "identificador"
    PORCENTAJE = "porcentaje"
    ORDINAL = "ordinal"
    MONETARIO = "monetario"
    NUM_DISCRETO = "numerico_discreto"
    NUM_CONTINUO = "numerico_continuo"
    TEXTO_LIBRE = "texto_libre"
    CATEGORICO = "categorico"
    MIXTA = "mixta"


NUMERICOS = {
    TipoColumna.MONETARIO, TipoColumna.NUM_DISCRETO, TipoColumna.NUM_CONTINUO,
    TipoColumna.PORCENTAJE,
}
FECHAS = {TipoColumna.FECHA, TipoColumna.FECHA_HORA}
CATEGORIAS = {TipoColumna.CATEGORICO, TipoColumna.ORDINAL, TipoColumna.BOOLEANO}
EXCLUIDOS = {TipoColumna.VACIA, TipoColumna.CONSTANTE, TipoColumna.MIXTA}


class EstadoEtapa(str, Enum):
    OK = "ok"
    PARCIAL = "parcial"
    OMITIDA = "omitida"
    ERROR = "error"


Personal = Literal["nombre", "correo", "telefono", "documento", "direccion"]


# ------------------------------------------------------------ deterministas
class PerfilColumna(Estricto):
    clave: str
    nombre_original: str
    tipo: TipoColumna
    personal: Personal | None = None
    aditiva: bool | None = None
    alta_cardinalidad: bool = False
    pct_vacios: float = Field(ge=0, le=100)
    pct_convertible: float = Field(ge=0, le=100)
    n_distintos: int = Field(ge=0)
    ejemplos: list[str] = Field(default_factory=list, max_length=5)
    advertencias: list[str] = Field(default_factory=list)
    detalle: dict[str, str | float | int | bool | None] = Field(default_factory=dict)


class CambioRegistro(Estricto):
    etapa: str
    regla: str
    columna: str | None = None
    filas: int = 0
    ejemplos: list[str] = Field(default_factory=list)


class Hecho(Estricto):
    id: str = Field(pattern=r"^H-\d{3,4}$")
    categoria: Literal["calidad", "descriptivo", "temporal", "relacion",
                       "concentracion", "texto"]
    columnas: list[str]
    valor: float | int | str
    unidad: str
    n: int = Field(ge=0)
    frase: str
    relevancia: float = Field(ge=0, le=1)
    advertencias: list[str] = Field(default_factory=list)
    detalle: str = ""  # detalle técnico (prueba estadística); la frase va en lenguaje sencillo


class ResultadoEtapa(Estricto):
    etapa: str
    estado: EstadoEtapa
    motivo: str = ""
    segundos: float = 0.0


# ------------------------------------------------------------------ agentes
class AjusteTipo(Estricto):
    columna: str
    tipo_propuesto: TipoColumna
    justificacion: str = Field(max_length=200)


class SemanticaMedida(Estricto):
    columna: str
    aditiva: bool
    justificacion: str = Field(max_length=200)


class Problema(Estricto):
    columnas: list[str]
    severidad: Literal["alta", "media", "baja"]
    descripcion: str = Field(max_length=300)
    impacto: str = Field(max_length=200)


class SalidaAuditor(Estricto):
    ajustes_tipo: list[AjusteTipo]
    semantica_medidas: list[SemanticaMedida]
    problemas: list[Problema] = Field(max_length=10)
    resumen: str = Field(max_length=600)


class Hallazgo(Estricto):
    titulo: str = Field(max_length=100)
    explicacion: str = Field(max_length=500)
    hechos: list[str] = Field(min_length=1)
    limitaciones: list[str]


class SalidaAnalista(Estricto):
    hallazgos: list[Hallazgo] = Field(min_length=1, max_length=8)
    datos_insuficientes: list[str]


class Categoria(Estricto):
    nombre: str = Field(max_length=40)
    definicion: str = Field(max_length=150)


class EsquemaTexto(Estricto):
    categorias: list[Categoria] = Field(min_length=3, max_length=9)


class Clasificado(Estricto):
    id: int
    categoria: str
    sentimiento: Literal["positivo", "neutro", "negativo"]


class SalidaClasificacion(Estricto):
    textos: list[Clasificado]


class Dominio(Estricto):
    nombre: str
    columnas_evidencia: list[str] = Field(min_length=1)
    confianza: Literal["alta", "media", "baja"]


class Implicacion(Estricto):
    hallazgo: str
    significado: str = Field(max_length=400)
    clase: Literal["riesgo", "oportunidad", "alerta_calidad"]
    prioridad: Literal["alta", "media", "baja"]
    hechos: list[str] = Field(min_length=1)


class SalidaInterprete(Estricto):
    dominio: Dominio
    implicaciones: list[Implicacion]
    preguntas_abiertas: list[str] = Field(max_length=5)


TipoGrafico = Literal["barra", "linea", "histograma", "caja", "dispersion",
                      "mapa_calor", "barras_apiladas"]


class Grafico(Estricto):
    tipo: TipoGrafico
    x: str
    y: str | None
    color: str | None
    agregacion: Literal["suma", "promedio", "conteo", "mediana", "ninguna"]
    titulo: str = Field(max_length=90)
    hechos: list[str]


class Recomendacion(Estricto):
    accion: str = Field(max_length=250)
    prioridad: Literal["alta", "media", "baja"]
    plazo: Literal["corto", "mediano"] = "corto"
    hechos: list[str] = Field(min_length=1)


SECCIONES_INFORME = ["Calidad de los datos", "Resultados principales",
                     "Interpretación: riesgos y oportunidades", "Conclusiones", "Limitaciones"]


class Seccion(Estricto):
    titulo: str
    parrafos: list[str]


class SalidaRedactor(Estricto):
    titulo: str = Field(max_length=100)
    resumen_ejecutivo: str = Field(max_length=900)
    secciones: list[Seccion]
    recomendaciones: list[Recomendacion] = Field(min_length=1, max_length=6)
    graficos: list[Grafico] = Field(min_length=0, max_length=6)
    limitaciones: list[str]


# ------------------------------------------------- consultas y simulaciones
class Tolerante(BaseModel):
    """Contratos del chat: aceptan pequeñas variaciones del modelo sin perder la respuesta.

    Los null se reemplazan por el valor por defecto, los textos largos se
    recortan, los nombres se pasan a minúsculas y los campos extra se ignoran.
    La validación de columnas y valores la hace Python al ejecutar la consulta.
    """

    model_config = ConfigDict(extra="ignore")

    @model_validator(mode="before")
    @classmethod
    def _limpiar(cls, datos):
        if not isinstance(datos, dict):
            return datos
        datos = {k: v for k, v in datos.items() if v is not None or k in _ACEPTA_NULL}
        for nombre, campo in cls.model_fields.items():
            valor = datos.get(nombre)
            limite = next((getattr(m, "max_length", None) for m in campo.metadata
                           if getattr(m, "max_length", None)), None)
            if isinstance(valor, str):
                if nombre in _MINUSCULAS:
                    valor = _SINONIMOS.get(valor.strip().lower(), valor.strip().lower())
                if limite and len(valor) > limite:
                    valor = valor[:limite - 1].rsplit(" ", 1)[0] + "…"
                datos[nombre] = valor
            elif isinstance(valor, list) and limite and len(valor) > limite:
                datos[nombre] = valor[:limite]
            elif nombre == "limite" and isinstance(valor, (int, float)):
                datos[nombre] = int(min(20, max(1, valor)))
        return datos


_ACEPTA_NULL = {"medida", "por_periodo"}
_MINUSCULAS = {"operador", "agregacion", "por_periodo", "orden"}
_SINONIMOS = {"año": "anio", "ano": "anio", "count": "conteo", "sum": "suma", "mean": "promedio",
              "average": "promedio", "avg": "promedio", "media": "promedio", "median": "mediana",
              "min": "minimo", "mínimo": "minimo", "max": "maximo", "máximo": "maximo",
              "month": "mes", "year": "anio", "week": "semana", "day": "dia", "día": "dia",
              "quarter": "trimestre", "equals": "igual", "=": "igual", "==": "igual",
              "!=": "distinto", ">": "mayor", "<": "menor", "between": "entre", "contains": "contiene",
              "descendente": "desc", "ascendente": "asc"}


class Filtro(Tolerante):
    columna: str
    operador: Literal["igual", "distinto", "mayor", "menor", "entre", "contiene"]
    valores: list[str | float] = Field(min_length=1, max_length=20)


class Consulta(Tolerante):
    medida: str | None = None  # None = contar registros
    agregacion: Literal["conteo", "suma", "promedio", "mediana", "minimo", "maximo"] = "conteo"
    agrupar_por: list[str] = Field(default_factory=list, max_length=2)
    por_periodo: Literal["dia", "semana", "mes", "trimestre", "anio"] | None = None
    filtros: list[Filtro] = Field(default_factory=list, max_length=4)
    orden: Literal["desc", "asc"] = "desc"
    limite: int = Field(default=10, ge=1, le=20)


class PlanConsulta(Tolerante):
    respondible: bool
    motivo: str = Field(default="", max_length=400)  # si no se puede responder con los datos
    consultas: list[Consulta] = Field(default_factory=list, max_length=3)


class RespuestaChat(Tolerante):
    respuesta: str = Field(max_length=1200)
    hechos: list[str] = Field(default_factory=list)

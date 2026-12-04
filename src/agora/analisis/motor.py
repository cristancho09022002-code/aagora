"""Orquesta el motor analítico determinista.

Cada análisis corre aislado: si uno falla, los demás continúan y el error
queda en las advertencias (degradar, nunca caer).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from agora.analisis import relaciones, temporal, texto, univariado
from agora.analisis.hechos import Libreta
from agora.analisis.temporal import SerieTemporal
from agora.analisis.texto import MuestraTexto
from agora.contratos import PerfilColumna
from agora.ingesta.lector import ResultadoIngesta
from agora.limpieza.reglas import ResultadoLimpieza


@dataclass
class ResultadoMotor:
    libreta: Libreta
    serie: SerieTemporal | None
    muestras: list[MuestraTexto] = field(default_factory=list)
    advertencias: list[str] = field(default_factory=list)
    errores: list[str] = field(default_factory=list)


def analizar(ingesta: ResultadoIngesta, perfiles: list[PerfilColumna],
             limpieza: ResultadoLimpieza) -> ResultadoMotor:
    libreta = Libreta()
    datos = limpieza.datos
    resultado = ResultadoMotor(libreta=libreta, serie=None)

    def paso(nombre: str, funcion, *args):
        try:
            return funcion(*args)
        except Exception as error:  # noqa: BLE001 - se registra y se continúa
            resultado.errores.append(f"{nombre}: {type(error).__name__}: {error}")
            return None

    paso("calidad", univariado.hechos_calidad, libreta, ingesta, perfiles, limpieza)
    paso("columnas", univariado.hechos_columnas, libreta, datos, perfiles)
    paso("concentración", univariado.hechos_concentracion, libreta, datos, perfiles)
    resultado.serie = paso("serie temporal", temporal.construir_serie, datos, perfiles)
    resultado.advertencias += paso("temporal", temporal.hechos_temporales, libreta,
                                   resultado.serie, perfiles) or []
    paso("relaciones", relaciones.hechos_relaciones, libreta, datos, perfiles, resultado.serie)
    for perfil in texto.columnas_texto(perfiles)[:2]:
        paso(f"texto {perfil.clave}", texto.hechos_metricas, libreta, datos, perfil)
        muestra = paso(f"muestra {perfil.clave}", texto.preparar_muestra, datos, perfil, perfiles)
        if muestra is not None:
            resultado.muestras.append(muestra)
    return resultado

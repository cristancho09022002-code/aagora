"""Simulaciones «¿Qué pasaría si…?» para cualquier base de datos.

Se cambia una medida en un porcentaje, en todos los registros o solo en un
grupo, y se recalcula a nivel de registro (así los promedios quedan bien
ponderados). Son escenarios hipotéticos: no predicen el futuro.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from agora.analisis.hechos import formato_valor
from agora.analisis.univariado import unidad_de
from agora.contratos import PerfilColumna
from agora.perfilado.vacios import clave_texto

ESCENARIOS = {"Conservador": 5.0, "Moderado": 15.0, "Optimista": 30.0}


@dataclass
class Escenario:
    nombre: str
    cambio_pct: float
    valor: float
    variacion_pct: float | None


@dataclass
class ResultadoSimulacion:
    medida: str
    nombre_medida: str
    agregacion: str
    unidad: str
    base: float
    escenarios: list[Escenario]
    por_grupo: pd.DataFrame | None = None
    grupo: str | None = None
    valores_grupo: list[str] = field(default_factory=list)
    registros_afectados: int = 0
    registros: int = 0

    def frase(self, escenario: Escenario) -> str:
        donde = (f" solo en «{', '.join(self.valores_grupo)}»" if self.valores_grupo else "")
        verbo = "sube" if escenario.cambio_pct > 0 else "baja"
        cambio = (f" ({formato_valor(escenario.variacion_pct, '%')})"
                  if escenario.variacion_pct is not None else "")
        return (f"Si «{self.nombre_medida}» {verbo} {formato_valor(abs(escenario.cambio_pct), '%')}{donde}, "
                f"el {self.agregacion} general pasaría de {formato_valor(self.base, self.unidad)} a "
                f"{formato_valor(escenario.valor, self.unidad)}{cambio}.")


def simular(datos: pd.DataFrame, medida: PerfilColumna, direccion: int = -1,
            grupo: PerfilColumna | None = None, valores_grupo: list[str] | None = None,
            personalizado: float | None = None) -> ResultadoSimulacion:
    """`direccion` = -1 para reducir, +1 para aumentar."""
    columna = datos[medida.clave].astype(float)
    sumar = medida.aditiva is True or (medida.aditiva is None and medida.tipo.value == "monetario")
    agregar = (lambda s: float(s.sum())) if sumar else (lambda s: float(s.mean()))
    mascara = pd.Series(True, index=datos.index)
    if grupo is not None and valores_grupo:
        claves = {clave_texto(v) for v in valores_grupo}
        mascara = datos[grupo.clave].map(lambda v: clave_texto(str(v)) in claves if pd.notna(v) else False)
    base = agregar(columna.dropna())
    cambios = dict(ESCENARIOS)
    if personalizado is not None:
        cambios = {"Personalizado": abs(personalizado)}
    escenarios = []
    simuladas = {}
    for nombre, pct in cambios.items():
        factor = 1 + direccion * pct / 100
        nueva = columna.where(~mascara, columna * factor)
        valor = agregar(nueva.dropna())
        variacion = 100 * (valor - base) / abs(base) if base else None
        escenarios.append(Escenario(nombre, direccion * pct, valor, variacion))
        simuladas[nombre] = nueva
    por_grupo = None
    if grupo is not None:
        tabla = pd.DataFrame({"grupo": datos[grupo.clave].astype(str), "Actual": columna})
        for nombre, nueva in simuladas.items():
            tabla[nombre] = nueva
        funcion = "sum" if sumar else "mean"
        por_grupo = tabla.groupby("grupo").agg(funcion).sort_values("Actual", ascending=False).head(10)
        por_grupo.index.name = grupo.nombre_original
    return ResultadoSimulacion(
        medida=medida.clave, nombre_medida=medida.nombre_original,
        agregacion="total" if sumar else "promedio", unidad=unidad_de(medida), base=base,
        escenarios=escenarios, por_grupo=por_grupo, grupo=grupo.clave if grupo else None,
        valores_grupo=list(valores_grupo or []), registros_afectados=int(mascara.sum()),
        registros=int(columna.notna().sum()))

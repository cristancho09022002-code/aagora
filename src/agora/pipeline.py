"""Pipeline completo de Ágora con estados por etapa y registro de ejecución."""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import plotly.graph_objects as go

from agora import config
from agora.agentes import red
from agora.agentes.llm import ClienteCrewAI, ClienteLLM, ErrorLLM
from agora.agentes.red import ResultadoAgente
from agora.analisis.motor import ResultadoMotor, analizar
from agora.analisis.univariado import analizable
from agora.contratos import (
    EstadoEtapa,
    Grafico,
    PerfilColumna,
    ResultadoEtapa,
    SalidaAuditor,
    SalidaRedactor,
    TipoColumna,
)
from agora.graficos import plotly_render
from agora.ingesta.lector import ResultadoIngesta, leer_archivo
from agora.limpieza.reglas import ResultadoLimpieza, limpiar
from agora.perfilado.tipos import forzar_tipo, perfilar, validar_ajuste

Progreso = Callable[[ResultadoEtapa], None]


@dataclass
class GraficoListo:
    directiva: Grafico
    figura: go.Figure | None
    origen: str  # agente | respaldo
    rechazo: str | None = None


@dataclass
class ResultadoAgora:
    archivo: str
    modo: str
    ingesta: ResultadoIngesta
    perfiles_reglas: list[PerfilColumna]
    perfiles: list[PerfilColumna]
    ajustes: list[dict] = field(default_factory=list)
    auditor: ResultadoAgente | None = None
    limpieza: ResultadoLimpieza | None = None
    motor: ResultadoMotor | None = None
    analista: ResultadoAgente | None = None
    interprete: ResultadoAgente | None = None
    redactor: ResultadoAgente | None = None
    graficos: list[GraficoListo] = field(default_factory=list)
    etapas: list[ResultadoEtapa] = field(default_factory=list)
    carpeta_run: Path | None = None
    cliente: ClienteLLM | None = None

    @property
    def informe(self) -> SalidaRedactor | None:
        return self.redactor.salida if self.redactor else None

    @property
    def hechos(self):
        return self.motor.libreta.hechos if self.motor else []


def cliente_por_defecto() -> ClienteLLM | None:
    """Cliente real si hay modelo y clave en .env; si no, modo sin IA."""
    try:
        return ClienteCrewAI()
    except ErrorLLM:
        return None


class _Cronometro:
    def __init__(self, resultado: ResultadoAgora, progreso: Progreso | None):
        self.resultado, self.progreso = resultado, progreso

    def registrar(self, etapa: str, estado: EstadoEtapa, motivo: str, inicio: float) -> None:
        item = ResultadoEtapa(etapa=etapa, estado=estado, motivo=motivo[:400],
                              segundos=round(time.time() - inicio, 2))
        self.resultado.etapas = [e for e in self.resultado.etapas if e.etapa != etapa] + [item]
        if self.progreso:
            self.progreso(item)


def _aplicar_auditor(resultado: ResultadoAgora, salida: SalidaAuditor) -> list[PerfilColumna]:
    datos = resultado.ingesta.datos
    perfiles = {p.clave: p for p in resultado.perfiles_reglas}
    for ajuste in salida.ajustes_tipo:
        perfil = perfiles.get(ajuste.columna)
        if perfil is None:
            resultado.ajustes.append({"columna": ajuste.columna, "origen": "agente_1", "aceptado": False,
                                      "motivo": "La columna no existe", "propuesto": ajuste.tipo_propuesto.value})
            continue
        if perfil.personal:
            resultado.ajustes.append({"columna": ajuste.columna, "origen": "agente_1", "aceptado": False,
                                      "motivo": "Columna con datos personales", "propuesto": ajuste.tipo_propuesto.value})
            continue
        aceptado, motivo, pct = validar_ajuste(datos[perfil.clave], perfil, ajuste.tipo_propuesto)
        resultado.ajustes.append({"columna": ajuste.columna, "origen": "agente_1", "aceptado": aceptado,
                                  "motivo": motivo, "anterior": perfil.tipo.value,
                                  "propuesto": ajuste.tipo_propuesto.value,
                                  "justificacion": ajuste.justificacion})
        if aceptado:
            perfiles[perfil.clave] = forzar_tipo(datos[perfil.clave], perfil, ajuste.tipo_propuesto, pct)
    numericos = {TipoColumna.MONETARIO, TipoColumna.NUM_DISCRETO, TipoColumna.NUM_CONTINUO}
    for semantica in salida.semantica_medidas:
        perfil = perfiles.get(semantica.columna)
        if perfil is not None and perfil.tipo in numericos and perfil.aditiva != semantica.aditiva:
            perfiles[perfil.clave] = perfil.model_copy(update={"aditiva": semantica.aditiva})
            resultado.ajustes.append({"columna": perfil.clave, "origen": "agente_1", "aceptado": True,
                                      "motivo": "Semántica de la medida",
                                      "propuesto": "aditiva" if semantica.aditiva else "no aditiva",
                                      "justificacion": semantica.justificacion})
    return list(perfiles.values())


def _graficos(resultado: ResultadoAgora) -> None:
    motor, perfiles = resultado.motor, resultado.perfiles
    datos = resultado.limpieza.datos
    respaldo = plotly_render.automaticos(perfiles, datos, motor.serie, resultado.hechos, motor.muestras)
    propuestos = resultado.informe.graficos if resultado.informe else []
    listos: list[GraficoListo] = []
    origen = "respaldo" if (resultado.redactor and resultado.redactor.respaldo) else "agente"
    for g in propuestos:
        motivo = plotly_render.validar(g, perfiles, datos, motor.muestras)
        figura = None
        if motivo is None:
            try:
                figura = plotly_render.dibujar(g, perfiles, datos, motor.serie, motor.muestras)
            except Exception as error:  # noqa: BLE001
                motivo = f"No se pudo dibujar: {error}"
        listos.append(GraficoListo(g, figura, origen, motivo))
    usados = {(x.directiva.tipo, x.directiva.x, x.directiva.y) for x in listos if x.figura is not None}
    if len(usados) < 2:
        for g in respaldo:
            if sum(x.figura is not None for x in listos) >= 2:
                break
            if (g.tipo, g.x, g.y) in usados:
                continue
            try:
                listos.append(GraficoListo(g, plotly_render.dibujar(g, perfiles, datos, motor.serie,
                                                                    motor.muestras), "respaldo"))
            except Exception as error:  # noqa: BLE001
                listos.append(GraficoListo(g, None, "respaldo", f"No se pudo dibujar: {error}"))
    resultado.graficos = listos


def _desde_limpieza(resultado: ResultadoAgora, cliente: ClienteLLM | None, crono: _Cronometro) -> None:
    inicio = time.time()
    resultado.limpieza = limpiar(resultado.ingesta.datos, resultado.perfiles)
    crono.registrar("limpieza", EstadoEtapa.OK,
                    f"{len(resultado.limpieza.registro)} reglas aplicadas", inicio)

    inicio = time.time()
    resultado.motor = analizar(resultado.ingesta, resultado.perfiles, resultado.limpieza)
    motor = resultado.motor
    estado = EstadoEtapa.PARCIAL if motor.errores else EstadoEtapa.OK
    crono.registrar("motor", estado, "; ".join(motor.errores + motor.advertencias)
                    or f"{len(motor.libreta.hechos)} hechos calculados", inicio)

    for muestra in motor.muestras:
        inicio = time.time()
        estado, motivo = red.ejecutar_texto(cliente, muestra, motor.libreta)
        crono.registrar(f"texto:{muestra.columna}", estado, motivo, inicio)

    hechos = motor.libreta.hechos
    columnas = {p.clave for p in resultado.perfiles}
    salida_auditor = resultado.auditor.salida

    inicio = time.time()
    resultado.analista = red.ejecutar_analista(cliente, hechos, salida_auditor, columnas)
    crono.registrar("agente_2", resultado.analista.estado, resultado.analista.motivo or "Hallazgos verificados", inicio)

    inicio = time.time()
    resultado.interprete = red.ejecutar_interprete(cliente, hechos, resultado.perfiles, salida_auditor,
                                                   resultado.analista.salida, columnas)
    crono.registrar("agente_3", resultado.interprete.estado,
                    resultado.interprete.motivo or "Interpretación verificada", inicio)

    inicio = time.time()
    graficables = plotly_render.columnas_graficables(resultado.perfiles, motor.muestras)
    graficables_claves = columnas | {g["clave"] for g in graficables}
    respaldo_graficos = plotly_render.automaticos(resultado.perfiles, resultado.limpieza.datos,
                                                  motor.serie, hechos, motor.muestras)
    resultado.redactor = red.ejecutar_redactor(
        cliente, hechos, resultado.perfiles, salida_auditor, resultado.analista.salida,
        resultado.interprete.salida, graficables, respaldo_graficos, graficables_claves)
    crono.registrar("agente_4", resultado.redactor.estado, resultado.redactor.motivo or "Informe verificado", inicio)

    inicio = time.time()
    _graficos(resultado)
    rechazados = [g for g in resultado.graficos if g.rechazo]
    pendientes = sum(len(a.observaciones_finales) for a in (resultado.analista, resultado.interprete,
                                                             resultado.redactor) if a)
    estado = EstadoEtapa.OK if not pendientes else EstadoEtapa.PARCIAL
    crono.registrar("verificacion", estado,
                    f"{pendientes} problemas sin resolver; {len(rechazados)} gráficos descartados", inicio)


def ejecutar(ruta: str | Path, nombre: str | None = None, cliente: ClienteLLM | None | str = "auto",
             hoja: str | None = None, progreso: Progreso | None = None, guardar: bool = True,
             hoy: dt.date | None = None) -> ResultadoAgora:
    """Ejecuta Ágora completo sobre un archivo.

    `cliente="auto"` usa Gemini si está configurado en .env; `None` fuerza el
    modo sin IA; un ClienteSimulado sirve para pruebas.
    """
    if cliente == "auto":
        cliente = cliente_por_defecto()
    nombre = nombre or Path(ruta).name
    inicio = time.time()
    ingesta = leer_archivo(ruta, hoja=hoja, nombre=nombre)
    resultado = ResultadoAgora(archivo=nombre, modo=_modo(cliente), ingesta=ingesta,
                               perfiles_reglas=[], perfiles=[], cliente=cliente)
    crono = _Cronometro(resultado, progreso)
    detalle = [f"{len(ingesta.datos):,} filas".replace(",", "."), f"{len(ingesta.datos.columns)} columnas"]
    if ingesta.separador:
        detalle.append(f"separador «{ingesta.separador}»")
    if ingesta.hoja:
        detalle.append(f"hoja «{ingesta.hoja}»")
    crono.registrar("ingesta", EstadoEtapa.OK, ", ".join(detalle), inicio)

    inicio = time.time()
    resultado.perfiles_reglas = perfilar(ingesta.datos, ingesta.nombres_originales, hoy=hoy)
    resultado.perfiles = list(resultado.perfiles_reglas)
    crono.registrar("tipificacion", EstadoEtapa.OK,
                    f"{sum(analizable(p) for p in resultado.perfiles)} columnas analizables", inicio)

    inicio = time.time()
    resultado.auditor = red.ejecutar_auditor(cliente, resultado.perfiles_reglas, ingesta.registro)
    resultado.perfiles = _aplicar_auditor(resultado, resultado.auditor.salida)
    aceptados = sum(1 for a in resultado.ajustes if a["aceptado"])
    crono.registrar("agente_1", resultado.auditor.estado,
                    resultado.auditor.motivo or f"{aceptados} ajustes aceptados de {len(resultado.ajustes)}",
                    inicio)

    _desde_limpieza(resultado, cliente, crono)
    if guardar:
        guardar_run(resultado)
    return resultado


def reanudar(anterior: ResultadoAgora, tipos_usuario: dict[str, TipoColumna],
             progreso: Progreso | None = None, guardar: bool = True) -> ResultadoAgora:
    """Vuelve a correr desde la limpieza con tipos corregidos por el usuario."""
    perfiles = {p.clave: p for p in anterior.perfiles}
    ajustes = list(anterior.ajustes)
    for clave, tipo in tipos_usuario.items():
        if clave in perfiles and perfiles[clave].tipo != tipo:
            ajustes.append({"columna": clave, "origen": "usuario", "aceptado": True,
                            "motivo": "Cambio manual", "anterior": perfiles[clave].tipo.value,
                            "propuesto": tipo.value})
            perfiles[clave] = forzar_tipo(anterior.ingesta.datos[clave], perfiles[clave], tipo)
    resultado = ResultadoAgora(archivo=anterior.archivo, modo=anterior.modo, ingesta=anterior.ingesta,
                               perfiles_reglas=anterior.perfiles_reglas, perfiles=list(perfiles.values()),
                               ajustes=ajustes, auditor=anterior.auditor, cliente=anterior.cliente,
                               etapas=[e for e in anterior.etapas
                                       if e.etapa in {"ingesta", "tipificacion", "agente_1"}])
    _desde_limpieza(resultado, anterior.cliente, _Cronometro(resultado, progreso))
    if guardar:
        guardar_run(resultado)
    return resultado


def _modo(cliente) -> str:
    if cliente is None:
        return "sin_ia"
    return getattr(cliente, "nombre", "ia")


# ---------------------------------------------------------- registro (runs/)
def guardar_run(resultado: ResultadoAgora, carpeta: Path | None = None) -> Path:
    """Guarda hechos, prompts (ya enmascarados) y respuestas; nunca el archivo original."""
    base = carpeta or config.CARPETA_RUNS
    marca = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    limpio = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(resultado.archivo).stem)[:40]
    destino = Path(base) / f"{marca}_{limpio}"
    sufijo = 1
    while destino.exists():
        sufijo += 1
        destino = Path(base) / f"{marca}_{limpio}_{sufijo}"
    destino.mkdir(parents=True)

    def escribir(nombre: str, contenido) -> None:
        (destino / nombre).write_text(json.dumps(contenido, ensure_ascii=False, indent=2, default=str),
                                      encoding="utf-8")

    escribir("resumen.json", {
        "archivo": resultado.archivo, "modo": resultado.modo, "fecha": marca,
        "filas": len(resultado.limpieza.datos) if resultado.limpieza else None,
        "etapas": [e.model_dump(mode="json") for e in resultado.etapas],
        "tipos": {p.clave: p.tipo.value for p in resultado.perfiles},
        "ajustes": resultado.ajustes,
    })
    escribir("perfiles.json", [p.model_dump(mode="json") for p in resultado.perfiles])
    escribir("hechos.json", [h.model_dump(mode="json") for h in resultado.hechos])
    escribir("registro_cambios.json",
             [r.model_dump(mode="json") for r in resultado.ingesta.registro
              + (resultado.limpieza.registro if resultado.limpieza else [])])
    verificador = {}
    for nombre in ("analista", "interprete", "redactor"):
        agente = getattr(resultado, nombre)
        if agente is None:
            continue
        verificador[nombre] = {
            "estado": agente.estado.value, "motivo": agente.motivo, "respaldo": agente.respaldo,
            "corregido": agente.corregido,
            "iniciales": [o.__dict__ for o in agente.observaciones],
            "finales": [o.__dict__ for o in agente.observaciones_finales],
        }
        escribir(f"salida_{nombre}.json", agente.salida.model_dump(mode="json"))
    if resultado.auditor:
        escribir("salida_auditor.json", resultado.auditor.salida.model_dump(mode="json"))
    escribir("verificador.json", verificador)
    escribir("graficos.json", [{"directiva": g.directiva.model_dump(mode="json"), "origen": g.origen,
                                "rechazo": g.rechazo} for g in resultado.graficos])
    if resultado.cliente is not None:
        with (destino / "llamadas.jsonl").open("w", encoding="utf-8") as archivo:
            for llamada in resultado.cliente.llamadas:
                archivo.write(json.dumps(llamada.__dict__, ensure_ascii=False) + "\n")
    resultado.carpeta_run = destino
    return destino

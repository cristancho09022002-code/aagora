"""Agente Consultor: responde preguntas de la persona sobre sus datos.

Pregunta → el agente arma un plan declarativo de consultas → Python las
ejecuta y crea hechos nuevos → el agente responde citándolos → el
verificador comprueba cada cifra. Si la pregunta no se puede responder con
los datos, lo dice y explica qué datos harían falta.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from agora.agentes import prompts
from agora.agentes.llm import ClienteLLM, ErrorLLM
from agora.agentes.red import ResultadoAgente, con_verificacion
from agora.analisis.consultas import (
    ErrorConsulta,
    ResultadoConsulta,
    catalogo_para_preguntas,
    ejecutar,
)
from agora.analisis.hechos import ordenar_por_relevancia
from agora.contratos import Consulta, EstadoEtapa, Filtro, PlanConsulta, RespuestaChat
from agora.ingesta.encabezados import sin_tildes
from agora.perfilado.vacios import clave_texto


@dataclass
class RespuestaPregunta:
    pregunta: str
    texto: str
    resultados: list[ResultadoConsulta] = field(default_factory=list)
    no_respondible: str = ""
    errores: list[str] = field(default_factory=list)
    agente: ResultadoAgente | None = None
    aviso_ia: str = ""  # por qué la IA no respondió y se usó la respuesta automática


# ----------------------------------------------------------------- respaldos
_CAUSA = re.compile(r"\b(por que|porque|factor\w*|causa\w*|provoc\w*|motiv\w*|razon\w*|explica\w*)\b")
_IMPACTO = re.compile(r"\b(impacto|cost\w*|perdida\w*|dinero|financier\w*|economic\w*|presupuest\w*)\b")
_COMO = re.compile(r"\b(como se puede|como podemos|como puedo|como deberia\w*|que hacer|que debemos|"
                   r"procedimiento\w*|rastrear|prevenir|evitar|mitigar|plan de)\b")
_PERIODO = re.compile(r"\b(por mes|mensual\w*|meses|mes|tendencia|evolucion|en el tiempo)\b")

MOTIVO_COMO = ("Esta pregunta es sobre cómo hacer algo (un procedimiento o una decisión), y eso no está en "
               "los datos: el archivo solo registra lo que pasó. La puede responder el equipo responsable o "
               "una persona experta en el tema.")
MOTIVO_CAUSA = ("El archivo dice qué pasó, cuándo y dónde, pero no por qué pasó. Para conocer las causas "
                "habría que revisar los casos uno por uno o preguntar al equipo responsable.")
MOTIVO_IMPACTO = ("El archivo no tiene columnas de dinero, costos o pérdidas, así que no se puede medir el "
                  "impacto financiero. Haría falta registrar, por ejemplo, el costo o el tiempo perdido en "
                  "cada caso.")


def _normal(texto: str) -> str:
    return sin_tildes(str(texto)).lower().replace("_", " ").replace("-", " ")


def _menciona(nombre: str, clave: str, texto: str) -> bool:
    completo = _normal(clave_texto(nombre))
    if completo in texto or clave.replace("_", " ") in texto:
        return True
    partes = [t for t in completo.split() if len(t) >= 5]
    return bool(partes) and all(re.search(r"\b" + re.escape(t[:-1]), texto) for t in partes)


def _valor_mencionado(valores: list[str], texto: str) -> str | None:
    for valor in valores:
        normal = _normal(valor).strip()
        if len(normal) < 4:
            continue
        raiz = normal if len(normal) <= 5 else normal[:-2]
        if re.search(r"\b" + re.escape(raiz), texto):
            return valor
    return None


def plan_respaldo(pregunta: str, columnas: list[dict], **_) -> PlanConsulta:
    """Plan por palabras clave, para modo de prueba o si el agente falla."""
    texto = _normal(pregunta)
    numericas = [c for c in columnas if "se_suma" in c and _menciona(c["nombre"], c["clave"], texto)]
    categorias = [c for c in columnas if "valores" in c and _menciona(c["nombre"], c["clave"], texto)]
    filtros = []
    for c in columnas:
        if "valores" in c and c not in categorias:
            valor = _valor_mencionado(c["valores"], texto)
            if valor is not None:
                filtros.append(Filtro(columna=c["clave"], operador="igual", valores=[valor]))
    periodo = "mes" if _PERIODO.search(texto) else None
    hay_dinero = any(c.get("tipo") == "moneda" for c in columnas)

    motivo = ""
    if _COMO.search(texto):
        motivo = MOTIVO_COMO
    elif _IMPACTO.search(texto) and not hay_dinero:
        motivo = MOTIVO_IMPACTO
    elif _CAUSA.search(texto):
        motivo = MOTIVO_CAUSA

    if not (numericas or categorias or filtros or periodo):
        if motivo:
            return PlanConsulta(respondible=False, motivo=motivo)
        nombres = ", ".join(f"«{c['nombre']}»" for c in columnas[:8])
        return PlanConsulta(respondible=False, motivo=(
            f"No encontré en tu pregunta ninguna columna del archivo. Las columnas son: {nombres}. "
            "Prueba nombrando una de ellas o usa la consulta guiada."))
    medida = numericas[0] if numericas else None
    agregacion = "conteo" if medida is None else ("suma" if medida.get("se_suma") else "promedio")
    if medida is not None and re.search(r"\b(promedio|media)\b", texto):
        agregacion = "promedio"
    elif medida is not None and re.search(r"\b(total|suma)\b", texto) and medida.get("se_suma"):
        agregacion = "suma"
    consulta = Consulta(medida=medida["clave"] if medida else None, agregacion=agregacion,
                        agrupar_por=[c["clave"] for c in categorias[:2]], por_periodo=periodo,
                        filtros=filtros[:4])
    return PlanConsulta(respondible=True, motivo=motivo, consultas=[consulta])


def respuesta_respaldo(pregunta: str, resultados: list[ResultadoConsulta], no_respondible: str = "",
                       **_) -> RespuestaChat:
    frases, citas = [], []
    for r in resultados:
        for h in r.hechos[:4]:
            frases.append(f"{h.frase} [{h.id}]")
            citas.append(h.id)
    if no_respondible:
        frases.append(no_respondible)
    if not frases:
        frases = ["No encontré datos para responder esta pregunta."]
    return RespuestaChat(respuesta=" ".join(frases)[:1200], hechos=citas)


# ------------------------------------------------------------------- flujo
def preguntar(cliente: ClienteLLM | None, pregunta: str, resultado) -> RespuestaPregunta:
    datos = resultado.limpieza.datos
    perfiles = resultado.perfiles
    libreta = resultado.motor.libreta
    fecha = resultado.motor.serie.fecha if resultado.motor.serie else None
    columnas = catalogo_para_preguntas(perfiles, datos)
    if cliente is None:
        return RespuestaPregunta(pregunta, "Para responder preguntas escritas hace falta la IA. "
                                           "Usa la consulta guiada de abajo, que funciona sin IA.")
    ficha = prompts.cargar("consultor")
    clave_hechos = [h.model_dump(mode="json", exclude={"relevancia", "detalle"})
                    for h in ordenar_por_relevancia(libreta.hechos)[:25]]
    prompt_plan = prompts.armar(ficha["plantilla_plan"], columnas=columnas, hechos=clave_hechos,
                                pregunta=pregunta)
    contexto_plan = {"pregunta": pregunta, "columnas": columnas}
    aviso = ""
    try:
        plan: PlanConsulta = cliente.generar("consultor", prompt_plan, PlanConsulta, contexto_plan)
        if plan.respondible and not plan.consultas:
            plan = PlanConsulta(respondible=False, motivo=plan.motivo)
    except ErrorLLM as error:
        aviso = str(error)
        plan = plan_respaldo(pregunta, columnas)

    respuesta = RespuestaPregunta(pregunta, "", no_respondible=plan.motivo if plan.motivo else "",
                                  aviso_ia=aviso)
    if not plan.respondible:
        respuesta.texto = plan.motivo or "Esta pregunta no se puede responder con los datos del archivo."
        return respuesta

    def correr(plan_: PlanConsulta) -> None:
        for consulta in plan_.consultas:
            try:
                respuesta.resultados.append(ejecutar(consulta, datos, perfiles, fecha, libreta))
            except ErrorConsulta as error:
                respuesta.errores.append(str(error))

    correr(plan)
    if not respuesta.resultados and respuesta.errores:
        correccion = (prompt_plan + "\n\n[CORRECCIÓN] Estas consultas no se pudieron ejecutar: "
                      + "; ".join(respuesta.errores) + ". Corrige el plan usando solo columnas y valores "
                      "que existan.")
        try:
            plan = cliente.generar("consultor", correccion, PlanConsulta, contexto_plan)
            respuesta.errores = []
            correr(plan)
        except ErrorLLM:
            pass
    if not respuesta.resultados:
        respuesta.texto = ("No pude calcular una respuesta con estos datos: "
                           + "; ".join(respuesta.errores or ["la pregunta no corresponde a las columnas"]))
        return respuesta

    nuevos = [h for r in respuesta.resultados for h in r.hechos]
    prompt_respuesta = prompts.armar(
        ficha["plantilla_respuesta"], pregunta=pregunta,
        resultados=[h.model_dump(mode="json", exclude={"relevancia"}) for h in nuevos],
        hechos=clave_hechos, no_respondible=respuesta.no_respondible or "nada")
    contexto = {"pregunta": pregunta, "resultados": respuesta.resultados,
                "no_respondible": respuesta.no_respondible}
    agente = con_verificacion(cliente, "consultor", prompt_respuesta, RespuestaChat, contexto,
                              libreta.hechos, {p.clave for p in perfiles}, respuesta_respaldo)
    respuesta.agente = agente
    respuesta.texto = agente.salida.respuesta
    if agente.estado == EstadoEtapa.PARCIAL and agente.respaldo and not respuesta.aviso_ia:
        respuesta.aviso_ia = agente.motivo or "el agente no respondió"
    return respuesta

"""Red secuencial de agentes con ciclo de verificación.

Auditor → (Python valida) → … motor … → Analista (+ texto) → Intérprete →
Redactor. Las salidas de los agentes 2, 3 y 4 pasan por el verificador; si
hay problemas, el agente corrige una vez; si persisten, se eliminan las
oraciones afectadas y la etapa queda "parcial".
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from pydantic import BaseModel

from agora import config
from agora.agentes import prompts, respaldos
from agora.agentes.llm import ClienteLLM, ErrorLLM
from agora.analisis.hechos import Libreta
from agora.analisis.texto import (
    MuestraTexto,
    hechos_clasificacion,
    lote_control,
    lotes,
    validar_clasificacion,
)
from agora.contratos import (
    EsquemaTexto,
    EstadoEtapa,
    Hecho,
    PerfilColumna,
    RespuestaChat,
    SalidaAnalista,
    SalidaAuditor,
    SalidaClasificacion,
    SalidaInterprete,
    SalidaRedactor,
    TipoColumna,
)
from agora.verificacion.verificador import (
    CITA,
    Observacion,
    describir,
    oraciones,
    verificar_salida,
    verificar_texto,
)


@dataclass
class ResultadoAgente:
    salida: BaseModel
    estado: EstadoEtapa = EstadoEtapa.OK
    motivo: str = ""
    observaciones: list[Observacion] = field(default_factory=list)
    observaciones_finales: list[Observacion] = field(default_factory=list)
    respaldo: bool = False
    corregido: bool = False


# --------------------------------------------------------------- saneamiento
def _limpiar_texto(texto: str, por_id: dict[str, Hecho], citas: list[str] | None = None) -> str:
    del_parrafo = [c for c in CITA.findall(texto) if c in por_id]
    conservadas = []
    for oracion in oraciones(texto):
        propias = [c for c in CITA.findall(oracion) if c in por_id]
        contexto = propias or del_parrafo or list(citas or [])
        extra = " " + " ".join(f"[{c}]" for c in contexto if c not in propias)
        if not verificar_texto(oracion + extra, por_id):
            conservadas.append(oracion)
    return " ".join(conservadas)


def sanear(salida: BaseModel, hechos: list[Hecho], columnas: set[str]) -> BaseModel:
    """Quita las oraciones y citas que no pasan el verificador."""
    por_id = {h.id: h for h in hechos}

    def ids(lista: list[str]) -> list[str]:
        return [i for i in lista if i in por_id]

    if isinstance(salida, SalidaAnalista):
        hallazgos = []
        for i, h in enumerate(salida.hallazgos):
            citas = ids(h.hechos)
            explicacion = _limpiar_texto(h.explicacion, por_id, citas)
            if citas and explicacion:
                titulo = h.titulo if not verificar_texto(f"{h.titulo} " + " ".join(f"[{c}]" for c in citas),
                                                         por_id) else f"Hallazgo {i + 1}"
                hallazgos.append(h.model_copy(update={"titulo": titulo, "explicacion": explicacion,
                                                      "hechos": citas}))
        if not hallazgos:
            return respaldos.analista(hechos)
        return salida.model_copy(update={"hallazgos": hallazgos})
    if isinstance(salida, SalidaInterprete):
        implicaciones = []
        for imp in salida.implicaciones:
            citas = ids(imp.hechos)
            significado = _limpiar_texto(imp.significado, por_id, citas)
            hallazgo = _limpiar_texto(imp.hallazgo, por_id, citas) or "Hallazgo"
            if citas and significado:
                implicaciones.append(imp.model_copy(update={"hechos": citas, "significado": significado,
                                                            "hallazgo": hallazgo}))
        dominio = salida.dominio
        evidencia = [c for c in dominio.columnas_evidencia if c in columnas]
        if not evidencia:
            dominio = dominio.model_copy(update={"columnas_evidencia": [sorted(columnas)[0]],
                                                 "confianza": "baja"})
        else:
            dominio = dominio.model_copy(update={"columnas_evidencia": evidencia})
        return salida.model_copy(update={"implicaciones": implicaciones, "dominio": dominio})
    if isinstance(salida, RespuestaChat):
        citas = ids(salida.hechos)
        texto = _limpiar_texto(salida.respuesta, por_id, citas) or "No pude dar una respuesta verificada."
        return salida.model_copy(update={"respuesta": texto, "hechos": citas})
    if isinstance(salida, SalidaRedactor):
        secciones = []
        for s in salida.secciones:
            parrafos = [p for p in (_limpiar_texto(x, por_id) for x in s.parrafos) if p]
            if parrafos:
                secciones.append(s.model_copy(update={"parrafos": parrafos}))
        recomendaciones = []
        for r in salida.recomendaciones:
            citas = ids(r.hechos)
            accion = _limpiar_texto(r.accion, por_id, citas)
            if citas and accion:
                recomendaciones.append(r.model_copy(update={"accion": accion, "hechos": citas}))
        graficos = [g.model_copy(update={"hechos": ids(g.hechos)}) for g in salida.graficos]
        resumen = _limpiar_texto(salida.resumen_ejecutivo, por_id) or "El resumen no superó la verificación."
        if not recomendaciones:
            primero = sorted(hechos, key=lambda h: -h.relevancia)[0]
            recomendaciones = [salida.recomendaciones[0].model_copy(update={
                "accion": "Revisar los hallazgos con el equipo antes de definir acciones.",
                "hechos": [primero.id]})] if salida.recomendaciones else []
        return salida.model_copy(update={"secciones": secciones, "recomendaciones": recomendaciones,
                                         "graficos": graficos, "resumen_ejecutivo": resumen})
    return salida


# ------------------------------------------------------------ ciclo general
def con_verificacion(cliente: ClienteLLM | None, agente: str, prompt: str, esquema: type[BaseModel],
                     contexto: dict, hechos: list[Hecho], columnas: set[str],
                     respaldo) -> ResultadoAgente:
    if cliente is None:
        salida = respaldo(**contexto)
        return ResultadoAgente(salida=salida, estado=EstadoEtapa.OMITIDA,
                               motivo="Modo sin IA: salida determinista", respaldo=True,
                               observaciones_finales=verificar_salida(salida, hechos, columnas))
    try:
        salida = cliente.generar(agente, prompt, esquema, contexto)
    except ErrorLLM as error:
        salida = respaldo(**contexto)
        return ResultadoAgente(salida=salida, estado=EstadoEtapa.PARCIAL,
                               motivo=f"El agente falló y se usó el respaldo: {error}"[:300],
                               respaldo=True,
                               observaciones_finales=verificar_salida(salida, hechos, columnas))
    observaciones = verificar_salida(salida, hechos, columnas)
    resultado = ResultadoAgente(salida=salida, observaciones=observaciones)
    if not observaciones:
        return resultado
    correccion = (
        prompt + "\n\n[CORRECCIÓN] El verificador encontró estos problemas en tu respuesta "
        "anterior:\n" + describir(observaciones) + "\nDevuelve la salida completa corregida. Cita "
        "solo hechos que existen y escribe sus cifras tal como aparecen en la frase del hecho.\n"
        "Respuesta anterior: " + salida.model_dump_json())
    try:
        corregida = cliente.generar(agente, correccion, esquema, contexto)
        resultado.corregido = True
    except ErrorLLM:
        corregida = salida
    finales = verificar_salida(corregida, hechos, columnas)
    if finales:
        corregida = sanear(corregida, hechos, columnas)
        resultado.estado = EstadoEtapa.PARCIAL
        resultado.motivo = (f"{len(finales)} problemas persistieron tras la corrección; "
                            "se eliminaron las oraciones afectadas (parcialmente verificada)")
    else:
        resultado.motivo = f"Se corrigieron {len(observaciones)} problemas en un segundo intento"
    resultado.salida = corregida
    resultado.observaciones_finales = finales
    return resultado


# ---------------------------------------------------------------- Agente 1
def ejecutar_auditor(cliente: ClienteLLM | None, perfiles: list[PerfilColumna],
                     registro: list) -> ResultadoAgente:
    contexto = {"perfiles": perfiles}
    ficha = prompts.cargar("auditor")
    prompt = prompts.armar(
        ficha["plantilla"], tipos_permitidos=[t.value for t in TipoColumna],
        perfiles_columnas=prompts.perfiles_payload(perfiles),
        registro_ingesta=prompts.registro_payload(registro))
    if prompts.tokens_aprox(prompt) > config.MAX_TOKENS_ENTRADA:
        prompt = prompts.armar(ficha["plantilla"], tipos_permitidos=[t.value for t in TipoColumna],
                               perfiles_columnas=prompts.perfiles_payload(perfiles, ejemplos=2),
                               registro_ingesta=prompts.registro_payload(registro))
    if cliente is None:
        return ResultadoAgente(salida=respaldos.auditor(perfiles), estado=EstadoEtapa.OMITIDA,
                               motivo="Modo sin IA: tipos por reglas", respaldo=True)
    try:
        salida = cliente.generar("auditor", prompt, SalidaAuditor, contexto)
        return ResultadoAgente(salida=salida)
    except ErrorLLM as error:
        return ResultadoAgente(salida=respaldos.auditor(perfiles), estado=EstadoEtapa.PARCIAL,
                               motivo=f"Se usaron los tipos por reglas: {error}"[:300], respaldo=True)


# ------------------------------------------------------- Agente 2 · texto
def ejecutar_texto(cliente: ClienteLLM | None, muestra: MuestraTexto, libreta: Libreta) -> tuple[EstadoEtapa, str]:
    if cliente is None:
        return EstadoEtapa.OMITIDA, "Modo sin IA: el texto libre no se categoriza"
    ficha = prompts.cargar("analista_texto")
    primeros = muestra.textos[: config.TEXTO_ESQUEMA]
    try:
        esquema = cliente.generar(
            "analista_texto",
            prompts.armar(ficha["plantilla_esquema"], n=str(len(primeros)), columna=muestra.nombre,
                          textos=primeros),
            EsquemaTexto, {"textos": primeros})
    except ErrorLLM as error:
        return EstadoEtapa.ERROR, f"No se pudo proponer el esquema de categorías: {error}"[:300]
    muestra.esquema = esquema
    nombres = [c.nombre for c in esquema.categorias]

    def clasificar(lote: list[tuple[int, str]]) -> dict[int, tuple[str, str]]:
        prompt = prompts.armar(ficha["plantilla_clasificacion"], categorias=nombres,
                               textos=[{"id": i, "texto": t} for i, t in lote])
        contexto = {"lote": lote, "esquema": esquema}
        salida: SalidaClasificacion = cliente.generar("analista_texto", prompt, SalidaClasificacion, contexto)
        problemas = validar_clasificacion(salida, lote, esquema)
        if problemas:
            salida = cliente.generar(
                "analista_texto", prompt + "\n\n[CORRECCIÓN] " + " ".join(problemas), SalidaClasificacion,
                contexto)
        validas = set(nombres) | {"Otro", "Sin contenido"}
        enviados = {i for i, _ in lote}
        return {t.id: (t.categoria, t.sentimiento) for t in salida.textos
                if t.id in enviados and t.categoria in validas}

    fallidos = 0
    for lote in lotes(muestra):
        try:
            muestra.clasificacion.update(clasificar(lote))
        except ErrorLLM:
            fallidos += len(lote)
    if not muestra.clasificacion:
        return EstadoEtapa.ERROR, "No se pudo clasificar ningún texto"
    try:
        control = clasificar(lote_control(muestra))
        comunes = [i for i in control if i in muestra.clasificacion]
        if comunes:
            muestra.estabilidad = sum(control[i][0] == muestra.clasificacion[i][0] for i in comunes) / len(comunes)
    except ErrorLLM:
        muestra.estabilidad = None
    hechos_clasificacion(libreta, muestra)
    faltan = len(muestra.ids) - len(muestra.clasificacion)
    if faltan or fallidos:
        return EstadoEtapa.PARCIAL, f"{faltan} textos de la muestra quedaron sin clasificar"
    return EstadoEtapa.OK, f"{len(muestra.clasificacion)} textos clasificados en {len(nombres)} categorías"


# ---------------------------------------------------------- Agentes 2, 3, 4
def ejecutar_analista(cliente, hechos: list[Hecho], salida_auditor: SalidaAuditor,
                      columnas: set[str]) -> ResultadoAgente:
    ficha = prompts.cargar("analista")
    fijo = prompts.armar(ficha["plantilla"], hechos="", salida_auditor=salida_auditor)
    prompt = prompts.armar(ficha["plantilla"],
                           hechos=prompts.hechos_payload(hechos, prompts.presupuesto_para_hechos(fijo)),
                           salida_auditor=salida_auditor)
    return con_verificacion(cliente, "analista", prompt, SalidaAnalista, {"hechos": hechos},
                            hechos, columnas, respaldos.analista)


def ejecutar_interprete(cliente, hechos, perfiles, salida_auditor, salida_analista,
                        columnas) -> ResultadoAgente:
    ficha = prompts.cargar("interprete")
    catalogo_ = prompts.catalogo(perfiles)
    fijo = prompts.armar(ficha["plantilla"], catalogo_columnas=catalogo_, hechos="",
                         salida_auditor=salida_auditor, salida_analista=salida_analista)
    prompt = prompts.armar(ficha["plantilla"], catalogo_columnas=catalogo_,
                           hechos=prompts.hechos_payload(hechos, prompts.presupuesto_para_hechos(fijo)),
                           salida_auditor=salida_auditor, salida_analista=salida_analista)
    contexto = {"hechos": hechos, "perfiles": perfiles, "salida_analista": salida_analista}
    return con_verificacion(cliente, "interprete", prompt, SalidaInterprete, contexto, hechos,
                            columnas, respaldos.interprete)


def ejecutar_redactor(cliente, hechos, perfiles, salida_auditor, salida_analista, salida_interprete,
                      graficables: list[dict], graficos_respaldo: list, columnas) -> ResultadoAgente:
    ficha = prompts.cargar("redactor")
    fijo = prompts.armar(ficha["plantilla"], hechos="", salida_auditor=salida_auditor,
                         salida_analista=salida_analista, salida_interprete=salida_interprete,
                         columnas_graficables=graficables)
    prompt = prompts.armar(ficha["plantilla"],
                           hechos=prompts.hechos_payload(hechos, prompts.presupuesto_para_hechos(fijo)),
                           salida_auditor=salida_auditor, salida_analista=salida_analista,
                           salida_interprete=salida_interprete, columnas_graficables=graficables)
    contexto = {"hechos": hechos, "perfiles": perfiles, "salida_auditor": salida_auditor,
                "salida_analista": salida_analista, "salida_interprete": salida_interprete,
                "graficos": graficos_respaldo}
    resultado = con_verificacion(cliente, "redactor", prompt, SalidaRedactor, contexto, hechos,
                                 columnas, respaldos.redactor)
    resultado.salida = completar_informe(resultado.salida)
    return resultado


def completar_informe(salida: SalidaRedactor) -> SalidaRedactor:
    """Garantiza las cinco secciones del informe en su orden, aunque el agente omita alguna."""
    from agora.contratos import SECCIONES_INFORME, Seccion

    por_titulo = {s.titulo.strip().lower(): s for s in salida.secciones}
    secciones = []
    for titulo in SECCIONES_INFORME:
        seccion = por_titulo.pop(titulo.lower(), None)
        secciones.append(seccion or Seccion(titulo=titulo, parrafos=["Sin información para esta sección."]))
    secciones += list(por_titulo.values())
    return salida.model_copy(update={"secciones": secciones})


def citas_en(texto: str) -> Counter:
    return Counter(CITA.findall(texto))

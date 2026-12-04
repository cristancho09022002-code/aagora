"""Salidas deterministas de cada agente.

Se usan cuando no hay conexión (modo sin IA) o cuando un agente falla tras
sus reintentos. Solo usan frases de hechos y citas, así que siempre pasan
el verificador.
"""

from __future__ import annotations

import re
from collections import Counter

from pydantic import BaseModel

from agora.analisis.hechos import ordenar_por_relevancia
from agora.analisis.texto import PALABRAS_VACIAS
from agora.contratos import (
    Categoria,
    Clasificado,
    Dominio,
    EsquemaTexto,
    Hallazgo,
    Hecho,
    Implicacion,
    PerfilColumna,
    Problema,
    Recomendacion,
    SalidaAnalista,
    SalidaAuditor,
    SalidaClasificacion,
    SalidaInterprete,
    SalidaRedactor,
    Seccion,
    TipoColumna,
)
from agora.ingesta.encabezados import sin_tildes

T = TipoColumna
ETIQUETAS = {"calidad": "Calidad de los datos", "descriptivo": "Cómo se reparten los datos",
             "temporal": "Cómo cambia en el tiempo", "relacion": "Cosas que van juntas",
             "concentracion": "Dónde se concentra", "texto": "De qué hablan los textos"}
DOMINIOS = {
    "ventas": ("venta", "ventas", "factura", "producto", "precio", "pedido", "order", "sales",
               "amount", "store", "tienda", "cliente", "total", "sku", "unidades"),
    "atención al cliente (PQR)": ("pqr", "radicado", "queja", "reclamo", "peticion", "solicitud",
                                  "descripcion", "canal", "caso", "ticket"),
    "talento humano y nómina": ("salario", "cargo", "empleado", "nomina", "ingreso", "contrato",
                                "cedula", "area"),
    "producción y operación": ("produccion", "maquina", "defectos", "turno", "lote", "operario",
                               "producidas", "planta"),
    "monitoreo de sensores": ("sensor", "temperatura", "humedad", "presion", "timestamp", "lectura"),
    "encuestas de satisfacción": ("encuesta", "calificacion", "nps", "satisfaccion", "comentario",
                                  "percepcion", "sede"),
    "finanzas": ("ingresos", "gasto", "gastos", "saldo", "presupuesto", "cuenta", "deuda"),
    "ciberseguridad": ("cvss", "vector", "ataque", "severidad", "incidente", "vulnerabilidad",
                       "remediacion", "iso27001", "ip", "activo", "amenaza", "evento"),
    "salud": ("paciente", "diagnostico", "medico", "cama", "urgencias", "consulta", "eps"),
    "educación": ("estudiante", "nota", "curso", "docente", "asignatura", "matricula", "colegio"),
    "logística e inventario": ("bodega", "inventario", "stock", "proveedor", "despacho", "envio",
                               "guia", "transportadora"),
}
POSITIVAS = {"excelente", "gracias", "contenta", "contento", "amable", "buena", "bueno", "rapido",
             "felicito", "agradezco", "resolvio", "satisfecho", "genial"}
NEGATIVAS = {"mal", "malo", "pesima", "pesimo", "roto", "rota", "cobro", "cobraron", "retraso",
             "danado", "danada", "lento", "nadie", "defectos", "dejo", "queja", "reclamo", "no",
             "todavia", "esperando", "tarde", "error", "problema"}


def _palabras(texto: str) -> list[str]:
    limpio = sin_tildes(texto).lower()
    return [t for t in re.findall(r"[a-zñ]{3,}", limpio) if t not in PALABRAS_VACIAS]


# ------------------------------------------------------------------ Agente 1
def auditor(perfiles: list[PerfilColumna], **_) -> SalidaAuditor:
    problemas = []
    for p in sorted(perfiles, key=lambda x: -x.pct_vacios):
        if p.tipo == T.MIXTA:
            problemas.append(Problema(columnas=[p.clave], severidad="alta",
                                      descripcion=f"La columna mezcla números y texto ({p.detalle.get('composicion', '')}).",
                                      impacto="No se puede analizar como número ni como categoría."))
        elif p.tipo == T.VACIA:
            problemas.append(Problema(columnas=[p.clave], severidad="baja",
                                      descripcion="La columna está vacía.", impacto="Se excluye."))
        elif p.pct_vacios >= 20:
            problemas.append(Problema(columnas=[p.clave], severidad="alta" if p.pct_vacios >= 40 else "media",
                                      descripcion=f"Tiene {p.pct_vacios} % de valores vacíos.",
                                      impacto="Los resultados de esta columna pueden no representar el total."))
        elif p.pct_convertible < 98 and p.tipo not in {T.CATEGORICO, T.TEXTO_LIBRE}:
            problemas.append(Problema(columnas=[p.clave], severidad="media",
                                      descripcion=f"Solo el {p.pct_convertible} % de los valores es válido para su tipo.",
                                      impacto="Los valores no válidos quedan como vacíos."))
    orden = {"alta": 0, "media": 1, "baja": 2}
    problemas = sorted(problemas, key=lambda x: orden[x.severidad])[:10]
    return SalidaAuditor(
        ajustes_tipo=[], semantica_medidas=[], problemas=problemas,
        resumen=(f"Se revisaron {len(perfiles)} columnas con reglas automáticas; "
                 f"se encontraron {len(problemas)} problemas de calidad que afectan el análisis.")[:600])


# ------------------------------------------------------------------ Agente 2
def analista(hechos: list[Hecho], **_) -> SalidaAnalista:
    basicos = ("El archivo tiene", "La calidad de los datos es")
    candidatos = [h for h in ordenar_por_relevancia(hechos)
                  if h.relevancia >= 0.5 and not h.frase.startswith(basicos)]
    elegidos, usados = [], Counter()
    for h in candidatos:
        clave = (h.categoria, tuple(h.columnas[:2]))
        if usados[clave] >= 1 or (h.categoria == "calidad" and usados["calidad"] >= 2):
            continue
        usados[clave] += 1
        usados[h.categoria] += 1
        elegidos.append(h)
        if len(elegidos) == 6:
            break
    if not elegidos:
        elegidos = ordenar_por_relevancia(hechos)[:3]
    hallazgos = [Hallazgo(titulo=ETIQUETAS[h.categoria], explicacion=f"{h.frase} [{h.id}]"[:500],
                          hechos=[h.id], limitaciones=h.advertencias) for h in elegidos]
    return SalidaAnalista(hallazgos=hallazgos, datos_insuficientes=[])


def esquema_texto(textos: list[str], **_) -> EsquemaTexto:
    conteo = Counter(p for t in textos for p in set(_palabras(t))
                     if p not in {"numero", "correo", "telefono"})
    palabras = [p for p, _ in conteo.most_common(6)]
    while len(palabras) < 3:
        palabras.append(f"tema{len(palabras) + 1}")
    return EsquemaTexto(categorias=[
        Categoria(nombre=f"Menciona {p}"[:40], definicion=f"Textos que mencionan la palabra «{p}».")
        for p in palabras[:6]])


def clasificacion(lote: list[tuple[int, str]], esquema: EsquemaTexto, **_) -> SalidaClasificacion:
    salida = []
    for identificador, texto in lote:
        palabras = set(_palabras(texto))
        categoria = "Sin contenido" if not palabras else "Otro"
        for c in esquema.categorias:
            clave = c.nombre.replace("Menciona ", "")
            if clave in palabras:
                categoria = c.nombre
                break
        puntos = len(palabras & POSITIVAS) - len(palabras & NEGATIVAS)
        sentimiento = "positivo" if puntos > 0 else "negativo" if puntos < 0 else "neutro"
        salida.append(Clasificado(id=identificador, categoria=categoria, sentimiento=sentimiento))
    return SalidaClasificacion(textos=salida)


# ------------------------------------------------------------------ Agente 3
def dominio(perfiles: list[PerfilColumna]) -> Dominio:
    puntajes = {}
    for nombre, pistas in DOMINIOS.items():
        evidencia = [p.clave for p in perfiles if set(p.clave.split("_")) & set(pistas)]
        puntajes[nombre] = evidencia
    mejor = max(puntajes, key=lambda n: len(puntajes[n]))
    evidencia = puntajes[mejor]
    if not evidencia:
        return Dominio(nombre="general (no se pudo inferir)",
                       columnas_evidencia=[perfiles[0].clave], confianza="baja")
    confianza = "alta" if len(evidencia) >= 3 else "media" if len(evidencia) == 2 else "baja"
    return Dominio(nombre=mejor, columnas_evidencia=evidencia[:5], confianza=confianza)


def _clase(hechos_citados: list[Hecho]) -> str:
    for h in hechos_citados:
        if h.categoria == "calidad":
            return "alerta_calidad"
    for h in hechos_citados:
        if h.valor == "decreciente" or (h.categoria == "temporal" and h.unidad == "%"
                                         and isinstance(h.valor, (int, float)) and h.valor < 0):
            return "riesgo"
        if h.categoria == "concentracion":
            return "riesgo"
    return "oportunidad"


SIGNIFICADOS = {
    "alerta_calidad": "Esta parte de los datos tiene fallas, así que las conclusiones sobre ella son menos seguras.",
    "riesgo": "Si sigue así puede traer problemas; conviene vigilarlo y entender por qué pasa.",
    "oportunidad": "Muestra dónde está el mayor peso de la operación; sirve para decidir dónde enfocarse.",
}


def _significado(clase: str, hecho: Hecho) -> str:
    if clase == "alerta_calidad":
        return SIGNIFICADOS["alerta_calidad"]
    if hecho.categoria == "concentracion":
        return "Depender de pocos elementos es un riesgo: si alguno falla, el impacto es grande."
    if hecho.categoria == "relacion":
        return "Conviene mirar estas dos cosas juntas: cuando cambia una, suele cambiar la otra."
    if hecho.categoria == "temporal":
        return SIGNIFICADOS[clase] if clase == "riesgo" else "Muestra hacia dónde va la situación; sirve para planear."
    if hecho.categoria == "texto":
        return "Dice de qué hablan más las personas; ayuda a saber qué atender primero."
    return "Es un punto de partida para comparar en los próximos periodos."


def interprete(hechos: list[Hecho], perfiles: list[PerfilColumna], salida_analista: SalidaAnalista,
               **_) -> SalidaInterprete:
    por_id = {h.id: h for h in hechos}
    implicaciones = []
    for hallazgo in salida_analista.hallazgos:
        citados = [por_id[i] for i in hallazgo.hechos if i in por_id]
        if not citados:
            continue
        clase = _clase(citados)
        significado = _significado(clase, citados[0])
        relevancia = max(h.relevancia for h in citados)
        prioridad = "alta" if relevancia >= 0.75 else "media" if relevancia >= 0.55 else "baja"
        frase = re.sub(r"\s*\[H-\d{3,4}\]", "", hallazgo.explicacion).strip().rstrip(".")
        implicaciones.append(Implicacion(hallazgo=frase[:300], significado=significado,
                                         clase=clase, prioridad=prioridad, hechos=hallazgo.hechos))
    preguntas = ["¿Qué factores de la operación explican los cambios observados en el tiempo?",
                 "¿Los resultados se mantienen si se analiza un periodo más largo?"]
    return SalidaInterprete(dominio=dominio(perfiles), implicaciones=implicaciones,
                            preguntas_abiertas=preguntas)


# ------------------------------------------------------------------ Agente 4
ACCIONES = {
    "alerta_calidad": "Corregir donde se capturan los datos este problema: {t}.",
    "riesgo": "Averiguar por qué pasa esto y revisarlo cada mes: {t}.",
    "oportunidad": "Usar este resultado para decidir dónde poner más esfuerzo: {t}.",
}


def redactor(hechos: list[Hecho], perfiles: list[PerfilColumna], salida_auditor: SalidaAuditor,
             salida_analista: SalidaAnalista, salida_interprete: SalidaInterprete,
             graficos: list | None = None, **_) -> SalidaRedactor:
    hallazgos = salida_analista.hallazgos
    resumen = " ".join(h.explicacion for h in hallazgos[:3])[:900]
    calidad = [h for h in ordenar_por_relevancia(hechos) if h.categoria == "calidad"][:4]
    interpretacion = [f"{i.hallazgo}. {i.significado} " + " ".join(f"[{x}]" for x in i.hechos)
                      for i in salida_interprete.implicaciones]
    conclusiones = [h.explicacion for h in hallazgos[:4]]
    limitaciones: list[str] = []
    vistas: set[str] = set()
    for h in hallazgos:
        for advertencia in h.limitaciones:
            if advertencia not in vistas:
                vistas.add(advertencia)
                limitaciones.append(f"{advertencia} " + " ".join(f"[{x}]" for x in h.hechos))
    for problema in [p for p in salida_auditor.problemas if p.severidad == "alta"][:3]:
        calidad_col = next((h for h in hechos if h.categoria == "calidad"
                            and set(problema.columnas) & set(h.columnas)), None)
        if calidad_col is not None and calidad_col.frase not in vistas:
            vistas.add(calidad_col.frase)
            limitaciones.append(f"{calidad_col.frase} [{calidad_col.id}]")
    if salida_interprete.dominio.confianza == "baja":
        limitaciones.append("No fue posible saber con seguridad a qué se dedica la organización.")
    limitaciones.append("Este informe se generó sin agentes de IA, con frases automáticas.")
    secciones = [
        Seccion(titulo="Calidad de los datos",
                parrafos=[f"{h.frase} [{h.id}]" for h in calidad] or ["No se encontraron problemas de calidad."]),
        Seccion(titulo="Resultados principales", parrafos=[h.explicacion for h in hallazgos]),
        Seccion(titulo="Interpretación: riesgos y oportunidades",
                parrafos=interpretacion or ["No se identificaron riesgos ni oportunidades claras."]),
        Seccion(titulo="Conclusiones", parrafos=conclusiones),
        Seccion(titulo="Limitaciones", parrafos=limitaciones),
    ]
    orden = {"alta": 0, "media": 1, "baja": 2}
    implicaciones = sorted(salida_interprete.implicaciones, key=lambda i: orden[i.prioridad])
    recomendaciones = [Recomendacion(accion=ACCIONES[i.clase].format(t=i.hallazgo)[:250],
                                     prioridad=i.prioridad,
                                     plazo="corto" if i.prioridad == "alta" or i.clase == "alerta_calidad" else "mediano",
                                     hechos=i.hechos) for i in implicaciones[:5]]
    if not recomendaciones:
        primero = ordenar_por_relevancia(hechos)[0]
        recomendaciones = [Recomendacion(accion="Recoger más datos para poder sacar conclusiones más sólidas.",
                                         prioridad="media", plazo="mediano", hechos=[primero.id])]
    titulo = f"Análisis de datos de {salida_interprete.dominio.nombre}"[:100]
    return SalidaRedactor(titulo=titulo, resumen_ejecutivo=resumen or "No hubo hallazgos suficientes.",
                          secciones=secciones, recomendaciones=recomendaciones,
                          graficos=(graficos or [])[:6], limitaciones=limitaciones)


def para_simulado(agente: str, esquema: type[BaseModel], contexto: dict) -> BaseModel:
    """Despachador para ClienteSimulado."""
    funciones = {
        "auditor": auditor, "analista": analista, "interprete": interprete, "redactor": redactor,
    }
    if agente == "consultor":
        from agora.agentes import consultor
        from agora.contratos import PlanConsulta

        if esquema is PlanConsulta:
            return consultor.plan_respaldo(**contexto)
        return consultor.respuesta_respaldo(**contexto)
    if agente == "analista_texto":
        if esquema is EsquemaTexto:
            return esquema_texto(**contexto)
        return clasificacion(**contexto)
    return funciones[agente](**contexto)

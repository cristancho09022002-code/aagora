"""Interfaz de Ágora (Streamlit), pensada para que cualquier persona la use sin ayuda."""

from __future__ import annotations

import hmac
import html
import os
import tempfile
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from agora import presentacion as P
from agora.agentes.consultor import preguntar
from agora.agentes.llm import ErrorLLM
from agora.analisis.consultas import ErrorConsulta, ResultadoConsulta
from agora.analisis.consultas import ejecutar as ejecutar_consulta
from agora.analisis.hechos import formato_valor
from agora.analisis.simulacion import simular
from agora.analisis.univariado import analizable
from agora.app import estilo as E
from agora.contratos import NUMERICOS, Consulta, EstadoEtapa, Filtro, ResultadoEtapa
from agora.informe import exportar
from agora.ingesta.lector import ErrorIngesta
from agora.pipeline import ResultadoAgora, cliente_por_defecto, ejecutar, reanudar

st.set_page_config(page_title="Ágora · entiende tus datos", page_icon="◆", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(E.CSS, unsafe_allow_html=True)
# La página está en español: evita que el traductor del navegador cambie palabras
# ("pregunta" → "junta", "promedio" → "prometido").
components.html(E.SIN_TRADUCIR, height=0)


def texto(parrafo: str, resultado: ResultadoAgora, con_fuentes: bool) -> str:
    """Escapa el texto; con fuentes, cada [H-xxx] se vuelve una etiqueta con el cálculo."""
    if not con_fuentes:
        return html.escape(P.quitar_citas(parrafo))
    por_id = {h.id: h for h in resultado.hechos}

    def etiqueta(m):
        chips = []
        for ident in P.UNA_CITA.findall(m.group(1)):
            hecho = por_id.get(ident)
            ayuda = f"{hecho.frase} ({formato_valor(hecho.n, 'registros')})" if hecho else "No existe"
            chips.append(f'<span class="cita" title="{html.escape(ayuda, quote=True)}">{ident}</span>')
        return " " + "".join(chips)

    return P.CITA.sub(etiqueta, html.escape(parrafo))


# ------------------------------------------------------------------- inicio
ia_lista = cliente_por_defecto() is not None
st.markdown(E.hero(ia_lista), unsafe_allow_html=True)

# Publicada en internet: si se define AGORA_CLAVE_ACCESO, solo entra quien la conozca
# (así nadie más gasta tu clave de Gemini ni ve tus archivos).
clave_acceso = os.environ.get("AGORA_CLAVE_ACCESO", "")
if clave_acceso and not st.session_state.get("acceso_ok"):
    with st.form("acceso"):
        escrita = st.text_input("Contraseña de acceso", type="password")
        if st.form_submit_button("Entrar", type="primary"):
            if hmac.compare_digest(escrita, clave_acceso):
                st.session_state.acceso_ok = True
                st.rerun()
            st.error("Contraseña incorrecta.")
    st.stop()
with st.sidebar:
    st.header("Ajustes")
    usar_ia = st.toggle("Usar inteligencia artificial", value=ia_lista, disabled=not ia_lista,
                        help="Con IA, cuatro agentes escriben e interpretan el informe. "
                             "Sin IA, se entrega un informe automático más simple.")
    if not ia_lista:
        st.warning("La IA no está configurada. Falta la clave de Gemini en el archivo **.env** "
                   "(AGORA_MODELO y GEMINI_API_KEY). Igual puedes analizar sin IA.")
    st.divider()
    st.caption("🔒 Tus datos personales (nombres, cédulas, correos, teléfonos) se protegen y nunca "
               "se envían a la IA. El archivo se borra al terminar.")

archivo = st.file_uploader("Sube tu archivo: Excel, CSV o JSON, de hasta 50 MB", label_visibility="visible",
                           type=["csv", "txt", "tsv", "xlsx", "xls", "xlsm", "json"])
if archivo is not None and st.session_state.get("archivo_nombre") != archivo.name:
    st.session_state.archivo_bytes = archivo.getvalue()
    st.session_state.archivo_nombre = archivo.name
    st.session_state.pop("resultado", None)
    st.session_state.pop("chat", None)

anterior: ResultadoAgora | None = st.session_state.get("resultado")
hoja = None
if anterior is not None and len(anterior.ingesta.hojas) > 1:
    hoja = st.selectbox("Tu Excel tiene varias hojas. ¿Cuál quieres analizar?", anterior.ingesta.hojas,
                        index=anterior.ingesta.hojas.index(anterior.ingesta.hoja))

analizar = st.button("Analizar mi archivo", type="primary", width="stretch",
                     disabled="archivo_bytes" not in st.session_state)


def correr(hoja_elegida: str | None = None) -> None:
    pasos = ["ingesta", "tipificacion", "agente_1", "limpieza", "motor", "agente_2", "agente_3",
             "agente_4", "verificacion"]
    with st.status("Trabajando en tu archivo…", expanded=True) as estado:
        barra = st.progress(0.0)
        lineas = st.empty()
        vistos: list[ResultadoEtapa] = []

        def progreso(etapa: ResultadoEtapa) -> None:
            vistos.append(etapa)
            hechas = sum(1 for e in vistos if e.etapa in pasos)
            barra.progress(min(1.0, hechas / len(pasos)))
            lineas.markdown("\n\n".join(f"{P.ICONO[e.estado]} {P.nombre_etapa(e.etapa)}" for e in vistos))

        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / Path(st.session_state.archivo_nombre).name
            ruta.write_bytes(st.session_state.archivo_bytes)
            try:
                cliente = cliente_por_defecto() if usar_ia else None
                resultado = ejecutar(ruta, nombre=st.session_state.archivo_nombre, cliente=cliente,
                                     hoja=hoja_elegida, progreso=progreso)
            except ErrorIngesta as error:
                estado.update(label="No pudimos leer el archivo", state="error")
                st.error(f"{error} Revisa que sea un Excel, CSV o JSON con datos.")
                return
            except ErrorLLM as error:
                estado.update(label="Falló la conexión con la IA", state="error")
                st.error(str(error))
                return
        st.session_state.resultado = resultado
        st.session_state.pop("chat", None)
        estado.update(label="¡Listo! Tu informe está abajo.", state="complete", expanded=False)


if analizar:
    correr()
elif anterior is not None and hoja and hoja != anterior.ingesta.hoja:
    correr(hoja)

resultado: ResultadoAgora | None = st.session_state.get("resultado")
if resultado is None:
    st.markdown(E.IDEAS, unsafe_allow_html=True)
    st.stop()

# ----------------------------------------------------------------- resultado
problemas_ia = [e for e in resultado.etapas if e.etapa.startswith("agente") and e.estado != EstadoEtapa.OK]
if resultado.modo == "sin_ia":
    st.info("Este informe se hizo **sin IA**: las cifras son exactas, pero el texto es automático y "
            "más simple. Activa la IA en *Ajustes* para un informe completo.")
elif problemas_ia:
    st.warning("Algún agente de IA no respondió bien y se usó el texto automático en su lugar. "
               "Mira *Detalles técnicos* para saber cuál.")

tarjetas = P.indicadores_clave(resultado)
if tarjetas:
    st.markdown(E.kpis(tarjetas), unsafe_allow_html=True)

(pestana_informe, pestana_preguntas, pestana_simulacion, pestana_columnas, pestana_agentes,
 pestana_tecnica) = st.tabs(["Informe", "Pregúntale a tus datos", "¿Qué pasaría si…?",
                             "Tus columnas", "Agentes", "Detalles técnicos"])

# ------------------------------------------------------------------- informe
with pestana_informe:
    informe = resultado.informe
    con_fuentes = st.toggle("Mostrar de dónde sale cada cifra", value=False, key="con_fuentes",
                            help="Cada cifra viene de un cálculo (H-001, H-002…). Pasa el mouse "
                                 "por encima para ver cuál.")
    st.markdown(f'<div class="titulo-informe">{html.escape(informe.titulo)}</div>', unsafe_allow_html=True)

    st.markdown(E.seccion(1, "Identificación del análisis"), unsafe_allow_html=True)
    ficha = "".join(f"<b>{html.escape(d.etiqueta)}</b><span>{html.escape(d.valor)}</span>"
                    for d in P.identificacion(resultado))
    st.markdown(f'<div class="ficha">{ficha}</div>', unsafe_allow_html=True)

    st.markdown(E.seccion(2, "Resumen ejecutivo"), unsafe_allow_html=True)
    st.markdown(f'<div class="resumen">{texto(informe.resumen_ejecutivo, resultado, con_fuentes)}</div>',
                unsafe_allow_html=True)

    secciones = P.secciones_ordenadas(informe)
    figuras = [g for g in resultado.graficos if g.figura is not None]
    numero = 3
    for seccion in secciones:
        st.markdown(E.seccion(numero, seccion.titulo), unsafe_allow_html=True)
        numero += 1
        parrafos = "".join(f"<p>{texto(p, resultado, con_fuentes)}</p>" for p in seccion.parrafos)
        st.markdown(f'<div class="lectura">{parrafos}</div>', unsafe_allow_html=True)
        if seccion.titulo == "Resultados principales" and figuras:
            st.markdown(E.seccion(numero, "Gráficos"), unsafe_allow_html=True)
            numero += 1
            for indice in range(0, len(figuras), 2):
                fila = st.columns(2, gap="medium")
                for columna, grafico in zip(fila, figuras[indice:indice + 2]):
                    with columna:
                        st.plotly_chart(E.neon(grafico.figura), width="stretch")
        if seccion.titulo == "Conclusiones":
            st.markdown(E.seccion(numero, "Recomendaciones"), unsafe_allow_html=True)
            numero += 1
            for plazo, titulo in (("corto", "Para hacer ya (próximas semanas)"),
                                  ("mediano", "Para los próximos meses")):
                grupo = [r for r in informe.recomendaciones if r.plazo == plazo]
                if grupo:
                    filas = "".join(
                        f'<div class="rec"><span class="prioridad p-{rec.prioridad}">prioridad {rec.prioridad}</span>'
                        f'<span>{texto(rec.accion + " " + " ".join(f"[{h}]" for h in rec.hechos), resultado, con_fuentes)}'
                        f"</span></div>" for rec in grupo)
                    st.markdown(f'<div class="subrotulo">{titulo}</div><div class="recs">{filas}</div>',
                                unsafe_allow_html=True)
    if resultado.interprete is not None and resultado.interprete.salida.preguntas_abiertas:
        numero += 1
        st.markdown(E.seccion(numero - 1, "Preguntas para seguir investigando"), unsafe_allow_html=True)
        filas = "".join(f"<div>{html.escape(p)}</div>" for p in resultado.interprete.salida.preguntas_abiertas)
        st.markdown(f'<div class="preguntas">{filas}</div>', unsafe_allow_html=True)
        st.caption("Estas preguntas van más allá de lo que registra el archivo (causas, costos o "
                   "procedimientos). Para responderlas hacen falta otros datos o la experiencia del equipo: "
                   "tómalas como próximos pasos.")

    st.markdown(E.seccion(numero, "Descargar el informe"), unsafe_allow_html=True)
    d1, d2, d3 = st.columns(3)
    base = Path(resultado.archivo).stem
    d1.download_button("Página web (HTML)", exportar.html_autonomo(resultado), f"informe_{base}.html",
                       "text/html", width="stretch")
    d2.download_button("Texto (Markdown)", exportar.markdown(resultado), f"informe_{base}.md",
                       "text/markdown", width="stretch")
    d3.download_button("Todo el proceso (ZIP)", exportar.zip_ejecucion(resultado),
                       f"ejecucion_{base}.zip", "application/zip", width="stretch")


# ----------------------------------------------------- preguntas y consultas
def figura_consulta(r: ResultadoConsulta) -> go.Figure | None:
    tabla = r.tabla
    grupos = [c for c in tabla.columns if c != "valor"]
    if not grupos or len(tabla) < 2:
        return None
    moneda = r.unidad == "moneda"
    if len(grupos) == 1 and grupos[0] == "Mes" or (len(grupos) == 1 and r.consulta.por_periodo):
        orden = tabla.sort_values(grupos[0])
        figura = go.Figure(go.Scatter(x=orden[grupos[0]].astype(str), y=orden["valor"], mode="lines+markers",
                                      line={"width": 2.5}))
    elif len(grupos) == 1:
        figura = go.Figure(go.Bar(x=tabla[grupos[0]].astype(str), y=tabla["valor"]))
    else:
        figura = go.Figure()
        for valor in tabla[grupos[1]].astype(str).unique()[:6]:
            parte = tabla[tabla[grupos[1]].astype(str) == valor]
            figura.add_bar(x=parte[grupos[0]].astype(str), y=parte["valor"], name=valor)
    figura.update_layout(title=r.titulo[:90], separators=",.", height=360,
                         margin={"l": 50, "r": 20, "t": 50, "b": 40})
    figura.update_xaxes(type="category")
    if moneda:
        figura.update_yaxes(tickprefix="$", tickformat=",.0f")
    return E.neon(figura)


def mostrar_resultado(r: ResultadoConsulta) -> None:
    figura = figura_consulta(r)
    if figura is not None:
        st.plotly_chart(figura, width="stretch")
    with st.expander(f"Ver los datos: {r.titulo}"):
        tabla = r.tabla.rename(columns={"valor": "Valor"})
        st.dataframe(tabla, hide_index=True, width="stretch")


with pestana_preguntas:
    st.markdown("Escribe una pregunta sobre tus datos o toca una de las sugeridas. Un agente decide qué "
                "calcular, Ágora hace el cálculo exacto y el verificador revisa la respuesta. Si los datos "
                "no alcanzan para responder, te lo dice y te explica qué datos harían falta.")
    historial = st.session_state.setdefault("chat", [])
    cliente_chat = resultado.cliente if resultado.modo != "sin_ia" else None
    if cliente_chat is None:
        st.info("Las preguntas escritas necesitan la IA. Mientras tanto, usa la **consulta guiada** de abajo.")
    else:
        st.markdown(E.rotulo("Preguntas que tus datos pueden responder"), unsafe_allow_html=True)
        for indice, sugerida in enumerate(P.sugerencias(resultado)):
            if st.button(sugerida, key=f"sug_{indice}", width="stretch"):
                st.session_state.pregunta_pendiente = sugerida
        with st.form("form_pregunta", clear_on_submit=True):
            escrita = st.text_input("Tu pregunta", placeholder="Ej.: " + (P.sugerencias(resultado) or ["¿Cuántos registros hay?"])[0])
            if st.form_submit_button("Preguntar", type="primary") and escrita.strip():
                st.session_state.pregunta_pendiente = escrita.strip()
        pendiente = st.session_state.pop("pregunta_pendiente", None)
        if pendiente:
            with st.spinner("El agente está pensando y calculando…"):
                historial.insert(0, preguntar(cliente_chat, pendiente, resultado))
    for respuesta in historial:
        with st.chat_message("user"):
            st.markdown(html.escape(respuesta.pregunta))
        with st.chat_message("assistant"):
            st.markdown(texto(respuesta.texto, resultado, st.session_state.get("con_fuentes", False)),
                        unsafe_allow_html=True)
            for r in respuesta.resultados:
                mostrar_resultado(r)
            if respuesta.aviso_ia:
                st.caption("La IA no respondió esta vez, así que Ágora armó esta respuesta de forma "
                           f"automática. Motivo técnico: {respuesta.aviso_ia[:220]}")
            if respuesta.agente is not None and respuesta.agente.observaciones:
                st.caption(f"El verificador corrigió {len(respuesta.agente.observaciones)} cifra(s) de esta respuesta.")

    st.markdown('<div class="titulo-bloque">Consulta guiada</div>', unsafe_allow_html=True)
    st.caption("Sin escribir: elige en los menús. Funciona incluso sin IA.")
    datos = resultado.limpieza.datos
    perfiles_ok = [p for p in resultado.perfiles if analizable(p) and p.clave in datos]
    medidas = [p for p in perfiles_ok if p.tipo in NUMERICOS]
    grupos = [p for p in perfiles_ok if p.tipo.value in {"categorico", "ordinal", "booleano"}
              and not p.alta_cardinalidad]
    calculos = ["Contar registros"] + [f"{a} de {m.nombre_original}" for m in medidas
                                       for a in ("Total", "Promedio", "Máximo", "Mínimo")]
    g1, g2, g3 = st.columns(3)
    calculo = g1.selectbox("¿Qué quieres calcular?", calculos)
    separar = g2.selectbox("¿Separado por?", ["Nada"] + [g.nombre_original for g in grupos])
    periodo = g3.selectbox("¿En el tiempo?", ["No", "Por mes", "Por trimestre", "Por año", "Por semana"],
                           disabled=resultado.motor.serie is None)
    f1, f2 = st.columns(2)
    filtro_col = f1.selectbox("Filtrar por (opcional)", ["Sin filtro"] + [g.nombre_original for g in grupos])
    filtro_vals = []
    if filtro_col != "Sin filtro":
        perfil_filtro = next(g for g in grupos if g.nombre_original == filtro_col)
        opciones = datos[perfil_filtro.clave].dropna().astype(str).value_counts().index.tolist()[:50]
        filtro_vals = f2.multiselect("Valores", opciones)
    if st.button("Calcular", type="primary"):
        medida, agregacion = None, "conteo"
        if calculo != "Contar registros":
            nombre_agr, nombre_med = calculo.split(" de ", 1)
            medida = next(m.clave for m in medidas if m.nombre_original == nombre_med)
            agregacion = {"Total": "suma", "Promedio": "promedio", "Máximo": "maximo", "Mínimo": "minimo"}[nombre_agr]
        consulta = Consulta(
            medida=medida, agregacion=agregacion,
            agrupar_por=[g.clave for g in grupos if g.nombre_original == separar],
            por_periodo={"No": None, "Por mes": "mes", "Por trimestre": "trimestre", "Por año": "anio",
                         "Por semana": "semana"}[periodo],
            filtros=[Filtro(columna=perfil_filtro.clave, operador="igual", valores=filtro_vals)]
            if filtro_vals else [], limite=20)
        try:
            r = ejecutar_consulta(consulta, datos, resultado.perfiles,
                                  resultado.motor.serie.fecha if resultado.motor.serie else None)
            st.markdown(f"**{r.titulo}**: {formato_valor(r.total, r.unidad)} "
                        f"({formato_valor(r.registros, 'registros')})" if r.total is not None else f"**{r.titulo}**")
            mostrar_resultado(r)
        except ErrorConsulta as error:
            st.warning(str(error))

# ------------------------------------------------------------- simulaciones
with pestana_simulacion:
    st.markdown("Prueba **qué pasaría si** una medida cambia, en todo el archivo o solo en un grupo. "
                "Son escenarios hipotéticos: muestran el efecto matemático del cambio, no predicen el futuro.")
    datos = resultado.limpieza.datos
    medidas = [p for p in resultado.perfiles if analizable(p) and p.clave in datos and p.tipo in NUMERICOS]
    grupos = [p for p in resultado.perfiles if analizable(p) and p.clave in datos
              and p.tipo.value in {"categorico", "ordinal", "booleano"} and not p.alta_cardinalidad]
    if not medidas:
        st.info("Tu archivo no tiene columnas numéricas para simular.")
    else:
        s1, s2 = st.columns(2)
        nombre_medida = s1.selectbox("¿Qué cambia?", [m.nombre_original for m in medidas])
        direccion = s2.radio("¿Sube o baja?", ["Baja", "Sube"], horizontal=True)
        s3, s4 = st.columns(2)
        donde = s3.selectbox("¿Dónde?", ["En todos los registros"] + [f"Solo en un grupo de {g.nombre_original}"
                                                                    for g in grupos])
        grupo = next((g for g in grupos if donde.endswith(g.nombre_original)), None)
        valores = []
        if grupo is not None:
            valores = s4.multiselect(f"¿Qué valores de {grupo.nombre_original}?",
                                     datos[grupo.clave].dropna().astype(str).value_counts().index.tolist()[:50])
        propio = st.slider("Tu propio porcentaje (opcional; 0 = usar los escenarios conservador, moderado y "
                           "optimista)", 0, 100, 0)
        medida = next(m for m in medidas if m.nombre_original == nombre_medida)
        if grupo is not None and not valores:
            st.caption("Elige al menos un valor del grupo.")
        else:
            sim = simular(datos, medida, -1 if direccion == "Baja" else 1,
                          grupo if valores else None, valores, propio or None)
            columnas = st.columns(1 + len(sim.escenarios))
            columnas[0].metric(f"Hoy ({sim.agregacion})", formato_valor(sim.base, sim.unidad))
            for columna, esc in zip(columnas[1:], sim.escenarios):
                columna.metric(f"{esc.nombre} ({formato_valor(esc.cambio_pct, '%')})",
                               formato_valor(esc.valor, sim.unidad),
                               delta=formato_valor(esc.variacion_pct, "%") if esc.variacion_pct is not None else None,
                               delta_color="off")
            for esc in sim.escenarios:
                st.markdown(f"- {html.escape(sim.frase(esc))}")
            st.caption(f"Registros afectados: {formato_valor(sim.registros_afectados, '')} de "
                       f"{formato_valor(sim.registros, '')}.")
            figura = go.Figure()
            if sim.por_grupo is not None:
                for nombre in sim.por_grupo.columns:
                    figura.add_bar(x=sim.por_grupo.index.astype(str), y=sim.por_grupo[nombre], name=nombre)
                titulo = f"{sim.agregacion.capitalize()} de «{sim.nombre_medida}» por {sim.por_grupo.index.name}"
            else:
                nombres = ["Hoy"] + [e.nombre for e in sim.escenarios]
                figura.add_bar(x=nombres, y=[sim.base] + [e.valor for e in sim.escenarios],
                               marker_color=["#888888"] * (1 + len(sim.escenarios)))
                titulo = f"{sim.agregacion.capitalize()} de «{sim.nombre_medida}» en cada escenario"
            figura.update_layout(title=titulo, separators=",.", height=380,
                                 barmode="group", margin={"l": 50, "r": 20, "t": 50, "b": 40})
            if sim.unidad == "moneda":
                figura.update_yaxes(tickprefix="$", tickformat=",.0f")
            st.plotly_chart(E.neon(figura), width="stretch")

# ------------------------------------------------------ trabajo de los agentes
with pestana_agentes:
    st.markdown("Ágora trabaja con **cuatro agentes de IA en cadena**: lo que entrega uno es lo que recibe el "
                "siguiente. Aquí está el trabajo de cada uno. Un verificador sin IA revisa las cifras de los "
                "agentes 2, 3 y 4.")
    estados = {e.etapa: e for e in resultado.etapas}

    def encabezado(etapa: str, titulo: str, agente) -> str:
        estado = estados.get(etapa)
        icono = P.ICONO[estado.estado] if estado else "⚪"
        origen = " · texto automático (sin IA)" if agente is not None and agente.respaldo else ""
        return f"{icono} {titulo}{origen}"

    if resultado.auditor is not None:
        with st.expander(encabezado("agente_1", "Agente 1 · Auditor de calidad", resultado.auditor)):
            salida = resultado.auditor.salida
            st.markdown(html.escape(salida.resumen))
            if salida.problemas:
                st.markdown("**Problemas encontrados**")
                for prob in salida.problemas:
                    st.markdown(f"- **{prob.severidad}** · {html.escape(prob.descripcion)} {html.escape(prob.impacto)}")
            propios = [a for a in resultado.ajustes if a.get("origen") == "agente_1"]
            if propios:
                st.markdown("**Cambios de tipo que propuso** (Python los valida antes de aceptarlos)")
                for aj in propios:
                    marca = "✅ aceptado" if aj["aceptado"] else "❌ rechazado"
                    st.markdown(f"- «{aj['columna']}» → {aj.get('propuesto')}: {marca}. {html.escape(aj.get('motivo', ''))}")
    if resultado.analista is not None:
        with st.expander(encabezado("agente_2", "Agente 2 · Analista", resultado.analista)):
            for h in resultado.analista.salida.hallazgos:
                st.markdown(f"**{html.escape(h.titulo)}**  \n"
                            f"{texto(h.explicacion, resultado, st.session_state.get('con_fuentes', False))}",
                            unsafe_allow_html=True)
            for muestra in resultado.motor.muestras:
                if muestra.esquema is not None:
                    st.markdown(f"**Temas que encontró en «{muestra.nombre}»**")
                    for cat in muestra.esquema.categorias:
                        st.markdown(f"- {html.escape(cat.nombre)}: {html.escape(cat.definicion)}")
    if resultado.interprete is not None:
        with st.expander(encabezado("agente_3", "Agente 3 · Intérprete", resultado.interprete)):
            salida = resultado.interprete.salida
            st.markdown(f"**De qué trata:** {html.escape(salida.dominio.nombre)} "
                        f"({P.CONFIANZA[salida.dominio.confianza]}), según las columnas "
                        f"{', '.join(salida.dominio.columnas_evidencia)}.")
            iconos = {"riesgo": "⚠️ Riesgo", "oportunidad": "🌱 Oportunidad", "alerta_calidad": "🧹 Calidad"}
            for imp in salida.implicaciones:
                st.markdown(f"- **{iconos[imp.clase]} · prioridad {imp.prioridad}:** "
                            f"{texto(imp.hallazgo + '. ' + imp.significado, resultado, st.session_state.get('con_fuentes', False))}",
                            unsafe_allow_html=True)
    if resultado.redactor is not None:
        with st.expander(encabezado("agente_4", "Agente 4 · Redactor del informe", resultado.redactor)):
            st.markdown("Escribió el informe de la pestaña **Informe** y propuso estos gráficos:")
            for g in resultado.graficos:
                estado_g = "✅ dibujado" if g.figura is not None else f"❌ descartado ({g.rechazo})"
                origen = "" if g.origen == "agente" else " · gráfico de respaldo"
                st.markdown(f"- {html.escape(g.directiva.titulo)} ({g.directiva.tipo}): {estado_g}{origen}")
    with st.expander("🔎 Verificador de cifras (sin IA)"):
        total = 0
        for nombre, etiqueta in (("analista", "Agente 2"), ("interprete", "Agente 3"), ("redactor", "Agente 4")):
            agente = getattr(resultado, nombre)
            if agente is None:
                continue
            total += len(agente.observaciones)
            if agente.observaciones:
                corregidos = len(agente.observaciones) - len(agente.observaciones_finales)
                st.markdown(f"**{etiqueta}:** encontró {len(agente.observaciones)} problema(s) y "
                            f"{corregidos} se corrigieron.")
                for obs in agente.observaciones[:8]:
                    st.markdown(f"- {html.escape(obs.problema)}")
        if total == 0:
            st.markdown("Todas las cifras de los agentes coincidieron con los cálculos a la primera.")

# ------------------------------------------------------------------ columnas
with pestana_columnas:
    st.markdown("Así entendió Ágora cada columna de tu archivo. Si alguna está mal, cámbiala en "
                "**Qué es** y pulsa **Volver a analizar**.")
    tabla = pd.DataFrame([{
        "Columna": p.nombre_original,
        "Qué es": P.NOMBRE_TIPO[p.tipo],
        "Datos completos": round(100 - p.pct_vacios, 1),
        "Ejemplo": "🔒 protegido" if p.personal else ", ".join(p.ejemplos[:2]),
        "Aviso": (f"🔒 {P.PERSONAL[p.personal]}: no se envía a la IA" if p.personal else "")
                 or " · ".join(p.advertencias[:1]),
        "_clave": p.clave,
    } for p in resultado.perfiles])
    editada = st.data_editor(
        tabla, hide_index=True, width="stretch",
        disabled=["Columna", "Datos completos", "Ejemplo", "Aviso"],
        column_order=["Columna", "Qué es", "Datos completos", "Ejemplo", "Aviso"],
        column_config={
            "Qué es": st.column_config.SelectboxColumn(options=list(P.NOMBRE_TIPO.values()), required=True),
            "Datos completos": st.column_config.ProgressColumn(format="%.0f %%", min_value=0, max_value=100),
        }, key="editor_tipos")
    cambios = {}
    for (_, original), (_, nueva) in zip(tabla.iterrows(), editada.iterrows()):
        if nueva["Qué es"] != original["Qué es"]:
            cambios[original["_clave"]] = P.TIPO_DESDE_NOMBRE[nueva["Qué es"]]
    if cambios:
        if st.button(f"Volver a analizar ({len(cambios)} cambio{'s' if len(cambios) > 1 else ''})",
                     type="primary"):
            with st.spinner("Volviendo a analizar…"):
                st.session_state.resultado = reanudar(resultado, cambios)
            st.rerun()
    with st.expander("¿Qué significa cada tipo?"):
        for tipo, nombre in P.NOMBRE_TIPO.items():
            st.markdown(f"**{nombre}**: {P.QUE_ES[tipo]}")
    registro = resultado.ingesta.registro + (resultado.limpieza.registro if resultado.limpieza else [])
    arreglos = [r for r in registro if r.regla != "encabezados_normalizados"]
    if arreglos:
        st.markdown("**Lo que Ágora arregló o encontró en tu archivo**")
        explicacion = {
            "filas_de_titulo": "Se saltaron filas de título al inicio",
            "fila_de_totales": "Se quitó la fila de totales del final",
            "categorias_equivalentes": "Se unieron valores escritos de forma distinta",
            "marcadores_de_vacio": "Valores como N/A o «-» se tomaron como vacíos",
            "no_convertible_a_numero": "Valores que no son números",
            "no_convertible_a_fecha": "Valores que no son fechas",
            "duplicados_reportados": "Filas repetidas (se conservaron)",
            "duplicados_eliminados": "Filas repetidas eliminadas",
            "identificador_repetido": "Códigos repetidos con datos distintos",
            "valores_imposibles": "Valores imposibles, que no se usaron",
            "filas_vacias": "Filas vacías eliminadas",
            "muestreo": "Se analizó una muestra por el tamaño del archivo",
            "filas_mal_formadas": "Filas mal formadas que se apartaron",
            "sin_encabezado": "El archivo no tenía títulos de columna",
        }
        for r in arreglos:
            donde = f" en «{resultado.ingesta.nombres_originales.get(r.columna, r.columna)}»" if r.columna else ""
            cuantas = f" ({formato_valor(r.filas, 'filas')})" if r.filas else ""
            ejemplo = f": {', '.join(r.ejemplos[:2])}" if r.ejemplos and r.regla in {
                "categorias_equivalentes", "no_convertible_a_numero", "no_convertible_a_fecha"} else ""
            st.markdown(f"- {explicacion.get(r.regla, r.regla)}{donde}{cuantas}{html.escape(ejemplo)}")

# --------------------------------------------------------- detalles técnicos
with pestana_tecnica:
    st.caption("Información para el equipo técnico y para la sustentación.")
    st.markdown("**Etapas del proceso**")
    st.dataframe(pd.DataFrame([{"Etapa": P.nombre_etapa(e.etapa), "Estado": f"{P.ICONO[e.estado]} {e.estado.value}",
                                "Segundos": e.segundos, "Detalle": e.motivo} for e in resultado.etapas]),
                 hide_index=True, width="stretch")
    st.markdown("**Hechos calculados** (toda cifra del informe sale de aquí)")
    st.dataframe(pd.DataFrame([{"Id": h.id, "Tipo": h.categoria, "Hecho": h.frase, "Detalle técnico": h.detalle,
                                "Registros": h.n, "Relevancia": h.relevancia,
                                "Advertencias": " · ".join(h.advertencias)} for h in resultado.hechos]),
                 hide_index=True, width="stretch", height=360)
    st.markdown("**Tipos de columna (nombre técnico)**")
    st.dataframe(pd.DataFrame([{"Columna": p.nombre_original, "Clave": p.clave, "Tipo": p.tipo.value,
                                "% vacíos": p.pct_vacios, "% válido": p.pct_convertible,
                                "Distintos": p.n_distintos, "Se suma": p.aditiva,
                                "Advertencias": " · ".join(p.advertencias)} for p in resultado.perfiles]),
                 hide_index=True, width="stretch")
    if resultado.ajustes:
        st.markdown("**Ajustes de tipo propuestos por el Agente 1 o por el usuario**")
        st.dataframe(pd.DataFrame(resultado.ajustes), hide_index=True, width="stretch")
    for nombre, etiqueta in (("analista", "Agente 2"), ("interprete", "Agente 3"), ("redactor", "Agente 4")):
        agente = getattr(resultado, nombre)
        if agente is not None and agente.observaciones:
            with st.expander(f"Verificador · {etiqueta}: {len(agente.observaciones)} problemas detectados"):
                for obs in agente.observaciones:
                    st.markdown(f"- {html.escape(obs.problema)} — «{html.escape(obs.oracion[:200])}»")
    rechazados = [g for g in resultado.graficos if g.rechazo]
    if rechazados:
        with st.expander(f"{len(rechazados)} gráficos descartados"):
            for g in rechazados:
                st.markdown(f"- {html.escape(g.directiva.titulo)}: {html.escape(g.rechazo)}")
    if resultado.carpeta_run:
        st.caption(f"Registro de esta ejecución: {resultado.carpeta_run}")

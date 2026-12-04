"""Exportación del informe: HTML autónomo, Markdown y ZIP de la ejecución.

Estructura (igual a la pantalla): 1 Identificación · 2 Resumen ejecutivo ·
3 Calidad · 4 Resultados principales · 5 Gráficos · 6 Interpretación ·
7 Conclusiones · 8 Recomendaciones · 9 Limitaciones · Anexo de cifras.
"""

from __future__ import annotations

import html
import io
import zipfile
from pathlib import Path

from agora import presentacion as P
from agora.analisis.hechos import formato_valor
from agora.pipeline import ResultadoAgora

nombre_etapa = P.nombre_etapa
PLAZOS = (("corto", "Para hacer ya (próximas semanas)"), ("mediano", "Para los próximos meses"))


def _bloques(resultado: ResultadoAgora):
    """Secuencia de (título, tipo, contenido) en el orden del informe."""
    informe = resultado.informe
    bloques = [("Identificación del análisis", "ficha", P.identificacion(resultado)),
               ("Resumen ejecutivo", "resumen", informe.resumen_ejecutivo)]
    for seccion in P.secciones_ordenadas(informe):
        bloques.append((seccion.titulo, "parrafos", seccion.parrafos))
        if seccion.titulo == "Resultados principales":
            bloques.append(("Gráficos", "graficos", [g for g in resultado.graficos if g.figura is not None]))
        if seccion.titulo == "Conclusiones":
            bloques.append(("Recomendaciones", "recomendaciones", informe.recomendaciones))
    return bloques


def _citados(resultado: ResultadoAgora) -> list:
    informe = resultado.informe
    textos = [informe.resumen_ejecutivo] + [p for s in informe.secciones for p in s.parrafos]
    ids = {i for t in textos for m in P.CITA.findall(t) for i in P.UNA_CITA.findall(m)}
    ids |= {h for r in informe.recomendaciones for h in r.hechos}
    por_id = {h.id: h for h in resultado.hechos}
    return [por_id[i] for i in sorted(ids, key=lambda x: int(x[2:])) if i in por_id]


def markdown(resultado: ResultadoAgora) -> str:
    informe = resultado.informe
    lineas = [f"# {informe.titulo}", ""]
    for numero, (titulo, tipo, contenido) in enumerate(_bloques(resultado), 1):
        if tipo == "graficos" and not contenido:
            continue
        lineas += [f"## {numero}. {titulo}", ""]
        if tipo == "ficha":
            lineas += [f"- **{d.etiqueta}:** {d.valor}" for d in contenido] + [""]
        elif tipo == "resumen":
            lineas += [P.quitar_citas(contenido), ""]
        elif tipo == "parrafos":
            lineas += [f"{P.quitar_citas(p)}\n" for p in contenido]
        elif tipo == "graficos":
            lineas += [f"- {g.directiva.titulo}" for g in contenido] + [""]
        elif tipo == "recomendaciones":
            for plazo, etiqueta in PLAZOS:
                grupo = [r for r in contenido if r.plazo == plazo]
                if grupo:
                    lineas += [f"**{etiqueta}**", ""]
                    lineas += [f"- ({r.prioridad}) {P.quitar_citas(r.accion)}" for r in grupo] + [""]
    lineas += ["## Anexo: de dónde sale cada cifra", "", "| Id | Cálculo | Registros |", "| --- | --- | --- |"]
    lineas += [f"| {h.id} | {h.frase.replace('|', '/')} | {formato_valor(h.n, '')} |" for h in _citados(resultado)]
    return "\n".join(lineas) + "\n"


def _parrafo_html(texto: str, por_id: dict) -> str:
    seguro = html.escape(texto)

    def cita(m):
        partes = []
        for ident in P.UNA_CITA.findall(m.group(1)):
            hecho = por_id.get(ident)
            titulo = html.escape(hecho.frase if hecho else "Cifra no encontrada", quote=True)
            partes.append(f'<sup class="cita" title="{titulo}">{ident}</sup>')
        return "".join(partes)

    return P.CITA.sub(cita, seguro)


def html_autonomo(resultado: ResultadoAgora) -> str:
    informe = resultado.informe
    por_id = {h.id: h for h in resultado.hechos}
    partes = [f"<h1>{html.escape(informe.titulo)}</h1>"]
    tarjetas = P.indicadores_clave(resultado)
    if tarjetas:
        partes.append('<div class="tarjetas">' + "".join(
            f'<div class="tarjeta"><div class="t-et">{html.escape(d.etiqueta)}</div>'
            f'<div class="t-val">{html.escape(d.valor)}</div></div>' for d, _ in tarjetas) + "</div>")
    numero = 0
    for titulo, tipo, contenido in _bloques(resultado):
        if tipo == "graficos" and not contenido:
            continue
        numero += 1
        partes.append(f"<h2>{numero}. {html.escape(titulo)}</h2>")
        if tipo == "ficha":
            partes.append('<div class="ficha">' + "".join(
                f"<b>{html.escape(d.etiqueta)}</b><span>{html.escape(d.valor)}</span>" for d in contenido)
                + "</div>")
        elif tipo == "resumen":
            partes.append(f'<p class="resumen">{_parrafo_html(contenido, por_id)}</p>')
        elif tipo == "parrafos":
            partes += [f"<p>{_parrafo_html(p, por_id)}</p>" for p in contenido]
        elif tipo == "graficos":
            for indice, g in enumerate(contenido):
                partes.append('<div class="grafico">' + g.figura.to_html(
                    full_html=False, include_plotlyjs=indice == 0, config={"displaylogo": False}) + "</div>")
        elif tipo == "recomendaciones":
            for plazo, etiqueta in PLAZOS:
                grupo = [r for r in contenido if r.plazo == plazo]
                if grupo:
                    partes.append(f"<h3>{etiqueta}</h3><ul>")
                    for r in grupo:
                        citas = " ".join(f"[{h}]" for h in r.hechos)
                        partes.append(f'<li><span class="prioridad {r.prioridad}">prioridad {r.prioridad}</span> '
                                      f"{_parrafo_html(r.accion + ' ' + citas, por_id)}</li>")
                    partes.append("</ul>")
    partes.append('<h2>Anexo: de dónde sale cada cifra</h2><table><tr><th>Id</th><th>Cálculo</th>'
                  "<th>Registros</th></tr>")
    partes += [f"<tr><td>{h.id}</td><td>{html.escape(h.frase)}</td><td>{formato_valor(h.n, '')}</td></tr>"
               for h in _citados(resultado)]
    partes.append("</table>")
    estilos = """
    body{font-family:Inter,'Segoe UI',Arial,sans-serif;max-width:920px;margin:40px auto;padding:0 20px;color:#1d2733;line-height:1.6}
    h1{font-size:30px;margin-bottom:8px} h2{font-size:20px;margin-top:34px;border-bottom:1px solid #dde3ea;padding-bottom:6px}
    h3{font-size:16px;margin:18px 0 6px}
    .resumen{font-size:17px;background:#F3F6FA;border-left:4px solid #2F5D8A;padding:14px 18px;border-radius:6px}
    .ficha{display:grid;grid-template-columns:190px 1fr;gap:6px 18px} .ficha b{color:#5b6875}
    .tarjetas{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0}
    .tarjeta{flex:1;min-width:170px;border:1px solid #dde3ea;border-radius:8px;padding:12px 14px}
    .t-et{font-size:13px;color:#5b6875} .t-val{font-size:24px;font-weight:700}
    .cita{font-size:10px;color:#2f5d8a;cursor:help;margin-left:2px}
    .prioridad{font-size:12px;border-radius:4px;padding:1px 6px;margin-right:4px;color:#fff}
    .alta{background:#b5473a}.media{background:#d98e04}.baja{background:#5b6875}
    table{border-collapse:collapse;width:100%;font-size:14px} td,th{border-bottom:1px solid #dde3ea;padding:6px 8px;text-align:left}
    .grafico{margin:18px 0}
    """
    return (f"<!DOCTYPE html><html lang=\"es\"><head><meta charset=\"utf-8\"><title>{html.escape(informe.titulo)}"
            f"</title><style>{estilos}</style></head><body>{''.join(partes)}</body></html>")


def zip_ejecucion(resultado: ResultadoAgora) -> bytes:
    """ZIP con el informe y el registro de la ejecución (hechos, prompts, respuestas, verificador)."""
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as archivo:
        archivo.writestr("informe.md", markdown(resultado))
        archivo.writestr("informe.html", html_autonomo(resultado))
        if resultado.carpeta_run and Path(resultado.carpeta_run).exists():
            for ruta in sorted(Path(resultado.carpeta_run).iterdir()):
                archivo.write(ruta, f"ejecucion/{ruta.name}")
    return memoria.getvalue()

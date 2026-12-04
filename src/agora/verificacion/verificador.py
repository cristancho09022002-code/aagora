"""Verificador determinista de las salidas de los agentes.

Comprueba en cada texto: citas existentes, cifras respaldadas por un hecho
citado, lenguaje causal sobre relaciones, ausencia de datos personales y
columnas existentes. Convierte la regla "no inventes cifras" en una garantía.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pydantic import BaseModel

from agora import config
from agora.contratos import (
    Hecho,
    RespuestaChat,
    SalidaAnalista,
    SalidaInterprete,
    SalidaRedactor,
)
from agora.perfilado.personales import CELULAR, CORREO

CITA = re.compile(r"\[?\b(H-\d{3,4})\b\]?")
_QUITAR = [
    re.compile(r"«[^»]*»"), re.compile(r"`[^`]*`"), re.compile(r"\"[^\"]*\""),
    re.compile(r"\bH-\d{3,4}\b"),
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"), re.compile(r"\b\d{4}-\d{2}\b"),
    re.compile(r"\b\d{4}-T[1-4]\b"), re.compile(r"(?m)^\s*\d+[.)]\s"),
    re.compile(r"\bIC 95 ?%"), re.compile(r"\b95 ?% de confianza"),
]
_NUMERO = re.compile(
    r"(?P<signo>[-−])?\$?\s?(?P<num>\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)"
    r"\s?(?P<escala>millones|millón|millon|mil millones|mil|billones|k|M)?\b\s?(?P<pct>%)?"
)
_ESCALAS = {"mil": 1e3, "k": 1e3, "millones": 1e6, "millón": 1e6, "millon": 1e6, "M": 1e6,
            "mil millones": 1e9, "billones": 1e12}
CAUSALES = re.compile(r"(?i)(?<!no )\b(causa|causan|causó|provoca|provocan|provocó|debido a|gracias a|"
                      r"ocasiona|ocasionan|genera que|hace que)\b")
MARCAS_PERSONALES = re.compile(r"\[(NOMBRE|CORREO|TELEFONO|DOCUMENTO|DIRECCION)\]")


@dataclass
class Observacion:
    campo: str
    oracion: str
    problema: str


def _candidatos(texto_num: str, escala: str | None) -> list[tuple[float, float]]:
    """Interpretaciones posibles de una cifra: (valor, precisión)."""
    factor = _ESCALAS.get(escala or "", 1.0)
    salida = []
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", texto_num):
        entero, _, dec = texto_num.partition(",")
        valor = float(entero.replace(".", "") + ("." + dec if dec else ""))
        salida.append((valor * factor, 0.5 * 10 ** (-len(dec)) * factor))
    if re.fullmatch(r"\d+,\d+", texto_num):
        entero, dec = texto_num.split(",")
        salida.append((float(f"{entero}.{dec}") * factor, 0.5 * 10 ** (-len(dec)) * factor))
    if re.fullmatch(r"\d+\.\d+", texto_num):
        entero, dec = texto_num.split(".")
        salida.append((float(texto_num) * factor, 0.5 * 10 ** (-len(dec)) * factor))
        if len(dec) == 3:
            salida.append((float(entero + dec) * factor, 0.5 * factor))
    if re.fullmatch(r"\d+", texto_num):
        salida.append((float(texto_num) * factor, 0.5 * factor))
    return salida


def extraer_cifras(texto: str) -> list[tuple[str, list[tuple[float, float]]]]:
    """Cifras de un texto con sus interpretaciones; ignora años, ids y numeraciones."""
    limpio = texto
    for patron in _QUITAR:
        limpio = patron.sub(" ", limpio)
    cifras = []
    for m in _NUMERO.finditer(limpio):
        num = m.group("num")
        con_unidad = bool(m.group("pct") or m.group("escala") or "$" in m.group(0))
        if re.fullmatch(r"\d+", num) and not con_unidad:
            valor = int(num)
            if config.ANIO_MIN <= valor <= config.ANIO_MAX or valor <= 10:
                continue
        signo = -1 if m.group("signo") else 1
        candidatos = [(signo * v, p) for v, p in _candidatos(num, m.group("escala"))]
        cifras.append((m.group(0).strip(), candidatos))
    return cifras


def _valores_hecho(hecho: Hecho) -> list[float]:
    valores = []
    if isinstance(hecho.valor, (int, float)) and not isinstance(hecho.valor, bool):
        valores.append(float(hecho.valor))
    for texto in [hecho.frase, hecho.detalle, *hecho.advertencias]:
        for _, candidatos in extraer_cifras(texto):
            valores += [v for v, _ in candidatos]
    return valores


def _coincide(candidatos: list[tuple[float, float]], valores: list[float]) -> bool:
    for x, precision in candidatos:
        for v in valores:
            tolerancia = max(config.TOLERANCIA_CIFRA * abs(v), precision)
            if abs(abs(x) - abs(v)) <= tolerancia + 1e-9:
                return True
    return False


def oraciones(texto: str) -> list[str]:
    # Una cita escrita después del punto pertenece a la oración anterior:
    # "… registros. [H-022] La siguiente…" → "… registros [H-022]. La siguiente…"
    texto = re.sub(r"([.!?])((?:\s*\[H-\d{3,4}(?:\s*[,;]\s*H-\d{3,4})*\])+)",
                   lambda m: m.group(2) + m.group(1), texto)
    partes = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«\[])|\n+", texto)
    return [p.strip() for p in partes if p and p.strip()]


def verificar_texto(texto: str, hechos: dict[str, Hecho], campo: str = "") -> list[Observacion]:
    observaciones = []
    citas_parrafo = set(CITA.findall(texto))
    for cita in sorted(citas_parrafo):
        if cita not in hechos:
            observaciones.append(Observacion(campo, cita, f"Se cita {cita}, que no existe"))
    for oracion in oraciones(texto):
        citas = [c for c in CITA.findall(oracion) if c in hechos] or [
            c for c in citas_parrafo if c in hechos]
        valores = [v for c in citas for v in _valores_hecho(hechos[c])]
        for cifra, candidatos in extraer_cifras(oracion):
            if not candidatos:
                continue
            if not citas:
                observaciones.append(Observacion(
                    campo, oracion, f"La cifra {cifra} no cita ningún hecho"))
            elif not _coincide(candidatos, valores):
                detalle = "; ".join(f"{c} = {hechos[c].valor}" for c in citas[:3])
                observaciones.append(Observacion(
                    campo, oracion, f"La cifra {cifra} no coincide con los hechos citados ({detalle})"))
        if CAUSALES.search(oracion) and any(hechos[c].categoria == "relacion" for c in citas):
            observaciones.append(Observacion(
                campo, oracion, "Usa lenguaje causal sobre una asociación estadística"))
        if CORREO.search(oracion) or CELULAR.search(oracion) or MARCAS_PERSONALES.search(oracion):
            observaciones.append(Observacion(campo, oracion, "Contiene datos personales"))
    return observaciones


def _citas_listadas(ids: list[str], hechos: dict[str, Hecho], campo: str) -> list[Observacion]:
    return [Observacion(campo, i, f"Se cita {i}, que no existe") for i in ids if i not in hechos]


def textos_de(salida: BaseModel) -> list[tuple[str, str]]:
    """(campo, texto) de cada texto libre de una salida de agente."""
    textos: list[tuple[str, str]] = []
    if isinstance(salida, SalidaAnalista):
        for i, h in enumerate(salida.hallazgos):
            citas = " ".join(f"[{c}]" for c in h.hechos)
            textos += [(f"hallazgos[{i}].titulo", f"{h.titulo} {citas}"),
                       (f"hallazgos[{i}].explicacion", f"{h.explicacion} {citas}")]
    elif isinstance(salida, SalidaInterprete):
        for i, imp in enumerate(salida.implicaciones):
            citas = " ".join(f"[{c}]" for c in imp.hechos)
            textos += [(f"implicaciones[{i}].hallazgo", f"{imp.hallazgo} {citas}"),
                       (f"implicaciones[{i}].significado", f"{imp.significado} {citas}")]
    elif isinstance(salida, RespuestaChat):
        textos.append(("respuesta", salida.respuesta + " " + " ".join(f"[{c}]" for c in salida.hechos)))
    elif isinstance(salida, SalidaRedactor):
        textos.append(("resumen_ejecutivo", salida.resumen_ejecutivo))
        for i, s in enumerate(salida.secciones):
            for j, p in enumerate(s.parrafos):
                textos.append((f"secciones[{i}].parrafos[{j}]", p))
        for i, r in enumerate(salida.recomendaciones):
            textos.append((f"recomendaciones[{i}]", f"{r.accion} " + " ".join(f"[{c}]" for c in r.hechos)))
        for i, g in enumerate(salida.graficos):
            textos.append((f"graficos[{i}].titulo", f"{g.titulo} " + " ".join(f"[{c}]" for c in g.hechos)))
    return textos


def verificar_salida(salida: BaseModel, hechos: list[Hecho],
                     columnas: set[str] | None = None) -> list[Observacion]:
    por_id = {h.id: h for h in hechos}
    observaciones: list[Observacion] = []
    for campo, texto in textos_de(salida):
        observaciones += verificar_texto(texto, por_id, campo)
    if isinstance(salida, SalidaAnalista):
        for i, h in enumerate(salida.hallazgos):
            observaciones += _citas_listadas(h.hechos, por_id, f"hallazgos[{i}].hechos")
    if isinstance(salida, SalidaInterprete):
        for i, imp in enumerate(salida.implicaciones):
            observaciones += _citas_listadas(imp.hechos, por_id, f"implicaciones[{i}].hechos")
        if columnas is not None:
            for c in salida.dominio.columnas_evidencia:
                if c not in columnas:
                    observaciones.append(Observacion("dominio", c, f"La columna «{c}» no existe"))
    if isinstance(salida, SalidaRedactor):
        for i, r in enumerate(salida.recomendaciones):
            observaciones += _citas_listadas(r.hechos, por_id, f"recomendaciones[{i}].hechos")
    # una observación por oración y problema
    vistos, unicas = set(), []
    for o in observaciones:
        if (o.oracion, o.problema) not in vistos:
            vistos.add((o.oracion, o.problema))
            unicas.append(o)
    return unicas


def describir(observaciones: list[Observacion]) -> str:
    return "\n".join(f"- [{o.campo}] {o.problema}. Oración: \"{o.oracion[:200]}\"" for o in observaciones)


def quitar_oraciones(texto: str, malas: set[str]) -> str:
    """Elimina del texto las oraciones señaladas por el verificador."""
    conservadas = [o for o in oraciones(texto) if o not in malas]
    return " ".join(conservadas)

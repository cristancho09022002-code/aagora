"""Carga del catálogo de prompts (YAML versionado) y armado de payloads.

Los payloads respetan el presupuesto de tokens: los hechos de menor relevancia
se recortan primero; los de calidad y los 25 más relevantes se conservan.
"""

from __future__ import annotations

import json
import os
from functools import cache
from pathlib import Path

import yaml
from pydantic import BaseModel

from agora import config
from agora.analisis.hechos import ordenar_por_relevancia
from agora.analisis.univariado import analizable
from agora.contratos import CambioRegistro, Hecho, PerfilColumna, TipoColumna


def carpeta_prompts() -> Path:
    candidatas = [os.getenv("AGORA_PROMPTS"), Path(__file__).resolve().parents[1] / "prompts"]
    for candidata in candidatas:
        if candidata and Path(candidata, "auditor.yaml").exists():
            return Path(candidata)
    raise FileNotFoundError("No se encontró src/agora/prompts/ con el catálogo de prompts")


@cache
def cargar(agente: str) -> dict:
    return yaml.safe_load((carpeta_prompts() / f"{agente}.yaml").read_text(encoding="utf-8"))


def version(agente: str) -> str:
    return f"{agente} v{cargar(agente)['version']}"


def tokens_aprox(texto: str) -> int:
    """Aproximación conservadora: 1 token ≈ 3,5 caracteres en español."""
    return int(len(texto) / 3.5) + 1


def a_json(valor) -> str:
    if isinstance(valor, BaseModel):
        valor = valor.model_dump(mode="json")
    elif isinstance(valor, list) and valor and isinstance(valor[0], BaseModel):
        valor = [v.model_dump(mode="json") for v in valor]
    return json.dumps(valor, ensure_ascii=False, separators=(",", ":"))


def perfiles_payload(perfiles: list[PerfilColumna], ejemplos: int = 5) -> list[dict]:
    salida = []
    for p in perfiles:
        if p.tipo in {TipoColumna.VACIA, TipoColumna.CONSTANTE}:
            salida.append({"clave": p.clave, "nombre": p.nombre_original, "tipo": p.tipo.value})
            continue
        salida.append({
            "clave": p.clave, "nombre": p.nombre_original, "tipo": p.tipo.value,
            "dato_personal": p.personal, "aditiva": p.aditiva,
            "pct_vacios": p.pct_vacios, "pct_convertible": p.pct_convertible,
            "n_distintos": p.n_distintos, "ejemplos": p.ejemplos[:ejemplos],
            "advertencias": p.advertencias,
        })
    return salida


def hechos_payload(hechos: list[Hecho], presupuesto_tokens: int) -> list[dict]:
    ordenados = ordenar_por_relevancia(hechos)
    obligatorios = {h.id for h in ordenados[: config.HECHOS_SIEMPRE]}
    obligatorios |= {h.id for h in hechos if h.categoria == "calidad"}
    elegidos, usados = [], 0
    for h in ordenados:
        item = h.model_dump(mode="json", exclude={"relevancia"})
        costo = tokens_aprox(a_json(item))
        if h.id in obligatorios or usados + costo <= presupuesto_tokens:
            elegidos.append(item)
            usados += costo
    return sorted(elegidos, key=lambda x: int(x["id"][2:]))


def catalogo(perfiles: list[PerfilColumna]) -> list[dict]:
    return [{"clave": p.clave, "nombre": p.nombre_original, "tipo": p.tipo.value}
            for p in perfiles if analizable(p)]


def registro_payload(registro: list[CambioRegistro]) -> list[dict]:
    return [r.model_dump(mode="json", exclude_defaults=True) for r in registro]


def armar(plantilla: str, **valores) -> str:
    """Rellena una plantilla del catálogo; los valores no se reinterpretan."""
    texto = plantilla
    for clave, valor in valores.items():
        texto = texto.replace("{" + clave + "}", valor if isinstance(valor, str) else a_json(valor))
    return texto


def presupuesto_para_hechos(fijo: str) -> int:
    return max(4000, config.MAX_TOKENS_ENTRADA - tokens_aprox(fijo) - 1500)

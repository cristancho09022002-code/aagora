"""Genera docs/catalogo_prompts.md desde src/agora/prompts/*.yaml (fuente única).

Uso:  agora-catalogo [salida.md]
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

from agora.agentes.prompts import carpeta_prompts

ORDEN = ["auditor", "analista", "analista_texto", "interprete", "redactor", "consultor"]


def generar(salida: Path | None = None) -> Path:
    salida = Path(salida or "docs/catalogo_prompts.md")
    salida.parent.mkdir(parents=True, exist_ok=True)
    lineas = ["# Catálogo de prompts de Ágora", "",
              ("Generado desde `src/agora/prompts/*.yaml`. Cada cambio de prompt sube su versión y "
               "se anota en la matriz de auditoría."), ""]
    for agente in ORDEN:
        ficha = yaml.safe_load((carpeta_prompts() / f"{agente}.yaml").read_text(encoding="utf-8"))
        lineas += [f"## {ficha['rol']} · `{agente}` v{ficha['version']}", "",
                   f"**Objetivo:** {ficha['objetivo']}", ""]
        for clave in ("plantilla", "plantilla_esquema", "plantilla_clasificacion", "plantilla_plan",
                      "plantilla_respuesta"):
            if clave in ficha:
                if clave != "plantilla":
                    lineas += [f"### {clave.replace('plantilla_', '').capitalize()}", ""]
                lineas += ["```text", ficha[clave].rstrip(), "```", ""]
    salida.write_text("\n".join(lineas), encoding="utf-8")
    return salida


def main() -> None:
    print(f"Catálogo generado en {generar(*(Path(a) for a in sys.argv[1:2]))}")


if __name__ == "__main__":
    main()

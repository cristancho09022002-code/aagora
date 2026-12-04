"""Genera la matriz de auditoría a partir de los registros de ejecución (runs/).

Cada fila sale de un problema real detectado por el verificador o de un
agente que falló, no de memoria. El equipo completa "Ajuste aplicado",
"Re-prueba" y la versión nueva del prompt.

Uso:  agora-matriz [carpeta_runs] [salida.xlsx]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from agora import config

AGENTE = {"analista": "2 · Analista", "interprete": "3 · Intérprete", "redactor": "4 · Redactor"}
COLUMNAS = ["Id", "Dataset", "Agente auditado", "Esperado", "Obtenido", "Ajuste aplicado",
            "Versión del prompt", "Re-prueba", "Ejecución"]


def _version(carpeta: Path, agente: str) -> str:
    ruta = carpeta / "llamadas.jsonl"
    if not ruta.exists():
        return ""
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        llamada = json.loads(linea)
        if llamada.get("agente") == agente:
            return llamada.get("version", "")
    return ""


def filas_desde_runs(carpeta_runs: Path) -> list[dict]:
    filas = []
    for carpeta in sorted(p for p in Path(carpeta_runs).iterdir() if p.is_dir()):
        resumen_ruta, verificador_ruta = carpeta / "resumen.json", carpeta / "verificador.json"
        if not resumen_ruta.exists() or not verificador_ruta.exists():
            continue
        resumen = json.loads(resumen_ruta.read_text(encoding="utf-8"))
        verificador = json.loads(verificador_ruta.read_text(encoding="utf-8"))
        for agente, datos in verificador.items():
            for obs in datos.get("iniciales", []):
                corregido = obs not in datos.get("finales", [])
                filas.append({
                    "Dataset": resumen["archivo"], "Agente auditado": AGENTE.get(agente, agente),
                    "Esperado": "Cifras y citas respaldadas por los hechos calculados",
                    "Obtenido": f"{obs['problema']}. «{obs['oracion'][:160]}»",
                    "Ajuste aplicado": "Corregido por el ciclo verificador → agente" if corregido
                    else "Pendiente: ajustar el prompt",
                    "Versión del prompt": _version(carpeta, agente),
                    "Re-prueba": "Aprobada" if corregido else "",
                    "Ejecución": f"runs/{carpeta.name}",
                })
            if datos.get("respaldo") and resumen.get("modo") != "sin_ia":
                filas.append({
                    "Dataset": resumen["archivo"], "Agente auditado": AGENTE.get(agente, agente),
                    "Esperado": "Salida JSON válida con el esquema del agente",
                    "Obtenido": datos.get("motivo", "")[:200], "Ajuste aplicado": "",
                    "Versión del prompt": _version(carpeta, agente), "Re-prueba": "",
                    "Ejecución": f"runs/{carpeta.name}",
                })
        for ajuste in resumen.get("ajustes", []):
            if ajuste.get("origen") == "agente_1" and not ajuste.get("aceptado"):
                filas.append({
                    "Dataset": resumen["archivo"], "Agente auditado": "1 · Auditor",
                    "Esperado": "Ajustes de tipo con evidencia en los datos",
                    "Obtenido": f"Propuso {ajuste.get('propuesto')} para «{ajuste['columna']}»: "
                                f"{ajuste.get('motivo')}",
                    "Ajuste aplicado": "Rechazado por la validación de Python",
                    "Versión del prompt": _version(carpeta, "auditor"), "Re-prueba": "",
                    "Ejecución": f"runs/{carpeta.name}",
                })
    for i, fila in enumerate(filas, 1):
        fila["Id"] = f"M-{i:02d}"
    return filas


def generar(carpeta_runs: Path | None = None, salida: Path | None = None) -> Path:
    carpeta_runs = Path(carpeta_runs or config.CARPETA_RUNS)
    salida = Path(salida or "docs/matriz_auditoria.xlsx")
    salida.parent.mkdir(parents=True, exist_ok=True)
    tabla = pd.DataFrame(filas_desde_runs(carpeta_runs), columns=COLUMNAS)
    with pd.ExcelWriter(salida, engine="openpyxl") as escritor:
        tabla.to_excel(escritor, index=False, sheet_name="Matriz")
        hoja = escritor.sheets["Matriz"]
        for letra, ancho in zip("ABCDEFGHI", [8, 22, 16, 34, 60, 34, 18, 12, 30]):
            hoja.column_dimensions[letra].width = ancho
    return salida


def main() -> None:
    argumentos = sys.argv[1:]
    ruta = generar(*(Path(a) for a in argumentos[:2]))
    print(f"Matriz generada en {ruta}")


if __name__ == "__main__":
    main()

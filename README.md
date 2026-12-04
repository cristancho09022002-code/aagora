# Ágora

Sistema multiagente agnóstico para el análisis de datos. Recibe cualquier archivo CSV, Excel o JSON sin conocer su estructura y entrega un informe ejecutivo con gráficos.

**Python calcula, la IA interpreta y un verificador comprueba.** Ninguna cifra del informe sale del modelo de lenguaje: los agentes citan hechos calculados (`H-014`) y un verificador sin IA rechaza cualquier número que no esté respaldado.

## Instalación (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env
```

En macOS o Linux: `source .venv/bin/activate` y `cp .env.example .env`. Requiere Python 3.11 o superior.

Abre `.env` y completa `AGORA_MODELO` (por ejemplo `gemini/gemini-2.5-flash`, o el modelo Flash vigente en Google AI Studio) y `GEMINI_API_KEY`. Sin estos valores, Ágora funciona en **modo sin IA**: tipificación, limpieza, hechos, gráficos e informe por plantilla.

## Uso

```powershell
agora
```

Se abre el navegador. Sube el archivo y pulsa **Analizar mi archivo**. Pestañas:

- **📄 Informe**: 10 secciones numeradas, gráficos y descarga en HTML, Markdown o ZIP.
- **💬 Pregúntale a tus datos**: escribe una pregunta (o toca una sugerida). El agente Consultor arma un plan de consultas, Python calcula, el agente responde y el verificador revisa cada cifra. Si los datos no alcanzan, lo dice y explica qué faltaría. Incluye una consulta guiada con menús que funciona sin IA.
- **🔮 ¿Qué pasaría si…?**: simulaciones conservadora, moderada, optimista o con tu propio porcentaje, en todo el archivo o en un grupo.
- **🔎 Tus columnas**: qué entendió Ágora de cada columna; se puede corregir y reanalizar.
- **🤖 Trabajo de cada agente**: la salida del auditor, el analista, el intérprete, el redactor y el verificador.
- **🧰 Detalles técnicos**: hechos con su detalle estadístico, etapas y registro de cambios.


Desde Python:

```python
from agora.pipeline import ejecutar
resultado = ejecutar("ventas.csv")          # usa Gemini si .env está completo
print(resultado.informe.resumen_ejecutivo)
```

## Cómo funciona

| Etapa | Qué hace | Archivo |
| --- | --- | --- |
| Ingesta | Codificación, separador (`;` `,` tab `\|`), fila de encabezado, filas de título y de totales, hojas de Excel, JSON anidado | `src/agora/ingesta/` |
| Tipificación | 14 tipos: fecha, identificador, monto, porcentaje, ordinal, texto libre… + marca de dato personal | `src/agora/perfilado/` |
| Agente 1 · Auditor | Propone ajustes de tipo y si cada medida se suma o se promedia; Python valida cada propuesta | `src/agora/prompts/auditor.yaml` |
| Limpieza | No destructiva, con registro de cada cambio; nunca imputa ni borra sin evidencia | `src/agora/limpieza/` |
| Motor analítico | Hechos `H-xxx`: descriptivos, concentración, serie temporal con Mann-Kendall, relaciones, texto | `src/agora/analisis/` |
| Agente 2 · Analista | Elige los hallazgos; categoriza textos libres y su sentimiento sobre una muestra | `src/agora/prompts/analista*.yaml` |
| Agente 3 · Intérprete | Infiere el dominio, riesgos y oportunidades | `src/agora/prompts/interprete.yaml` |
| Agente 4 · Redactor | Informe ejecutivo, recomendaciones y directivas de gráficos | `src/agora/prompts/redactor.yaml` |
| Verificador | Cifras, citas, lenguaje causal y datos personales; un ciclo de corrección | `src/agora/verificacion/` |
| Agente Consultor | Responde preguntas: plan declarativo de consultas → cálculo en Python → respuesta verificada | `src/agora/prompts/consultor.yaml` |
| Simulaciones | Escenarios «¿qué pasaría si…?» recalculados registro por registro | `src/agora/analisis/simulacion.py` |

Los umbrales están todos en `src/agora/config.py`. El diseño completo está en el documento «Ágora · Sistema multiagente agnóstico de análisis de datos».

## Pruebas

```powershell
python tests/datasets/generar.py   # regenera los datasets de prueba (ya vienen incluidos)
pytest                              # 129 pruebas, sin red, ~25 s
pytest -m vivo                      # 3 pruebas con Gemini real (necesita .env)
```

Los 12 datasets de `tests/datasets/` (ventas colombianas, Excel con títulos y totales, formato inglés, PQR, encuesta, ruido con 30 % de vacíos, JSON anidado, solo texto, 8 filas, 500.000 filas, nómina con datos personales y sensores) traen su verdad esperada en `*.esperado.json`.

## Expediente técnico

- `docs/catalogo_prompts.md`: se regenera con `agora-catalogo` desde `src/agora/prompts/*.yaml`.
- `docs/bitacora_pruebas.md`: fallas reales encontradas al construir el sistema y su corrección.
- **Matriz de auditoría**: corre los datasets con Gemini real (desde la app o con `pytest -m vivo`) y luego `agora-matriz`. Genera `docs/matriz_auditoria.xlsx` con cada problema que detectó el verificador y si el ciclo de corrección lo resolvió. El equipo completa «Ajuste aplicado» cuando cambia un prompt y sube su versión en el YAML.

## Antes de la sustentación

- Fijar versiones: `pip freeze > requirements.lock`.
- Revisar la cuota de Gemini y poner `GEMINI_API_KEY_RESPALDO` en `.env`.
- Ensayar con 5 bases públicas nuevas (por ejemplo de datos.gov.co), cronometrado.
- Probar el modo sin IA desconectando la red.

## Privacidad

Nombres, cédulas, correos, teléfonos y direcciones se detectan y se excluyen; dentro de los textos libres se enmascaran antes de cualquier llamada al modelo. El archivo subido se borra al terminar el análisis y `runs/` guarda solo hechos y prompts enmascarados.

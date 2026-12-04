# Bitácora de pruebas · construcción de Ágora

Fallas reales encontradas al correr los datasets de prueba durante la construcción (3 de diciembre de 2026), con su corrección. Cada una tiene hoy una prueba automática que impide que vuelva.

Esta bitácora cubre el código determinista. La **matriz de auditoría** de la guía (fallas de los agentes y ajustes de prompt) se genera con `agora-matriz` a partir de las ejecuciones con Gemini real (`runs/`); ver el README.

| Id | Dataset | Componente | Esperado | Obtenido | Corrección | Prueba que lo cubre |
| --- | --- | --- | --- | --- | --- | --- |
| D-01 | A3 `sales_en.csv` | Tipificación · fechas | `created_at` como fecha con hora | Categórico: `2026-06-01T08:03:00` no se reconocía (la `T` pasaba a minúscula al normalizar) | El patrón de hora acepta `t` y espacio | `test_fechas::test_iso_con_hora_y_textos_en_espanol` |
| D-02 | R4 `pequeno.csv` | Tipificación · fechas | `mes` (`2026-01`) como fecha | Categórico | Nuevos formatos año-mes (`2026-01`) y mes/año (`01/2026`) | `test_fechas::test_iso_con_hora_y_textos_en_espanol` |
| D-03 | R1 `ruido.csv` | Motor temporal | Serie temporal con 30 % de vacíos | Análisis temporal omitido: el diseño exigía 80 % de cobertura | Umbral de cobertura de la fecha principal en 60 % (`config.COBERTURA_FECHA_MIN`) | `test_datasets::test_r1_ruido_reporta_duplicados_y_no_convertibles` |
| D-04 | R6 `nomina.csv` | Tipificación · datos personales | Celular como identificador personal | `numerico_continuo` (sí se marcaba como teléfono) | Teléfonos y documentos numéricos pasan a `identificador` antes de convertir a número | `test_tipos::test_datos_personales` |
| D-05 | R3 `solo_texto.csv` | Dataset de prueba | Opiniones libres | Solo 15 textos distintos en 120 filas: la regla los vio, con razón, como categorías | Se corrigió el generador para que cada opinión sea única; la regla no cambió | `test_datasets` (R3) |
| D-06 | Todos | Verificador | Informe de respaldo sin observaciones | Una cita escrita después del punto (`… registros. [H-022]`) quedaba en la oración siguiente y sus cifras no cuadraban | La cita se reubica antes del punto al partir oraciones | `test_verificador::test_cita_despues_del_punto_pertenece_a_la_oracion_anterior` |
| D-07 | A1, B2 | Verificador | La advertencia «Asociación, no causa» es válida | Se marcaba como lenguaje causal | La detección ignora la forma negada «no causa» | `test_verificador::test_textos_correctos_pasan` |
| D-08 | A1 | Motor · concentración | Concentración por grupos con sentido | «El 20 % de Factura concentra…»: agrupaba por número de factura | Solo se agrupa por columnas categóricas | `test_datasets` (A1) |
| D-09 | Unitaria | Limpieza | `Bogotá`, `bogota`, `BOGOTÁ ` → una categoría `Bogotá` | No se agrupaban (la columna se veía de alta cardinalidad) y en empate ganaba `bogota` | Cardinalidad medida sobre valores normalizados; en empate gana la forma con mayúscula inicial y tildes | `test_limpieza_y_analisis::test_categorias_equivalentes_se_agrupan` |
| D-10 | A1 | Gráficos | Título coherente con lo graficado | Barras de suma de ventas con un título de conteo de registros | El título sale del hecho de concentración de esa misma medida | Revisión visual con navegador |
| D-11 | A1 | Gráficos | Etiquetas de periodo en español (`2025-10`) | Plotly convertía las etiquetas en fechas en inglés («Oct 2025») | Eje temporal categórico con las etiquetas propias | Revisión visual con navegador |

| D-12 | Windows del equipo | Agentes (CrewAI) | Los 4 agentes con Gemini | Ningún agente corrió: CrewAI necesita el proveedor de Google aparte («crewai[google-genai]») y se usó el informe de respaldo | Dependencia `crewai[google-genai]` en `pyproject.toml` | Prueba en la PC del equipo |
| D-13 | Ciberseguridad (1.000 × 12) | Motor temporal | Tendencias por mes | El análisis temporal fallaba (`KeyError`) y el motor lo absorbía en silencio | Corregido el caso del conteo de registros; nueva prueba exige 0 errores internos del motor en todos los datasets | `test_datasets::test_pipeline_completo_sin_fallos_y_verificado` |
| D-14 | Revisión del equipo | Informe | Lenguaje que entienda cualquier persona | Frases con «Kruskal-Wallis», «ε²», «mediana», «Spearman ρ» | Frases en lenguaje sencillo; el detalle estadístico pasa al campo `detalle` (pestaña técnica). Prompts v2 con reglas de lenguaje sencillo | `test_datasets::test_lenguaje_sencillo_en_las_frases` |
| D-15 | Revisión del equipo | Informe | Estructura completa como la de DataMind | Solo 4 secciones | 9 secciones numeradas: identificación, resumen, calidad, resultados, gráficos, interpretación, conclusiones, recomendaciones por plazo, limitaciones, más anexo de cifras | `test_reanudar_y_exportar::test_exportaciones` |
| D-16 | Ciberseguridad | Tipificación | «Baja / Media / Alta / Crítica» como escala | Categoría sin orden | Nuevas escalas de severidad en `config.ESCALAS_ORDINALES` | Revisión con el dataset de ciberseguridad |
| D-17 | `trabajo final.xlsx` del equipo | Ingesta · encabezados | Títulos de columna leídos | Columnas con años como título (`2023`, `2024`) hacían rechazar toda la fila de títulos: salían «Columna 4 (sin nombre)» | Los años cuentan como títulos y se acepta una fila de texto encima de columnas numéricas | `test_ingesta::test_titulos_con_anios_no_se_pierden` |
| D-18 | Empresas activas de Palmira (datos.gov.co, 18.071 × 14) | Tipificación | `ORGANIZACION` (código de tipo de sociedad) como categoría | Número: el informe mostró «Promedio de ORGANIZACION: 4,3» | Enteros con ≤ 30 valores distintos y sin nombre de cantidad se tratan como códigos (categoría) | `test_tipos::test_los_14_tipos` |
| D-19 | Empresas activas de Palmira | Tipificación · fechas | `FEC-RENOVACION` (`20240315`) como fecha | Número; generó una relación obvia con el año de renovación | Formato AAAAMMDD con pista de nombre y nueva pista `fec` | `test_tipos::test_los_14_tipos` |
| D-20 | Empresas activas de Palmira | Agente 4 · presentación | Citas ocultas en el texto para el lector | Gemini agrupó citas «[H-003, H-004]» y quedaban visibles | Citas agrupadas reconocidas en pantalla, exportación y verificador | `test_verificador::test_citas_agrupadas` |

## Resultado tras las correcciones

- Tipificación: 54 de 54 columnas con el tipo correcto en los 11 datasets guardados (100 %; el criterio era ≥ 95 %).
- Hechos: la suma de ventas de A1 coincide exactamente ($585.308.000), igual que A2 y A3.
- 22 ejecuciones completas (11 datasets × modo sin IA y modo simulado) sin errores y con 0 problemas pendientes en el verificador.
- R5: 500.000 filas analizadas en unos 11 segundos.
- 129 pruebas automáticas pasan (incluye preguntas al Consultor y simulaciones); 3 pruebas con Gemini real quedan para correr con clave (`pytest -m vivo`).

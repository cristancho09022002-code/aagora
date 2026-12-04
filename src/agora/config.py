"""Umbrales y parámetros de Ágora.

Todo número que decide un comportamiento vive aquí, con el nombre que usa
el documento de diseño. Ningún módulo escribe umbrales sueltos.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ------------------------------------------------------------------ ingesta
MAX_MB_ARCHIVO = 50
MAX_FILAS = 1_000_000
FILAS_MUESTRA_GRANDE = 200_000
SEMILLA = 2026
LINEAS_DETECCION_SEPARADOR = 50
SEPARADORES_CANDIDATOS = [",", ";", "\t", "|"]
FILAS_BUSQUEDA_ENCABEZADO = 15
ENCABEZADO_MIN_LLENAS = 0.60
ENCABEZADO_MIN_TEXTO = 0.80
CODIFICACIONES = ["utf-8-sig", "utf-8", "cp1252"]
PALABRAS_TOTAL = ("total", "subtotal", "suma", "totales", "gran total")

# ------------------------------------------------------------ tipificación
MARCADORES_VACIO = {
    "", "na", "n/a", "n.a.", "null", "none", "nan", "-", "--", "?", "#n/a",
    "sin dato", "s/d", "no aplica", "nat",
}
UMBRAL_FECHA = 0.90
UMBRAL_FECHA_CON_PISTA = 0.80
UMBRAL_FECHA_HORA = 0.50
UMBRAL_IDENTIFICADOR_UNICOS = 0.95
UMBRAL_CONSECUTIVOS = 0.90
UMBRAL_CONVERTIBLE = 0.90
UMBRAL_SIMBOLO_MONEDA = 0.30
MAX_DISTINTOS_DISCRETO = 30
TEXTO_LIBRE_MIN_CARACTERES = 40
TEXTO_LIBRE_MIN_PALABRAS = 6
TEXTO_LIBRE_MIN_UNICOS = 0.30
CATEGORICO_MAX_UNICOS = 0.50
UMBRAL_PERSONAL = 0.50
TOLERANCIA_AJUSTE_AGENTE = 20.0  # puntos porcentuales
SERIAL_EXCEL_MIN, SERIAL_EXCEL_MAX = 20_000, 73_050
ANIO_MIN, ANIO_MAX = 1900, 2100

PISTAS = {
    "fecha": ("fecha", "fec", "fch", "date", "dia", "mes", "periodo", "corte", "vencimiento",
              "nacimiento", "radicacion", "registro", "creado", "timestamp"),
    "anio": ("anio", "ano", "year"),
    "identificador": ("id", "codigo", "cod", "radicado", "ticket", "factura", "sku",
                      "referencia", "consecutivo", "documento", "cedula", "nit"),
    "porcentaje": ("porcentaje", "pct", "tasa", "participacion", "margen"),
    "ordinal": ("calificacion", "satisfaccion", "nivel", "escala", "nps", "estrato"),
    "monetario": ("valor", "precio", "costo", "monto", "total", "venta", "ventas",
                  "ingreso", "gasto", "salario", "pago", "saldo", "deuda",
                  "presupuesto", "importe", "sales", "amount", "price"),
    "discreto": ("cantidad", "unidades", "numero_de", "n_", "edad", "dias", "qty"),
    "no_aditiva": ("tiempo", "duracion", "espera", "edad", "precio_unitario", "tasa",
                   "temperatura", "puntaje", "promedio", "humedad", "presion"),
    "aditiva": ("cantidad", "unidades", "conteo", "qty"),
    "nombre": ("nombre", "apellido", "paciente", "empleado", "cliente", "usuario"),
    "documento": ("cedula", "documento", "nit", "cc", "identificacion", "pasaporte"),
    "telefono": ("telefono", "celular", "movil", "tel"),
    "direccion": ("direccion",),
}

ESCALAS_ORDINALES = [
    ["muy bajo", "bajo", "medio", "alto", "muy alto"],
    ["bajo", "medio", "alto"],
    ["muy baja", "baja", "media", "alta", "muy alta"],
    ["baja", "media", "alta", "critica"],
    ["bajo", "medio", "alto", "critico"],
    ["informativa", "baja", "media", "alta", "critica"],
    ["leve", "moderado", "grave", "muy grave"],
    ["muy malo", "malo", "regular", "bueno", "excelente"],
    ["muy malo", "malo", "regular", "bueno", "muy bueno"],
    ["nunca", "casi nunca", "a veces", "casi siempre", "siempre"],
    ["totalmente en desacuerdo", "en desacuerdo", "neutral", "de acuerdo",
     "totalmente de acuerdo"],
    ["muy insatisfecho", "insatisfecho", "neutral", "satisfecho", "muy satisfecho"],
]

# ---------------------------------------------------------------- análisis
MAX_CATEGORIAS = 10
ASIMETRIA_FUERTE = 1.0
Z_ROBUSTA = 3.5
MIN_PERIODOS = 4
# El diseño pedía 80 %; la prueba R1 (30 % de vacíos) mostró que así se perdía
# el análisis temporal de bases ruidosas. Ver matriz de auditoría M-03.
COBERTURA_FECHA_MIN = 0.60
SPEARMAN_MIN, SPEARMAN_MIN_N, MAX_PARES = 0.30, 30, 5
EPSILON2_MIN, MIN_POR_GRUPO, MAX_GRUPOS = 0.06, 5, 10
CRAMER_MIN = 0.20
CAMBIO_PARTICIPACION_MIN = 10.0
ALFA = 0.05
TEXTO_MUESTRA = 300
TEXTO_CARACTERES = 400
TEXTO_ESQUEMA = 60
TEXTO_LOTE = 50
TEXTO_CONTROL = 20
TEXTO_ESTABILIDAD_MIN = 0.80

# ---------------------------------------------------------------- agentes
MAX_TOKENS_ENTRADA = 30_000
HECHOS_SIEMPRE = 25
TEMPERATURA = 0.1
REINTENTOS_RED = (2, 8)  # segundos de espera
TOLERANCIA_CIFRA = 0.005
CARPETA_RUNS = Path(os.getenv("AGORA_RUNS", "runs"))


@dataclass
class ConfigLLM:
    """Configuración del modelo, leída de .env."""

    modelo: str = field(default_factory=lambda: os.getenv("AGORA_MODELO", ""))
    claves: list[str] = field(
        default_factory=lambda: [
            k for k in (os.getenv("GEMINI_API_KEY"), os.getenv("GEMINI_API_KEY_RESPALDO")) if k
        ]
    )

    @property
    def disponible(self) -> bool:
        return bool(self.modelo and self.claves)

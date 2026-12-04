import datetime as dt

import pandas as pd
import pytest

from agora.contratos import TipoColumna as T
from agora.perfilado.tipos import tipificar_columna, validar_ajuste


def tipo(clave, valores):
    return tipificar_columna(pd.Series(valores, dtype=object), clave, clave, hoy=dt.date(2026, 12, 3))


@pytest.mark.parametrize("clave, valores, esperado", [
    ("radicado", [str(i) for i in range(1, 101)], T.IDENTIFICADOR),
    ("codigo", [f"PQR-{i:04d}" for i in range(50)], T.IDENTIFICADOR),
    ("calificacion", ["1", "5", "3", "4", "2"] * 5, T.ORDINAL),
    ("estado", ["Alto", "bajo", "Medio"] * 4, T.ORDINAL),
    ("activo", ["Sí", "No", "sí"], T.BOOLEANO),
    ("valor", ["$1.250.000", "$950.000", "N/A"], T.MONETARIO),
    ("cantidad", ["1", "2", "3", "2"], T.NUM_DISCRETO),
    ("temperatura", ["21.5", "22.1", "20.9", "23.4", "19.8"], T.NUM_CONTINUO),
    ("pct", ["10%", "20 %", "5,5%"], T.PORCENTAJE),
    ("fecha", ["03/12/2026", "25/12/2026"], T.FECHA),
    ("creado", ["2026-01-01 10:00", "2026-01-02 11:30"], T.FECHA_HORA),
    ("descripcion", [f"El pedido llegó tarde y nadie responde la solicitud {i}" for i in range(20)],
     T.TEXTO_LIBRE),
    ("ciudad", ["Bogotá", "bogota", "Cali", "Medellín"] * 5, T.CATEGORICO),
    ("mixto", ["1200", "abc", "1300", "xyz", "1400"], T.MIXTA),
    ("vacia", [None, "", "N/A"], T.VACIA),
    ("pais", ["Colombia"] * 4, T.CONSTANTE),
    ("organizacion", ["1", "2", "3", "8"] * 5, T.CATEGORICO),
    ("fec_renovacion", ["20240315", "20231102", "20250120"] * 5, T.FECHA),
    ("ult_ano_ren", ["2024", "2023", "2025"] * 5, T.FECHA),
])
def test_los_14_tipos(clave, valores, esperado):
    assert tipo(clave, valores).tipo == esperado


def test_radicado_nunca_se_promedia_ni_suma():
    assert tipo("radicado", [str(i) for i in range(1, 101)]).aditiva is None


def test_semantica_de_medidas():
    assert tipo("tiempo_espera", ["10", "25", "30", "41"]).aditiva is False
    assert tipo("valor_venta", ["$1.000", "$2.000"]).aditiva is True


def test_datos_personales():
    assert tipo("correo", [f"a{i}@x.com" for i in range(10)]).personal == "correo"
    assert tipo("celular", [f"30012345{i:02d}" for i in range(10)]).personal == "telefono"
    assert tipo("nombre_cliente", [f"Juan Pérez {i}" for i in range(30)]).personal == "nombre"
    assert tipo("cedula", [str(10_000_000 + 7 * i) for i in range(30)]).personal == "documento"


def test_validar_ajuste_rechaza_sin_evidencia():
    serie = pd.Series(["hola", "chao", "2026-01-01"], dtype=object)
    perfil = tipificar_columna(serie, "x", "x")
    aceptado, motivo, _ = validar_ajuste(serie, perfil, T.FECHA)
    assert not aceptado and "mínimo" in motivo


def test_validar_ajuste_acepta_con_evidencia():
    serie = pd.Series(["1", "2", "3", "4", "5", "6"] * 3, dtype=object)
    perfil = tipificar_columna(serie, "x", "x")
    aceptado, _, _ = validar_ajuste(serie, perfil, T.ORDINAL)
    assert aceptado

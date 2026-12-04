import pandas as pd
import pytest

from agora.perfilado import numeros


def conv(valores, convencion=None):
    return numeros.convertir(pd.Series(valores, dtype=object), convencion).valores.tolist()


@pytest.mark.parametrize("texto, esperado", [
    ("1.250.000", 1250000), ("1.500,50", 1500.5), ("$ 2.000", 2000), ("(1.200)", -1200),
    ("1200-", -1200), ("COP 3.500", 3500), ("-45", -45), ("15%", 15),
])
def test_valores_sueltos(texto, esperado):
    assert conv([texto]) == [esperado]


def test_convencion_por_columna_punto_decimal():
    assert conv(["12.5", "3.25", "1.000"]) == [12.5, 3.25, 1.0]


def test_convencion_por_columna_coma_decimal():
    assert conv(["1.500,50", "2.000", "300,25"]) == [1500.5, 2000.0, 300.25]


def test_convencion_inglesa_con_miles():
    assert conv(["1,250.50", "980.00", "12,345.10"]) == [1250.5, 980.0, 12345.1]


def test_sin_evidencia_supone_punto_de_miles():
    info = numeros.convertir(pd.Series(["1.500", "2.000"], dtype=object))
    assert info.convencion == numeros.PUNTO_MILES_SUPUESTO
    assert info.valores.tolist() == [1500, 2000]


def test_dos_puntos_prueban_punto_de_miles():
    assert conv(["1.500", "2.000.000"]) == [1500, 2000000]


def test_no_convertibles_se_cuentan_no_se_ocultan():
    info = numeros.convertir(pd.Series(["10", "abc", None, "20"], dtype=object))
    assert info.convertibles == 2 and info.no_vacios == 3
    assert info.fallidos == ["abc"]

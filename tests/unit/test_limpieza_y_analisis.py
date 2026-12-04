import pandas as pd

from agora.analisis.hechos import Libreta, formato_numero, formato_valor
from agora.analisis.temporal import construir_serie, hechos_temporales
from agora.limpieza.reglas import limpiar
from agora.perfilado.tipos import perfilar


def preparar(diccionario):
    datos = pd.DataFrame({k: pd.Series(v, dtype=object) for k, v in diccionario.items()})
    perfiles = perfilar(datos, {c: c for c in datos.columns})
    return datos, perfiles, limpiar(datos, perfiles)


def test_formato_colombiano():
    assert formato_numero(1234567.5) == "1.234.568"
    assert formato_numero(12.34) == "12,3"
    assert formato_valor(1250000, "moneda") == "$1.250.000"
    assert formato_valor(38.6, "%") == "38,6 %"


def test_categorias_equivalentes_se_agrupan():
    _, _, r = preparar({"ciudad": ["Bogotá", "bogota", "BOGOTÁ ", "Cali", "Cali", "Cali"]})
    assert sorted(r.datos["ciudad"].unique()) == ["Bogotá", "Cali"]


def test_duplicados_sin_identificador_se_conservan():
    _, _, r = preparar({"producto": ["A", "A", "B"], "valor": ["$10.000", "$10.000", "$5.000"]})
    assert r.duplicados_exactos == 1 and r.duplicados_eliminados == 0 and len(r.datos) == 3


def test_duplicados_con_identificador_se_eliminan():
    facturas = [f"F-{i}" for i in range(40)] + ["F-0"]
    valores = [f"${i}.000" for i in range(40)] + ["$0.000"]
    _, _, r = preparar({"factura": facturas, "valor": valores})
    assert r.duplicados_eliminados == 1 and len(r.datos) == 40


def test_no_imputa_vacios():
    _, _, r = preparar({"valor": ["$1.000", None, "$3.000", "N/A"], "ciudad": ["A", "B", "A", "B"]})
    assert r.datos["valor"].isna().sum() == 2


def test_mes_sin_registros_es_hueco_no_cero():
    fechas = [f"2026-{m:02d}-10" for m in [1, 2, 3, 5, 6, 7, 8, 9] for _ in range(3)]
    _, perfiles, r = preparar({"fecha": fechas, "valor": ["$1.000", "$2.000", "$3.000"] * 8})
    serie = construir_serie(r.datos, perfiles)
    assert serie.frecuencia == "MS" and serie.huecos == 1
    assert pd.isna(serie.medidas["valor"].loc["2026-04-01"])


def test_medida_no_aditiva_se_promedia():
    fechas = [f"2026-{m:02d}-1{d}" for m in range(1, 10) for d in range(3)]
    _, perfiles, r = preparar({"fecha": fechas, "tiempo_espera": ["10", "20", "30"] * 9})
    serie = construir_serie(r.datos, perfiles)
    assert serie.agregacion["tiempo_espera"] == "promedio"
    assert serie.medidas["tiempo_espera"].iloc[0] == 20


def test_tendencia_creciente():
    fechas = [f"2026-{m:02d}-15" for m in range(1, 11)]
    valores = [f"${1000 * m}" for m in range(1, 11)]
    _, perfiles, r = preparar({"fecha": fechas, "ventas": valores})
    libreta = Libreta()
    hechos_temporales(libreta, construir_serie(r.datos, perfiles), perfiles)
    assert any(h.valor == "creciente" for h in libreta.hechos)

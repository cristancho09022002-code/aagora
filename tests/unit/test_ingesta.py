import json

import pytest

from agora.ingesta.encabezados import normalizar_encabezados
from agora.ingesta.lector import ErrorIngesta, leer_archivo
from agora.ingesta.separador import detectar_separador


def test_normalizar_encabezados():
    claves, originales = normalizar_encabezados(["Fecha de Radicación", "Unnamed: 3", "", "Valor",
                                                  "valor", "VALOR "])
    assert claves == ["fecha_de_radicacion", "columna_2", "columna_3", "valor", "valor_2", "valor_3"]
    assert originales[1] == "Columna 2 (sin nombre)"


def test_separador_punto_y_coma_con_decimales_coma():
    assert detectar_separador("fecha;valor\n01/02/2026;1,5\n02/02/2026;2,75\n") == ";"


def test_separador_coma():
    assert detectar_separador("a,b,c\n1,2,3\n4,5,6\n") == ","


def test_filas_de_titulo_y_totales(tmp_path):
    ruta = tmp_path / "r.csv"
    ruta.write_text("Reporte de ventas 2026\n\nciudad;valor\nCali;10\nBogotá;20\nMedellín;30\nTOTAL;60\n",
                    encoding="utf-8")
    r = leer_archivo(ruta)
    assert list(r.datos.columns) == ["ciudad", "valor"] and len(r.datos) == 3
    reglas = {x.regla for x in r.registro}
    assert {"filas_de_titulo", "fila_de_totales"} <= reglas


def test_codificacion_cp1252(tmp_path):
    ruta = tmp_path / "w.csv"
    ruta.write_bytes("ciudad;año\nBogotá;2026\nMedellín;2025\n".encode("cp1252"))
    r = leer_archivo(ruta)
    assert r.codificacion == "cp1252" and r.datos["ciudad"].tolist() == ["Bogotá", "Medellín"]


def test_ceros_a_la_izquierda_se_conservan(tmp_path):
    ruta = tmp_path / "c.csv"
    ruta.write_text("codigo,valor\n00123,1\n00456,2\n", encoding="utf-8")
    assert leer_archivo(ruta).datos["codigo"].tolist() == ["00123", "00456"]


def test_json_envuelto_y_anidado(tmp_path):
    ruta = tmp_path / "d.json"
    ruta.write_text(json.dumps({"meta": {}, "data": [
        {"id": 1, "cliente": {"ciudad": "Cali"}, "items": [1, 2]},
        {"id": 2, "cliente": {"ciudad": "Bogotá"}, "items": [1]}]}), encoding="utf-8")
    r = leer_archivo(ruta)
    assert set(r.datos.columns) == {"id", "cliente_ciudad", "n_items"}
    assert r.datos["n_items"].tolist() == ["2", "1"]


def test_formato_no_compatible(tmp_path):
    ruta = tmp_path / "x.pdf"
    ruta.write_bytes(b"%PDF")
    with pytest.raises(ErrorIngesta):
        leer_archivo(ruta)


def test_archivo_sin_filas(tmp_path):
    ruta = tmp_path / "v.csv"
    ruta.write_text("a,b\n", encoding="utf-8")
    with pytest.raises(ErrorIngesta):
        leer_archivo(ruta)


def test_titulos_con_anios_no_se_pierden(tmp_path):
    import pandas as pd

    ruta = tmp_path / "anios.xlsx"
    pd.DataFrame({"Proyecto": [f"P{i}" for i in range(10)], "Área": ["N", "S"] * 5,
                  2023: range(10), 2024: range(10, 20)}).to_excel(ruta, index=False)
    r = leer_archivo(ruta)
    assert list(r.nombres_originales.values()) == ["Proyecto", "Área", "2023", "2024"]
    assert len(r.datos) == 10

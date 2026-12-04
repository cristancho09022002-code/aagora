import datetime as dt

import pandas as pd

from agora.perfilado import fechas


def conv(valores, **kw):
    return fechas.convertir(pd.Series(valores, dtype=object), hoy=dt.date(2026, 12, 3), **kw)


def test_dia_primero_cuando_un_dia_pasa_de_12():
    info = conv(["03/12/2026", "25/12/2026"])
    assert info.orden == fechas.DIA_PRIMERO and not info.ambiguo
    assert info.valores.iloc[0] == pd.Timestamp("2026-12-03")


def test_mes_primero_cuando_el_segundo_pasa_de_12():
    info = conv(["12/25/2026", "01/02/2026"])
    assert info.orden == fechas.MES_PRIMERO
    assert list(info.valores) == [pd.Timestamp("2026-12-25"), pd.Timestamp("2026-01-02")]


def test_ambiguo_lee_dia_primero_y_avisa():
    info = conv(["03/04/2026", "05/06/2026"])
    assert info.ambiguo and info.valores.iloc[0] == pd.Timestamp("2026-04-03")


def test_formatos_mezclados():
    info = conv(["25/01/2026", "01/25/2026"])
    assert info.orden == fechas.MEZCLADO
    assert list(info.valores) == [pd.Timestamp("2026-01-25"), pd.Timestamp("2026-01-25")]


def test_serial_de_excel():
    info = conv(["45991"], permitir_numeros=True)
    assert info.valores.iloc[0] == pd.Timestamp("2025-11-30") and info.origen == "serial_excel"


def test_iso_con_hora_y_textos_en_espanol():
    info = conv(["2026-06-01T08:03:00", "3 de marzo de 2026", "mar-2026", "marzo 3 2026", "2026-01"])
    assert list(info.valores) == [pd.Timestamp("2026-06-01 08:03:00"), pd.Timestamp("2026-03-03"),
                                  pd.Timestamp("2026-03-01"), pd.Timestamp("2026-03-03"),
                                  pd.Timestamp("2026-01-01")]


def test_fuera_de_rango_se_cuenta():
    info = conv(["01/01/1850", "01/01/2026", "01/01/2099"])
    assert info.fuera_de_rango == 2 and info.convertibles == 1


def test_fecha_imposible_no_rompe():
    assert conv(["31/02/2026"]).convertibles == 0

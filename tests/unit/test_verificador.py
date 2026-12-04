import pytest

from agora.contratos import Hecho
from agora.verificacion.verificador import oraciones, verificar_texto

H = {
    "H-014": Hecho(id="H-014", categoria="temporal", columnas=[], valor=38.6, unidad="%", n=10,
                   frase="Crecieron 38,6 %.", relevancia=0.5),
    "H-022": Hecho(id="H-022", categoria="descriptivo", columnas=[], valor=585308000, unidad="moneda",
                   n=5000, frase="«Valor venta» suma $585.308.000 en 5.000 registros.", relevancia=0.9),
    "H-054": Hecho(id="H-054", categoria="relacion", columnas=[], valor=0.537, unidad="rho", n=5000,
                   frase="ρ = 0,537", relevancia=0.7, advertencias=["Asociación, no causa"]),
}


@pytest.mark.parametrize("texto", [
    "Las ventas crecieron 38,6 % [H-014].",
    "Las ventas suman $585,3 millones en 5.000 registros [H-022].",
    "Las ventas fueron 585 millones [H-022] y crecieron 38.6% [H-014].",
    "Las ventas suman $585.308.000 [H-022]. En 2026 hubo 3 riesgos.",
    "Asociación, no causa [H-054].",
])
def test_textos_correctos_pasan(texto):
    assert verificar_texto(texto, H) == []


@pytest.mark.parametrize("texto, fragmento", [
    ("Las ventas crecieron 41 % [H-014].", "no coincide"),
    ("Se vendieron 999 unidades.", "no cita"),
    ("Ver [H-999].", "no existe"),
    ("El precio provoca más ventas [H-054].", "causal"),
    ("El cliente ana@x.com se quejó [H-022].", "personales"),
])
def test_alucinaciones_detectadas(texto, fragmento):
    assert any(fragmento in o.problema for o in verificar_texto(texto, H))


def test_cita_despues_del_punto_pertenece_a_la_oracion_anterior():
    assert oraciones("Suma $1. [H-022] Sigue otra.") == ["Suma $1 [H-022].", "Sigue otra."]


def test_citas_agrupadas():
    from agora.presentacion import quitar_citas

    assert quitar_citas("Hay vacíos [H-014, H-022]. Fin.") == "Hay vacíos. Fin."
    assert verificar_texto("Crecieron 38,6 % y suman $585.308.000 [H-014, H-022].", H) == []

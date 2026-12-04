"""Prueba con Gemini real. Se corre a mano antes de cada entrega:  pytest -m vivo"""

import pytest
from conftest import DATASETS

from agora.agentes.llm import ClienteCrewAI, ErrorLLM
from agora.pipeline import ejecutar


@pytest.mark.vivo
@pytest.mark.parametrize("archivo", ["A1_ventas_co.csv", "B1_pqr.csv", "R1_ruido.csv"])
def test_cadena_completa_con_gemini(archivo):
    try:
        cliente = ClienteCrewAI()
    except ErrorLLM:
        pytest.skip("Falta AGORA_MODELO o GEMINI_API_KEY en .env")
    r = ejecutar(DATASETS / archivo, cliente=cliente)
    for agente in (r.analista, r.interprete, r.redactor):
        assert agente.observaciones_finales == [], agente.motivo
    print("Registro:", r.carpeta_run)

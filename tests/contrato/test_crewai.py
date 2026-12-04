"""ClienteCrewAI con un LLM falso: integra Agent + Task + output_pydantic sin red."""

import os

import pytest
from llm_falso import LLMFalso

from agora.agentes.llm import ClienteCrewAI, ErrorLLM
from agora.contratos import SalidaAuditor

os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

VALIDA = ('{"ajustes_tipo":[{"columna":"estrato","tipo_propuesto":"ordinal","justificacion":"1 a 6"}],'
          '"semantica_medidas":[],"problemas":[],"resumen":"Bien."}')


def test_salida_valida_con_llaves_en_el_prompt():
    cliente = ClienteCrewAI(fabrica_llm=lambda a, p: LLMFalso(model="falso", respuesta=VALIDA))
    salida = cliente.generar("auditor", 'Perfiles: [{"clave":"x"}] {sin_interpolar}', SalidaAuditor)
    assert salida.ajustes_tipo[0].tipo_propuesto.value == "ordinal"
    assert cliente.llamadas[0].version == "auditor v1"


def test_campo_inventado_reintenta_y_falla():
    mala = VALIDA[:-1] + ',"inventado":1}'
    cliente = ClienteCrewAI(fabrica_llm=lambda a, p: LLMFalso(model="falso", respuesta=mala))
    with pytest.raises(ErrorLLM):
        cliente.generar("auditor", "x", SalidaAuditor)
    assert len(cliente.llamadas) == 2 and "[FORMATO]" in cliente.llamadas[1].prompt


def test_sin_configuracion_no_crea_cliente(monkeypatch):
    monkeypatch.delenv("AGORA_MODELO", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ErrorLLM):
        ClienteCrewAI(ajustes=__import__("agora.config", fromlist=["ConfigLLM"]).ConfigLLM())

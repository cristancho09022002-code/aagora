"""Las preguntas sugeridas siempre se pueden responder, y las imposibles se explican con honestidad."""

import numpy as np
import pandas as pd
import pytest
from conftest import DATASETS, HOY

from agora.agentes import respaldos
from agora.agentes.consultor import MOTIVO_CAUSA, MOTIVO_COMO, MOTIVO_IMPACTO, plan_respaldo, preguntar
from agora.agentes.llm import ClienteSimulado, ErrorLLM
from agora.analisis.consultas import catalogo_para_preguntas, ejecutar
from agora.pipeline import ejecutar as correr
from agora.presentacion import sugerencias


@pytest.fixture(scope="module")
def ciber(tmp_path_factory):
    rng = np.random.default_rng(7)
    n = 1000
    tabla = pd.DataFrame({
        "ID_Evento": [f"EV-{i:05d}" for i in range(n)],
        "Fecha_Deteccion": pd.date_range("2026-01-01", periods=n, freq="7h").strftime("%d/%m/%Y"),
        "Departamento": rng.choice(["Finanzas", "Operaciones", "Recursos Humanos", "Tecnología (TI)",
                                    "Atención al Cliente"], n),
        "Severidad": rng.choice(["Baja", "Media", "Alta", "Crítica"], n, p=[.4, .3, .2, .1]),
        "Estado_Remediacion": rng.choice(["Resuelto", "En proceso", "Pendiente"], n),
        "Puntuacion_CVSS": rng.uniform(1, 10, n).round(1),
        "Tiempo_Respuesta_Horas": rng.uniform(1, 72, n).round(1),
        "IP_Origen": [f"10.0.{i % 255}.{i % 7}" for i in range(n)],
    })
    ruta = tmp_path_factory.mktemp("ciber") / "eventos.csv"
    tabla.to_csv(ruta, index=False, sep=";")
    return correr(ruta, cliente=None, guardar=False, hoy=HOY)


@pytest.mark.parametrize("archivo", ["A1_ventas_co.csv", "B1_pqr.csv", "R1_ruido.csv", "R2_pedidos.json",
                                     "R6_nomina.csv", "R7_sensores.csv"])
def test_sugerencias_siempre_respondibles(archivo):
    r = correr(DATASETS / archivo, cliente=None, guardar=False, hoy=HOY)
    _comprobar(r)


def test_sugerencias_ciberseguridad(ciber):
    preguntas = _comprobar(ciber)
    assert any("«" in p for p in preguntas)


def _comprobar(r):
    datos = r.limpieza.datos
    columnas = catalogo_para_preguntas(r.perfiles, datos)
    fecha = r.motor.serie.fecha if r.motor.serie else None
    preguntas = sugerencias(r)
    assert preguntas
    for pregunta in preguntas:
        plan = plan_respaldo(pregunta, columnas)
        assert plan.respondible and not plan.motivo, pregunta
        for consulta in plan.consultas:
            resultado = ejecutar(consulta, datos, r.perfiles, fecha)
            assert len(resultado.tabla) or resultado.total is not None, pregunta
    return preguntas


def test_pregunta_con_valor_filtra_y_agrupa(ciber):
    columnas = catalogo_para_preguntas(ciber.perfiles, ciber.limpieza.datos)
    plan = plan_respaldo("¿Qué departamento tiene más eventos críticos?", columnas)
    consulta = plan.consultas[0]
    assert consulta.agrupar_por == ["departamento"]
    assert consulta.filtros[0].columna == "severidad" and consulta.filtros[0].valores == ["Crítica"]


@pytest.mark.parametrize("pregunta, motivo, respondible", [
    ("¿Cuál es el impacto financiero o operativo real asociado a los 1.000 eventos registrados?",
     MOTIVO_IMPACTO, False),
    ("Dado que las IP están enmascaradas, ¿cómo se puede rastrear el origen geográfico de los atacantes?",
     MOTIVO_COMO, False),
    ("¿Qué factores provocaron el pico máximo de registros en el mes de julio de 2026?", MOTIVO_CAUSA, True),
    ("¿Por qué los eventos de severidad baja tardan tanto en responderse?", MOTIVO_CAUSA, True),
])
def test_preguntas_imposibles_honestas(ciber, pregunta, motivo, respondible):
    columnas = catalogo_para_preguntas(ciber.perfiles, ciber.limpieza.datos)
    plan = plan_respaldo(pregunta, columnas)
    assert plan.motivo == motivo
    assert plan.respondible == respondible


def test_si_la_ia_falla_se_avisa_y_se_responde(ciber):
    cliente = ClienteSimulado(respaldo=respaldos.para_simulado,
                              guion={"consultor": [ErrorLLM("consultor: cuota agotada")]})
    respuesta = preguntar(cliente, "¿Por qué los eventos de severidad baja tardan tanto en responderse?", ciber)
    assert "cuota" in respuesta.aviso_ia
    assert respuesta.resultados and MOTIVO_CAUSA in respuesta.texto

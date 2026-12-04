"""Pregúntale a tus datos (agente Consultor) y simulaciones «¿qué pasaría si…?»."""

import pytest
from conftest import DATASETS, HOY

from agora.agentes import respaldos
from agora.agentes.consultor import preguntar
from agora.agentes.llm import ClienteSimulado
from agora.analisis.consultas import ErrorConsulta, ejecutar
from agora.analisis.simulacion import simular
from agora.contratos import Consulta, Filtro, PlanConsulta, RespuestaChat
from agora.pipeline import ejecutar as correr

ARCHIVO = DATASETS / "A1_ventas_co.csv"


@pytest.fixture(scope="module")
def base():
    return correr(ARCHIVO, cliente=None, guardar=False, hoy=HOY)


def test_consulta_total_por_ciudad_exacto(base):
    datos = base.limpieza.datos
    r = ejecutar(Consulta(medida="valor_venta", agregacion="suma", agrupar_por=["ciudad"]),
                 datos, base.perfiles, "fecha")
    esperado = datos.groupby("ciudad")["valor_venta"].sum().sort_values(ascending=False)
    assert r.tabla["valor"].tolist()[:3] == esperado.tolist()[:3]
    assert r.total == datos["valor_venta"].sum()


def test_consulta_con_filtro_y_periodo(base):
    r = ejecutar(Consulta(agregacion="conteo", por_periodo="mes",
                          filtros=[Filtro(columna="ciudad", operador="igual", valores=["bogota"])]),
                 base.limpieza.datos, base.perfiles, "fecha")
    assert r.total == (base.limpieza.datos["ciudad"] == "Bogotá").sum()
    assert "Bogotá" in r.titulo or "bogota" in r.titulo


def test_consulta_rechaza_columnas_invalidas(base):
    with pytest.raises(ErrorConsulta):
        ejecutar(Consulta(medida="inexistente", agregacion="suma"), base.limpieza.datos, base.perfiles, None)
    with pytest.raises(ErrorConsulta):
        ejecutar(Consulta(medida="ciudad", agregacion="suma"), base.limpieza.datos, base.perfiles, None)
    with pytest.raises(ErrorConsulta):
        ejecutar(Consulta(filtros=[Filtro(columna="ciudad", operador="igual", valores=["Tokio"])]),
                 base.limpieza.datos, base.perfiles, None)


def test_simulacion_ponderada_por_grupo(base):
    datos = base.limpieza.datos
    medida = next(p for p in base.perfiles if p.clave == "valor_venta")
    ciudad = next(p for p in base.perfiles if p.clave == "ciudad")
    sim = simular(datos, medida, -1, ciudad, ["Bogotá"])
    bogota = datos.loc[datos["ciudad"] == "Bogotá", "valor_venta"].sum()
    moderado = next(e for e in sim.escenarios if e.nombre == "Moderado")
    assert moderado.valor == pytest.approx(sim.base - 0.15 * bogota)
    assert sim.registros_afectados == (datos["ciudad"] == "Bogotá").sum()


def test_pregunta_respondida_y_verificada(base):
    cliente = ClienteSimulado(respaldo=respaldos.para_simulado)
    r = correr(ARCHIVO, cliente=cliente, guardar=False, hoy=HOY)
    respuesta = preguntar(cliente, "¿Cuál es el total de valor venta por ciudad?", r)
    assert respuesta.resultados and respuesta.agente.observaciones_finales == []
    assert "Bogotá" in respuesta.texto


def test_pregunta_imposible_se_dice_con_honestidad(base):
    cliente = ClienteSimulado(respaldo=respaldos.para_simulado, guion={"consultor": [
        PlanConsulta(respondible=False, motivo="El archivo no tiene datos sobre procedimientos internos.")]})
    respuesta = preguntar(cliente, "¿Qué procedimientos aplican?", base)
    assert not respuesta.resultados and "procedimientos" in respuesta.texto


def test_plan_invalido_se_corrige_y_cifra_inventada_se_corrige(base):
    r = correr(ARCHIVO, cliente=None, guardar=False, hoy=HOY)
    cliente = ClienteSimulado(respaldo=respaldos.para_simulado)
    malo = PlanConsulta(respondible=True, consultas=[Consulta(medida="no_existe", agregacion="suma")])
    bueno = PlanConsulta(respondible=True, consultas=[Consulta(medida="valor_venta", agregacion="suma")])
    proximo = len(r.motor.libreta.hechos) + 1
    cita = f"H-{proximo:03d}"
    cliente.guion = {"consultor": [malo, bueno,
                                   RespuestaChat(respuesta=f"Las ventas suman $1 [{cita}].", hechos=[cita]),
                                   RespuestaChat(respuesta=f"Las ventas suman $585.308.000 [{cita}].",
                                                 hechos=[cita])]}
    respuesta = preguntar(cliente, "¿Cuánto se vendió?", r)
    assert respuesta.resultados and respuesta.agente.corregido
    assert "585.308.000" in respuesta.texto

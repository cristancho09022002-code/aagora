"""El ciclo verificador → agente: corrección, saneamiento y respaldo."""

from conftest import DATASETS, HOY

from agora.agentes import respaldos
from agora.agentes.llm import ClienteSimulado
from agora.contratos import EstadoEtapa, Hallazgo, SalidaAnalista
from agora.pipeline import ejecutar

ARCHIVO = DATASETS / "A1_ventas_co.csv"


def salida_con(texto, hechos=("H-022",)):
    return SalidaAnalista(hallazgos=[Hallazgo(titulo="Ventas", explicacion=texto, hechos=list(hechos),
                                              limitaciones=[])], datos_insuficientes=[])


def test_alucinacion_corregida_en_segundo_intento():
    base = ejecutar(ARCHIVO, cliente=None, guardar=False, hoy=HOY)
    suma = next(h for h in base.hechos if h.frase.startswith("«Valor venta» suma"))
    cliente = ClienteSimulado(respaldo=respaldos.para_simulado, guion={"analista": [
        salida_con(f"Las ventas suman $999.999.999 [{suma.id}].", [suma.id]),
        salida_con(f"Las ventas suman $585.308.000 [{suma.id}].", [suma.id]),
    ]})
    r = ejecutar(ARCHIVO, cliente=cliente, hoy=HOY)
    assert r.analista.observaciones and r.analista.corregido
    assert r.analista.observaciones_finales == [] and r.analista.estado == EstadoEtapa.OK
    assert "585.308.000" in r.analista.salida.hallazgos[0].explicacion


def test_alucinacion_persistente_se_elimina_y_queda_parcial():
    base = ejecutar(ARCHIVO, cliente=None, guardar=False, hoy=HOY)
    suma = next(h for h in base.hechos if h.frase.startswith("«Valor venta» suma"))
    mala = salida_con(f"Las ventas suman $585.308.000 [{suma.id}]. Crecieron 77 % [{suma.id}].", [suma.id])
    cliente = ClienteSimulado(respaldo=respaldos.para_simulado, guion={"analista": [mala, mala]})
    r = ejecutar(ARCHIVO, cliente=cliente, hoy=HOY)
    assert r.analista.estado == EstadoEtapa.PARCIAL
    explicacion = r.analista.salida.hallazgos[0].explicacion
    assert "77 %" not in explicacion and "585.308.000" in explicacion


def test_cita_inexistente_se_quita():
    mala = salida_con("Las ventas fueron altas [H-999].", ["H-999"])
    cliente = ClienteSimulado(respaldo=respaldos.para_simulado, guion={"analista": [mala, mala]})
    r = ejecutar(ARCHIVO, cliente=cliente, hoy=HOY)
    ids = {h.id for h in r.hechos}
    assert all(c in ids for h in r.analista.salida.hallazgos for c in h.hechos)


def test_agente_caido_usa_respaldo_y_sigue():
    cliente = ClienteSimulado(respaldo=respaldos.para_simulado,
                              guion={"interprete": [RuntimeError("503 servicio no disponible")]})
    r = ejecutar(ARCHIVO, cliente=cliente, hoy=HOY)
    assert r.interprete.respaldo and r.interprete.estado == EstadoEtapa.PARCIAL
    assert r.redactor.salida.recomendaciones


def test_matriz_se_genera_desde_runs(runs_temporal, tmp_path):
    from agora.informe.matriz import generar

    base = ejecutar(ARCHIVO, cliente=None, guardar=False, hoy=HOY)
    suma = next(h for h in base.hechos if h.frase.startswith("«Valor venta» suma"))
    cliente = ClienteSimulado(respaldo=respaldos.para_simulado, guion={"analista": [
        salida_con(f"Las ventas suman $1 [{suma.id}].", [suma.id]),
        salida_con(f"Las ventas suman $585.308.000 [{suma.id}].", [suma.id])]})
    ejecutar(ARCHIVO, cliente=cliente, hoy=HOY)
    import pandas as pd

    tabla = pd.read_excel(generar(runs_temporal, tmp_path / "matriz.xlsx"))
    assert len(tabla) >= 1 and tabla.iloc[0]["Re-prueba"] == "Aprobada"

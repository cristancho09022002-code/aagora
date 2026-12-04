"""Los 12 datasets: tipos correctos, hechos exactos y ningún fallo, con y sin IA."""

import json
import time

import pytest
from conftest import DATASETS, HOY

from agora.agentes import respaldos
from agora.agentes.llm import ClienteSimulado
from agora.contratos import EstadoEtapa
from agora.pipeline import ejecutar

ARCHIVOS = sorted(p for p in DATASETS.iterdir()
                  if p.suffix in {".csv", ".xlsx", ".json"} and not p.name.endswith(".esperado.json"))


def esperado(ruta):
    return json.loads((ruta.parent / f"{ruta.stem}.esperado.json").read_text(encoding="utf-8"))


def simulado():
    return ClienteSimulado(respaldo=respaldos.para_simulado)


def test_hay_11_archivos_mas_el_generado():
    assert len(ARCHIVOS) == 11


def test_tipificacion_global_al_menos_95():
    correctos = total = 0
    for ruta in ARCHIVOS:
        r = ejecutar(ruta, cliente=None, guardar=False, hoy=HOY)
        tipos = {p.clave: p.tipo.value for p in r.perfiles}
        for clave, tipo in esperado(ruta)["tipos"].items():
            total += 1
            correctos += tipos.get(clave) == tipo
    assert correctos / total >= 0.95


@pytest.mark.parametrize("ruta", ARCHIVOS, ids=lambda p: p.stem)
@pytest.mark.parametrize("modo", ["sin_ia", "simulado"])
def test_pipeline_completo_sin_fallos_y_verificado(ruta, modo):
    r = ejecutar(ruta, cliente=None if modo == "sin_ia" else simulado(), hoy=HOY)
    assert not [e for e in r.etapas if e.estado == EstadoEtapa.ERROR]
    assert r.motor.errores == []  # ningún análisis puede fallar en silencio
    for agente in (r.analista, r.interprete, r.redactor):
        assert agente.observaciones_finales == []
    assert r.informe.recomendaciones and r.carpeta_run.exists()
    tipos = {p.clave: p.tipo.value for p in r.perfiles}
    assert tipos == {**tipos, **esperado(ruta)["tipos"]}


def _hecho(r, columna, inicio):
    return next(h for h in r.hechos if columna in h.columnas and h.frase.startswith(inicio))


def test_a1_suma_exacta_separador_y_agrupacion():
    ruta = DATASETS / "A1_ventas_co.csv"
    r = ejecutar(ruta, cliente=None, guardar=False, hoy=HOY)
    e = esperado(ruta)
    assert r.ingesta.separador == ";" and r.ingesta.codificacion == "cp1252"
    assert _hecho(r, "valor_venta", "«Valor venta» suma").valor == e["hechos"]["suma_valor_venta"]
    assert r.limpieza.datos["canal"].nunique() == e["hechos"]["categorias_canal_tras_agrupar"]
    assert r.motor.serie.huecos == 1  # marzo de 2026 sin ventas


def test_a2_excel_titulos_totales_y_hoja():
    ruta = DATASETS / "A2_ventas.xlsx"
    r = ejecutar(ruta, cliente=None, guardar=False, hoy=HOY)
    e = esperado(ruta)
    assert r.ingesta.hoja == e["hoja"] and len(r.limpieza.datos) == e["filas"]
    assert _hecho(r, "total", "«Total ($)» suma").valor == e["hechos"]["suma_total"]


def test_a3_formato_ingles():
    ruta = DATASETS / "A3_sales_en.csv"
    r = ejecutar(ruta, cliente=None, guardar=False, hoy=HOY)
    assert _hecho(r, "amount", "«amount» suma").valor == pytest.approx(esperado(ruta)["hechos"]["suma_amount"])


def test_r1_ruido_reporta_duplicados_y_no_convertibles():
    r = ejecutar(DATASETS / "R1_ruido.csv", cliente=None, guardar=False, hoy=HOY)
    assert r.limpieza.duplicados_exactos >= 25 and r.limpieza.duplicados_eliminados == 0
    assert r.limpieza.no_convertibles.get("valor", 0) > 0
    assert r.motor.serie is not None


def test_r6_datos_personales_nunca_llegan_al_modelo():
    cliente = simulado()
    r = ejecutar(DATASETS / "R6_nomina.csv", cliente=cliente, hoy=HOY)
    assert {p.clave: p.personal for p in r.perfiles if p.personal} == esperado(DATASETS / "R6_nomina.csv")["personales"]
    enviados = " ".join(llamada.prompt for llamada in cliente.llamadas)
    assert "@empresa.co" not in enviados
    datos = r.ingesta.datos
    for columna in ("cedula", "celular", "nombre_completo"):
        assert not any(str(v) in enviados for v in datos[columna].head(50))


def test_b1_textos_enmascarados_y_clasificados():
    cliente = simulado()
    r = ejecutar(DATASETS / "B1_pqr.csv", cliente=cliente, hoy=HOY)
    enviados = " ".join(llamada.prompt for llamada in cliente.llamadas)
    assert "@correo.com" not in enviados
    muestra = r.motor.muestras[0]
    assert len(muestra.clasificacion) == 300 and not muestra.es_censo
    assert any("Intervalo de confianza" in h.detalle for h in r.hechos if h.categoria == "texto")
    assert all("IC 95" not in h.frase for h in r.hechos)


def test_lenguaje_sencillo_en_las_frases():
    jerga = ("mediana", "Spearman", "Kruskal", "Mann-Kendall", "ε²", "ρ", "atípico", "IC 95", "Theil")
    for ruta in ARCHIVOS:
        r = ejecutar(ruta, cliente=None, guardar=False, hoy=HOY)
        for h in r.hechos:
            assert not any(t in h.frase for t in jerga), h.frase


def test_r4_pocos_datos_no_cae():
    r = ejecutar(DATASETS / "R4_pequeno.csv", cliente=None, guardar=False, hoy=HOY)
    assert r.informe is not None
    assert any("Pocos registros" in a for h in r.hechos for a in h.advertencias)


def test_r5_rendimiento_500_mil_filas(tmp_path):
    from generar import r5_grande

    ruta = tmp_path / "R5_grande.csv"
    r5_grande().to_csv(ruta, index=False)
    inicio = time.time()
    r = ejecutar(ruta, cliente=None, guardar=False, hoy=HOY)
    assert len(r.limpieza.datos) == 500_000
    assert time.time() - inicio < 120

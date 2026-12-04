import io
import zipfile

from conftest import DATASETS, HOY

from agora.contratos import TipoColumna
from agora.informe import exportar
from agora.pipeline import ejecutar, reanudar


def test_usuario_corrige_tipo_y_se_reanuda_sin_releer():
    r = ejecutar(DATASETS / "B2_encuesta.xlsx", cliente=None, hoy=HOY)
    nuevo = reanudar(r, {"nps": TipoColumna.NUM_DISCRETO})
    tipos = {p.clave: p.tipo for p in nuevo.perfiles}
    assert tipos["nps"] == TipoColumna.NUM_DISCRETO
    assert any(a["origen"] == "usuario" for a in nuevo.ajustes)
    assert nuevo.ingesta is r.ingesta


def test_exportaciones():
    r = ejecutar(DATASETS / "A1_ventas_co.csv", cliente=None, hoy=HOY)
    md = exportar.markdown(r)
    for titulo in ("1. Identificación del análisis", "2. Resumen ejecutivo", "Calidad de los datos",
                   "Resultados principales", "Gráficos", "Interpretación: riesgos y oportunidades",
                   "Conclusiones", "Recomendaciones", "Limitaciones", "de dónde sale cada cifra"):
        assert titulo in md, titulo
    assert "[H-" not in md.split("## Anexo")[0]  # el cuerpo se lee sin códigos técnicos
    documento = exportar.html_autonomo(r)
    assert "<!DOCTYPE html>" in documento and "plotly" in documento.lower()
    with zipfile.ZipFile(io.BytesIO(exportar.zip_ejecucion(r))) as z:
        nombres = z.namelist()
    assert "informe.html" in nombres and "ejecucion/hechos.json" in nombres
    assert not any(n.endswith(".csv") for n in nombres)  # nunca el archivo original


def test_html_escapa_contenido_del_archivo(tmp_path):
    ruta = tmp_path / "x.csv"
    filas = ["ciudad,valor"] + [f"<img src=x onerror=alert(1)>,{i}" for i in range(5)] + \
            [f"Cali,{i}" for i in range(5)]
    ruta.write_text("\n".join(filas), encoding="utf-8")
    r = ejecutar(ruta, cliente=None, hoy=HOY)
    assert "<img src=x" not in exportar.html_autonomo(r)

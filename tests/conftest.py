import datetime as dt
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).parent
DATASETS = RAIZ / "datasets"
sys.path.insert(0, str(RAIZ / "contrato"))
sys.path.insert(0, str(RAIZ / "datasets"))
sys.path.insert(0, str(RAIZ))

HOY = dt.date(2026, 12, 3)


@pytest.fixture(autouse=True)
def runs_temporal(tmp_path, monkeypatch):
    """Cada prueba escribe sus registros de ejecución en una carpeta temporal."""
    from agora import config

    monkeypatch.setattr(config, "CARPETA_RUNS", tmp_path / "runs")
    yield tmp_path / "runs"


@pytest.fixture(scope="session", autouse=True)
def datasets_generados():
    if not (DATASETS / "A1_ventas_co.csv").exists():
        import runpy

        runpy.run_path(str(DATASETS / "generar.py"), run_name="__main__")

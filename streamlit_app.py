"""Punto de entrada para publicar Ágora en Streamlit Community Cloud.

En la nube no se usa el comando `agora`; Streamlit abre este archivo.
"""

import os
import runpy
from pathlib import Path

os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

runpy.run_path(str(Path(__file__).parent / "src" / "agora" / "app" / "main.py"), run_name="__main__")

"""Comando `agora`: abre la interfaz desde cualquier carpeta."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import os

    from streamlit.web import cli as streamlit_cli

    # Sin preguntas de CrewAI en la terminal ni envío de telemetría.
    os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
    os.environ.setdefault("OTEL_SDK_DISABLED", "true")

    app = Path(__file__).parent / "app" / "main.py"
    tema = {
        "base": "dark", "primaryColor": "#22D3EE", "backgroundColor": "#070B14",
        "secondaryBackgroundColor": "#111A2E", "textColor": "#E6EDF7", "borderColor": "#1E293B",
        "baseRadius": "0.75rem",
        "font": "Inter:https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap",
        "headingFont": "Space Grotesk:https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700"
                       "&display=swap",
    }
    opciones = [x for clave, valor in tema.items() for x in (f"--theme.{clave}", valor)]
    sys.argv = ["streamlit", "run", str(app), *opciones, "--browser.gatherUsageStats", "false", *sys.argv[1:]]
    sys.exit(streamlit_cli.main())


if __name__ == "__main__":
    main()

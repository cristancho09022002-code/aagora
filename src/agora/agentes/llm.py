"""Clientes del modelo de lenguaje.

- ClienteCrewAI: cada llamada es un agente CrewAI con una tarea cuya salida
  se valida con `output_pydantic`. Reintentos de red, clave de respaldo y un
  reintento con el error de validación.
- ClienteSimulado: para pruebas y para ensayar sin conexión. Devuelve las
  salidas de los respaldos deterministas o un guion de respuestas grabadas.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from pydantic import BaseModel, ValidationError

from agora import config
from agora.agentes import prompts as catalogo


class ErrorLLM(RuntimeError):
    """El modelo no respondió una salida válida tras los reintentos."""


@dataclass
class Llamada:
    agente: str
    version: str
    prompt: str
    respuesta: str | None
    error: str | None
    segundos: float
    intento: int


class ClienteLLM(Protocol):
    llamadas: list[Llamada]
    nombre: str

    def generar(self, agente: str, prompt: str, esquema: type[BaseModel],
                contexto: dict | None = None) -> BaseModel: ...


def _es_cuota(error: Exception) -> bool:
    texto = str(error).lower()
    return any(p in texto for p in ("429", "quota", "resource_exhausted", "rate limit"))


def _es_red(error: Exception) -> bool:
    texto = f"{type(error).__name__} {error}".lower()
    return _es_cuota(error) or any(p in texto for p in (
        "timeout", "connection", "unavailable", "503", "500", "temporarily", "network"))


def _extraer_json(texto: str) -> str:
    texto = texto.strip()
    if texto.startswith("```"):
        texto = texto.split("\n", 1)[1] if "\n" in texto else texto
        texto = texto.rsplit("```", 1)[0]
    inicio = min([i for i in (texto.find("{"), texto.find("[")) if i >= 0], default=0)
    return texto[inicio:]


def _silenciar_trazas() -> None:
    """Evita que CrewAI pregunte "View trace? [y/N]" en la terminal y detenga a los agentes."""
    os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
    os.environ.setdefault("OTEL_SDK_DISABLED", "true")
    try:
        from crewai.events.listeners.tracing.utils import set_suppress_tracing_messages

        set_suppress_tracing_messages(True)
    except Exception:  # noqa: BLE001 - versiones de CrewAI sin esta función
        pass


@dataclass
class ClienteCrewAI:
    """Cliente real: Gemini a través de CrewAI."""

    ajustes: config.ConfigLLM = field(default_factory=config.ConfigLLM)
    llamadas: list[Llamada] = field(default_factory=list)
    nombre: str = "crewai"
    fabrica_llm: Callable[[str, str], object] | None = None  # para pruebas sin red
    _clave_actual: int = 0

    def __post_init__(self) -> None:
        if self.fabrica_llm is None and not self.ajustes.disponible:
            raise ErrorLLM("Falta AGORA_MODELO o GEMINI_API_KEY en el archivo .env")

    def _ejecutar(self, agente: str, prompt: str, esquema: type[BaseModel]) -> BaseModel:
        from crewai import LLM, Agent, Crew, Process, Task

        _silenciar_trazas()

        ficha = catalogo.cargar(agente)
        if self.fabrica_llm is not None:
            modelo = self.fabrica_llm(agente, prompt)
        else:
            modelo = LLM(model=self.ajustes.modelo, api_key=self.ajustes.claves[self._clave_actual],
                         temperature=config.TEMPERATURA)
        agente_crew = Agent(role=ficha["rol"], goal=ficha["objetivo"], backstory=ficha["historia"],
                            llm=modelo, allow_delegation=False, verbose=False)
        tarea = Task(description=prompt,
                     expected_output=f"Un único objeto JSON válido con el esquema {esquema.__name__}.",
                     agent=agente_crew, output_pydantic=esquema)
        resultado = Crew(agents=[agente_crew], tasks=[tarea], process=Process.sequential,
                         verbose=False).kickoff()
        if getattr(resultado, "pydantic", None) is not None:
            return esquema.model_validate(resultado.pydantic.model_dump())
        return esquema.model_validate_json(_extraer_json(resultado.raw))

    def generar(self, agente: str, prompt: str, esquema: type[BaseModel],
                contexto: dict | None = None) -> BaseModel:
        version = catalogo.version(agente)
        esperas = list(config.REINTENTOS_RED)
        intento, error_validacion = 0, None
        while True:
            intento += 1
            texto = prompt if error_validacion is None else (
                prompt + "\n\n[FORMATO] Tu respuesta anterior no cumplió el esquema "
                f"{esquema.__name__}: {error_validacion}. Devuelve solo el JSON corregido.")
            inicio = time.time()
            try:
                salida = self._ejecutar(agente, texto, esquema)
                self.llamadas.append(Llamada(agente, version, texto, salida.model_dump_json(),
                                             None, time.time() - inicio, intento))
                return salida
            except (ValidationError, json.JSONDecodeError, ValueError) as error:
                self.llamadas.append(Llamada(agente, version, texto, None, str(error)[:2000],
                                             time.time() - inicio, intento))
                if error_validacion is not None:
                    raise ErrorLLM(f"{agente}: salida inválida dos veces: {error}") from error
                error_validacion = str(error)[:800]
            except Exception as error:
                self.llamadas.append(Llamada(agente, version, texto, None, str(error)[:2000],
                                             time.time() - inicio, intento))
                if _es_cuota(error) and self._clave_actual + 1 < len(self.ajustes.claves):
                    self._clave_actual += 1
                    continue
                if _es_red(error) and esperas:
                    time.sleep(esperas.pop(0))
                    continue
                raise ErrorLLM(f"{agente}: {error}") from error


@dataclass
class ClienteSimulado:
    """Cliente sin conexión.

    `guion` permite grabar respuestas por agente (lista que se consume en orden);
    si un agente no tiene guion, se usa `respaldo(agente, esquema, contexto)`.
    """

    respaldo: Callable[[str, type[BaseModel], dict], BaseModel]
    guion: dict[str, list[BaseModel | Exception]] = field(default_factory=dict)
    llamadas: list[Llamada] = field(default_factory=list)
    nombre: str = "simulado"

    def generar(self, agente: str, prompt: str, esquema: type[BaseModel],
                contexto: dict | None = None) -> BaseModel:
        inicio = time.time()
        if self.guion.get(agente):
            salida = self.guion[agente].pop(0)
            if isinstance(salida, Exception):
                self.llamadas.append(Llamada(agente, catalogo.version(agente), prompt, None,
                                             str(salida), 0.0, 1))
                raise ErrorLLM(str(salida))
        else:
            salida = self.respaldo(agente, esquema, contexto or {})
        self.llamadas.append(Llamada(agente, catalogo.version(agente), prompt,
                                     salida.model_dump_json(), None, time.time() - inicio, 1))
        return salida

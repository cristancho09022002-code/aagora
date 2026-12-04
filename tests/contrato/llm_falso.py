"""Un LLM falso compatible con CrewAI: responde JSON grabado sin red."""

from __future__ import annotations

from crewai import BaseLLM


class LLMFalso(BaseLLM):
    """Devuelve `respuesta` (texto JSON) en cada llamada y guarda los mensajes."""

    respuesta: str = "{}"
    mensajes: list = []

    def call(self, messages, tools=None, callbacks=None, available_functions=None,
             from_task=None, from_agent=None, response_model=None):
        self.mensajes.append(messages)
        return self.respuesta

    def supports_function_calling(self) -> bool:
        return False

    def supports_stop_words(self) -> bool:
        return False

    def get_context_window_size(self) -> int:
        return 200_000

"""Configuration helpers for lightweight LLM-assisted UI functions."""

from __future__ import annotations

import json
from dataclasses import dataclass
from urllib import error, request

DEFAULT_LLM_FUNCTION_HOST = "localhost"
DEFAULT_LLM_FUNCTION_PORT = 11434
DEFAULT_DRAFT_ASSIST_MODEL = "qwen3.5:4b"


@dataclass(slots=True)
class LlmFunctionSettings:
    """Resolved backend settings for one lightweight UI LLM function."""

    name: str
    host: str
    port: int
    model: str


class LlmFunctionError(RuntimeError):
    """Raised when a lightweight UI LLM function cannot complete successfully."""


def load_llm_function_settings(project_config: dict, function_name: str) -> LlmFunctionSettings:
    """Resolve LLM utility settings from project config with bootstrap defaults."""
    llm_functions = project_config.get("llm-functions", {})
    if not isinstance(llm_functions, dict):
        llm_functions = {}

    function_settings = llm_functions.get(function_name, {})
    if not isinstance(function_settings, dict):
        function_settings = {}

    host = function_settings.get("host")
    if not isinstance(host, str) or not host.strip():
        host = DEFAULT_LLM_FUNCTION_HOST

    port = function_settings.get("port")
    if not isinstance(port, int) or port <= 0:
        port = DEFAULT_LLM_FUNCTION_PORT

    model = function_settings.get("model")
    if not isinstance(model, str) or not model.strip():
        model = DEFAULT_DRAFT_ASSIST_MODEL

    return LlmFunctionSettings(name=function_name, host=host, port=port, model=model)


def validate_llm_function_settings(project_config: dict, function_name: str) -> list[str]:
    """Return validation issues for one configured lightweight UI LLM function."""
    llm_functions = project_config.get("llm-functions")
    if llm_functions is None:
        return []
    if not isinstance(llm_functions, dict):
        return ["llm-functions must be an object."]

    function_settings = llm_functions.get(function_name)
    if function_settings is None:
        return []
    if not isinstance(function_settings, dict):
        return [f"llm-functions.{function_name} must be an object."]

    errors: list[str] = []
    host = function_settings.get("host")
    if not isinstance(host, str) or not host.strip():
        errors.append(f"llm-functions.{function_name}.host must be a non-empty string.")

    port = function_settings.get("port")
    if not isinstance(port, int) or port <= 0:
        errors.append(f"llm-functions.{function_name}.port must be a positive integer.")

    model = function_settings.get("model")
    if not isinstance(model, str) or not model.strip():
        errors.append(f"llm-functions.{function_name}.model must be a non-empty string.")

    return errors


def generate_llm_text(
    settings: LlmFunctionSettings,
    *,
    prompt: str,
    system: str | None = None,
) -> str:
    """Call the configured local LLM backend and return one full response."""
    try:
        return _generate_via_chat_completions(settings, prompt=prompt, system=system)
    except error.URLError as exc:
        raise LlmFunctionError(f"LLM request failed for {settings.name}: {exc}") from exc


def _post_json(endpoint: str, payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with request.urlopen(req, timeout=60) as response:
        raw = response.read().decode("utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LlmFunctionError("LLM response was not valid JSON") from exc


def _generate_via_chat_completions(
    settings: LlmFunctionSettings,
    *,
    prompt: str,
    system: str | None = None,
) -> str:
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    endpoint = f"http://{settings.host}:{settings.port}/v1/chat/completions"
    data = _post_json(
        endpoint,
        {
            "model": settings.model,
            "messages": messages,
            "stream": False,
        },
    )
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LlmFunctionError(f"LLM response did not contain choices for {settings.name}")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    text = message.get("content") if isinstance(message, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise LlmFunctionError(f"LLM response did not contain generated text for {settings.name}")
    return text.strip()

import math
import os
from pathlib import Path


class ConfigurationError(RuntimeError):
    pass


def load_env(path=None, environ=None):
    environ = os.environ if environ is None else environ
    path = Path(path) if path else Path(__file__).resolve().parent / ".env"
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        environ.setdefault(key, value)


def timeout_from(environ=None):
    environ = os.environ if environ is None else environ
    raw = environ.get("LLM_TIMEOUT")
    if raw is None or not str(raw).strip():
        raise ConfigurationError("LLM_TIMEOUT is required.")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ConfigurationError("LLM_TIMEOUT must be a valid positive number.")
    if not math.isfinite(value) or value <= 0:
        raise ConfigurationError("LLM_TIMEOUT must be greater than zero.")
    return value


def provider_settings(environ=None):
    environ = os.environ if environ is None else environ
    return {
        "openai_key": environ.get("OPENAI_API_KEY"),
        "azure_key": environ.get("AZURE_OPENAI_API_KEY"),
        "azure_endpoint": environ.get("AZURE_OPENAI_ENDPOINT"),
        "azure_deployment": environ.get("AZURE_OPENAI_DEPLOYMENT"),
        "claude_key": environ.get("ANTHROPIC_API_KEY"),
    }


def select_provider(environ=None, ollama_available=None):
    environ = os.environ if environ is None else environ
    explicit = environ.get("LLM_PROVIDER", "").strip().lower()
    settings = provider_settings(environ)
    if explicit:
        provider = explicit
    elif settings["azure_key"] and settings["azure_endpoint"] and settings["azure_deployment"]:
        provider = "azure"
    elif settings["openai_key"]:
        provider = "openai"
    elif settings["claude_key"]:
        provider = "claude"
    else:
        provider = "ollama"
    if provider not in {"openai", "azure", "claude", "ollama"}:
        raise ConfigurationError("LLM_PROVIDER must be openai, azure, claude, or ollama.")
    if provider == "azure" and not all((settings["azure_key"], settings["azure_endpoint"], settings["azure_deployment"])):
        raise ConfigurationError("Azure provider requires AZURE_OPENAI_API_KEY, AZURE_OPENAI_ENDPOINT, and AZURE_OPENAI_DEPLOYMENT.")
    if provider == "openai" and not settings["openai_key"]:
        raise ConfigurationError("OpenAI provider requires OPENAI_API_KEY.")
    if provider == "claude" and not settings["claude_key"]:
        raise ConfigurationError("Claude provider requires ANTHROPIC_API_KEY.")
    return provider

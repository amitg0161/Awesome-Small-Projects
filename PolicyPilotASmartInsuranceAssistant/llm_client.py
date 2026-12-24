import json
import urllib.error
import urllib.request

from config import ConfigurationError, load_env, select_provider, timeout_from


INTENT_SCHEMA = {
    "type": "object",
    "required": ["intent", "reason"],
    "properties": {
        "intent": {"type": "string", "enum": ["claims", "underwriting", "policy"]},
        "reason": {"type": "string"},
    },
    "additionalProperties": False,
}

ANSWER_SCHEMA = {
    "type": "object",
    "required": ["answer", "reason"],
    "properties": {"answer": {"type": "string"}, "reason": {"type": "string"}},
    "additionalProperties": False,
}


class LLMError(RuntimeError):
    pass


def validate_schema(value, schema):
    if not isinstance(schema, dict):
        return
    kind = schema.get("type")
    if kind == "object" and not isinstance(value, dict):
        raise LLMError("LLM response must be a JSON object.")
    if kind == "object":
        for key in schema.get("required", []):
            if key not in value:
                raise LLMError("LLM response missing required field '{}'.".format(key))
        if schema.get("additionalProperties") is False:
            extra = set(value) - set(schema.get("properties", {}))
            if extra:
                raise LLMError("LLM response has unexpected fields: {}.".format(", ".join(sorted(extra))))
        for key, subschema in schema.get("properties", {}).items():
            if key in value:
                validate_schema(value[key], subschema)
    if kind == "array" and not isinstance(value, list):
        raise LLMError("LLM response must be a JSON array.")
    if kind == "string" and not isinstance(value, str):
        raise LLMError("LLM response field must be a string.")
    if "enum" in schema and value not in schema["enum"]:
        raise LLMError("LLM response value '{}' is not allowed.".format(value))
    if kind == "number" and (isinstance(value, bool) or not isinstance(value, (int, float))):
        raise LLMError("LLM response field has an invalid number.")
    if kind == "integer" and (isinstance(value, bool) or not isinstance(value, int)):
        raise LLMError("LLM response field has an invalid integer.")


def parse_json_response(text):
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        start = text.find("{") if isinstance(text, str) else -1
        end = text.rfind("}") if isinstance(text, str) else -1
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                pass
        raise LLMError("LLM did not return valid JSON.")


def http_request(url, payload, headers, timeout):
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                     headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise LLMError("LLM HTTP {}: {}".format(exc.code, detail[:500]))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMError("Unable to reach LLM provider: {}".format(exc))


class UnifiedLLMClient:
    def __init__(self, provider, environ=None):
        self.environ = __import__("os").environ if environ is None else environ
        self.provider = provider
        self.timeout = timeout_from(self.environ)

    def complete_structured(self, system_prompt, user_prompt, schema):
        if self.provider == "openai":
            text = self._openai(system_prompt, user_prompt, schema)
        elif self.provider == "azure":
            text = self._azure(system_prompt, user_prompt, schema)
        elif self.provider == "claude":
            text = self._claude(system_prompt, user_prompt, schema)
        elif self.provider == "ollama":
            text = self._ollama(system_prompt, user_prompt, schema)
        else:
            raise LLMError("No configured LLM provider.")
        result = parse_json_response(text)
        validate_schema(result, schema)
        return result

    def _openai(self, system_prompt, user_prompt, schema):
        base = self.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        payload = {
            "model": self.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            "input": [{"role": "system", "content": system_prompt},
                      {"role": "user", "content": user_prompt}],
            "text": {"format": {"type": "json_schema", "name": "policypilot_response",
                               "schema": schema, "strict": True}},
        }
        data = http_request(base + "/responses", payload,
                            {"Authorization": "Bearer " + self.environ["OPENAI_API_KEY"],
                             "Content-Type": "application/json"}, self.timeout)
        if "output_text" in data:
            return data["output_text"]
        parts = []
        for item in data.get("output", []):
            for block in item.get("content", []):
                if block.get("type") in {"output_text", "text"}:
                    parts.append(block.get("text", ""))
        return "".join(parts)

    def _azure(self, system_prompt, user_prompt, schema):
        endpoint = self.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/")
        deployment = self.environ["AZURE_OPENAI_DEPLOYMENT"]
        api_version = self.environ.get("AZURE_OPENAI_API_VERSION", "2024-10-21")
        url = "{}/openai/deployments/{}/chat/completions?api-version={}".format(endpoint, deployment, api_version)
        payload = {
            "messages": [{"role": "system", "content": system_prompt},
                         {"role": "user", "content": user_prompt}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "policypilot_response",
                                                "schema": schema, "strict": True}},
        }
        data = http_request(url, payload,
                            {"api-key": self.environ["AZURE_OPENAI_API_KEY"],
                             "Content-Type": "application/json"}, self.timeout)
        return data["choices"][0]["message"]["content"]

    def _claude(self, system_prompt, user_prompt, schema):
        base = self.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1").rstrip("/")
        payload = {
            "model": self.environ.get("ANTHROPIC_MODEL", "claude-3-5-haiku-latest"),
            "max_tokens": 1000,
            "system": system_prompt + "\nRespond only with valid JSON matching this JSON Schema:\n" + json.dumps(schema),
            "messages": [{"role": "user", "content": user_prompt}],
        }
        data = http_request(base + "/messages", payload,
                            {"x-api-key": self.environ["ANTHROPIC_API_KEY"],
                             "anthropic-version": self.environ.get("ANTHROPIC_API_VERSION", "2023-06-01"),
                             "Content-Type": "application/json"}, self.timeout)
        return "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")

    def _ollama(self, system_prompt, user_prompt, schema):
        base = self.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        payload = {
            "model": self.environ.get("OLLAMA_MODEL", "llama3.1"),
            "messages": [{"role": "system", "content": system_prompt},
                         {"role": "user", "content": user_prompt}],
            "format": schema,
            "stream": False,
        }
        data = http_request(base + "/api/chat", payload, {"Content-Type": "application/json"}, self.timeout)
        return data.get("message", {}).get("content", "")


def create_llm_client(environ=None):
    load_env(environ=environ)
    environ = __import__("os").environ if environ is None else environ
    provider = select_provider(environ)
    if provider == "ollama":
        base = environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        try:
            urllib.request.urlopen(base + "/api/tags", timeout=timeout_from(environ))
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ConfigurationError("Ollama provider is unavailable at {}. Start Ollama or configure another provider.".format(base))
    return UnifiedLLMClient(provider, environ)

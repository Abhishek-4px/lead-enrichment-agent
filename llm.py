"""One structured-output call: Ollama (default) or any OpenAI-compatible API, validated by Pydantic."""
import json
import os
import time
import urllib.error
import urllib.request
from typing import TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


def config() -> dict:
    return {
        "provider": os.getenv("LLM_PROVIDER", "ollama"),
        "model": os.getenv("LLM_MODEL", "qwen3.5:9b"),
        "base_url": os.getenv("LLM_BASE_URL", ""),
        "api_key": os.getenv("LLM_API_KEY", ""),
        "price_in": float(os.getenv("PRICE_IN_PER_M") or 0),  # USD per 1M tokens
        "price_out": float(os.getenv("PRICE_OUT_PER_M") or 0),
    }


def preflight() -> str | None:
    """A readable reason the default local model cannot run, so we fail before crawling anything."""
    cfg = config()
    if cfg["provider"] != "ollama":
        return None if cfg["api_key"] else "LLM_API_KEY is empty (see .env.example)"
    base = cfg["base_url"] or "http://localhost:11434"
    try:
        with urllib.request.urlopen(f"{base}/api/tags", timeout=5) as resp:
            names = {m["name"] for m in json.load(resp)["models"]}
    except (OSError, ValueError, KeyError):
        return f"Ollama is not reachable at {base}. Start it with `ollama serve`, or set up .env for a hosted model."
    wanted = cfg["model"] if ":" in cfg["model"] else f"{cfg['model']}:latest"
    return None if wanted in names else f"model {cfg['model']} is not installed. Run `ollama pull {cfg['model']}`."


def _post(url: str, body: dict, headers: dict, retries: int = 3) -> dict:
    for attempt in range(retries):
        req = urllib.request.Request(url, json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "User-Agent": "lead-enricher", **headers})
        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503) or attempt == retries - 1:
                raise RuntimeError(f"LLM HTTP {exc.code}: {exc.read()[:200]!r}") from exc
            wait = exc.headers.get("retry-after", "")
            time.sleep(float(wait) if wait.replace(".", "", 1).isdigit() else 2 ** (attempt + 2))
    raise RuntimeError("unreachable")


def _raw_call(system: str, user: str, schema: dict, cfg: dict) -> tuple[str, int, int]:
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    if cfg["provider"] == "ollama":
        base = cfg["base_url"] or "http://localhost:11434"
        data = _post(f"{base}/api/chat", {
            "model": cfg["model"], "messages": messages, "stream": False, "think": False,
            "format": schema, "options": {"temperature": 0, "num_ctx": 16384}}, {})
        return data["message"]["content"], data.get("prompt_eval_count", 0), data.get("eval_count", 0)
    base = cfg["base_url"] or "https://api.openai.com/v1"
    messages[0]["content"] += (
        f"\nReply with one JSON object of actual values with the keys {list(schema.get('properties', {}))}. "
        "Do not repeat the schema. It must validate against this JSON Schema:\n" + json.dumps(schema))
    data = _post(f"{base}/chat/completions",
                 {"model": cfg["model"], "messages": messages, "temperature": 0,
                  "response_format": {"type": "json_object"}},
                 {"Authorization": f"Bearer {cfg['api_key']}"})
    usage = data.get("usage", {})
    return data["choices"][0]["message"]["content"], usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)


def ask(system: str, user: str, model: type[T], usage: dict, attempts: int = 3) -> T:
    """Return a validated `model`. A schema failure is fed back to the LLM and retried."""
    cfg, feedback, error = config(), "", ""
    for _ in range(attempts):
        text, tokens_in, tokens_out = _raw_call(system, user + feedback, model.model_json_schema(), cfg)
        usage["calls"] += 1
        usage["input_tokens"] += tokens_in
        usage["output_tokens"] += tokens_out
        usage["estimated_cost_usd"] = round(
            (usage["input_tokens"] * cfg["price_in"] + usage["output_tokens"] * cfg["price_out"]) / 1e6, 6)
        try:
            return model.model_validate_json(text)
        except ValidationError as exc:
            error = str(exc)[:500]
            feedback = f"\n\nYour last reply was rejected: {error}\nReturn corrected JSON only."
    raise RuntimeError(f"no valid {model.__name__} after {attempts} attempts: {error}")

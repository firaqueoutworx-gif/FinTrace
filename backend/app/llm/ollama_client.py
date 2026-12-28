"""Local Ollama HTTP client adapter (zero-cost local inference)."""
from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

from backend.app.core.config import get_settings
from backend.app.core.exceptions import LLMUnavailableError
from backend.app.core.logging import get_logger

logger = get_logger("llm.ollama")


def extract_json_object(text: str) -> Optional[Dict[str, Any]]:
    """Robustly extract the first valid JSON object from an LLM response."""
    if not text:
        return None
    stripped = text.strip()
    try:
        obj = json.loads(stripped)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass

    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, flags=re.DOTALL)
    if fence_match:
        try:
            obj = json.loads(fence_match.group(1))
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass

    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            obj = json.loads(stripped[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    return None


class OllamaClient:
    """Client for local Ollama API supporting generate/chat and model discovery."""

    def __init__(self, base_url: Optional[str] = None, timeout: Optional[float] = None):
        settings = get_settings()
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.timeout = float(timeout or settings.llm_timeout_seconds)

    def check_health(self) -> Tuple[bool, List[str]]:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                if resp.status_code != 200:
                    return False, []
                models = [m["name"] for m in resp.json().get("models", []) if "name" in m]
                return True, models
        except Exception:
            return False, []

    def generate(
        self,
        prompt: str,
        model: str,
        system: str = "",
        temperature: float = 0.0,
        seed: Optional[int] = None,
        json_mode: bool = True,
    ) -> Dict[str, Any]:
        options: Dict[str, Any] = {"temperature": temperature}
        if seed is not None:
            options["seed"] = seed

        payload: Dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": options,
        }
        if system:
            payload["system"] = system
        if json_mode:
            payload["format"] = "json"

        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(f"{self.base_url}/api/generate", json=payload)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            raise LLMUnavailableError(f"Ollama inference failed for model '{model}': {exc}") from exc

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "text": data.get("response", ""),
            "model": data.get("model", model),
            "prompt_tokens": int(data.get("prompt_eval_count", 0) or 0),
            "completion_tokens": int(data.get("eval_count", 0) or 0),
            "latency_ms": latency_ms,
        }

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


def resolve_uncaught_with_ollama(
    snippet: str,
    context_label: str,
    existing_findings_count: int = 0,
    model: str | None = None,
    host: str | None = None,
    timeout_sec: float = 15.0,
) -> dict[str, Any]:
    cleaned_snippet = (snippet or "").strip()
    if not cleaned_snippet:
        return {
            "llm_fallback_used": False,
            "reason": "Empty snippet; skipped LLM fallback.",
            "suggestion": None,
        }

    target_model = (model or os.getenv("OLLAMA_MODEL") or "qwen2.5-coder:3b-4k").strip()
    base_url = (host or os.getenv("OLLAMA_HOST") or "http://127.0.0.1:11434").strip()
    if not base_url.startswith("http://") and not base_url.startswith("https://"):
        base_url = f"http://{base_url}"
    endpoint = f"{base_url.rstrip('/')}/api/generate"

    prompt = (
        f"Context: {context_label}. Deterministic engines found {existing_findings_count} prior issue(s).\n"
        "Inspect this excerpt for any missed formatting, completeness, or clarity issue.\n"
        'Reply strictly as JSON with keys: {"issue_found": true/false, "summary": "...", "suggested_fix": "..."}\n\n'
        f"EXCERPT:\n{cleaned_snippet[:1200]}"
    )

    payload = json.dumps(
        {
            "model": target_model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.1},
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            raw_body = resp.read().decode("utf-8", errors="replace")
        outer = json.loads(raw_body)
        model_text = str(outer.get("response", "")).strip()
        try:
            parsed = json.loads(model_text)
        except json.JSONDecodeError:
            parsed = {
                "issue_found": bool(model_text),
                "summary": "Non-JSON response from local Ollama model.",
                "suggested_fix": model_text[:500],
            }
        return {
            "llm_fallback_used": True,
            "model": target_model,
            "reason": "Resolved via local Ollama fallback.",
            "analysis": parsed,
        }
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return {
            "llm_fallback_used": False,
            "model": target_model,
            "reason": f"Ollama fallback skipped/unavailable: {exc}",
            "analysis": None,
        }
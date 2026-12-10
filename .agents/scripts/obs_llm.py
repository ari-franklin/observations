#!/usr/bin/env python3
"""Zero-dependency stdlib REST client for Observations v4 (<200-token compiled prompts).

Supports Gemini REST (default), OpenAI, and internal your OpenAI-compatible gateways
via environment variables: OBS_API_PROVIDER, OBS_API_BASE_URL, OBS_API_KEY, OBS_MODEL.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_OPENAI_BASE = "https://api.openai.com/v1"
DEFAULT_MODEL = "gemini-2.5-flash"
DEFAULT_MODELS_BY_PROVIDER = {
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
    "openai-compatible": "gpt-4o-mini",
}
SUPPORTED_PROVIDERS = tuple(DEFAULT_MODELS_BY_PROVIDER.keys())

WEEKLY_SYSTEM_PROMPT = (
    "You are Observations v4. Separate facts from interpretation. Never invent quotes or speakers. "
    "Return ONLY valid JSON with keys: bottom_line (string), strongest_pattern (string), "
    "contradiction (string or 'none'), proposals (array of max 5 objects with keys: "
    "title, type in [assumption,learning,insight,decision,task], team (use allowed_teams if provided else Other), "
    "what_changed, why_it_matters, confidence in [high,medium,low], evidence_refs array). Be concise."
)

MANUAL_SYSTEM_PROMPT = (
    "You are Observations v4 manual triage. Separate facts from interpretation. Never invent quotes. "
    "Return ONLY valid JSON with keys: summary (string), proposals (array of max 3 objects with keys: "
    "title, type in [assumption,learning,insight,decision,task], team (use allowed_teams if provided else Other), "
    "what_changed, why_it_matters, confidence in [high,medium,low], evidence_refs array). Be concise."
)


def resolve_provider_config(
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, str]:
    """Resolve provider, default model, base_url, and provider-scoped API key."""
    e = env if env is not None else os.environ
    prov = (provider or e.get("OBS_API_PROVIDER") or "gemini").strip().lower()
    if prov not in SUPPORTED_PROVIDERS:
        raise ValueError(f"Unsupported provider '{prov}'. Choose one of: {', '.join(SUPPORTED_PROVIDERS)}")
    resolved_model = (model or e.get("OBS_MODEL") or DEFAULT_MODELS_BY_PROVIDER[prov]).strip()
    resolved_base = (base_url or e.get("OBS_API_BASE_URL") or (DEFAULT_GEMINI_BASE if prov == "gemini" else DEFAULT_OPENAI_BASE)).strip()
    if prov == "gemini":
        api_key = (e.get("OBS_API_KEY") or e.get("GEMINI_API_KEY") or "").strip()
    elif prov == "openai":
        api_key = (e.get("OBS_API_KEY") or e.get("OPENAI_API_KEY") or "").strip()
    else:
        api_key = (e.get("OBS_API_KEY") or e.get("OPENAI_API_KEY") or "").strip()
    return {
        "provider": prov,
        "model": resolved_model,
        "base_url": resolved_base,
        "api_key": api_key,
    }


def est_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4))


def build_request(
    provider: str,
    model: str,
    mode: str,
    packet: dict,
    max_output_tokens: int,
    base_url: str,
    api_key: str,
) -> tuple[str, dict[str, str], dict]:
    system_prompt = WEEKLY_SYSTEM_PROMPT if mode == "weekly" else MANUAL_SYSTEM_PROMPT
    user_payload = json.dumps(packet, separators=(",", ":"), ensure_ascii=False)

    if provider == "gemini":
        url = f"{base_url.rstrip('/')}/models/{model}:generateContent?key={api_key}"
        headers = {"Content-Type": "application/json"}
        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_payload}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": max_output_tokens,
                "temperature": 0.2,
            },
        }
        return url, headers, body

    # OpenAI or public OpenAI-compatible gateway (also compatible with local Ollama /v1)
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    body = {
        "model": model,
        "response_format": {"type": "json_object"},
        "max_tokens": max_output_tokens,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_payload},
        ],
    }
    return url, headers, body


def _strip_json_fences(raw_text: str) -> str:
    txt = raw_text.strip()
    if txt.startswith("```"):
        lines = txt.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return txt


def parse_response(provider: str, raw_response: dict, prompt_fallback_text: str) -> dict:
    if provider == "gemini":
        parts = (
            raw_response.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])
        )
        raw_text = str(parts[0].get("text") or "{}")
        meta = raw_response.get("usageMetadata") or {}
        prompt_tok = int(meta.get("promptTokenCount") or est_tokens(prompt_fallback_text))
        comp_tok = int(meta.get("candidatesTokenCount") or est_tokens(raw_text))
        total_tok = int(meta.get("totalTokenCount") or (prompt_tok + comp_tok))
    else:
        raw_text = str(
            raw_response.get("choices", [{}])[0]
            .get("message", {})
            .get("content")
            or "{}"
        )
        meta = raw_response.get("usage") or {}
        prompt_tok = int(meta.get("prompt_tokens") or est_tokens(prompt_fallback_text))
        comp_tok = int(meta.get("completion_tokens") or est_tokens(raw_text))
        total_tok = int(meta.get("total_tokens") or (prompt_tok + comp_tok))

    parsed_json = json.loads(_strip_json_fences(raw_text))
    return {
        "result": parsed_json,
        "usage": {
            "prompt_tokens": prompt_tok,
            "completion_tokens": comp_tok,
            "total_tokens": total_tok,
        },
    }


def call_http(url: str, headers: dict[str, str], body: dict, timeout: int = 30) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Direct stdlib REST synthesis client for Observations v4.")
    parser.add_argument("--mode", choices=["weekly", "manual"], required=True)
    parser.add_argument("--packet-json", required=True)
    parser.add_argument("--max-output-tokens", type=int, default=600)
    parser.add_argument("--provider", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--mock-response-json")
    args = parser.parse_args()

    packet = json.loads(Path(args.packet_json).expanduser().read_text(encoding="utf-8"))
    try:
        pcfg = resolve_provider_config(
            provider=args.provider,
            model=args.model,
            base_url=args.base_url,
        )
    except ValueError as exc:
        print(json.dumps({"error": "invalid_provider", "detail": str(exc)}), file=sys.stderr)
        return 2
    provider = pcfg["provider"]
    model = pcfg["model"]
    base_url = pcfg["base_url"]
    api_key = pcfg["api_key"]

    url, headers, body = build_request(
        provider=provider,
        model=model,
        mode=args.mode,
        packet=packet,
        max_output_tokens=args.max_output_tokens,
        base_url=base_url,
        api_key=api_key,
    )
    fallback_prompt = json.dumps(body)

    if args.mock_response_json:
        raw_resp = json.loads(Path(args.mock_response_json).expanduser().read_text(encoding="utf-8"))
    else:
        if not api_key and provider in {"gemini", "openai"}:
            print(json.dumps({"error": "missing_api_key", "provider": provider}), file=sys.stderr)
            return 2
        try:
            raw_resp = call_http(url, headers, body)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            print(json.dumps({"error": "llm_request_failed", "detail": str(exc)}), file=sys.stderr)
            return 3

    out = parse_response(provider, raw_resp, fallback_prompt)
    out["provider"] = provider
    out["model"] = model
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

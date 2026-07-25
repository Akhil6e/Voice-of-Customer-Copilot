import json
import os
import re

import anthropic

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5")

_client: anthropic.Anthropic | None = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def _extract_json(text: str) -> str:
    """Strip markdown code fences and surrounding prose so we can attempt json.loads."""
    text = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence_match:
        return fence_match.group(1)
    brace_start = text.find("{")
    brace_end = text.rfind("}")
    if brace_start != -1 and brace_end != -1 and brace_end > brace_start:
        return text[brace_start : brace_end + 1]
    return text


def call_claude(system_prompt: str, user_prompt: str, max_tokens: int = 8000) -> str:
    client = get_client()
    response = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    text_parts = [block.text for block in response.content if block.type == "text"]
    return "".join(text_parts)


def call_claude_json(
    system_prompt: str,
    user_prompt: str,
    retry_suffix: str = "",
    max_tokens: int = 8000,
) -> tuple[dict | None, str]:
    """Call Claude expecting a JSON object back. Retries once with a stricter prompt
    if the first response cannot be parsed. Returns (parsed_dict_or_None, last_raw_text)."""
    raw = call_claude(system_prompt, user_prompt, max_tokens=max_tokens)
    try:
        return json.loads(_extract_json(raw)), raw
    except (json.JSONDecodeError, ValueError):
        pass

    stricter_system = system_prompt + retry_suffix
    raw2 = call_claude(stricter_system, user_prompt, max_tokens=max_tokens)
    try:
        return json.loads(_extract_json(raw2)), raw2
    except (json.JSONDecodeError, ValueError):
        return None, raw2

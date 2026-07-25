import json

from . import prompts
from .ai_client import call_claude_json

CHUNK_CHAR_THRESHOLD = 12000
CHUNK_ITEM_THRESHOLD = 60
MAX_THEMES = 15

VALID_SEVERITIES = {"Low", "Medium", "High", "Critical"}
VALID_ACTIONS = {"Investigate Further", "Quick Fix", "Roadmap Item", "Won't Fix"}


def split_feedback_items(content: str) -> list[str]:
    """Heuristic: feedback items are separated by blank lines (or single newlines
    if no blank lines are present)."""
    blocks = [b.strip() for b in content.split("\n\n") if b.strip()]
    if len(blocks) <= 1:
        blocks = [line.strip() for line in content.split("\n") if line.strip()]
    return blocks


def count_feedback_items(batches: list[dict]) -> int:
    return sum(len(split_feedback_items(b["content"])) for b in batches)


def _enforce_guardrails(output: dict) -> dict:
    """Belt-and-suspenders enforcement of guardrails the model might miss."""
    for theme in output.get("themes", []):
        if theme.get("severity") == "Critical" and theme.get("recommended_action") == "Won't Fix":
            theme["recommended_action"] = "Investigate Further"
            theme["justification"] = (theme.get("justification") or "") + " (auto-corrected: Critical issues cannot be Won't Fix)"
        if theme.get("severity") not in VALID_SEVERITIES:
            theme["severity"] = "Medium"
        if theme.get("recommended_action") not in VALID_ACTIONS:
            theme["recommended_action"] = "Investigate Further"
    return output


def _chunk_batches(batches: list[dict]) -> list[list[dict]]:
    """Group batches into chunks that fit under the char/item thresholds."""
    total_chars = sum(len(b["content"]) for b in batches)
    total_items = count_feedback_items(batches)
    if total_chars <= CHUNK_CHAR_THRESHOLD and total_items <= CHUNK_ITEM_THRESHOLD:
        return [batches]

    chunks: list[list[dict]] = []
    current: list[dict] = []
    current_chars = 0
    current_items = 0
    for b in batches:
        b_chars = len(b["content"])
        b_items = len(split_feedback_items(b["content"]))
        if current and (current_chars + b_chars > CHUNK_CHAR_THRESHOLD or current_items + b_items > CHUNK_ITEM_THRESHOLD):
            chunks.append(current)
            current, current_chars, current_items = [], 0, 0
        current.append(b)
        current_chars += b_chars
        current_items += b_items
    if current:
        chunks.append(current)
    return chunks


def _cap_themes_if_needed(output: dict) -> tuple[dict, bool]:
    """If more than MAX_THEMES themes, ask the model to merge down. Returns (output, malformed)."""
    if len(output.get("themes", [])) <= MAX_THEMES:
        return output, False
    merge_input = json.dumps(output)
    merged, raw = call_claude_json(
        prompts.CAP_THEMES_SYSTEM_PROMPT,
        merge_input,
        retry_suffix=prompts.STRICT_RETRY_SUFFIX,
    )
    if merged is None:
        # Fall back: truncate deterministically rather than losing everything.
        output["themes"] = output["themes"][:MAX_THEMES]
        return output, False
    return merged, False


def analyze_batches(batches: list[dict]) -> dict:
    """Run the full analysis pipeline: chunk if needed, analyze each chunk,
    merge chunk results, cap theme count, enforce guardrails.
    Returns a dict with keys: output (parsed dict or None), raw_text, is_malformed.
    """
    chunks = _chunk_batches(batches)

    if len(chunks) == 1:
        user_prompt = prompts.build_user_prompt(chunks[0])
        parsed, raw = call_claude_json(
            prompts.SYSTEM_PROMPT, user_prompt, retry_suffix=prompts.STRICT_RETRY_SUFFIX
        )
        if parsed is None:
            return {"output": None, "raw_text": raw, "is_malformed": True}
        parsed, _ = _cap_themes_if_needed(parsed)
        parsed = _enforce_guardrails(parsed)
        return {"output": parsed, "raw_text": raw, "is_malformed": False}

    # Multi-chunk path: analyze each chunk, then merge.
    chunk_results = []
    last_raw = ""
    for chunk in chunks:
        user_prompt = prompts.build_user_prompt(chunk)
        parsed, raw = call_claude_json(
            prompts.SYSTEM_PROMPT, user_prompt, retry_suffix=prompts.STRICT_RETRY_SUFFIX
        )
        last_raw = raw
        if parsed is not None:
            chunk_results.append(parsed)

    if not chunk_results:
        return {"output": None, "raw_text": last_raw, "is_malformed": True}

    if len(chunk_results) == 1:
        merged = chunk_results[0]
    else:
        merge_input = json.dumps({"chunks": chunk_results})
        merged, raw = call_claude_json(
            prompts.MERGE_SYSTEM_PROMPT, merge_input, retry_suffix=prompts.STRICT_RETRY_SUFFIX
        )
        last_raw = raw
        if merged is None:
            # Fall back to naive concatenation if the merge pass fails.
            merged = {"themes": [], "churn_signals": []}
            for cr in chunk_results:
                merged["themes"].extend(cr.get("themes", []))
                merged["churn_signals"].extend(cr.get("churn_signals", []))

    merged, _ = _cap_themes_if_needed(merged)
    merged = _enforce_guardrails(merged)
    return {"output": merged, "raw_text": last_raw, "is_malformed": False}

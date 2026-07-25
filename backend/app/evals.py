import re

from .analysis import split_feedback_items

NO_QUOTE_MARKER = "no direct quote available"

GENERIC_PHRASES = [
    "users are unhappy",
    "users are frustrated",
    "customers are upset",
    "customers are unhappy",
    "people don't like it",
    "users dislike this",
    "users are not happy",
    "bad experience",
    "users have issues",
    "customers have complaints",
    "users are annoyed",
    "poor experience overall",
]


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def grounding_check(output: dict, batches: list[dict]) -> dict:
    haystack = _normalize(" \n ".join(b["content"] for b in batches))

    quotes: list[tuple[str, str]] = []  # (quote_text, context)
    for theme in output.get("themes", []):
        for q in theme.get("quotes", []):
            text = q.get("text", "")
            if _normalize(text) == NO_QUOTE_MARKER:
                continue
            quotes.append((text, f"theme:{theme.get('name')}"))
    for signal in output.get("churn_signals", []):
        text = signal.get("quote", "")
        if _normalize(text) == NO_QUOTE_MARKER:
            continue
        quotes.append((text, "churn_signal"))

    total = len(quotes)
    not_found: list[dict] = []
    verified = 0
    for text, context in quotes:
        norm = _normalize(text)
        if norm and norm in haystack:
            verified += 1
        else:
            not_found.append({"quote": text, "context": context})

    score = round((verified / total) * 100, 1) if total else 100.0
    if score >= 90:
        indicator = "green"
    elif score >= 70:
        indicator = "yellow"
    else:
        indicator = "red"

    return {
        "total_quotes": total,
        "verified": verified,
        "not_found": not_found,
        "hallucinated_count": len(not_found),
        "score_pct": score,
        "indicator": indicator,
    }


def theme_overlap_check(output: dict) -> dict:
    themes = output.get("themes", [])
    quote_sets = []
    for theme in themes:
        quotes = {
            _normalize(q.get("text", ""))
            for q in theme.get("quotes", [])
            if _normalize(q.get("text", "")) != NO_QUOTE_MARKER and q.get("text")
        }
        quote_sets.append(quotes)

    duplicate_pairs = []
    for i in range(len(themes)):
        for j in range(i + 1, len(themes)):
            a, b = quote_sets[i], quote_sets[j]
            if not a or not b:
                continue
            overlap = len(a & b) / min(len(a), len(b))
            if overlap > 0.6:
                duplicate_pairs.append(
                    {
                        "theme_a": themes[i].get("name"),
                        "theme_b": themes[j].get("name"),
                        "overlap_pct": round(overlap * 100, 1),
                    }
                )

    if not duplicate_pairs:
        indicator = "green"
    elif any(p["overlap_pct"] >= 80 for p in duplicate_pairs):
        indicator = "red"
    else:
        indicator = "yellow"

    return {
        "duplicate_pairs": duplicate_pairs,
        "duplicate_count": len(duplicate_pairs),
        "indicator": indicator,
    }


def vague_vs_specific_check(output: dict) -> dict:
    themes = output.get("themes", [])
    vague: list[dict] = []
    specific_count = 0

    for theme in themes:
        desc = theme.get("description", "") or ""
        word_count = len(desc.split())
        norm_desc = _normalize(desc)
        is_generic_phrase = any(
            phrase in norm_desc and word_count <= 12 for phrase in GENERIC_PHRASES
        )
        if word_count < 10 or is_generic_phrase:
            vague.append({"theme": theme.get("name"), "description": desc, "word_count": word_count})
        else:
            specific_count += 1

    total = len(themes)
    vague_ratio = (len(vague) / total) if total else 0
    if vague_ratio < 0.2:
        indicator = "green"
    elif vague_ratio < 0.5:
        indicator = "yellow"
    else:
        indicator = "red"

    return {
        "total_themes": total,
        "vague_count": len(vague),
        "specific_count": specific_count,
        "vague_themes": vague,
        "indicator": indicator,
    }


def coverage_check(output: dict, batches: list[dict]) -> dict:
    all_items = []
    for b in batches:
        all_items.extend(split_feedback_items(b["content"]))

    cited_quotes = []
    for theme in output.get("themes", []):
        for q in theme.get("quotes", []):
            text = q.get("text", "")
            if _normalize(text) != NO_QUOTE_MARKER and text:
                cited_quotes.append(_normalize(text))
    for signal in output.get("churn_signals", []):
        text = signal.get("quote", "")
        if _normalize(text) != NO_QUOTE_MARKER and text:
            cited_quotes.append(_normalize(text))

    total_items = len(all_items)
    covered = 0
    for item in all_items:
        norm_item = _normalize(item)
        if not norm_item:
            continue
        if any(cq in norm_item or norm_item in cq for cq in cited_quotes if cq):
            covered += 1

    coverage_pct = round((covered / total_items) * 100, 1) if total_items else 0.0
    if coverage_pct >= 70:
        indicator = "green"
    elif coverage_pct >= 50:
        indicator = "yellow"
    else:
        indicator = "red"

    return {
        "total_items": total_items,
        "covered_items": covered,
        "coverage_pct": coverage_pct,
        "indicator": indicator,
        "flagged": coverage_pct < 50,
    }


def run_all_evals(output: dict, batches: list[dict]) -> dict:
    return {
        "grounding": grounding_check(output, batches),
        "theme_overlap": theme_overlap_check(output),
        "vague_specific": vague_vs_specific_check(output),
        "coverage": coverage_check(output, batches),
    }

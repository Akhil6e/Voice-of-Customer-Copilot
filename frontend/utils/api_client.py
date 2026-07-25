import os

import requests

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")

# Consistent status/severity palette (red-amber-green extended), single hue per level.
SEVERITY_COLORS = {
    "Low": "#2E7D32",
    "Medium": "#F9A825",
    "High": "#EF6C00",
    "Critical": "#C62828",
}

INDICATOR_EMOJI = {"green": "🟢", "yellow": "🟡", "red": "🔴"}


class ApiError(Exception):
    pass


def _handle(resp: requests.Response):
    if not resp.ok:
        try:
            detail = resp.json().get("detail", resp.text)
        except Exception:
            detail = resp.text
        raise ApiError(f"{resp.status_code}: {detail}")
    return resp.json()


def list_batches():
    return _handle(requests.get(f"{API_BASE_URL}/api/batches", timeout=30))


def create_batch(source_type: str, content: str):
    return _handle(
        requests.post(
            f"{API_BASE_URL}/api/batches",
            json={"source_type": source_type, "content": content},
            timeout=30,
        )
    )


def delete_batch(batch_id: int):
    return _handle(requests.delete(f"{API_BASE_URL}/api/batches/{batch_id}", timeout=30))


def clear_batches():
    return _handle(requests.delete(f"{API_BASE_URL}/api/batches", timeout=30))


def run_analyze():
    return _handle(requests.post(f"{API_BASE_URL}/api/analyze", timeout=300))


def list_analyses():
    return _handle(requests.get(f"{API_BASE_URL}/api/analyses", timeout=30))


def get_analysis(analysis_id: int):
    return _handle(requests.get(f"{API_BASE_URL}/api/analyses/{analysis_id}", timeout=30))


def get_evals(analysis_id: int):
    return _handle(requests.get(f"{API_BASE_URL}/api/evals/{analysis_id}", timeout=30))


def health() -> bool:
    try:
        r = requests.get(f"{API_BASE_URL}/api/health", timeout=3)
        return r.ok
    except requests.RequestException:
        return False

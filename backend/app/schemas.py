from datetime import datetime
from typing import Any

from pydantic import BaseModel

SOURCE_TYPES = ["App Store Review", "Support Ticket", "Sales Call", "User Interview", "Other"]


class BatchCreate(BaseModel):
    source_type: str
    content: str


class BatchOut(BaseModel):
    id: int
    source_type: str
    content: str
    char_count: int
    created_at: datetime

    class Config:
        from_attributes = True


class AnalysisSummary(BaseModel):
    id: int
    created_at: datetime
    theme_count: int
    is_malformed: bool

    class Config:
        from_attributes = True


class AnalysisOut(BaseModel):
    id: int
    created_at: datetime
    theme_count: int
    is_malformed: bool
    output: dict[str, Any] | None
    raw_text: str | None
    warnings: list[str] = []

    class Config:
        from_attributes = True


class EvalResult(BaseModel):
    analysis_id: int
    grounding: dict[str, Any]
    theme_overlap: dict[str, Any]
    vague_specific: dict[str, Any]
    coverage: dict[str, Any]

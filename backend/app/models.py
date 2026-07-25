from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Batch(Base):
    __tablename__ = "batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    batches_snapshot: Mapped[str] = mapped_column(Text, nullable=False)  # JSON list of batches used
    output_json: Mapped[str] = mapped_column(Text, nullable=True)  # parsed AI output as JSON text
    raw_text: Mapped[str] = mapped_column(Text, nullable=True)  # raw response if malformed
    is_malformed: Mapped[bool] = mapped_column(Boolean, default=False)
    theme_count: Mapped[int] = mapped_column(Integer, default=0)

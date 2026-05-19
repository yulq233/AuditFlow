from __future__ import annotations

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class Analysis(Base):
    __tablename__ = "analysis"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    rule_results_json: Mapped[str | None] = mapped_column(Text)
    ai_risk_json: Mapped[str | None] = mapped_column(Text)
    workpaper_path: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)

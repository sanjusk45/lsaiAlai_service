"""User reports and automated upload scan logs."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.database import Base
from ..utils.ids import new_id
from ..utils.time import utcnow


# --------------------------------------------------------------------------
# Moderation
# --------------------------------------------------------------------------
class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (Index("ix_reports_status_created", "status", "created_at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("rp_"))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reporter_name: Mapped[str] = mapped_column(String(120), default="")
    track_id: Mapped[str] = mapped_column(String(80), index=True)
    track_title: Mapped[str] = mapped_column(String(300), default="")
    type: Mapped[str] = mapped_column(String(60))  # Broken audio | Wrong lyrics | ...
    message: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | resolved | dismissed
    resolved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ScanLog(Base):
    __tablename__ = "scan_logs"
    __table_args__ = (Index("ix_scan_logs_result_created", "result", "created_at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("sc_"))
    track_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    track_title: Mapped[str] = mapped_column(String(300), default="")
    scan_type: Mapped[str] = mapped_column(String(60))  # File integrity | Copyright fingerprint
    result: Mapped[str] = mapped_column(String(20))  # passed | flagged | failed
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

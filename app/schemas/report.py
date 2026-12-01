"""User reports and scan logs."""

from datetime import datetime

from pydantic import BaseModel, Field

from .common import ORM, ReportStatus


# ---------------- Reports ----------------
class ReportIn(BaseModel):
    track_id: str
    track_title: str = ""
    type: str = Field(min_length=1, max_length=60)
    message: str = Field(default="", max_length=2000)


class ReportOut(ORM):
    id: str
    track_id: str
    track_title: str
    reporter_name: str
    type: str
    message: str
    status: str
    created_at: datetime


class ReportStatusIn(BaseModel):
    status: ReportStatus


class ScanLogOut(ORM):
    id: str
    track_id: str | None
    track_title: str
    scan_type: str
    result: str
    detail: str
    created_at: datetime

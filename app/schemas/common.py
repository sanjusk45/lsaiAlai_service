"""Shared types and small response bodies."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


Role = Literal["user", "moderator", "admin"]


ReportStatus = Literal["open", "resolved", "dismissed"]


AudioQuality = Literal["low", "normal", "high"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MessageOut(BaseModel):
    message: str


# ---------------- Library ----------------
class ToggleOut(BaseModel):
    track_id: str = ""
    active: bool

"""Song menu → "Report a Problem"."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..dependencies import get_current_user, get_db
from ..models import Report, Track, User
from ..schemas import ReportIn, ReportOut
from ..services.common import log_activity

router = APIRouter(prefix="/api/reports", tags=["Reports"])

REPORT_TYPES = ["Broken audio", "Wrong lyrics", "Wrong metadata", "Copyright issue", "Other"]


@router.get("/types", response_model=list[str])
async def report_types():
    return REPORT_TYPES


@router.post("", response_model=ReportOut, status_code=201)
async def submit_report(body: ReportIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    title = body.track_title
    if not title:
        track = await db.get(Track, body.track_id)
        title = track.title if track else body.track_id
    report = Report(
        user_id=user.id,
        reporter_name=user.name,
        track_id=body.track_id,
        track_title=title,
        type=body.type,
        message=body.message,
    )
    db.add(report)
    await log_activity(db, user.id, f'Reported "{title}" ({body.type})')
    await db.commit()
    return report


@router.get("/mine", response_model=list[ReportOut])
async def my_reports(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return (await db.execute(select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc()))).scalars().all()

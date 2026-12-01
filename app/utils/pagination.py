"""Paging and sorting shared by every list endpoint.

Lists stay plain JSON arrays (so existing clients keep working); the total
number of matching rows is returned in the ``X-Total-Count`` header.
"""

from dataclasses import dataclass
from typing import Any

from fastapi import Query, Response
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..exceptions import BadRequestError


@dataclass
class PageParams:
    page: int
    limit: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.limit


def page_params(
    page: int = Query(1, ge=1, description="Page number, starting at 1"),
    limit: int = Query(50, ge=1, le=200, description="Items per page"),
) -> PageParams:
    return PageParams(page=page, limit=limit)


def apply_sort(stmt: Select, sort: str | None, allowed: dict[str, Any], default: str) -> Select:
    """``sort`` is a key of ``allowed``; prefix with ``-`` for descending
    (e.g. ``-created_at``). Unknown keys are rejected with 400."""
    key = (sort or default).strip()
    desc = key.startswith("-")
    name = key.lstrip("-")
    if name not in allowed:
        raise BadRequestError(f"Unknown sort '{name}'. Use one of: {', '.join(sorted(allowed))} (prefix - for descending)")
    column = allowed[name]
    return stmt.order_by(column.desc() if desc else column.asc())


async def paginate(db: AsyncSession, stmt: Select, params: PageParams, response: Response | None = None) -> list:
    """Run ``stmt`` for one page and put the total count in ``X-Total-Count``."""
    if response is not None:
        total = await db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
        response.headers["X-Total-Count"] = str(total)
    return list((await db.execute(stmt.offset(params.offset).limit(params.limit))).scalars().all())


def paginate_list(items: list, params: PageParams, response: Response | None = None) -> list:
    """Same as :func:`paginate` for lists already in memory."""
    if response is not None:
        response.headers["X-Total-Count"] = str(len(items))
    return items[params.offset : params.offset + params.limit]

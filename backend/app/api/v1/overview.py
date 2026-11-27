from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import AuthDep, DbDep
from app.schemas.overview import OverviewOut
from app.services.overview import build_overview

router = APIRouter(prefix="/overview", tags=["overview"])


@router.get("")
def get_overview(
    auth: AuthDep,
    db: DbDep,
    repositories: Annotated[int, Query(ge=1, le=50)] = 12,
    history: Annotated[int, Query(ge=2, le=50)] = 10,
) -> OverviewOut:
    """Totals, per-repository risk trends and current exposure for the signed-in user."""
    return build_overview(db, user_id=auth.user.id, repository_limit=repositories, history=history)

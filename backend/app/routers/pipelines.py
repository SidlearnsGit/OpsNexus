"""Optional read-only GitHub Actions workflow visibility routes."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from app.deps import get_current_user
from app.schemas import UserResponse

router = APIRouter(prefix="/api/v1/pipelines", tags=["pipelines"])


@router.get("/runs")
def list_pipeline_runs(
    request: Request,
    _: Annotated[UserResponse, Depends(get_current_user)],
    branch: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1, le=50),
    per_page: int = Query(default=15, ge=1, le=50),
) -> dict[str, Any]:
    return request.app.state.github.list_workflow_runs(
        page=page,
        per_page=per_page,
        branch=branch,
    )

"""Centralized authorization and release/rollback transition policies."""

from __future__ import annotations

from fastapi import HTTPException, status

ALLOWED_RELEASE_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"rolling_out", "deployed", "failed"},
    "rolling_out": {"deployed", "failed", "rolled_back"},
    "deployed": {"rolled_back", "failed"},
    "failed": {"pending", "rolling_out"},
    "rolled_back": {"rolling_out", "deployed"},
}

VALID_ROLLBACK_TARGET_STATUSES: set[str] = {"deployed", "rolled_back"}


def enforce_production_confirmation(
    *,
    environment: str,
    target_status: str,
    confirmed: bool,
    actor_role: str,
) -> None:
    """Require explicit confirmation and admin/operator role for production changes."""
    if actor_role not in {"admin", "operator"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operator or admin role required for release transitions.",
        )
    if environment == "production" and target_status in {"deployed", "rolled_back"}:
        if not confirmed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Explicit confirmation (confirmed=true) required for production changes.",
            )


def validate_release_transition(current_status: str, next_status: str) -> None:
    """Reject illegal state-machine transitions for releases."""
    if current_status == next_status:
        return
    allowed = ALLOWED_RELEASE_TRANSITIONS.get(current_status, set())
    if next_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid release transition: {current_status} -> {next_status}.",
        )


def validate_rollback_target(
    *,
    target_status: str,
    target_environment: str,
    app_environment: str,
) -> None:
    """Reject rollbacks targeting failed/pending/rolling_out or cross-environment releases."""
    if target_status not in VALID_ROLLBACK_TARGET_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cannot roll back to a release with status '{target_status}'. "
                "Target must be 'deployed' or 'rolled_back'."
            ),
        )
    if target_environment != app_environment:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Target release environment '{target_environment}' does not match "
                f"application environment '{app_environment}'."
            ),
        )


def enforce_separation_of_duties(
    *,
    requested_by: int | None,
    approver_id: int,
    required: bool,
) -> None:
    """Prevent self-approval of rollback requests when separation of duties is enabled."""
    if required and requested_by is not None and requested_by == approver_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Separation of duties violation: requester cannot approve their own rollback "
                "request."
            ),
        )

"""Pydantic schemas with strict input validation."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

DNS_LABEL_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
APP_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,63}$")
IMAGE_REF_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._/:@-]{1,254}$")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
COMMIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")

Role = Literal["admin", "operator", "viewer"]
Environment = Literal["development", "staging", "production"]
DeploymentStatus = Literal["healthy", "degraded", "deploying", "failed", "unknown"]
HealthStatus = Literal["healthy", "degraded", "down", "unknown"]
ReleaseStatus = Literal["pending", "rolling_out", "deployed", "failed", "rolled_back"]
RollbackStatus = Literal["pending_approval", "approved", "rejected", "executed"]
ExecutionStatus = Literal[
    "not_started", "unconfigured", "dispatched", "succeeded", "failed"
]
IncidentSeverity = Literal["critical", "high", "medium", "low"]
IncidentStatus = Literal["open", "investigating", "mitigated", "resolved"]
AuditResult = Literal["success", "failure", "denied"]


def validate_dns_label(value: str, field_name: str = "value") -> str:
    cleaned = value.strip()
    if not DNS_LABEL_RE.match(cleaned):
        raise ValueError(f"{field_name} must be a valid lowercase DNS-1123 label")
    return cleaned


def _validate_http_url(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        return ""
    if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
        raise ValueError("URL must start with http:// or https://")
    return cleaned


# --- Auth & Users ---

class SetupRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return v.strip().lower()


class CreateUserRequest(SetupRequest):
    role: Role = "viewer"


class UpdateUserRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: Role | None = None
    is_active: bool | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool
    created_at: str


class AuthStatusResponse(BaseModel):
    setup_required: bool
    authenticated: bool
    user: UserResponse | None = None
    csrf_token: str | None = None


class LoginResponse(BaseModel):
    user: UserResponse
    expires_at: str
    csrf_token: str


# --- Applications ---

class ApplicationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=64)
    description: str = Field(default="", max_length=500)
    environment: Environment = "development"
    namespace: str = Field(default="default", min_length=1, max_length=63)
    current_version: str = Field(..., min_length=1, max_length=64)
    image_ref: str = Field(..., min_length=2, max_length=255)
    repo_url: str = Field(default="", max_length=300)
    health_url: str = Field(default="", max_length=300)
    deployment_status: DeploymentStatus = "unknown"
    health_status: HealthStatus = "unknown"
    owner_team: str = Field(default="platform", min_length=1, max_length=64)

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not APP_NAME_RE.match(cleaned):
            raise ValueError("name may contain letters, numbers, '.', '_', '-' only")
        return cleaned

    @field_validator("namespace")
    @classmethod
    def check_ns(cls, v: str) -> str:
        return validate_dns_label(v, "namespace")

    @field_validator("image_ref")
    @classmethod
    def check_image(cls, v: str) -> str:
        cleaned = v.strip()
        if not IMAGE_REF_RE.match(cleaned):
            raise ValueError("Invalid container image reference")
        return cleaned

    @field_validator("repo_url", "health_url")
    @classmethod
    def check_urls(cls, v: str) -> str:
        return _validate_http_url(v)


class ApplicationUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=500)
    environment: Environment | None = None
    namespace: str | None = Field(default=None, min_length=1, max_length=63)
    current_version: str | None = Field(default=None, min_length=1, max_length=64)
    image_ref: str | None = Field(default=None, min_length=2, max_length=255)
    repo_url: str | None = Field(default=None, max_length=300)
    health_url: str | None = Field(default=None, max_length=300)
    deployment_status: DeploymentStatus | None = None
    health_status: HealthStatus | None = None
    owner_team: str | None = Field(default=None, min_length=1, max_length=64)
    change_note: str | None = Field(default=None, max_length=500)
    confirmed: bool = False

    @field_validator("namespace")
    @classmethod
    def check_ns(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return validate_dns_label(v, "namespace")

    @field_validator("image_ref")
    @classmethod
    def check_image(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not IMAGE_REF_RE.match(cleaned):
            raise ValueError("Invalid container image reference")
        return cleaned

    @field_validator("repo_url", "health_url")
    @classmethod
    def check_urls(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validate_http_url(v)


class ApplicationResponse(BaseModel):
    id: int
    name: str
    description: str
    environment: Environment
    namespace: str
    current_version: str
    image_ref: str
    repo_url: str
    health_url: str
    deployment_status: DeploymentStatus
    health_status: HealthStatus
    owner_team: str
    created_at: str
    updated_at: str


# --- Releases & Rollbacks ---

class ReleaseCreate(BaseModel):
    application_id: int = Field(..., ge=1)
    version: str = Field(..., min_length=1, max_length=64)
    image_ref: str = Field(..., min_length=2, max_length=255)
    image_digest: str = Field(default="", max_length=80)
    deployment_revision: str = Field(default="", max_length=64)
    environment: Environment
    commit_sha: str = Field(default="", max_length=40)
    status: ReleaseStatus = "pending"
    notes: str = Field(default="", max_length=1000)
    confirmed: bool = Field(
        default=False,
        description="Explicit human confirmation required for production deployed/rolled_back.",
    )

    @field_validator("image_ref")
    @classmethod
    def check_image(cls, v: str) -> str:
        cleaned = v.strip()
        if not IMAGE_REF_RE.match(cleaned):
            raise ValueError("Invalid container image reference")
        return cleaned

    @field_validator("image_digest")
    @classmethod
    def check_digest(cls, v: str) -> str:
        cleaned = v.strip()
        if cleaned and not DIGEST_RE.match(cleaned):
            raise ValueError("image_digest must be a sha256:<64 hex chars> digest")
        return cleaned

    @field_validator("commit_sha")
    @classmethod
    def check_sha(cls, v: str) -> str:
        cleaned = v.strip()
        if cleaned and not COMMIT_SHA_RE.match(cleaned):
            raise ValueError("commit_sha must be 7-40 hex characters")
        return cleaned


class ReleaseStatusUpdate(BaseModel):
    status: ReleaseStatus
    notes: str | None = Field(default=None, max_length=1000)
    deployment_revision: str | None = Field(default=None, max_length=64)
    confirmed: bool = Field(
        default=False,
        description="Explicit human confirmation required for production changes.",
    )


class ReleaseResponse(BaseModel):
    id: int
    application_id: int
    application_name: str
    version: str
    image_ref: str
    image_digest: str = ""
    deployment_revision: str = ""
    environment: Environment
    commit_sha: str
    status: ReleaseStatus
    notes: str
    created_by: int | None
    created_by_name: str | None
    approved_by: int | None = None
    approved_by_name: str | None = None
    created_at: str


class RollbackRequestCreate(BaseModel):
    application_id: int = Field(..., ge=1)
    target_release_id: int = Field(..., ge=1)
    reason: str = Field(..., min_length=5, max_length=500)


class RollbackDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    decision_note: str = Field(..., min_length=3, max_length=500)
    confirmed: bool = Field(
        ...,
        description="Explicit human approval confirmation flag.",
    )
    trigger_gitops: bool = Field(
        default=True,
        description="Attempt to dispatch controlled GitOps rollback workflow when configured.",
    )


class RollbackExecutionUpdate(BaseModel):
    execution_status: Literal["dispatched", "succeeded", "failed"]
    external_run_id: str = Field(default="", max_length=64)
    external_run_url: str = Field(default="", max_length=300)
    execution_error: str = Field(default="", max_length=1000)

    @field_validator("external_run_url")
    @classmethod
    def check_url(cls, v: str) -> str:
        return _validate_http_url(v)


class RollbackRequestResponse(BaseModel):
    id: int
    application_id: int
    application_name: str
    target_release_id: int
    target_version: str
    target_image_ref: str
    target_image_digest: str = ""
    reason: str
    status: RollbackStatus
    execution_status: str = "not_started"
    external_run_id: str = ""
    external_run_url: str = ""
    execution_error: str = ""
    executed_at: str | None = None
    requested_by: int | None
    requested_by_name: str | None
    approved_by: int | None
    approved_by_name: str | None
    decision_note: str
    created_at: str
    decided_at: str | None


# --- Incidents ---

class IncidentCreate(BaseModel):
    title: str = Field(..., min_length=4, max_length=200)
    severity: IncidentSeverity
    application_id: int | None = Field(default=None, ge=1)
    summary: str = Field(default="", max_length=2000)


class IncidentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=4, max_length=200)
    severity: IncidentSeverity | None = None
    status: IncidentStatus | None = None
    application_id: int | None = Field(default=None, ge=1)
    summary: str | None = Field(default=None, max_length=2000)
    resolution: str | None = Field(default=None, max_length=2000)


class IncidentNoteCreate(BaseModel):
    body: str = Field(..., min_length=2, max_length=2000)


class IncidentNoteResponse(BaseModel):
    id: int
    incident_id: int
    body: str
    author_id: int | None
    author_name: str | None
    created_at: str


class IncidentResponse(BaseModel):
    id: int
    title: str
    severity: IncidentSeverity
    status: IncidentStatus
    application_id: int | None
    application_name: str | None
    summary: str
    resolution: str
    created_by: int | None
    created_by_name: str | None
    created_at: str
    updated_at: str
    resolved_at: str | None
    notes: list[IncidentNoteResponse] = Field(default_factory=list)


# --- Audit Logs ---

class AuditLogResponse(BaseModel):
    id: int
    actor_id: int | None
    actor_email: str
    action: str
    resource_type: str
    resource_id: str
    result: AuditResult
    details: dict[str, object]
    request_id: str
    ip_address: str
    created_at: str


# --- Dashboard ---

class DashboardSummary(BaseModel):
    applications_total: int
    applications_healthy: int
    applications_degraded: int
    applications_failed: int
    open_incidents_total: int
    open_incidents_by_severity: dict[str, int]
    pending_rollbacks: int
    recent_incidents: list[IncidentResponse]
    recent_releases: list[ReleaseResponse]
    applications: list[ApplicationResponse]
    kubernetes_connected: bool
    kubernetes_state: str = "disconnected"
    kubernetes_mode: str

"""Read-only Kubernetes inspection routes."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.deps import get_current_user
from app.schemas import UserResponse
from app.services.k8s import KubernetesClientError, ReadOnlyKubernetesService

router = APIRouter(prefix="/api/v1/k8s", tags=["kubernetes"])


def get_k8s_service(request: Request) -> ReadOnlyKubernetesService:
    return request.app.state.k8s


@router.get("/status")
def k8s_status(
    _: Annotated[UserResponse, Depends(get_current_user)],
    k8s: Annotated[ReadOnlyKubernetesService, Depends(get_k8s_service)],
) -> dict[str, Any]:
    return k8s.get_status()


@router.get("/deployments")
def k8s_deployments(
    _: Annotated[UserResponse, Depends(get_current_user)],
    k8s: Annotated[ReadOnlyKubernetesService, Depends(get_k8s_service)],
    namespace: str | None = Query(default=None, max_length=63),
) -> dict[str, Any]:
    try:
        items = k8s.list_deployments(namespace=namespace)
        return {"connected": True, "items": items}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except KubernetesClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@router.get("/pods")
def k8s_pods(
    _: Annotated[UserResponse, Depends(get_current_user)],
    k8s: Annotated[ReadOnlyKubernetesService, Depends(get_k8s_service)],
    namespace: str | None = Query(default=None, max_length=63),
) -> dict[str, Any]:
    try:
        items = k8s.list_pods(namespace=namespace)
        return {"connected": True, "items": items}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except KubernetesClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@router.get("/services")
def k8s_services(
    _: Annotated[UserResponse, Depends(get_current_user)],
    k8s: Annotated[ReadOnlyKubernetesService, Depends(get_k8s_service)],
    namespace: str | None = Query(default=None, max_length=63),
) -> dict[str, Any]:
    try:
        items = k8s.list_services(namespace=namespace)
        return {"connected": True, "items": items}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except KubernetesClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@router.get("/pods/{pod_name}/logs")
def k8s_pod_logs(
    pod_name: str,
    _: Annotated[UserResponse, Depends(get_current_user)],
    k8s: Annotated[ReadOnlyKubernetesService, Depends(get_k8s_service)],
    namespace: str | None = Query(default=None, max_length=63),
    container: str | None = Query(default=None, max_length=63),
    tail_lines: int = Query(default=100, ge=1, le=1000),
) -> dict[str, Any]:
    try:
        return k8s.get_pod_logs(
            pod_name=pod_name,
            namespace=namespace,
            container=container,
            tail_lines=tail_lines,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except KubernetesClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@router.get("/metrics")
def k8s_pod_metrics(
    _: Annotated[UserResponse, Depends(get_current_user)],
    k8s: Annotated[ReadOnlyKubernetesService, Depends(get_k8s_service)],
    namespace: str | None = Query(default=None, max_length=63),
) -> dict[str, Any]:
    try:
        return k8s.get_pod_metrics(namespace=namespace)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

"""Read-only Kubernetes API integration (in-cluster ServiceAccount or kubeconfig).

Security properties:
- HTTP GET only; never mutates cluster state.
- Never invokes shell commands or subprocesses.
- Validates namespace, pod, and container names against DNS-1123 rules.
- Caps returned container log lines.
- Reports honest disconnected status when no cluster is configured or reachable.
"""

from __future__ import annotations

import base64
import os
import ssl
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import yaml

from app.config import Settings
from app.schemas import validate_dns_label

IN_CLUSTER_TOKEN_PATH = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
IN_CLUSTER_CA_PATH = Path("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt")


class KubernetesClientError(Exception):
    """Raised when a Kubernetes API request fails."""


@dataclass
class _K8sConnectionConfig:
    mode: str
    api_server: str
    headers: dict[str, str]
    verify: ssl.SSLContext | bool
    cert: tuple[str, str] | None = None
    temp_files: list[str] | None = None

    def cleanup(self) -> None:
        if not self.temp_files:
            return
        for path in self.temp_files:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass


def _write_temp_pem(data: bytes) -> str:
    fd, path = tempfile.mkstemp(prefix="opsnexus-k8s-", suffix=".pem")
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    os.chmod(path, 0o600)
    return path


def _load_in_cluster_config() -> _K8sConnectionConfig | None:
    host = os.getenv("KUBERNETES_SERVICE_HOST")
    port = os.getenv("KUBERNETES_SERVICE_PORT", "443")
    if not host or not IN_CLUSTER_TOKEN_PATH.is_file():
        return None
    token = IN_CLUSTER_TOKEN_PATH.read_text(encoding="utf-8").strip()
    if not token:
        return None
    verify: ssl.SSLContext | bool = True
    if IN_CLUSTER_CA_PATH.is_file():
        ctx = ssl.create_default_context(cafile=str(IN_CLUSTER_CA_PATH))
        verify = ctx
    return _K8sConnectionConfig(
        mode="in_cluster",
        api_server=f"https://{host}:{port}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        verify=verify,
    )


def _load_kubeconfig(kubeconfig_path: str) -> _K8sConnectionConfig | None:
    candidate = Path(kubeconfig_path) if kubeconfig_path else Path.home() / ".kube" / "config"
    if not candidate.is_file():
        return None

    raw = yaml.safe_load(candidate.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return None

    current_ctx = raw.get("current-context")
    contexts = {c.get("name"): c.get("context", {}) for c in raw.get("contexts", [])}
    ctx_data = contexts.get(current_ctx)
    if not ctx_data:
        return None

    clusters = {c.get("name"): c.get("cluster", {}) for c in raw.get("clusters", [])}
    users = {u.get("name"): u.get("user", {}) for u in raw.get("users", [])}
    cluster = clusters.get(ctx_data.get("cluster"), {})
    user = users.get(ctx_data.get("user"), {})

    api_server = str(cluster.get("server", "")).rstrip("/")
    if not api_server.startswith(("https://", "http://")):
        return None

    temp_files: list[str] = []
    verify: ssl.SSLContext | bool = True
    if cluster.get("insecure-skip-tls-verify") is True:
        verify = False
    elif cluster.get("certificate-authority-data"):
        ca_bytes = base64.b64decode(cluster["certificate-authority-data"])
        ca_path = _write_temp_pem(ca_bytes)
        temp_files.append(ca_path)
        verify = ssl.create_default_context(cafile=ca_path)
    elif cluster.get("certificate-authority"):
        ca_file = Path(cluster["certificate-authority"])
        if not ca_file.is_absolute():
            ca_file = candidate.parent / ca_file
        if ca_file.is_file():
            verify = ssl.create_default_context(cafile=str(ca_file))

    headers: dict[str, str] = {"Accept": "application/json"}
    if user.get("token"):
        headers["Authorization"] = f"Bearer {user['token']}"

    cert: tuple[str, str] | None = None
    if user.get("client-certificate-data") and user.get("client-key-data"):
        cert_path = _write_temp_pem(base64.b64decode(user["client-certificate-data"]))
        key_path = _write_temp_pem(base64.b64decode(user["client-key-data"]))
        temp_files.extend([cert_path, key_path])
        cert = (cert_path, key_path)
    elif user.get("client-certificate") and user.get("client-key"):
        cert_file = Path(user["client-certificate"])
        key_file = Path(user["client-key"])
        if not cert_file.is_absolute():
            cert_file = candidate.parent / cert_file
        if not key_file.is_absolute():
            key_file = candidate.parent / key_file
        if cert_file.is_file() and key_file.is_file():
            cert = (str(cert_file), str(key_file))

    return _K8sConnectionConfig(
        mode="kubeconfig",
        api_server=api_server,
        headers=headers,
        verify=verify,
        cert=cert,
        temp_files=temp_files,
    )


class ReadOnlyKubernetesService:
    """Strictly read-only facade over the Kubernetes HTTP API."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _resolve_config(self) -> tuple[_K8sConnectionConfig | None, str]:
        mode = self._settings.k8s_mode
        if mode == "disabled":
            return None, "Kubernetes integration is disabled via OPSNEXUS_K8S_MODE."
        if mode == "in_cluster":
            cfg = _load_in_cluster_config()
            if cfg is None:
                return None, "In-cluster ServiceAccount token not found."
            return cfg, ""
        if mode == "kubeconfig":
            cfg = _load_kubeconfig(self._settings.kubeconfig_path)
            if cfg is None:
                return None, "Configured kubeconfig file not found or invalid."
            return cfg, ""

        # auto mode: prefer in-cluster, fall back to kubeconfig
        cfg = _load_in_cluster_config()
        if cfg is not None:
            return cfg, ""
        cfg = _load_kubeconfig(self._settings.kubeconfig_path)
        if cfg is not None:
            return cfg, ""
        return None, "No Kubernetes cluster credentials found (in-cluster or kubeconfig)."

    def _get(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        expect_json: bool = True,
    ) -> Any:
        cfg, reason = self._resolve_config()
        if cfg is None:
            raise KubernetesClientError(reason)
        try:
            with httpx.Client(
                base_url=cfg.api_server,
                headers=cfg.headers,
                verify=cfg.verify,
                cert=cfg.cert,
                timeout=self._settings.k8s_timeout_seconds,
            ) as client:
                response = client.get(path, params=params)
                response.raise_for_status()
                return response.json() if expect_json else response.text
        except httpx.HTTPError as exc:
            raise KubernetesClientError(f"Kubernetes API request failed: {exc}") from exc
        finally:
            cfg.cleanup()

    def get_status(self) -> dict[str, Any]:
        cfg, reason = self._resolve_config()
        if cfg is None:
            return {
                "connected": False,
                "mode": self._settings.k8s_mode,
                "default_namespace": self._settings.k8s_namespace,
                "server_version": None,
                "message": reason,
            }
        mode = cfg.mode
        try:
            with httpx.Client(
                base_url=cfg.api_server,
                headers=cfg.headers,
                verify=cfg.verify,
                cert=cfg.cert,
                timeout=self._settings.k8s_timeout_seconds,
            ) as client:
                resp = client.get("/version")
                resp.raise_for_status()
                version_info = resp.json()
                return {
                    "connected": True,
                    "mode": mode,
                    "default_namespace": self._settings.k8s_namespace,
                    "server_version": version_info.get("gitVersion"),
                    "message": "Connected in read-only mode.",
                }
        except httpx.HTTPError as exc:
            return {
                "connected": False,
                "mode": mode,
                "default_namespace": self._settings.k8s_namespace,
                "server_version": None,
                "message": f"Cluster unreachable: {exc}",
            }
        finally:
            cfg.cleanup()

    def list_deployments(self, namespace: str | None = None) -> list[dict[str, Any]]:
        ns = validate_dns_label(namespace or self._settings.k8s_namespace, "namespace")
        payload = self._get(f"/apis/apps/v1/namespaces/{ns}/deployments")
        items = []
        for dep in payload.get("items", []):
            meta = dep.get("metadata", {})
            spec = dep.get("spec", {})
            status = dep.get("status", {})
            containers = spec.get("template", {}).get("spec", {}).get("containers", [])
            items.append(
                {
                    "name": meta.get("name"),
                    "namespace": meta.get("namespace"),
                    "replicas": spec.get("replicas", 0),
                    "ready_replicas": status.get("readyReplicas", 0),
                    "available_replicas": status.get("availableReplicas", 0),
                    "updated_replicas": status.get("updatedReplicas", 0),
                    "images": [c.get("image") for c in containers],
                    "created_at": meta.get("creationTimestamp"),
                }
            )
        return items

    def list_pods(self, namespace: str | None = None) -> list[dict[str, Any]]:
        ns = validate_dns_label(namespace or self._settings.k8s_namespace, "namespace")
        payload = self._get(f"/api/v1/namespaces/{ns}/pods")
        items = []
        for pod in payload.get("items", []):
            meta = pod.get("metadata", {})
            status = pod.get("status", {})
            spec = pod.get("spec", {})
            container_statuses = status.get("containerStatuses", [])
            restarts = sum(cs.get("restartCount", 0) for cs in container_statuses)
            ready_count = sum(1 for cs in container_statuses if cs.get("ready"))
            total_count = len(spec.get("containers", []))
            items.append(
                {
                    "name": meta.get("name"),
                    "namespace": meta.get("namespace"),
                    "phase": status.get("phase", "Unknown"),
                    "ready": f"{ready_count}/{total_count}",
                    "restarts": restarts,
                    "node_name": spec.get("nodeName"),
                    "containers": [c.get("name") for c in spec.get("containers", [])],
                    "started_at": status.get("startTime"),
                }
            )
        return items

    def list_services(self, namespace: str | None = None) -> list[dict[str, Any]]:
        ns = validate_dns_label(namespace or self._settings.k8s_namespace, "namespace")
        payload = self._get(f"/api/v1/namespaces/{ns}/services")
        items = []
        for svc in payload.get("items", []):
            meta = svc.get("metadata", {})
            spec = svc.get("spec", {})
            ports = [
                {
                    "name": p.get("name"),
                    "port": p.get("port"),
                    "target_port": p.get("targetPort"),
                    "protocol": p.get("protocol", "TCP"),
                }
                for p in spec.get("ports", [])
            ]
            items.append(
                {
                    "name": meta.get("name"),
                    "namespace": meta.get("namespace"),
                    "type": spec.get("type", "ClusterIP"),
                    "cluster_ip": spec.get("clusterIP"),
                    "ports": ports,
                }
            )
        return items

    def get_pod_logs(
        self,
        pod_name: str,
        namespace: str | None = None,
        container: str | None = None,
        tail_lines: int = 100,
    ) -> dict[str, Any]:
        ns = validate_dns_label(namespace or self._settings.k8s_namespace, "namespace")
        safe_pod = validate_dns_label(pod_name, "pod_name")
        capped_lines = max(1, min(tail_lines, self._settings.k8s_max_log_lines))
        params: dict[str, Any] = {"tailLines": capped_lines, "timestamps": "true"}
        if container:
            params["container"] = validate_dns_label(container, "container")
        logs = self._get(
            f"/api/v1/namespaces/{ns}/pods/{safe_pod}/log",
            params=params,
            expect_json=False,
        )
        return {
            "namespace": ns,
            "pod": safe_pod,
            "container": container,
            "tail_lines": capped_lines,
            "logs": logs,
        }

    def get_pod_metrics(self, namespace: str | None = None) -> dict[str, Any]:
        ns = validate_dns_label(namespace or self._settings.k8s_namespace, "namespace")
        try:
            payload = self._get(f"/apis/metrics.k8s.io/v1beta1/namespaces/{ns}/pods")
        except KubernetesClientError as exc:
            return {
                "available": False,
                "namespace": ns,
                "message": f"Metrics API unavailable: {exc}",
                "items": [],
            }
        items = [
            {
                "pod": item.get("metadata", {}).get("name"),
                "timestamp": item.get("timestamp"),
                "containers": [
                    {
                        "name": c.get("name"),
                        "cpu": c.get("usage", {}).get("cpu"),
                        "memory": c.get("usage", {}).get("memory"),
                    }
                    for c in item.get("containers", [])
                ],
            }
            for item in payload.get("items", [])
        ]
        return {"available": True, "namespace": ns, "message": "OK", "items": items}

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
import time
from typing import Any

import httpx

from app.core.logging import get_logger
from app.services.immich.exceptions import (
    ImmichAuthError,
    ImmichError,
    ImmichUploadError,
)
from app.services.immich.schemas import (
    ImmichFace,
    ImmichQueueCounts,
    ImmichUploadResult,
)

logger = get_logger(__name__)

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class ImmichClient(ABC):
    """Abstract interface for communicating with the Immich REST API."""

    @abstractmethod
    def ping(self) -> bool:
        """Return True if the Immich server responds to ping."""

    @abstractmethod
    def create_album(self, album_name: str, description: str | None = None) -> str:
        """Create an Immich album and return its UUID."""

    @abstractmethod
    def add_assets_to_album(self, album_id: str, asset_ids: list[str]) -> None:
        """Attach uploaded Immich asset IDs to an album."""

    @abstractmethod
    def delete_album(self, album_id: str) -> None:
        """Delete an Immich album (best effort)."""

    @abstractmethod
    def upload_asset(
        self,
        *,
        file_path: Path,
        device_asset_id: str,
        device_id: str,
        file_created_at: datetime,
        file_modified_at: datetime,
        filename: str,
        mime_type: str,
    ) -> ImmichUploadResult:
        """Upload a photo file to Immich and return its asset ID."""

    @abstractmethod
    def delete_assets(self, asset_ids: list[str], force: bool = True) -> None:
        """Delete assets from Immich."""

    @abstractmethod
    def get_job_queues(self) -> dict[str, ImmichQueueCounts]:
        """Retrieve current queue counters for Immich background jobs."""

    @abstractmethod
    def get_asset_faces(self, asset_id: str) -> list[ImmichFace]:
        """Retrieve detected faces and assigned person IDs for an asset."""

    @abstractmethod
    def get_person_thumbnail(self, person_id: str) -> bytes | None:
        """Retrieve Immich's representative thumbnail bytes for a person."""


class HttpxImmichClient(ImmichClient):
    """Immich REST API client using httpx and server-side x-api-key authentication."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._transport = transport

    def _build_client(self) -> httpx.Client:
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["x-api-key"] = self.api_key
        return httpx.Client(
            base_url=self.base_url,
            headers=headers,
            timeout=self.timeout_seconds,
            transport=self._transport,
        )

    def _request_with_retry(
        self,
        client: httpx.Client,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = client.request(method, path, **kwargs)
                if response.status_code in (401, 403):
                    raise ImmichAuthError("Immich rejected API credentials (check IMMICH_API_KEY).")
                if response.status_code in _RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    time.sleep(min(2**attempt, 10))
                    continue
                return response
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(min(2**attempt, 10))
                    continue
                raise ImmichError(f"Network error contacting Immich: {exc}") from exc
        raise ImmichError(f"Immich request failed after retries: {last_exc}")

    def ping(self) -> bool:
        with self._build_client() as client:
            resp = self._request_with_retry(client, "GET", "/server/ping")
            return resp.status_code == 200

    def create_album(self, album_name: str, description: str | None = None) -> str:
        payload: dict[str, Any] = {"albumName": album_name[:255]}
        if description:
            payload["description"] = description
        with self._build_client() as client:
            resp = self._request_with_retry(client, "POST", "/albums", json=payload)
            if resp.status_code not in (200, 201):
                raise ImmichError(f"Failed to create Immich album (HTTP {resp.status_code}): {resp.text[:300]}")
            return str(resp.json()["id"])

    def add_assets_to_album(self, album_id: str, asset_ids: list[str]) -> None:
        if not asset_ids:
            return
        with self._build_client() as client:
            for idx in range(0, len(asset_ids), 500):
                batch = asset_ids[idx : idx + 500]
                resp = self._request_with_retry(
                    client,
                    "PUT",
                    f"/albums/{album_id}/assets",
                    json={"ids": batch},
                )
                if resp.status_code not in (200, 201):
                    raise ImmichError(
                        f"Failed adding assets to Immich album {album_id} (HTTP {resp.status_code}): {resp.text[:300]}"
                    )

    def delete_album(self, album_id: str) -> None:
        with self._build_client() as client:
            resp = self._request_with_retry(client, "DELETE", f"/albums/{album_id}")
            if resp.status_code not in (200, 204, 404):
                logger.warning("Failed deleting Immich album %s: HTTP %s", album_id, resp.status_code)

    def upload_asset(
        self,
        *,
        file_path: Path,
        device_asset_id: str,
        device_id: str,
        file_created_at: datetime,
        file_modified_at: datetime,
        filename: str,
        mime_type: str,
    ) -> ImmichUploadResult:
        if not self.api_key:
            raise ImmichAuthError("IMMICH_API_KEY is not configured on the server.")

        created_iso = file_created_at.astimezone(timezone.utc).isoformat()
        modified_iso = file_modified_at.astimezone(timezone.utc).isoformat()

        with self._build_client() as client:
            with file_path.open("rb") as fh:
                files = {"assetData": (filename, fh, mime_type)}
                data = {
                    "deviceAssetId": device_asset_id,
                    "deviceId": device_id,
                    "fileCreatedAt": created_iso,
                    "fileModifiedAt": modified_iso,
                    "isFavorite": "false",
                }
                resp = self._request_with_retry(client, "POST", "/assets", data=data, files=files)

        if resp.status_code not in (200, 201):
            raise ImmichUploadError(
                f"Immich upload failed for {filename} (HTTP {resp.status_code}): {resp.text[:300]}"
            )
        body = resp.json()
        asset_id = body.get("id")
        if not asset_id:
            raise ImmichUploadError(f"Immich upload response missing asset id for {filename}")
        return ImmichUploadResult(
            asset_id=str(asset_id),
            status=str(body.get("status", "created")),
        )

    def delete_assets(self, asset_ids: list[str], force: bool = True) -> None:
        if not asset_ids:
            return
        with self._build_client() as client:
            for idx in range(0, len(asset_ids), 500):
                batch = asset_ids[idx : idx + 500]
                resp = self._request_with_retry(
                    client,
                    "DELETE",
                    "/assets",
                    json={"ids": batch, "force": force},
                )
                if resp.status_code not in (200, 204):
                    logger.warning("Immich asset deletion returned HTTP %s: %s", resp.status_code, resp.text[:200])

    def get_job_queues(self) -> dict[str, ImmichQueueCounts]:
        with self._build_client() as client:
            resp = self._request_with_retry(client, "GET", "/jobs")
            if resp.status_code != 200:
                raise ImmichError(f"Failed to query Immich job queues (HTTP {resp.status_code}): {resp.text[:200]}")
            payload = resp.json()

        queues: dict[str, ImmichQueueCounts] = {}
        # Immich /jobs returns either a dict keyed by queue name or a list of {name, queueStatus, jobCounts}
        if isinstance(payload, dict):
            for name, entry in payload.items():
                counts = (entry or {}).get("jobCounts") or (entry or {}).get("queueStatus") or {}
                queues[name] = ImmichQueueCounts(
                    name=name,
                    active=int(counts.get("active", 0)),
                    waiting=int(counts.get("waiting", 0)),
                    delayed=int(counts.get("delayed", 0)),
                    failed=int(counts.get("failed", 0)),
                )
        elif isinstance(payload, list):
            for entry in payload:
                name = str(entry.get("name", ""))
                if not name:
                    continue
                counts = entry.get("jobCounts") or entry.get("queueStatus") or {}
                queues[name] = ImmichQueueCounts(
                    name=name,
                    active=int(counts.get("active", 0)),
                    waiting=int(counts.get("waiting", 0)),
                    delayed=int(counts.get("delayed", 0)),
                    failed=int(counts.get("failed", 0)),
                )
        return queues

    def get_asset_faces(self, asset_id: str) -> list[ImmichFace]:
        with self._build_client() as client:
            resp = self._request_with_retry(client, "GET", "/faces", params={"id": asset_id})
            if resp.status_code == 404:
                return []
            if resp.status_code != 200:
                raise ImmichError(
                    f"Failed fetching faces for Immich asset {asset_id} (HTTP {resp.status_code}): {resp.text[:200]}"
                )
            items = resp.json()

        faces: list[ImmichFace] = []
        for item in items:
            person_obj = item.get("person") if isinstance(item.get("person"), dict) else None
            person_id = item.get("personId") or (person_obj.get("id") if person_obj else None)
            faces.append(
                ImmichFace(
                    face_id=str(item["id"]),
                    person_id=str(person_id) if person_id else None,
                    x1=int(item.get("boundingBoxX1", 0)),
                    y1=int(item.get("boundingBoxY1", 0)),
                    x2=int(item.get("boundingBoxX2", 0)),
                    y2=int(item.get("boundingBoxY2", 0)),
                    image_width=int(item.get("imageWidth", 0)),
                    image_height=int(item.get("imageHeight", 0)),
                )
            )
        return faces

    def get_person_thumbnail(self, person_id: str) -> bytes | None:
        with self._build_client() as client:
            resp = self._request_with_retry(client, "GET", f"/people/{person_id}/thumbnail")
            if resp.status_code == 200:
                return resp.content
            return None

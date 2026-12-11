from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable
from datetime import datetime
import hashlib
import json
from pathlib import Path
import threading
import time
from typing import Any

from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.service_account import Credentials
import httpx

from app.core.config import Settings
from app.core.logging import get_logger
from app.services.google_drive.exceptions import (
    DriveAccessDeniedError,
    DriveDownloadError,
    DriveError,
    DriveFolderNotFoundError,
    DriveRateLimitError,
)
from app.services.google_drive.schemas import (
    DriveFolderInfo,
    DriveFolderRef,
    DriveImageFile,
    DriveScanResult,
)

logger = get_logger(__name__)

DRIVE_API_BASE = "https://www.googleapis.com/drive/v3"
DRIVE_READONLY_SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
SHORTCUT_MIME_TYPE = "application/vnd.google-apps.shortcut"

SUPPORTED_IMAGE_MIME_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
    "image/tiff": ".tiff",
    "image/bmp": ".bmp",
    "image/gif": ".gif",
}

EXTENSION_TO_MIME: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".heic": "image/heic",
    ".heif": "image/heif",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".bmp": "image/bmp",
}

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_QUOTA_OR_RATE_REASONS = {
    "rateLimitExceeded",
    "userRateLimitExceeded",
    "dailyLimitExceeded",
    "quotaExceeded",
    "downloadQuotaExceeded",
}


class ServiceAccountTokenProvider:
    """Thread-safe OAuth2 access-token provider backed by a Google Service Account JSON."""

    def __init__(self, *, file_path: str = "", raw_json: str = "") -> None:
        if raw_json.strip():
            try:
                info = json.loads(raw_json)
            except json.JSONDecodeError as exc:
                raise DriveError(f"Invalid GOOGLE_SERVICE_ACCOUNT_JSON: {exc}") from exc
            self._credentials = Credentials.from_service_account_info(info, scopes=DRIVE_READONLY_SCOPES)
        elif file_path.strip():
            path = Path(file_path.strip())
            if not path.is_file():
                raise DriveError(f"GOOGLE_SERVICE_ACCOUNT_FILE does not exist: {path}")
            self._credentials = Credentials.from_service_account_file(str(path), scopes=DRIVE_READONLY_SCOPES)
        else:
            raise DriveError("Either file_path or raw_json must be provided.")

        self._lock = threading.Lock()
        self._request = GoogleAuthRequest()

    def __call__(self) -> str:
        with self._lock:
            if not self._credentials.valid:
                self._credentials.refresh(self._request)
            if not self._credentials.token:
                raise DriveError("Failed to obtain access token from Google Service Account.")
            return str(self._credentials.token)


class GoogleDriveClient(ABC):
    """Abstract interface for Google Drive folder operations."""

    @abstractmethod
    def verify_folder_accessible(self, folder_ref: DriveFolderRef) -> DriveFolderInfo:
        """Validate that the root folder exists, is a folder, and is accessible."""

    @abstractmethod
    def scan_folder_recursive(self, folder_ref: DriveFolderRef) -> DriveScanResult:
        """Recursively discover all supported image files inside a Google Drive folder."""

    @abstractmethod
    def download_file(
        self,
        file_id: str,
        dest_path: Path,
        max_bytes: int,
        resource_key: str | None = None,
    ) -> tuple[str, int]:
        """Stream a file to dest_path and return (sha256_hex, total_bytes)."""


class HttpxGoogleDriveClient(GoogleDriveClient):
    """Google Drive API v3 client supporting Service Account Bearer auth or API key."""

    def __init__(
        self,
        api_key: str = "",
        timeout_seconds: float = 30.0,
        max_retries: int = 4,
        transport: httpx.BaseTransport | None = None,
        token_provider: Callable[[], str] | None = None,
    ) -> None:
        if not token_provider and not api_key:
            raise DriveError(
                "Google Drive credentials are not configured. Set GOOGLE_SERVICE_ACCOUNT_FILE, "
                "GOOGLE_SERVICE_ACCOUNT_JSON, or GOOGLE_DRIVE_API_KEY."
            )
        self.api_key = api_key
        self.token_provider = token_provider
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._transport = transport

    def _build_client(self) -> httpx.Client:
        return httpx.Client(
            base_url=DRIVE_API_BASE,
            timeout=self.timeout_seconds,
            follow_redirects=True,
            transport=self._transport,
        )

    def _apply_auth(self, params: dict[str, Any], headers: dict[str, str]) -> tuple[dict[str, Any], dict[str, str]]:
        merged_params = dict(params)
        merged_headers = dict(headers)
        if self.token_provider is not None:
            merged_headers["Authorization"] = f"Bearer {self.token_provider()}"
        elif self.api_key:
            merged_params["key"] = self.api_key
        return merged_params, merged_headers

    @staticmethod
    def _resource_headers(file_id: str, resource_key: str | None) -> dict[str, str]:
        if not resource_key:
            return {}
        return {"X-Goog-Drive-Resource-Keys": f"{file_id}/{resource_key}"}

    @staticmethod
    def _parse_datetime(raw: str | None) -> datetime | None:
        if not raw:
            return None
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None

    @staticmethod
    def _resolve_image_mime(name: str, mime_type: str | None) -> str | None:
        normalized = (mime_type or "").lower().strip()
        if normalized in SUPPORTED_IMAGE_MIME_TYPES:
            return "image/jpeg" if normalized == "image/jpg" else normalized
        if normalized == "application/octet-stream":
            ext = Path(name).suffix.lower()
            return EXTENSION_TO_MIME.get(ext)
        return None

    @staticmethod
    def _classify_forbidden(response: httpx.Response, target_label: str) -> DriveError:
        """Distinguish Google anti-bot/quota 403 responses from actual permission denials."""
        content_type = (response.headers.get("content-type") or "").lower()
        body_bytes = response.read() if not hasattr(response, "_content") else response.content
        body_text = body_bytes.decode("utf-8", errors="ignore")[:1000]

        if "text/html" in content_type or "automated queries" in body_text.lower():
            return DriveRateLimitError(
                "Google temporarily blocked automated download requests from this network (HTTP 403). "
                "Please wait and try again later."
            )

        try:
            payload = response.json()
            errors = payload.get("error", {}).get("errors", [])
            reason = errors[0].get("reason", "") if errors else ""
            if reason in _QUOTA_OR_RATE_REASONS:
                return DriveRateLimitError(
                    f"Google Drive quota/rate limit reached ({reason}). Please wait and try again later."
                )
        except Exception:
            pass

        return DriveAccessDeniedError(f"{target_label} is private or inaccessible.")

    def _request_json_with_retry(
        self,
        client: httpx.Client,
        method: str,
        url: str,
        params: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            full_params, full_headers = self._apply_auth(params, headers or {})
            try:
                response = client.request(method, url, params=full_params, headers=full_headers)
                if response.status_code == 200:
                    return response.json()
                if response.status_code in _RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    time.sleep(min(2**attempt, 16))
                    continue
                if response.status_code == 429:
                    raise DriveRateLimitError("Google Drive API rate limit exceeded. Please try again shortly.")
                if response.status_code == 401:
                    raise DriveAccessDeniedError(
                        "Google Drive rejected credentials or the folder is private."
                    )
                if response.status_code == 403:
                    raise self._classify_forbidden(response, "This Google Drive folder or file")
                if response.status_code == 404:
                    raise DriveFolderNotFoundError("Google Drive folder or file was not found.")
                raise DriveError(f"Google Drive API error (HTTP {response.status_code}): {response.text[:300]}")
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(min(2**attempt, 16))
                    continue
                raise DriveError(f"Network error contacting Google Drive: {exc}") from exc

        raise DriveError(f"Google Drive request failed after retries: {last_exc}")

    def verify_folder_accessible(self, folder_ref: DriveFolderRef) -> DriveFolderInfo:
        headers = self._resource_headers(folder_ref.folder_id, folder_ref.resource_key)
        with self._build_client() as client:
            data = self._request_json_with_retry(
                client,
                "GET",
                f"/files/{folder_ref.folder_id}",
                params={
                    "fields": "id,name,mimeType,trashed,resourceKey",
                    "supportsAllDrives": "true",
                },
                headers=headers,
            )

        if data.get("trashed"):
            raise DriveFolderNotFoundError("This Google Drive folder is in the trash.")
        if data.get("mimeType") != FOLDER_MIME_TYPE:
            raise DriveError("The provided Google Drive link does not point to a folder.")

        return DriveFolderInfo(
            folder_id=data["id"],
            name=data.get("name") or "Shared Gallery",
            resource_key=data.get("resourceKey") or folder_ref.resource_key,
        )

    def scan_folder_recursive(self, folder_ref: DriveFolderRef) -> DriveScanResult:
        folder_info = self.verify_folder_accessible(folder_ref)
        result = DriveScanResult(folder_info=folder_info)

        queue: deque[tuple[str, str | None]] = deque([(folder_info.folder_id, folder_info.resource_key)])
        visited_folders: set[str] = set()
        seen_file_ids: set[str] = set()

        with self._build_client() as client:
            while queue:
                current_folder_id, current_resource_key = queue.popleft()
                if current_folder_id in visited_folders:
                    continue
                visited_folders.add(current_folder_id)
                result.folders_scanned += 1

                page_token: str | None = None
                while True:
                    params: dict[str, Any] = {
                        "q": f"'{current_folder_id}' in parents and trashed = false",
                        "fields": (
                            "nextPageToken,"
                            "files(id,name,mimeType,size,md5Checksum,modifiedTime,resourceKey,"
                            "shortcutDetails(targetId,targetMimeType,targetResourceKey))"
                        ),
                        "pageSize": 1000,
                        "supportsAllDrives": "true",
                        "includeItemsFromAllDrives": "true",
                    }
                    if page_token:
                        params["pageToken"] = page_token

                    headers = self._resource_headers(current_folder_id, current_resource_key)
                    try:
                        listing = self._request_json_with_retry(client, "GET", "/files", params=params, headers=headers)
                    except (DriveAccessDeniedError, DriveFolderNotFoundError) as exc:
                        if current_folder_id == folder_info.folder_id:
                            raise
                        logger.warning("Skipping inaccessible subfolder %s: %s", current_folder_id, exc)
                        result.inaccessible_items += 1
                        break

                    for item in listing.get("files", []):
                        item_id = item.get("id")
                        item_name = item.get("name") or item_id or "unnamed"
                        item_mime = item.get("mimeType") or ""
                        item_res_key = item.get("resourceKey")

                        if item_mime == FOLDER_MIME_TYPE:
                            if item_id and item_id not in visited_folders:
                                queue.append((item_id, item_res_key))
                            continue

                        if item_mime == SHORTCUT_MIME_TYPE:
                            shortcut = item.get("shortcutDetails") or {}
                            target_id = shortcut.get("targetId")
                            target_mime = shortcut.get("targetMimeType") or ""
                            target_res_key = shortcut.get("targetResourceKey")
                            if target_mime == FOLDER_MIME_TYPE and target_id:
                                if target_id not in visited_folders:
                                    queue.append((target_id, target_res_key))
                                continue
                            resolved_mime = self._resolve_image_mime(item_name, target_mime)
                            if resolved_mime and target_id and target_id not in seen_file_ids:
                                seen_file_ids.add(target_id)
                                result.images.append(
                                    DriveImageFile(
                                        file_id=target_id,
                                        parent_folder_id=current_folder_id,
                                        name=item_name,
                                        mime_type=resolved_mime,
                                        resource_key=target_res_key,
                                    )
                                )
                            else:
                                result.skipped_files += 1
                            continue

                        resolved_mime = self._resolve_image_mime(item_name, item_mime)
                        if not resolved_mime:
                            result.skipped_files += 1
                            continue

                        if item_id and item_id not in seen_file_ids:
                            seen_file_ids.add(item_id)
                            raw_size = item.get("size")
                            result.images.append(
                                DriveImageFile(
                                    file_id=item_id,
                                    parent_folder_id=current_folder_id,
                                    name=item_name,
                                    mime_type=resolved_mime,
                                    size=int(raw_size) if raw_size is not None else None,
                                    md5_checksum=item.get("md5Checksum"),
                                    modified_time=self._parse_datetime(item.get("modifiedTime")),
                                    resource_key=item_res_key,
                                )
                            )

                    page_token = listing.get("nextPageToken")
                    if not page_token:
                        break

        return result

    def download_file(
        self,
        file_id: str,
        dest_path: Path,
        max_bytes: int,
        resource_key: str | None = None,
    ) -> tuple[str, int]:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        base_headers = self._resource_headers(file_id, resource_key)
        base_params = {
            "alt": "media",
            "supportsAllDrives": "true",
            "acknowledgeAbuse": "true",
        }

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            hasher = hashlib.sha256()
            total_bytes = 0
            params, headers = self._apply_auth(base_params, base_headers)
            try:
                with self._build_client() as client:
                    with client.stream("GET", f"/files/{file_id}", params=params, headers=headers) as resp:
                        if resp.status_code in _RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                            time.sleep(min(2**attempt, 16))
                            continue
                        if resp.status_code == 401:
                            raise DriveAccessDeniedError(f"Drive file {file_id} requires valid credentials.")
                        if resp.status_code == 403:
                            raise self._classify_forbidden(resp, f"Drive file {file_id}")
                        if resp.status_code == 404:
                            raise DriveFolderNotFoundError(f"Drive file {file_id} was not found.")
                        if resp.status_code != 200:
                            raise DriveDownloadError(f"Drive download failed (HTTP {resp.status_code}).")

                        with dest_path.open("wb") as out_file:
                            for chunk in resp.iter_bytes(chunk_size=65536):
                                total_bytes += len(chunk)
                                if total_bytes > max_bytes:
                                    raise DriveDownloadError(
                                        f"File exceeds maximum allowed size of {max_bytes} bytes."
                                    )
                                hasher.update(chunk)
                                out_file.write(chunk)
                return hasher.hexdigest(), total_bytes
            except httpx.RequestError as exc:
                last_exc = exc
                dest_path.unlink(missing_ok=True)
                if attempt < self.max_retries:
                    time.sleep(min(2**attempt, 16))
                    continue
                raise DriveDownloadError(f"Network error downloading file {file_id}: {exc}") from exc
            except DriveError:
                dest_path.unlink(missing_ok=True)
                raise

        raise DriveDownloadError(f"Failed downloading file {file_id}: {last_exc}")


def build_drive_client(settings: Settings) -> HttpxGoogleDriveClient:
    """Construct a GoogleDriveClient preferring Service Account auth over API key."""
    token_provider: ServiceAccountTokenProvider | None = None
    if settings.google_service_account_json.strip() or (
        settings.google_service_account_file.strip()
        and Path(settings.google_service_account_file.strip()).is_file()
    ):
        token_provider = ServiceAccountTokenProvider(
            file_path=settings.google_service_account_file,
            raw_json=settings.google_service_account_json,
        )

    return HttpxGoogleDriveClient(
        api_key=settings.google_drive_api_key,
        timeout_seconds=float(settings.google_drive_request_timeout_seconds),
        token_provider=token_provider,
    )


def has_drive_credentials(settings: Settings) -> bool:
    """Return True if Service Account credentials or an API key are configured."""
    if settings.google_service_account_json.strip():
        return True
    if settings.google_service_account_file.strip() and Path(settings.google_service_account_file.strip()).is_file():
        return True
    return bool(settings.google_drive_api_key.strip())

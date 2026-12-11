from pathlib import Path
import httpx
import pytest

from app.core.config import Settings
from app.services.google_drive.client import (
    FOLDER_MIME_TYPE,
    HttpxGoogleDriveClient,
    build_drive_client,
)
from app.services.google_drive.exceptions import (
    DriveAccessDeniedError,
    DriveDownloadError,
    DriveFolderNotFoundError,
    DriveRateLimitError,
)
from app.services.google_drive.schemas import DriveFolderRef


def test_recursive_folder_traversal_pagination_and_unsupported_skip() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        params = request.url.params

        if path == "/drive/v3/files/root_folder_123":
            return httpx.Response(200, json={"id": "root_folder_123", "name": "Wedding Photos", "mimeType": FOLDER_MIME_TYPE, "trashed": False})

        if path == "/drive/v3/files":
            q = params.get("q", "")
            page_token = params.get("pageToken")
            if "'root_folder_123'" in q and not page_token:
                return httpx.Response(
                    200,
                    json={
                        "nextPageToken": "page2",
                        "files": [
                            {"id": "img1", "name": "ceremony.jpg", "mimeType": "image/jpeg", "size": "1024"},
                            {"id": "doc1", "name": "schedule.pdf", "mimeType": "application/pdf", "size": "500"},
                            {"id": "sub1", "name": "Reception", "mimeType": FOLDER_MIME_TYPE},
                        ],
                    },
                )
            if "'root_folder_123'" in q and page_token == "page2":
                return httpx.Response(
                    200,
                    json={
                        "files": [
                            {"id": "img2", "name": "cake.png", "mimeType": "image/png", "size": "2048"},
                        ]
                    },
                )
            if "'sub1'" in q:
                return httpx.Response(
                    200,
                    json={
                        "files": [
                            {"id": "img3", "name": "dance.heic", "mimeType": "image/heic", "size": "4096"},
                            {"id": "img1", "name": "ceremony_dup_ref.jpg", "mimeType": "image/jpeg", "size": "1024"},
                            {"id": "vid1", "name": "clip.mp4", "mimeType": "video/mp4", "size": "99999"},
                        ]
                    },
                )

        return httpx.Response(404, json={"error": "not found"})

    client = HttpxGoogleDriveClient(api_key="test-key", transport=httpx.MockTransport(handler))
    result = client.scan_folder_recursive(DriveFolderRef(folder_id="root_folder_123"))

    assert result.folder_info.name == "Wedding Photos"
    assert result.folders_scanned == 2
    assert result.skipped_files == 2  # schedule.pdf + clip.mp4
    assert [img.file_id for img in result.images] == ["img1", "img2", "img3"]


def test_private_and_missing_folder_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "private_folder" in request.url.path:
            return httpx.Response(403, json={"error": "forbidden"})
        return httpx.Response(404, json={"error": "not found"})

    client = HttpxGoogleDriveClient(api_key="test-key", transport=httpx.MockTransport(handler))

    with pytest.raises(DriveAccessDeniedError):
        client.verify_folder_accessible(DriveFolderRef(folder_id="private_folder_1"))

    with pytest.raises(DriveFolderNotFoundError):
        client.verify_folder_accessible(DriveFolderRef(folder_id="missing_folder_1"))


def test_download_retries_transient_503_and_enforces_max_size(tmp_path: Path) -> None:
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if "retry_file" in request.url.path and attempts["count"] == 1:
            return httpx.Response(503, text="temporarily unavailable")
        if "huge_file" in request.url.path:
            return httpx.Response(200, content=b"x" * 200)
        return httpx.Response(200, content=b"jpeg-bytes-ok")

    client = HttpxGoogleDriveClient(api_key="test-key", max_retries=2, transport=httpx.MockTransport(handler))
    dest = tmp_path / "photo.jpg"
    digest, size = client.download_file("retry_file", dest, max_bytes=1024)
    assert size == len(b"jpeg-bytes-ok")
    assert len(digest) == 64
    assert attempts["count"] == 2

    with pytest.raises(DriveDownloadError):
        client.download_file("huge_file", tmp_path / "huge.jpg", max_bytes=50)


def test_download_classifies_google_403_automated_block_and_quota_as_rate_limit(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "bot_block" in request.url.path:
            return httpx.Response(
                403,
                headers={"content-type": "text/html; charset=UTF-8"},
                text="<html><title>Sorry...</title><p>your computer or network may be sending automated queries</p></html>",
            )
        if "quota_block" in request.url.path:
            return httpx.Response(
                403,
                json={"error": {"errors": [{"reason": "downloadQuotaExceeded"}]}},
            )
        return httpx.Response(403, json={"error": {"errors": [{"reason": "insufficientFilePermissions"}]}})

    client = HttpxGoogleDriveClient(api_key="test-key", transport=httpx.MockTransport(handler))

    with pytest.raises(DriveRateLimitError):
        client.download_file("bot_block", tmp_path / "a.jpg", max_bytes=1024)

    with pytest.raises(DriveRateLimitError):
        client.download_file("quota_block", tmp_path / "b.jpg", max_bytes=1024)

    with pytest.raises(DriveAccessDeniedError):
        client.download_file("private_file", tmp_path / "c.jpg", max_bytes=1024)


def test_bearer_token_provider_used_instead_of_api_key(tmp_path: Path) -> None:
    seen_auth: list[str | None] = []
    seen_key_param: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_auth.append(request.headers.get("authorization"))
        seen_key_param.append(request.url.params.get("key"))
        if request.url.path == "/drive/v3/files/folder_123":
            return httpx.Response(200, json={"id": "folder_123", "name": "SA Folder", "mimeType": FOLDER_MIME_TYPE})
        if request.url.path == "/drive/v3/files":
            return httpx.Response(200, json={"files": []})
        return httpx.Response(200, content=b"ok-bytes")

    client = HttpxGoogleDriveClient(
        token_provider=lambda: "ya29.test-sa-token",
        transport=httpx.MockTransport(handler),
    )
    scan = client.scan_folder_recursive(DriveFolderRef(folder_id="folder_123"))
    assert scan.folder_info.name == "SA Folder"
    _, size = client.download_file("file_123", tmp_path / "dl.jpg", max_bytes=1024)
    assert size == 8
    assert seen_auth == ["Bearer ya29.test-sa-token"] * 3
    assert seen_key_param == [None, None, None]


def test_build_drive_client_supports_service_account_json(tmp_path: Path) -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    import json

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")

    sa_payload = {
        "type": "service_account",
        "project_id": "test-project",
        "private_key_id": "key-1",
        "private_key": pem,
        "client_email": "findface@test-project.iam.gserviceaccount.com",
        "client_id": "1234567890",
        "token_uri": "https://oauth2.googleapis.com/token",
    }
    settings = Settings(google_service_account_json=json.dumps(sa_payload), google_drive_api_key="")
    client = build_drive_client(settings)
    assert client.token_provider is not None

from datetime import datetime, timezone
from pathlib import Path
import httpx
import pytest

from app.services.immich.client import HttpxImmichClient
from app.services.immich.exceptions import ImmichAuthError


def test_immich_client_upload_album_jobs_and_faces(tmp_path: Path) -> None:
    sample = tmp_path / "photo.jpg"
    sample.write_bytes(b"\xff\xd8\xff\xe0fake-jpeg")

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/server/ping":
            return httpx.Response(200, json={"res": "pong"})
        if path == "/api/albums" and request.method == "POST":
            return httpx.Response(201, json={"id": "album-uuid-1"})
        if path == "/api/assets" and request.method == "POST":
            return httpx.Response(201, json={"id": "asset-uuid-1", "status": "created"})
        if path == "/api/albums/album-uuid-1/assets" and request.method == "PUT":
            return httpx.Response(200, json=[{"id": "asset-uuid-1", "success": True}])
        if path == "/api/jobs":
            return httpx.Response(
                200,
                json={
                    "faceDetection": {"jobCounts": {"active": 0, "waiting": 0, "delayed": 0, "failed": 0}},
                    "facialRecognition": {"jobCounts": {"active": 1, "waiting": 2, "delayed": 0, "failed": 0}},
                },
            )
        if path == "/api/faces":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "face-1",
                        "personId": "person-1",
                        "boundingBoxX1": 10,
                        "boundingBoxY1": 15,
                        "boundingBoxX2": 60,
                        "boundingBoxY2": 65,
                        "imageWidth": 200,
                        "imageHeight": 150,
                    }
                ],
            )
        return httpx.Response(404)

    client = HttpxImmichClient(
        base_url="http://immich.local/api",
        api_key="secret-key",
        transport=httpx.MockTransport(handler),
    )

    assert client.ping() is True
    album_id = client.create_album("Test Album")
    assert album_id == "album-uuid-1"

    upload = client.upload_asset(
        file_path=sample,
        device_asset_id="g1:p1",
        device_id="findface-backend",
        file_created_at=datetime.now(timezone.utc),
        file_modified_at=datetime.now(timezone.utc),
        filename="photo.jpg",
        mime_type="image/jpeg",
    )
    assert upload.asset_id == "asset-uuid-1"
    client.add_assets_to_album(album_id, [upload.asset_id])

    queues = client.get_job_queues()
    assert queues["faceDetection"].is_idle is True
    assert queues["facialRecognition"].is_idle is False

    faces = client.get_asset_faces("asset-uuid-1")
    assert len(faces) == 1
    assert faces[0].person_id == "person-1"


def test_immich_client_raises_on_unauthorized() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Invalid API key"})

    client = HttpxImmichClient(
        base_url="http://immich.local/api",
        api_key="bad-key",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ImmichAuthError):
        client.get_job_queues()

import re
from urllib.parse import parse_qs, urlparse

from app.services.google_drive.exceptions import DriveInvalidUrlError
from app.services.google_drive.schemas import DriveFolderRef

_ALLOWED_HOSTS = {"drive.google.com"}
_FOLDER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,128}$")
_FOLDER_PATH_RE = re.compile(r"^/drive/(?:u/\d+/)?(?:mobile/)?folders/([A-Za-z0-9_-]{10,128})/?$")


def parse_drive_folder_url(raw_url: str) -> DriveFolderRef:
    """Validate a public Google Drive folder URL and extract folder_id & optional resource_key.

    Protects against SSRF by allowing only HTTPS drive.google.com folder URLs.
    """
    if not raw_url or not isinstance(raw_url, str):
        raise DriveInvalidUrlError("Google Drive folder URL is required.")

    candidate = raw_url.strip()
    parsed = urlparse(candidate)

    if parsed.scheme.lower() != "https":
        raise DriveInvalidUrlError("Only HTTPS Google Drive folder URLs are supported.")

    host = (parsed.hostname or "").lower()
    if host not in _ALLOWED_HOSTS or parsed.port is not None:
        raise DriveInvalidUrlError("URL must point to drive.google.com.")

    query_params = parse_qs(parsed.query)
    resource_key = (query_params.get("resourcekey") or [None])[0]
    if resource_key and not re.match(r"^[A-Za-z0-9_-]{4,128}$", resource_key):
        raise DriveInvalidUrlError("Invalid Google Drive resourcekey parameter.")

    # Pattern 1: /drive/folders/{id} or /drive/u/0/folders/{id}
    match = _FOLDER_PATH_RE.match(parsed.path)
    if match:
        return DriveFolderRef(folder_id=match.group(1), resource_key=resource_key)

    # Pattern 2: /open?id={id} or /folderview?id={id}
    if parsed.path.rstrip("/") in {"/open", "/folderview"}:
        folder_id = (query_params.get("id") or [None])[0]
        if folder_id and _FOLDER_ID_RE.match(folder_id):
            return DriveFolderRef(folder_id=folder_id, resource_key=resource_key)

    raise DriveInvalidUrlError(
        "Unsupported Google Drive URL format. Expected a public folder link like "
        "https://drive.google.com/drive/folders/<FOLDER_ID>."
    )

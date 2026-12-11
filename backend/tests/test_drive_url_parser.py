import pytest

from app.services.google_drive.exceptions import DriveInvalidUrlError
from app.services.google_drive.url_parser import parse_drive_folder_url


@pytest.mark.parametrize(
    ("url", "expected_id", "expected_rk"),
    [
        ("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz", "1AbCdEfGhIjKlMnOpQrStUvWxYz", None),
        ("https://drive.google.com/drive/u/0/folders/1AbCdEfGhIjKlMnOp?usp=sharing", "1AbCdEfGhIjKlMnOp", None),
        (
            "https://drive.google.com/drive/mobile/folders/1AbCdEfGhIjKlMnOp?resourcekey=0-AbCdEf1234",
            "1AbCdEfGhIjKlMnOp",
            "0-AbCdEf1234",
        ),
        ("https://drive.google.com/open?id=1AbCdEfGhIjKlMnOpQr", "1AbCdEfGhIjKlMnOpQr", None),
        ("https://drive.google.com/folderview?id=1AbCdEfGhIjKlMnOpQr", "1AbCdEfGhIjKlMnOpQr", None),
    ],
)
def test_valid_drive_folder_urls(url: str, expected_id: str, expected_rk: str | None) -> None:
    ref = parse_drive_folder_url(url)
    assert ref.folder_id == expected_id
    assert ref.resource_key == expected_rk


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "not-a-url",
        "http://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOp",
        "https://127.0.0.1/drive/folders/1AbCdEfGhIjKlMnOp",
        "https://evil.example.com/drive/folders/1AbCdEfGhIjKlMnOp",
        "https://drive.google.com:8443/drive/folders/1AbCdEfGhIjKlMnOp",
        "https://drive.google.com/file/d/1AbCdEfGhIjKlMnOp/view",
        "https://drive.google.com/drive/folders/short",
    ],
)
def test_invalid_or_ssrf_drive_urls_rejected(bad_url: str) -> None:
    with pytest.raises(DriveInvalidUrlError):
        parse_drive_folder_url(bad_url)

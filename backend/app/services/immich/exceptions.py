class ImmichError(Exception):
    """Base error for Immich API operations."""


class ImmichAuthError(ImmichError):
    """Raised when Immich rejects API credentials."""


class ImmichUploadError(ImmichError):
    """Raised when uploading an asset to Immich fails."""


class ImmichTimeoutError(ImmichError):
    """Raised when Immich face processing exceeds the configured timeout."""

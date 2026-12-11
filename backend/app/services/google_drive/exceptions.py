class DriveError(Exception):
    """Base error for Google Drive operations."""


class DriveInvalidUrlError(DriveError):
    """Raised when a user-supplied URL is not a valid public Google Drive folder URL."""


class DriveFolderNotFoundError(DriveError):
    """Raised when the target folder does not exist or is trashed."""


class DriveAccessDeniedError(DriveError):
    """Raised when a folder or file is private or API key lacks permission."""


class DriveRateLimitError(DriveError):
    """Raised when Google Drive API rate limits persist after retries."""


class DriveDownloadError(DriveError):
    """Raised when downloading a file fails."""

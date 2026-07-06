class GeocoderError(Exception):
    """Base exception for the geocoder package."""
    pass


class KakaoAPIError(GeocoderError):
    """Raised when Kakao API returns an error response."""

    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        super().__init__(f"Kakao API error {status_code}: {message}")


class KakaoRateLimitError(KakaoAPIError):
    """Raised specifically for HTTP 429 responses."""
    pass


class ClaudeNormalizationError(GeocoderError):
    """Raised when Claude API fails to normalize an address."""
    pass


class FileFormatError(GeocoderError):
    """Raised for unsupported or malformed input files."""
    pass

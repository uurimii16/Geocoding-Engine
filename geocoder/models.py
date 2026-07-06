from dataclasses import dataclass
from enum import Enum
from typing import Optional


class GeoStatus(Enum):
    SUCCESS_DIRECT = "kakao_direct"
    SUCCESS_NORMALIZED = "claude_normalized"
    NOT_FOUND = "not_found"
    ERROR = "error"


@dataclass
class GeoResult:
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    matched_place_name: Optional[str] = None
    matched_address: Optional[str] = None
    normalized_query: Optional[str] = None
    status: GeoStatus = GeoStatus.NOT_FOUND
    error_message: Optional[str] = None


@dataclass
class AddressRecord:
    row_index: int
    original_address: str
    result: Optional[GeoResult] = None

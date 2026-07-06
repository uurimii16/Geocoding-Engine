from typing import Callable, List, Optional

from tqdm import tqdm

from .claude_normalizer import ClaudeNormalizer
from .exceptions import ClaudeNormalizationError, KakaoAPIError
from .kakao_client import KakaoLocalClient
from .models import AddressRecord, GeoResult, GeoStatus


class GeocodePipeline:
    """Two-phase geocoding: Kakao keyword search -> Claude normalization fallback."""

    def __init__(
        self,
        kakao_client: KakaoLocalClient,
        claude_normalizer: ClaudeNormalizer,
        use_claude_fallback: bool = True,
    ):
        self.kakao = kakao_client
        self.claude = claude_normalizer
        self.use_claude_fallback = use_claude_fallback
        self.stats = {"direct": 0, "normalized": 0, "not_found": 0, "errors": 0}

    def geocode_single(self, address: str) -> GeoResult:
        """Process a single address through the two-phase pipeline."""
        # Phase 1: Direct Kakao keyword search
        try:
            doc = self.kakao.search_keyword(address)
            if doc:
                return GeoResult(
                    latitude=float(doc["y"]),
                    longitude=float(doc["x"]),
                    matched_place_name=doc.get("place_name"),
                    matched_address=doc.get("address_name"),
                    status=GeoStatus.SUCCESS_DIRECT,
                )
        except KakaoAPIError as e:
            return GeoResult(status=GeoStatus.ERROR, error_message=str(e))

        # Phase 2: Claude normalization + retry
        if self.use_claude_fallback:
            try:
                normalized = self.claude.normalize(address)
                if normalized and normalized != address:
                    doc = self.kakao.search_keyword(normalized)
                    if doc:
                        return GeoResult(
                            latitude=float(doc["y"]),
                            longitude=float(doc["x"]),
                            matched_place_name=doc.get("place_name"),
                            matched_address=doc.get("address_name"),
                            normalized_query=normalized,
                            status=GeoStatus.SUCCESS_NORMALIZED,
                        )
            except (ClaudeNormalizationError, KakaoAPIError) as e:
                return GeoResult(status=GeoStatus.ERROR, error_message=str(e))

        return GeoResult(status=GeoStatus.NOT_FOUND)

    def geocode_batch(
        self,
        records: List[AddressRecord],
        progress_callback: Optional[Callable[[int, int, str, str], None]] = None,
        stop_flag: Optional[Callable[[], bool]] = None,
    ) -> List[AddressRecord]:
        """Process a batch of address records.

        Args:
            progress_callback: Called with (current, total, address, status_msg)
            stop_flag: Callable returning True to stop processing early
        """
        use_tqdm = progress_callback is None
        iterator = tqdm(records, desc="Geocoding", unit="addr") if use_tqdm else records

        for i, record in enumerate(iterator):
            if stop_flag and stop_flag():
                break

            result = self.geocode_single(record.original_address)
            record.result = result

            if result.status == GeoStatus.SUCCESS_DIRECT:
                self.stats["direct"] += 1
                status_msg = f"카카오 매칭: {result.matched_place_name}"
            elif result.status == GeoStatus.SUCCESS_NORMALIZED:
                self.stats["normalized"] += 1
                status_msg = f"Claude 보정 → {result.matched_place_name}"
            elif result.status == GeoStatus.NOT_FOUND:
                self.stats["not_found"] += 1
                status_msg = "미발견"
            else:
                self.stats["errors"] += 1
                status_msg = f"오류: {result.error_message}"

            if progress_callback:
                progress_callback(i + 1, len(records), record.original_address, status_msg)

        return records

    def print_summary(self):
        """Print geocoding summary statistics."""
        total = sum(self.stats.values())
        print(f"\n--- 지오코딩 결과 요약 ---")
        print(f"총 처리:                    {total}")
        print(f"  카카오 직접 매칭:          {self.stats['direct']}")
        print(f"  Claude 정규화 후 매칭:     {self.stats['normalized']}")
        print(f"  미발견:                    {self.stats['not_found']}")
        print(f"  오류:                      {self.stats['errors']}")

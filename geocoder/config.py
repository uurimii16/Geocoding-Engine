import os
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv

from .exceptions import GeocoderError


@dataclass
class AppConfig:
    kakao_api_key: str
    anthropic_api_key: str
    kakao_requests_per_second: float = 10.0
    kakao_max_retries: int = 3
    kakao_retry_backoff: float = 1.0
    claude_model: str = "claude-haiku-4-5-20251001"
    claude_max_tokens: int = 256
    output_status_column: bool = True


def load_config(env_path: Optional[str] = None) -> AppConfig:
    """Load configuration from .env file and environment variables."""
    if env_path:
        load_dotenv(env_path)
    else:
        load_dotenv()

    kakao_key = os.environ.get("KAKAO_REST_API_KEY")
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY")

    if not kakao_key:
        raise GeocoderError(
            "KAKAO_REST_API_KEY가 설정되지 않았습니다. "
            ".env 파일에 KAKAO_REST_API_KEY=your_key 를 추가하세요."
        )
    if not anthropic_key:
        raise GeocoderError(
            "ANTHROPIC_API_KEY가 설정되지 않았습니다. "
            ".env 파일에 ANTHROPIC_API_KEY=your_key 를 추가하세요."
        )

    return AppConfig(
        kakao_api_key=kakao_key,
        anthropic_api_key=anthropic_key,
        kakao_requests_per_second=float(os.environ.get("KAKAO_RPS", "10")),
        claude_model=os.environ.get("CLAUDE_MODEL", "claude-haiku-4-5-20251001"),
    )

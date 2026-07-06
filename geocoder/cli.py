import argparse
import sys
from pathlib import Path
from typing import Optional

from .claude_normalizer import ClaudeNormalizer
from .config import load_config
from .file_io import read_input, write_output
from .geocode_pipeline import GeocodePipeline
from .kakao_client import KakaoLocalClient


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="korean-geocoder",
        description="비정형 한국 주소/장소명을 좌표로 변환합니다. (카카오 API + Claude AI)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
사용 예시:
  python main.py input.xlsx -c "주소"
  python main.py data.csv -c "address" -o geocoded_output.csv
  python main.py addresses.xlsx -c "장소명" --no-claude
  python main.py input.xlsx -c "주소" --env-file ./config/.env
        """,
    )
    parser.add_argument("input_file", help="입력 파일 경로 (.xlsx 또는 .csv)")
    parser.add_argument(
        "-c", "--column", required=True, help="주소가 들어있는 컬럼 이름"
    )
    parser.add_argument(
        "-o", "--output", default=None, help="출력 파일 경로 (기본: input_geocoded.xlsx/.csv)"
    )
    parser.add_argument(
        "--no-claude",
        action="store_true",
        help="Claude AI 정규화 비활성화 (카카오 검색만 사용)",
    )
    parser.add_argument(
        "--env-file", default=None, help=".env 파일 경로 (기본: 현재 디렉토리의 .env)"
    )
    parser.add_argument(
        "--rps",
        type=float,
        default=None,
        help="카카오 API 초당 요청 수 제한 (기본: 10)",
    )
    return parser


def resolve_output_path(input_path: str, output_path: Optional[str]) -> str:
    """Generate default output path if not specified."""
    if output_path:
        return output_path
    p = Path(input_path)
    return str(p.parent / f"{p.stem}_geocoded{p.suffix}")


def main():
    parser = build_parser()
    args = parser.parse_args()

    try:
        # Load configuration
        config = load_config(args.env_file)
        if args.rps:
            config.kakao_requests_per_second = args.rps

        # Read input
        print(f"입력 파일 읽는 중: {args.input_file}")
        df, records = read_input(args.input_file, args.column)
        print(f"지오코딩할 주소 {len(records)}개를 찾았습니다.")

        if not records:
            print("처리할 주소가 없습니다.")
            sys.exit(0)

        # Initialize clients
        kakao = KakaoLocalClient(
            api_key=config.kakao_api_key,
            rps_limit=config.kakao_requests_per_second,
            max_retries=config.kakao_max_retries,
            retry_backoff=config.kakao_retry_backoff,
        )
        claude = ClaudeNormalizer(
            api_key=config.anthropic_api_key,
            model=config.claude_model,
            max_tokens=config.claude_max_tokens,
        )

        # Run pipeline
        pipeline = GeocodePipeline(
            kakao_client=kakao,
            claude_normalizer=claude,
            use_claude_fallback=not args.no_claude,
        )

        try:
            pipeline.geocode_batch(records)
        except KeyboardInterrupt:
            print("\n\n중단되었습니다! 현재까지의 결과를 저장합니다...")

        pipeline.print_summary()

        # Write output
        output_path = resolve_output_path(args.input_file, args.output)
        write_output(df, records, output_path, include_status=config.output_status_column)
        print(f"\n결과 저장 완료: {output_path}")

    except Exception as e:
        print(f"\n오류: {e}", file=sys.stderr)
        sys.exit(1)

# Geocoding Engine

비정형 한국어 주소 및 장소명을 좌표(위도/경도)로 변환하는 지오코딩 엔진입니다.

카카오 로컬 API로 검색하고, 매칭 실패 시 Claude AI가 주소를 보정하여 재검색하는 **2단계 파이프라인** 구조입니다.

## 주요 기능

- **카카오 키워드 검색**: 카카오 로컬 API를 통한 장소/주소 검색
- **Claude AI 보정**: 비정형 주소, 오탈자, 구어체 표현을 AI가 정규화하여 재검색
- **3가지 사용 방식**: 웹앱(Streamlit) · 데스크톱 GUI(tkinter) · 커맨드라인(CLI)
- **배치 처리**: Excel(.xlsx) 및 CSV 파일의 주소를 일괄 지오코딩
- **직접 입력 모드**: 주소를 직접 입력하여 즉시 결과 확인 (웹앱은 지도 미리보기 포함)

## 동작 방식

```
입력 주소 → [카카오 API 검색] → 성공 → 좌표 반환
                                 ↓ 실패
                          [Claude AI 보정] → [카카오 API 재검색] → 좌표 반환
```

**예시:**
| 입력 | Claude 보정 | 매칭 결과 |
|------|-------------|-----------|
| 평촌고등학교 | - | 카카오 직접 매칭 |
| 강남역 근처 스타벅스 | 스타벅스 강남역점 | Claude 보정 후 매칭 |

## 설치

```bash
git clone https://github.com/mdrqnx/Geocoding-Engine.git
cd Geocoding-Engine
pip install -r requirements.txt
```

## 설정

`.env.example`을 `.env`로 복사하고 API 키를 입력하세요.

```bash
cp .env.example .env
```

```env
KAKAO_REST_API_KEY=your_kakao_rest_api_key_here
ANTHROPIC_API_KEY=your_anthropic_api_key_here
```

- **카카오 REST API Key**: [Kakao Developers](https://developers.kakao.com/)에서 발급
- **Anthropic API Key**: [Anthropic Console](https://console.anthropic.com/)에서 발급

## 사용법

### 웹앱 (Streamlit)

```bash
streamlit run streamlit_app.py
```

브라우저에서 열립니다. 왼쪽 사이드바에 API 키를 입력하고, **직접 입력** 또는 **파일 업로드** 탭에서 지오코딩을 실행합니다. 결과는 표 + 지도 미리보기로 확인하고 엑셀/CSV로 내려받습니다. (밝은 테마 + 파랑 포인트 — `.streamlit/config.toml`. [Streamlit Community Cloud](https://streamlit.io/cloud)로 배포하면 URL 공유도 가능합니다.)

### 데스크톱 GUI

```bash
python gui_main.py
```

API 키를 입력하고 파일을 선택하거나 주소를 직접 입력하여 지오코딩을 실행합니다. (Windows 11 풍 모던 테마 — `sv-ttk`. 미설치 시 기본 모양으로 동작.)

### CLI

```bash
# 기본 사용
python main.py input.xlsx -c "주소"

# 출력 파일 지정
python main.py data.csv -c "address" -o result.csv

# Claude AI 비활성화 (카카오 검색만 사용)
python main.py input.xlsx -c "주소" --no-claude

# .env 파일 경로 지정
python main.py input.xlsx -c "주소" --env-file ./config/.env
```

## 프로젝트 구조

```
├── main.py                  # CLI 진입점
├── gui_main.py              # 데스크톱 GUI 진입점
├── streamlit_app.py         # 웹앱 (엔진 재사용)
├── requirements.txt
├── .env.example
├── .streamlit/
│   └── config.toml          # 웹앱 테마 (밝은 테마 + 파랑 포인트)
└── geocoder/
    ├── __init__.py
    ├── config.py             # 환경변수 기반 설정 로드
    ├── models.py             # GeoResult, AddressRecord 데이터 모델
    ├── kakao_client.py       # 카카오 로컬 API 클라이언트
    ├── claude_normalizer.py  # Claude AI 주소 정규화
    ├── geocode_pipeline.py   # 2단계 지오코딩 파이프라인
    ├── file_io.py            # Excel/CSV 입출력
    ├── gui.py                # tkinter GUI (sv-ttk 모던 테마)
    ├── cli.py                # CLI 인터페이스
    └── exceptions.py         # 커스텀 예외
```

## 요구사항

- Python 3.9+
- 카카오 REST API Key
- Anthropic API Key (Claude AI 보정 사용 시)

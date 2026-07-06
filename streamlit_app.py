# -*- coding: utf-8 -*-
"""
한국어 주소 지오코딩 엔진 — 웹(Streamlit) 버전
 · 카카오 키워드 검색 + Claude AI 보정 2단계 파이프라인 (geocoder 패키지 재사용)
 · 직접 입력 / 파일 업로드(xlsx·csv) 두 가지 모드
실행:  streamlit run streamlit_app.py
"""
import io

import pandas as pd
import streamlit as st

from geocoder.config import AppConfig
from geocoder.kakao_client import KakaoLocalClient
from geocoder.claude_normalizer import ClaudeNormalizer
from geocoder.geocode_pipeline import GeocodePipeline
from geocoder.models import AddressRecord, GeoStatus

STATUS_LABEL = {
    GeoStatus.SUCCESS_DIRECT: "카카오 매칭",
    GeoStatus.SUCCESS_NORMALIZED: "Claude 보정",
    GeoStatus.NOT_FOUND: "미발견",
    GeoStatus.ERROR: "오류",
}


# ────────────────────────────── 엔진 실행 ──────────────────────────────
def run_pipeline(records, kakao_key, anthropic_key, use_claude, rps):
    """AddressRecord 목록을 지오코딩하고 (records, stats)를 반환한다."""
    config = AppConfig(
        kakao_api_key=kakao_key,
        anthropic_api_key=anthropic_key or "unused",
        kakao_requests_per_second=rps,
    )
    kakao = KakaoLocalClient(api_key=config.kakao_api_key, rps_limit=config.kakao_requests_per_second)
    claude = ClaudeNormalizer(api_key=config.anthropic_api_key, model=config.claude_model)
    pipeline = GeocodePipeline(kakao, claude, use_claude_fallback=use_claude)

    bar = st.progress(0.0, text="지오코딩 준비 중...")

    def on_progress(current, total, address, status_msg):
        bar.progress(current / total, text=f"{current}/{total} · {address} → {status_msg}")

    pipeline.geocode_batch(records, progress_callback=on_progress)
    bar.progress(1.0, text="완료")
    return records, pipeline.stats


def records_to_df(records):
    """결과 레코드를 표시·다운로드용 DataFrame으로 변환."""
    rows = []
    for rec in records:
        r = rec.result
        rows.append({
            "입력주소": rec.original_address,
            "위도": r.latitude if r else None,
            "경도": r.longitude if r else None,
            "매칭된_장소명": r.matched_place_name if r else None,
            "매칭된_주소": r.matched_address if r else None,
            "정규화된_검색어": r.normalized_query if r else None,
            "상태": STATUS_LABEL.get(r.status, "") if r else "",
        })
    return pd.DataFrame(rows)


# ────────────────────────────── 화면 ──────────────────────────────
st.set_page_config(page_title="주소 지오코딩", page_icon="🗺", layout="centered")

st.markdown("""
<style>
.stApp { background: linear-gradient(180deg,#f4f8fd 0%, #e9f1fa 100%); }
.block-container { padding-top: 2.2rem; max-width: 860px; }
h1 { color:#153a5b; font-weight:800; letter-spacing:-.5px; }
div.stButton > button, div[data-testid="stFormSubmitButton"] > button {
  border-radius:12px; font-weight:700; border:none;
  background:#0067c0; color:#fff; padding:.55rem 1rem;
}
div.stButton > button:hover { background:#0a5aa8; color:#fff; }
div[data-testid="stDownloadButton"] > button {
  border-radius:12px; font-weight:700; background:#fff;
  border:2px solid #0067c0; color:#0a5aa8;
}
div[data-testid="stVerticalBlockBorderWrapper"] {
  background:#fff; border-radius:16px;
  border:1px solid #dbe7f4 !important; box-shadow:0 2px 10px rgba(60,110,160,.06);
}
.stTabs [data-baseweb="tab-list"] { gap:6px; }
.stTabs [aria-selected="true"] { color:#0067c0; }
</style>
""", unsafe_allow_html=True)

st.title("🗺 한국어 주소 지오코딩")
st.caption("카카오 검색 + Claude AI 보정으로 비정형 주소·장소명을 좌표로 변환합니다")

# ── 사이드바: API 키 & 옵션 ──
with st.sidebar:
    st.markdown("### 🔑 API 키")
    kakao_key = st.text_input("카카오 REST API Key", type="password",
                              placeholder="Kakao Developers 발급 키")
    anthropic_key = st.text_input("Anthropic API Key", type="password",
                                  placeholder="Claude 보정 사용 시")
    st.caption("[카카오 발급](https://developers.kakao.com/) · "
               "[Anthropic 발급](https://console.anthropic.com/)")
    st.divider()
    st.markdown("### ⚙️ 옵션")
    use_claude = st.toggle("Claude AI 정규화 사용", value=True,
                           help="카카오에서 못 찾으면 AI가 검색어를 보정해 재검색합니다.")
    rps = st.slider("카카오 초당 요청 수 (RPS)", 1, 15, 10)
    st.caption("🔒 입력한 키는 변환에만 쓰이며 저장되지 않습니다.")

# ── 입력 모드 ──
tab_text, tab_file = st.tabs(["  ⌨  직접 입력  ", "  📄  파일 업로드  "])

records = None
run = False

with tab_text:
    st.markdown("주소를 **한 줄에 하나씩** 입력하세요.")
    text = st.text_area("주소 목록", height=160, label_visibility="collapsed",
                        placeholder="평촌고등학교\n강남역 근처 스타벅스\n동안 경찰서")
    if st.button("🚀 지오코딩 시작", key="run_text", use_container_width=True):
        addrs = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if not addrs:
            st.warning("주소를 한 줄에 하나씩 입력해 주세요.")
        else:
            records = [AddressRecord(row_index=i, original_address=a) for i, a in enumerate(addrs)]
            run = True

with tab_file:
    up = st.file_uploader("엑셀(.xlsx) 또는 CSV 파일", type=["xlsx", "csv"])
    if up is not None:
        try:
            if up.name.lower().endswith(".csv"):
                try:
                    df_in = pd.read_csv(io.BytesIO(up.getvalue()), encoding="utf-8-sig")
                except UnicodeDecodeError:
                    df_in = pd.read_csv(io.BytesIO(up.getvalue()), encoding="cp949")
            else:
                df_in = pd.read_excel(io.BytesIO(up.getvalue()), engine="openpyxl")
        except Exception as e:
            st.error(f"파일을 읽는 중 문제가 발생했습니다.\n\n{type(e).__name__}: {e}")
            df_in = None

        if df_in is not None:
            st.dataframe(df_in.head(8), use_container_width=True, height=240)
            addr_col = st.selectbox("주소가 담긴 컬럼을 선택하세요", list(df_in.columns))
            if st.button("🚀 지오코딩 시작", key="run_file", use_container_width=True):
                recs, seen = [], 0
                for idx, val in df_in[addr_col].items():
                    a = str(val).strip()
                    if a and a.lower() != "nan":
                        recs.append(AddressRecord(row_index=idx, original_address=a))
                        seen += 1
                if not recs:
                    st.warning("선택한 컬럼에서 유효한 주소를 찾지 못했습니다.")
                else:
                    records = recs
                    run = True
                    st.session_state["file_df"] = df_in
                    st.session_state["file_col"] = addr_col

# ── 실행 ──
if run and records is not None:
    if not kakao_key.strip():
        st.error("왼쪽 사이드바에 카카오 REST API Key를 입력해 주세요.")
    elif use_claude and not anthropic_key.strip():
        st.error("Claude 보정을 켜려면 Anthropic API Key가 필요합니다. (끄면 카카오 검색만 사용)")
    else:
        with st.spinner("지오코딩 중..."):
            records, stats = run_pipeline(records, kakao_key.strip(),
                                          anthropic_key.strip(), use_claude, rps)
        st.session_state["result_df"] = records_to_df(records)
        st.session_state["stats"] = stats

# ── 결과 ──
if "result_df" in st.session_state:
    df = st.session_state["result_df"]
    stats = st.session_state.get("stats", {})
    st.success("변환이 완료되었습니다.")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("✅ 카카오 매칭", stats.get("direct", 0))
    c2.metric("🤖 Claude 보정", stats.get("normalized", 0))
    c3.metric("➖ 미발견", stats.get("not_found", 0))
    c4.metric("⚠️ 오류", stats.get("errors", 0))

    st.dataframe(df, use_container_width=True, height=320)

    map_df = df.dropna(subset=["위도", "경도"]).rename(columns={"위도": "lat", "경도": "lon"})
    if not map_df.empty:
        st.map(map_df[["lat", "lon"]])

    # 다운로드 — 엑셀 / CSV
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    d1, d2 = st.columns(2)
    d1.download_button("⬇ 결과 엑셀 (.xlsx)", buf.getvalue(), file_name="지오코딩결과.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       use_container_width=True)
    d2.download_button("⬇ 결과 CSV (.csv)", df.to_csv(index=False).encode("utf-8-sig"),
                       file_name="지오코딩결과.csv", mime="text/csv", use_container_width=True)

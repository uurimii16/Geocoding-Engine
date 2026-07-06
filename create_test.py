"""테스트용 Excel 파일 생성 스크립트"""
import pandas as pd

data = {
    "장소": [
        "경기도 범계초등학교",
        "안양시 호계도서관",
        "서울 강남역",
        "부산 해운대 해수욕장",
        "잠실 롯데타워",
        "인천공항",
        "경복궁",
        "제주 성산일출봉",
        "대전 한밭수목원",
        "수원 화성",
    ],
    "메모": [
        "학교 앞 집합",
        "도서 반납",
        "미팅 장소",
        "여름 여행",
        "전망대",
        "출국",
        "관광",
        "일출 명소",
        "산책",
        "역사 탐방",
    ],
}

df = pd.DataFrame(data)
df.to_excel("test_addresses.xlsx", index=False, engine="openpyxl")
print("test_addresses.xlsx 생성 완료!")
print(df.to_string(index=False))

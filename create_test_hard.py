"""카카오에서 바로 못 찾을 만한 비정형 주소 테스트"""
import pandas as pd

data = {
    "장소": [
        # 카카오가 찾을 수 있을 것들
        "범계역",
        "국립중앙박물관",
        # 애매하게 적은 것들 (카카오 실패 가능)
        "강남역 근처 교보문고",
        "홍대 앞 놀이터 공원",
        "판교 네이버 본사",
        "여의도 63빌딩",
        "안양 평촌 학원가 맥도날드",
        "부산역 앞 롯데백화점",
        "코엑스 옆 현대백화점",
        "서울대입구역 근처 샤로수길",
        # 오타 / 줄임말
        "경복궁역 근처 삼청동 카페거리",
        "제주도 협재 해수욕장 근처 카페",
    ],
}

df = pd.DataFrame(data)
df.to_excel("test_hard.xlsx", index=False, engine="openpyxl")
print("test_hard.xlsx 생성 완료!")
print()
for i, place in enumerate(data["장소"], 1):
    print(f"  {i:2d}. {place}")

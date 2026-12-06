#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""재고 품목 자동 분류 — 분류(카테고리) + 1단계 '목록 다이어트'.

세 가지를 정한다.
  0) category: 분류 탭(식품·화장품·네일·생필품·강아지·패션·잡화·기타)
  1) kind: 'consumable'(소모품, 닳아서 다시 사야 함) / 'collection'(보유 물건, 계속 들고 쓰는 것)
  2) in_transit: 아직 배송 중(도착 전)인지 여부

generate.py(최초 생성)와 build.py(매일 밤 신규 품목 포함 재빌드)가 함께 쓴다.
분류 규칙은 이 파일 한 곳에만 두고 두 스크립트가 같이 가져다 쓴다.
규칙을 바꾸면 data.json 의 기존 kind 는 그대로 두므로, 필요하면
`python3 generate.py` 로 재생성하거나 `python3 classify.py --apply` 로 채운다.

강아지(🐶) 탭
  · 상품명에 강아지·반려·애완·펫·도그 등 반려견 표시나 강아지 용품 이름(배변패드, 덴탈껌,
    하네스, 인식표 …)이 있으면 분류를 '강아지'로 올린다. 매일 밤 새로 들어온 품목이
    '기타'로 들어와도 annotate() 가 같은 규칙으로 강아지 탭에 넣는다.
  · 소모품/보유 물건은 '사료·간식·배변패드·영양제·샴푸·펫티슈'처럼 닳는 것만 소모품,
    '장난감·하네스·옷·식기·도구·가방'처럼 계속 쓰는 것은 보유 물건으로 본다.
"""
import json
import os
import sys

CONSUMABLE = "consumable"
COLLECTION = "collection"

DOG = "강아지"
NAIL = "네일"

# 분류 기본값
CATEGORY_DEFAULT = {
    "식품": CONSUMABLE,
    "화장품": CONSUMABLE,
    "생필품": CONSUMABLE,
    NAIL: COLLECTION,        # 네일은 아래 소모성 품목만 소모품
    DOG: COLLECTION,         # 강아지는 아래 소모성 품목만 소모품
    "패션·잡화": COLLECTION,
    "기타": COLLECTION,      # 기타는 아래 명백한 소모품만 소모품
}

# ---- 분류(카테고리) 규칙 — 앞선 규칙이 우선. generate.py·build.py 공용 ----
# 네일아트/네일케어 용품 → '네일' 탭(화장품과 분리).
NAIL_KWS = ["네일", "매니큐어", "폴리쉬", "탑코트", "탑젤", "베이스젤", "지젤", "큐티클",
            "도팅펜", "스탬퍼", "글리터 파우더"]
# 이 중 액체·젤류만 유통기한을 추정한다(도구·스티커·파츠·파우더는 기한 없음).
NAIL_GEL_KWS = ["폴리쉬", "탑코트", "탑젤", "매니큐어", "베이스젤", "글루", "지젤", "페인팅 젤",
                "캣아이", "젤리", "익스텐션", "고무 젤", "글리터 젤", "컬러 젤"]

# 반려견(강아지) 용품 → '🐶 강아지' 탭. 강아지 전용 표시가 상품명에 있으면 다른 분류보다 먼저 잡는다.
DOG_KWS = [
    "강아지", "반려", "애완", "펫", "도그", "댕댕", "멍멍", "밤이", "멍찰", "바잇미",   # 강아지·브랜드 표시
    "사료", "화식", "습식사료", "건식사료", "펫푸드", "개사료",                        # 먹이
    "배변패드", "배변봉투", "노즈워크", "덴탈껌", "트릿",                              # 소모품
    "하네스", "목줄", "리드줄", "인식표", "네임택", "펫타올", "펫스츄리",               # 용품
    "강아지유모차", "펫유모차", "펫이동가방",
]
# 위 표시가 없는 강아지 용품 이름만으로도 잡히도록 하는 보조 규칙(오분류를 막기 위해 좁게).
DOG_ONLY_KWS = ["개껌", "강아지옷", "강아지패딩"]

CATEGORY_RULES = [
    # (category, keywords) — 위에서부터 먼저 맞는 규칙을 쓴다
    (DOG, DOG_KWS + DOG_ONLY_KWS),
    (NAIL, NAIL_KWS),
    ("화장품", ["투쿨포스쿨"]),
    ("기타", ["금액권", "상품권", "교환권", "구독권", "PPT", "크몽", "키캡", "KEYCAP", "SD카드",
              "이북", "리더기", "케이스", "필름", "거치대", "실링기", "방수팩", "아이스팩", "쿨러백",
              "아크릴 판", "고데기", "이어폰", "야돔", "인헤일러", "마사지기"]),
    ("화장품", ["앰풀", "파운데이션", "에센스", "미스트", "베이스젤", "팩트", "토너", "크림", "헤어",
                "바디워시", "선크림", "스킨", "로션", "립", "마스카라", "네일", "지젤", "아이섀도",
                "클렌징", "샴푸", "컨디셔너", "향수"]),
    ("생필품", ["드라이시트", "세제", "휴지", "치약", "칫솔", "구강", "주방", "욕실", "행주", "수건",
                "타올", "물티슈", "마스크", "섬유유연제", "쓰레기봉투"]),
    ("패션·잡화", ["팬티", "백팩", "보스턴백", "파우치", "키링", "스트랩", "양말", "원피스", "니트",
                   "패딩", "조끼", "가방", "지갑", "모자", "신발", "샌들", "티셔츠", "바지"]),
    ("식품", ["고구마", "가리비", "조개", "사탕", "망고", "절편", "쿠키", "브라우니", "빵", "황치즈칩",
              "오징어", "멜론", "비타민", "코편샷", "꿀잠샷", "캔디", "과자", "커피", "차", "음료",
              "생수", "사료", "간식"]),
]
CATEGORIES = ["식품", "화장품", NAIL, "생필품", DOG, "패션·잡화", "기타"]

# ---- 강아지: 계속 쓰는 용품(보유 물건) vs 닳는 것(소모품) ----
# 보유 물건을 먼저 본다 — '강아지 간식 가방'·'배변봉투 홀더'·'치아 관리 키트'처럼
# 소모품 단어가 들어 있어도 물건 자체는 계속 쓰기 때문.
DOG_HOLD_KWS = [
    "장난감", "노즈워크", "하네스", "목줄", "리드줄", "줄", "인식표", "네임택", "이름표",
    "가방", "파우치", "홀더", "캐리어", "유모차", "이동가방",
    "옷", "조끼", "재킷", "코트", "셔츠", "스웨트", "의상", "원피스", "망토", "앞치마", "턱받이",
    "신발", "부츠", "양말", "모자", "스카프", "우비", "방한",
    "식기", "그릇", "급수기", "물통", "밥그릇",
    "브러시", "빗", "발톱", "네일트리머", "가위", "키트", "도구",
    "방석", "쿠션", "침대", "하우스", "케이지", "계단", "매트",
    "클리커", "호루라기", "블링커", "라이트", "타올", "수건", "장갑",
]
DOG_CONSUMABLE_KWS = [
    "사료", "화식", "습식", "건식", "간식", "트릿", "껌", "덴탈", "개껌",
    "배변패드", "패드", "배변봉투", "펫티슈", "물티슈", "티슈", "탈취제", "소독", "세정제",
    "샴푸", "린스", "컨디셔너", "미스트", "파우더", "영양제", "비타민", "유산균", "오메가", "오일",
    "케이크", "치약", "칫솔", "구강", "스프레이",
]

# ---- 네일: 실제 소모성(리무버·솜/패드·파일·베이스젤·탑젤·클렌저·프라이머 등)만 소모품 ----
NAIL_CONSUMABLE_KWS = [
    "리무버", "리무벌", "네일솜", "물티슈", "와이프", "토너 용지", "클렌저", "클리너",
    "파일", "버퍼", "베이스젤", "베이스 젤", "지젤", "탑젤", "탑 젤", "탑코트", "탑 코트",
    "프라이머", "글루", "면봉", "쉐이커", "필터",
]
# 위 목록에 없으면 보유 물건: 스티커·파츠·참·스터드·비드 체인·글리터 파우더·스펀지·니퍼·커터·
# UV 램프/드라이어·브러시·도팅펜·스탬퍼·큐티클 푸셔·포일 전사지·컬러 젤(폴리쉬/매니큐어/캣아이/페인팅 젤).
# 액체인 컬러 젤도 kind 는 보유 물건이지만 유통기한 데이터는 그대로 둔다.

# ---- 기타: 기본 보유 물건, 명백한 소모품만 예외 ----
ETC_CONSUMABLE_KWS = [
    "사료", "화식", "습식", "간식팩", "체험팩", "덴탈껌", "생일 케이크", "영양제", "비타민",
    "물티슈", "마스크", "치약", "칫솔", "구강", "세제", "섬유유연제", "휴지", "쓰레기봉투",
    "드라이시트", "행주",
]
ETC_HOLD_KWS = [
    "가방", "홀더", "용기", "스탠드", "거치대", "필름", "케이스", "키캡", "앨범", "쿨러백",
    "타올", "타월", "아이스팩", "장난감", "조끼", "재킷", "코트", "마사지기", "무드등",
    "이어폰", "리더기", "스킨", "아크릴", "sd카드", "상품권", "구독", "템플릿", "인식표",
    "랜야드", "스트랩", "스티커", "피규어", "키체인", "행거", "부츠", "실링기", "방수팩",
    "키트",
]

# ---- 생필품: 기본 소모품, 보관 용기류만 보유 물건 ----
HOUSEHOLD_HOLD_KWS = ["보관 용기", "용기 세트", "밀폐", "수납", "정리함", "바구니"]

SHIPPING_KWS = [
    "배송 중", "배송중", "물류센터", "배송준비", "배송 준비", "출고", "간선",
    "집화", "배송 출발", "도착 예정", "상품 준비 중", "통관",
]


def _has(name, kws):
    low = (name or "").lower()
    return any(k.lower() in low for k in kws)


def category_of(name):
    """상품명 → 분류 탭. 강아지 용품은 '강아지', 네일 용품은 '네일'로 먼저 잡는다."""
    for cat, kws in CATEGORY_RULES:
        if _has(name, kws):
            return cat
    return "기타"


def is_nail(name):
    return _has(name, NAIL_KWS)


def is_dog(name):
    """강아지(반려견) 용품인지 — 분류를 '강아지'로 올릴지 판단한다."""
    return _has(name, DOG_KWS + DOG_ONLY_KWS)


def kind_of(name, category):
    """(kind, 근거) 반환. 근거는 테스트·보고용 짧은 문자열."""
    name = name or ""
    cat = category or "기타"
    if cat == DOG:
        if _has(name, DOG_HOLD_KWS):
            return COLLECTION, "dog-hold-kw"
        if _has(name, DOG_CONSUMABLE_KWS):
            return CONSUMABLE, "dog-consumable-kw"
        return COLLECTION, "dog-default(용품·도구)"
    if cat == NAIL:
        if _has(name, NAIL_CONSUMABLE_KWS):
            return CONSUMABLE, "nail-consumable-kw"
        return COLLECTION, "nail-default(도구·파츠·컬러젤)"
    if cat == "식품" or cat == "화장품":
        return CONSUMABLE, "category-default"
    if cat == "생필품":
        if _has(name, HOUSEHOLD_HOLD_KWS):
            return COLLECTION, "household-hold-kw"
        return CONSUMABLE, "category-default"
    if cat == "패션·잡화":
        return COLLECTION, "category-default"
    # 기타
    if _has(name, ETC_CONSUMABLE_KWS) and not _has(name, ETC_HOLD_KWS):
        return CONSUMABLE, "etc-consumable-kw"
    return COLLECTION, "category-default"


def in_transit(status):
    """배송 중(도착 전) 여부. '완료'·'배달 완료'는 도착으로 본다."""
    s = (status or "").strip()
    if not s:
        return False
    if s.startswith("완료") or s.startswith("배달 완료") or s.startswith("도착"):
        return False
    return any(k in s for k in SHIPPING_KWS)


def annotate(item):
    """품목 dict 에 category / kind / inTransit 를 채운다.

    · category 가 비어 있으면 이름 규칙으로 정한다(매일 밤 새 품목).
    · 강아지 용품인데 다른 분류로 들어와 있으면 '강아지'로 올린다 — 강아지 탭은 새 탭이라
      기존 품목·야간에 추가된 품목 모두 같은 규칙으로 모여야 한다.
    · kind 는 이미 정해진 값을 존중한다(직접 고친 값 유지).
    """
    name = item.get("name")
    cat = item.get("category")
    if not cat:
        item["category"] = category_of(name)
        item["categoryAuto"] = "kw"
    elif cat != DOG and is_dog(name):
        item["category"] = DOG
        item["categoryAuto"] = "dog-kw"
    if item.get("kind") not in (CONSUMABLE, COLLECTION):
        kind, why = kind_of(name, item.get("category"))
        item["kind"] = kind
        item["kindAuto"] = why
    item["inTransit"] = in_transit(item.get("status"))
    return item


def apply_to_file(path):
    data = json.load(open(path, encoding="utf-8"))
    for it in data.get("items", []):
        annotate(it)
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return data


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    target = args[0] if args else os.path.join(here, "data.json")
    if "--apply" not in sys.argv:
        print("dry run — 채우려면: python3 classify.py --apply")
        data = json.load(open(target, encoding="utf-8"))
        for it in data.get("items", []):
            annotate(it)
    else:
        data = apply_to_file(target)
    from collections import Counter
    items = data["items"]
    print("total", len(items))
    print("category", Counter(i["category"] for i in items))
    print("kind", Counter(i["kind"] for i in items))
    print("inTransit", sum(1 for i in items if i["inTransit"]))
    for i in items:
        print(" ", i["kind"], "|", i["category"], "|", i["name"][:50], "|", i.get("kindAuto"))

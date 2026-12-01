#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""재고 품목 자동 분류 — 1단계 '목록 다이어트'.

두 가지를 정한다.
  1) kind: 'consumable'(소모품, 닳아서 다시 사야 함) / 'collection'(보유 물건, 계속 들고 쓰는 것)
  2) in_transit: 아직 배송 중(도착 전)인지 여부

generate.py(최초 생성)와 build.py(매일 밤 신규 품목 포함 재빌드)가 함께 쓴다.
규칙을 바꾸면 data.json 의 기존 kind 는 그대로 두므로, 필요하면
`python3 generate.py` 로 재생성하거나 `python3 classify.py --apply` 로 채운다.
"""
import json
import os
import sys

CONSUMABLE = "consumable"
COLLECTION = "collection"

# 분류 기본값
CATEGORY_DEFAULT = {
    "식품": CONSUMABLE,
    "화장품": CONSUMABLE,
    "생필품": CONSUMABLE,
    "네일": COLLECTION,      # 네일은 아래 소모성 품목만 소모품
    "패션·잡화": COLLECTION,
    "기타": COLLECTION,      # 기타는 아래 명백한 소모품만 소모품
}

# ---- 네일: 실제 소모성(리무버·솜/패드·파일·베이스젤·탑젤·클렌저·프라이머 등)만 소모품 ----
NAIL_CONSUMABLE_KWS = [
    "리무버", "리무벌", "네일솜", "물티슈", "와이프", "토너 용지", "클렌저", "클리너",
    "파일", "버퍼", "베이스젤", "베이스 젤", "지젤", "탑젤", "탑 젤", "탑코트", "탑 코트",
    "프라이머", "글루", "면봉", "쉐이커",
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


def kind_of(name, category):
    """(kind, 근거) 반환. 근거는 테스트·보고용 짧은 문자열."""
    name = name or ""
    cat = category or "기타"
    if cat == "네일":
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
    """품목 dict 에 kind / inTransit 를 채운다(이미 있으면 존중)."""
    if item.get("kind") not in (CONSUMABLE, COLLECTION):
        kind, why = kind_of(item.get("name"), item.get("category"))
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
    print("kind", Counter(i["kind"] for i in items))
    print("inTransit", sum(1 for i in items if i["inTransit"]))
    for i in items:
        print(" ", i["kind"], "|", i["category"], "|", i["name"][:50], "|", i.get("kindAuto"))

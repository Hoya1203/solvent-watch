"""Line categorisation and merchant keys.

Solvent v1 classified statement lines with a small on-device logistic-regression
model (14 categories over hashed character n-grams). For a server-side agent the
same taxonomy is applied with an explicit keyword table: every classification is
then readable in the trace, which matters more here than a 3-point accuracy gain
on synthetic strings. The category set and the merchant-key rule are the v1 ones.
"""

from __future__ import annotations

import re

from .statement import Transaction

PROCESSOR_TOKENS = {
    "sq", "tst", "pos", "paypal", "sp", "dd", "pp", "pmt", "payment", "purchase",
    "debit", "card", "visa", "mastercard", "ach", "eft", "online", "web", "ref",
    "inc", "llc", "주식회사", "유한회사", "(주)",
}

# Ordered: the first matching rule wins, so put the narrow ones first.
RULES: list[tuple[str, tuple[str, ...]]] = [
    ("income", ("급여", "월급", "알바비", "아르바이트", "용돈", "장학금", "환급", "이체입금", "payroll")),
    ("subscription", (
        "넷플릭스", "netflix", "유튜브프리미엄", "유튜브 프리미엄", "youtube premium",
        "쿠팡와우", "쿠팡 와우", "spotify", "스포티파이", "디즈니", "disney", "밀리의서재",
        "노션", "notion", "챗지피티", "chatgpt", "claude", "클로드", "apple", "애플",
    )),
    ("utilities", (
        "skt", "kt", "유플러스", "통신", "요금", "전기", "가스", "수도", "도시가스",
        "한국전력", "인터넷", "mobile", "telecom",
    )),
    ("housing", ("월세", "관리비", "임대", "기숙사", "rent")),
    ("health", ("헬스", "피트니스", "gym", "fitness", "병원", "약국", "의원", "치과")),
    ("education", ("등록금", "교재", "책", "학원", "인강", "강의", "동아대", "도서")),
    ("debt", ("할부", "대출", "이자", "카드대금", "결제대금")),
    ("transfer", ("이체", "송금", "atm", "출금표", "카카오페이", "토스", "계좌이체")),
    ("transport", ("버스", "지하철", "교통", "택시", "카카오t", "주유", "부산교통", "티머니")),
    ("food", (
        "gs25", "cu", "세븐일레븐", "이마트24", "편의점", "식당", "김밥", "분식", "치킨",
        "카페", "이디야", "스타벅스", "메가커피", "배달", "쿠팡이츠", "배민", "마트",
    )),
    ("shopping", ("무신사", "올리브영", "쿠팡", "네이버쇼핑", "다이소", "유니클로", "쇼핑")),
    ("cash", ("현금", "atm출금", "출금")),
]


def category_of(desc: str, amount: int) -> str:
    lowered = str(desc).lower()
    if amount > 0:
        return "income"
    for category, words in RULES:
        if category == "income":
            continue
        if any(word.lower() in lowered for word in words):
            return category
    return "other"


def merchant_key(desc: str) -> str:
    """Coarse grouping key: the first meaningful tokens of a statement line."""
    text = str(desc).lower()
    text = re.sub(r"[^0-9a-z가-힣]+", " ", text)
    tokens = [
        token
        for token in text.split(" ")
        if token and not token.isdigit() and len(token) > 1 and token not in PROCESSOR_TOKENS
    ]
    return " ".join(tokens[:3]) or "unknown"


def display_name(desc: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(desc)).strip()
    cleaned = re.sub(r"^(SQ|TST|POS|PAYPAL|SP|DD|CMS)\s*\*\s*", "", cleaned, flags=re.I)
    return cleaned[:42]


def classify_rows(rows: list[Transaction]) -> None:
    for index, tx in enumerate(rows):
        tx.category = category_of(tx.desc, tx.amount)
        tx.key = merchant_key(tx.desc)
        tx.id = f"t{index:04d}-{tx.date}-{abs(tx.amount)}"

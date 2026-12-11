"""Tolerant reader for a bank/card statement export.

Ported from Solvent v1 (`docs/engine/csv.js`, MIT): the same "never silently
drop a row" rule. Anything the reader cannot parse is counted and reported, so a
forecast can say how much of the statement it actually saw.

Supported layouts
-----------------
* ``거래일시,적요,출금액,입금액,잔액``   (bank, debit/credit columns)
* ``날짜,내용,금액``                     (card, one signed amount column)
* English equivalents (``date,description,amount``).
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from typing import Iterable

from .util import rows_fingerprint

DATE_PATTERNS = (
    re.compile(r"^(\d{4})[-./](\d{1,2})[-./](\d{1,2})"),
    re.compile(r"^(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일"),
    re.compile(r"^(\d{2})[-./](\d{1,2})[-./](\d{1,2})"),
)

DATE_KEYS = ("거래일시", "거래일자", "거래일", "날짜", "이용일", "date", "Date", "날자")
DESC_KEYS = ("적요", "이용내역", "내용", "거래내용", "description", "Description", "memo")
OUT_KEYS = ("출금액", "출금", "지출", "인출", "찾은금액", "debit", "withdrawal")
IN_KEYS = ("입금액", "입금", "수입", "맡긴금액", "credit", "deposit")
AMOUNT_KEYS = ("거래금액", "금액", "amount", "Amount")
BALANCE_KEYS = ("잔액", "잔고", "balance", "Balance")


@dataclass
class Transaction:
    date: str
    desc: str
    amount: int          # negative = money out, positive = money in
    balance: int | None = None
    row: int = 0
    category: str = "other"
    key: str = ""
    id: str = ""

    @property
    def day(self) -> int:
        from .util import to_day

        return to_day(self.date)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "date": self.date,
            "desc": self.desc,
            "amount": self.amount,
            "category": self.category,
            "key": self.key,
        }


@dataclass
class Statement:
    path: str
    rows: list[Transaction] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    opening_balance: int | None = None
    closing_balance: int | None = None
    fingerprint: str = ""
    period: tuple[str, str] = ("", "")

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "rows": len(self.rows),
            "skipped": len(self.skipped),
            "period": {"start": self.period[0], "end": self.period[1]},
            "opening_balance": self.opening_balance,
            "closing_balance": self.closing_balance,
            "fingerprint": self.fingerprint,
        }


def _norm(number_text: str) -> int | None:
    """'1,234' / '-1,234' / '1,234원' / '(1,234)' -> int or None."""
    if number_text is None:
        return None
    text = str(number_text).strip()
    if not text or text in {"-", "0", "₩"}:
        return 0 if text == "0" else None
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()")
    text = text.replace(",", "").replace("원", "").replace("₩", "").replace(" ", "")
    text = text.replace("+", "")
    if not re.fullmatch(r"-?\d+(\.\d+)?", text):
        return None
    value = float(text)
    if negative:
        value = -abs(value)
    return int(round(value))


def _find(headers: list[str], keys: Iterable[str]) -> int | None:
    lowered = [h.strip().lower() for h in headers]
    for key in keys:
        if key.lower() in lowered:
            return lowered.index(key.lower())
    for index, header in enumerate(lowered):
        for key in keys:
            if key.lower() in header:
                return index
    return None


def _parse_date(cell: str) -> str | None:
    text = (cell or "").strip()
    for pattern in DATE_PATTERNS:
        match = pattern.match(text)
        if not match:
            continue
        year, month, day = (int(g) for g in match.groups())
        if year < 100:
            year += 2000
        return f"{year:04d}-{month:02d}-{day:02d}"
    return None


def parse_text(text: str, *, path: str = "<memory>", classify: bool = True) -> Statement:
    """Parse statement text. Rows that cannot be read are counted, never dropped."""
    if text.startswith("\ufeff"):
        text = text[1:]
    reader = csv.reader(io.StringIO(text))
    table = [row for row in reader if any(cell.strip() for cell in row)]
    statement = Statement(path=path)
    if not table:
        statement.fingerprint = rows_fingerprint([])
        return statement

    header_index = 0
    # Some exports start with an account title line; find the first row that
    # names a date column.
    for index, row in enumerate(table[:12]):
        if _find(row, DATE_KEYS) is not None:
            header_index = index
            break
    headers = table[header_index]
    date_at = _find(headers, DATE_KEYS)
    desc_at = _find(headers, DESC_KEYS)
    out_at = _find(headers, OUT_KEYS)
    in_at = _find(headers, IN_KEYS)
    amount_at = _find(headers, AMOUNT_KEYS)
    balance_at = _find(headers, BALANCE_KEYS)

    if date_at is None or desc_at is None:
        # Last resort: a two- or three-column file with no header names.
        date_at, desc_at = 0, 1
        if len(headers) >= 3 and amount_at is None and out_at is None:
            amount_at = 2

    for row_index, row in enumerate(table[header_index + 1 :], start=header_index + 2):
        if len(row) <= max(date_at, desc_at):
            statement.skipped.append(f"line {row_index}: 열 부족")
            continue
        date = _parse_date(row[date_at])
        desc = (row[desc_at] or "").strip()
        if date is None or not desc:
            statement.skipped.append(f"line {row_index}: 날짜/적요 해석 실패")
            continue
        amount: int | None = None
        if out_at is not None or in_at is not None:
            out_value = _norm(row[out_at]) if out_at is not None and out_at < len(row) else None
            in_value = _norm(row[in_at]) if in_at is not None and in_at < len(row) else None
            out_value = abs(out_value) if out_value else 0
            in_value = abs(in_value) if in_value else 0
            if out_value == 0 and in_value == 0:
                amount = 0
            else:
                amount = in_value - out_value
        elif amount_at is not None and amount_at < len(row):
            amount = _norm(row[amount_at])
        if amount is None:
            statement.skipped.append(f"line {row_index}: 금액 해석 실패")
            continue
        balance = None
        if balance_at is not None and balance_at < len(row):
            balance = _norm(row[balance_at])
        statement.rows.append(
            Transaction(date=date, desc=desc, amount=amount, balance=balance, row=row_index)
        )

    statement.rows.sort(key=lambda t: (t.date, t.row))
    if statement.rows:
        statement.period = (statement.rows[0].date, statement.rows[-1].date)
    first_balance = next((t for t in statement.rows if t.balance is not None), None)
    if first_balance is not None:
        statement.opening_balance = first_balance.balance - first_balance.amount
        statement.closing_balance = statement.rows[-1].balance
    statement.fingerprint = rows_fingerprint([t.as_dict() for t in statement.rows])

    if classify:
        from .classify import classify_rows

        classify_rows(statement.rows)
    return statement


def parse_file(path: str, *, classify: bool = True) -> Statement:
    with open(path, "r", encoding="utf-8-sig") as handle:
        return parse_text(handle.read(), path=path, classify=classify)

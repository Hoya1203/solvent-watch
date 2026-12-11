# 실행 기록 · 04-resolved

- 이벤트: `ev-04` (statement) 수신 2027-02-01T08:40:00+09:00
- 명세서: `events/statement_2027-01-31.csv`
- 판정: **🟢 해결**
- 알림 줄 수: 1

## 도구 호출

| # | 도구 | 입력 | 결과(요약) |
| --- | --- | --- | --- |
| 1 | `read_profile` | `{}` | { "source": "profile.json", "name": "이주호", "monthly_savings_target_krw": 150000, "income": { "payday_window": [ 5, 22 ], |
| 2 | `read_statement` | `{"path": "events/statement_2027-01-31.csv"}` | { "path": "events/statement_2027-01-31.csv", "fingerprint": "655c676472c8d0a0", "period": { "start": "2026-09-01", "end" |
| 3 | `read_last_report` | `{}` | { "last_notified_report": { "report_id": "rep-20261231-707ee1", "as_of": "2026-12-31", "forecast": { "p10_zero_date": "2 |
| 4 | `list_recurring` | `{"path": "events/statement_2027-01-31.csv"}` | { "recurring": [ { "name": "손정보쌈 부산화명점 급여", "sign": "in", "amount": 203500.0, "latest_amount": 187000, "cadence": "biwee |
| 5 | `simulate_60d` | `{"path": "events/statement_2027-01-31.csv"}` | { "start": "2027-01-31", "horizon_days": 60, "paths": 1200, "start_balance": 335450, "p10_zero_date": "2027-03-15", "pro |
| 6 | `compare_with_last_report` | `{"path": "events/statement_2027-01-31.csv"}` | { "report_id": "rep-20270131-655c67", "decision": "resolved", "lines": [ "잔고가 0원에 닿기까지 15일 → 43일로 28일 늘었습니다." ], "reason |

## 해결

- 잔고가 0원에 닿기까지 15일 → 43일로 28일 늘었습니다.

## 사용자에게 간 메시지

```
[Solvent Watch] 잔고가 0원에 닿기까지 15일 → 43일로 28일 늘었습니다.
```

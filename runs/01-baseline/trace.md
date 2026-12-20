# 실행 기록 · 01-baseline

- 이벤트: `ev-01` (statement) 수신 2026-12-01T08:10:00+09:00
- 명세서: `events/statement_2026-11-30.csv`
- 판정: **⚪ 기준선 저장**
- 알림 줄 수: 0

## 도구 호출

| # | 도구 | 입력 | 결과(요약) |
| --- | --- | --- | --- |
| 1 | `read_profile` | `{}` | { "source": "profile.json", "name": "김도윤", "monthly_savings_target_krw": 150000, "income": { "payday_window": [ 5, 22 ], |
| 2 | `read_statement` | `{"path": "events/statement_2026-11-30.csv"}` | { "path": "events/statement_2026-11-30.csv", "fingerprint": "6beeb71d76632e21", "period": { "start": "2026-09-01", "end" |
| 3 | `read_last_report` | `{}` | { "last_notified_report": null, "note": "아직 사용자에게 보고한 적이 없습니다." } |
| 4 | `list_recurring` | `{"path": "events/statement_2026-11-30.csv"}` | { "recurring": [ { "name": "별빛마트 해운대점 급여", "sign": "in", "amount": 203500.0, "latest_amount": 202000, "cadence": "biweek |
| 5 | `simulate_60d` | `{"path": "events/statement_2026-11-30.csv"}` | { "start": "2026-11-30", "horizon_days": 60, "paths": 1200, "start_balance": 372330, "p10_zero_date": "2027-01-15", "pro |
| 6 | `compare_with_last_report` | `{"path": "events/statement_2026-11-30.csv"}` | { "report_id": "rep-20261130-6beeb7", "decision": "baseline", "lines": [], "reasons": [], "resolved": [], "suppressed":  |

## 사용자에게 간 메시지

_(0줄 — 아무것도 보내지 않았습니다)_

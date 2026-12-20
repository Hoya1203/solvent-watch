# 실행 기록 · 06-duplicate

- 이벤트: `ev-06` (statement) 수신 2027-02-01T19:48:00+09:00
- 명세서: `events/statement_2027-01-31_reissue_resend.csv`
- 판정: **⚪ 중복 무시**
- 알림 줄 수: 0

## 도구 호출

| # | 도구 | 입력 | 결과(요약) |
| --- | --- | --- | --- |
| 1 | `read_profile` | `{}` | { "source": "profile.json", "name": "김도윤", "monthly_savings_target_krw": 150000, "income": { "payday_window": [ 5, 22 ], |
| 2 | `read_statement` | `{"path": "events/statement_2027-01-31_reissue_resend.csv"}` | { "path": "events/statement_2027-01-31_reissue_resend.csv", "fingerprint": "784922e9211a14f9", "period": { "start": "202 |
| 3 | `read_last_report` | `{}` | { "last_notified_report": { "report_id": "rep-20270131-5c0f73", "as_of": "2027-01-31", "forecast": { "p10_zero_date": "2 |
| 4 | `list_recurring` | `{"path": "events/statement_2027-01-31_reissue_resend.csv"}` | { "recurring": [ { "name": "별빛마트 해운대점 급여", "sign": "in", "amount": 203500.0, "latest_amount": 187000, "cadence": "biweek |
| 5 | `simulate_60d` | `{"path": "events/statement_2027-01-31_reissue_resend.csv"}` | { "start": "2027-01-31", "horizon_days": 60, "paths": 1200, "start_balance": 335450, "p10_zero_date": "2027-03-15", "pro |
| 6 | `compare_with_last_report` | `{"path": "events/statement_2027-01-31_reissue_resend.csv"}` | { "report_id": "rep-20270131-784922", "decision": "duplicate", "lines": [], "reasons": [], "resolved": [], "suppressed": |

## 사용자에게 간 메시지

_(0줄 — 아무것도 보내지 않았습니다)_

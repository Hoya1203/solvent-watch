# 실행 기록 · 02-alert

- 이벤트: `ev-02` (statement) 수신 2027-01-01T09:05:00+09:00
- 명세서: `events/statement_2026-12-31.csv`
- 판정: **🟠 경보**
- 알림 줄 수: 9

## 도구 호출

| # | 도구 | 입력 | 결과(요약) |
| --- | --- | --- | --- |
| 1 | `read_profile` | `{}` | { "source": "profile.json", "name": "김도윤", "monthly_savings_target_krw": 150000, "income": { "payday_window": [ 5, 22 ], |
| 2 | `read_statement` | `{"path": "events/statement_2026-12-31.csv"}` | { "path": "events/statement_2026-12-31.csv", "fingerprint": "a35a8c160c96140c", "period": { "start": "2026-09-01", "end" |
| 3 | `read_last_report` | `{}` | { "last_notified_report": { "report_id": "rep-20261130-6beeb7", "as_of": "2026-11-30", "forecast": { "p10_zero_date": "2 |
| 4 | `list_recurring` | `{"path": "events/statement_2026-12-31.csv"}` | { "recurring": [ { "name": "별빛마트 해운대점 급여", "sign": "in", "amount": 203500.0, "latest_amount": 196000, "cadence": "biweek |
| 5 | `simulate_60d` | `{"path": "events/statement_2026-12-31.csv"}` | { "start": "2026-12-31", "horizon_days": 60, "paths": 1200, "start_balance": 282340, "p10_zero_date": "2027-01-15", "pro |
| 6 | `compare_with_last_report` | `{"path": "events/statement_2026-12-31.csv"}` | { "report_id": "rep-20261231-a35a8c", "decision": "alert", "lines": [ "잔고가 0원에 닿기까지 46일 남았는데 이제 15일입니다 (31일 앞당겨짐, 기준 3일) |
| 7 | `propose_fix` | `{"path": "events/statement_2026-12-31.csv"}` | { "policy": "last_resort", "baseline": { "p10_zero_date": "2027-01-15", "p10_zero_in_days": 15, "p50_end": 128181, "safe |
| 8 | `write_weekly_card` | `{}` | { "card_id": "card-20270101090500", "path": "state/cards/card-20270101090500.md", "lines": 17 } |
| 9 | `draft_message` | `{"kind": "bill_date_shift", "target_key": "skt 통신요금 자동이체", "to": "SKT ` | { "draft_id": "draft-20270101090500-skt-통신요금-자동이체", "status": "draft", "preview": [ "안녕하세요. 김도윤입니다.", "" ] } |

## 경보 근거

- 잔고가 0원에 닿기까지 46일 남았는데 이제 15일입니다 (31일 앞당겨짐, 기준 3일).
- 새 정기결제로 보이는 청구가 처음 잡혔습니다: 유튜브 프리미엄 14,900원 (2026-12-03, 이번 명세서에서 처음 관측된 정기결제 후보 (1회)).
- 넷플릭스 요금이 13,500원 → 17,000원로 3,500원 올랐습니다.
- 지금 속도면 한 달에 78,210원씩 줄어듭니다. 프로필의 월 저축 목표 150,000원에 228,210원 모자랍니다.

## 사용자에게 간 메시지

```
[Solvent Watch] 잔고가 0원에 닿기까지 46일 남았는데 이제 15일입니다 (31일 앞당겨짐, 기준 3일).
· 새 정기결제로 보이는 청구가 처음 잡혔습니다: 유튜브 프리미엄 14,900원 (2026-12-03, 이번 명세서에서 처음 관측된 정기결제 후보 (1회)).
· 넷플릭스 요금이 13,500원 → 17,000원로 3,500원 올랐습니다.
· 지금 속도면 한 달에 78,210원씩 줄어듭니다. 프로필의 월 저축 목표 150,000원에 228,210원 모자랍니다.

이번 주 지출 상한 131,955원 · 60일 뒤 중간값 잔고 128,181원

준비한 다음 단계
· SKT 통신요금 자동이체 납부일을 7일 뒤(15일 → 22일)로 옮겨 급여 입금 뒤로 보냅니다. — 금액·요금제 변경 없음 (같은 금액을 며칠 늦게 냅니다)
· 변동 지출을 30% 줄여 주당 34,000원 덜 쓰기. — 오늘부터 바로 가능, 밖에서 사먹는 횟수를 줄이는 쪽

초안을 만들어 두었습니다. 보낼까요? 승인하시면 발송합니다.
```

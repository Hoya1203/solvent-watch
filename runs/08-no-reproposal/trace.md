# 실행 기록 · 08-no-reproposal

- 이벤트: `ev-08` (statement) 수신 2027-04-01T08:30:00+09:00
- 명세서: `events/statement_2027-03-31.csv`
- 판정: **🟠 경보**
- 알림 줄 수: 6

## 도구 호출

| # | 도구 | 입력 | 결과(요약) |
| --- | --- | --- | --- |
| 1 | `read_profile` | `{}` | { "source": "profile.json", "name": "이주호", "monthly_savings_target_krw": 150000, "income": { "payday_window": [ 5, 22 ], |
| 2 | `read_statement` | `{"path": "events/statement_2027-03-31.csv"}` | { "path": "events/statement_2027-03-31.csv", "fingerprint": "d89fbf4115c12fcc", "period": { "start": "2026-09-01", "end" |
| 3 | `read_last_report` | `{}` | { "last_notified_report": { "report_id": "rep-20270228-539df7", "as_of": "2027-02-28", "forecast": { "p10_zero_date": "2 |
| 4 | `list_recurring` | `{"path": "events/statement_2027-03-31.csv"}` | { "recurring": [ { "name": "손정보쌈 부산화명점 급여", "sign": "in", "amount": 203000.0, "latest_amount": 204000, "cadence": "biwee |
| 5 | `simulate_60d` | `{"path": "events/statement_2027-03-31.csv"}` | { "start": "2027-03-31", "horizon_days": 60, "paths": 1200, "start_balance": 254250, "p10_zero_date": "2027-04-13", "pro |
| 6 | `compare_with_last_report` | `{"path": "events/statement_2027-03-31.csv"}` | { "report_id": "rep-20270330-d89fbf", "decision": "alert", "lines": [ "새 정기결제로 보이는 청구가 처음 잡혔습니다: 스포티파이 프리미엄 10,900원 (202 |
| 7 | `propose_fix` | `{"path": "events/statement_2027-03-31.csv"}` | { "policy": "last_resort", "baseline": { "p10_zero_date": "2027-04-13", "p10_zero_in_days": 13, "p50_end": 93772, "safe_ |
| 8 | `write_weekly_card` | `{}` | { "card_id": "card-20270401083000", "path": "state/cards/card-20270401083000.md", "lines": 17 } |

## 경보 근거

- 새 정기결제로 보이는 청구가 처음 잡혔습니다: 스포티파이 프리미엄 10,900원 (2027-03-27, 이번 명세서에서 처음 관측된 정기결제 후보 (1회)).

## 다시 올리지 않은 제안

- 지난번 거절하신 해지 제안(부산화명 헬스클럽 자동결제)은 이번에도 다시 올리지 않았습니다.

## 사용자에게 간 메시지

```
[Solvent Watch] 새 정기결제로 보이는 청구가 처음 잡혔습니다: 스포티파이 프리미엄 10,900원 (2027-03-27, 이번 명세서에서 처음 관측된 정기결제 후보 (1회)).

이번 주 지출 상한 90,718원 · 60일 뒤 중간값 잔고 93,772원

준비한 다음 단계
· 부산화명 헬스클럽 자동결제 요금제를 절반 금액으로 낮춥니다. — 기능이 줄어듭니다
· 변동 지출을 30% 줄여 주당 34,000원 덜 쓰기. — 오늘부터 바로 가능, 밖에서 사먹는 횟수를 줄이는 쪽

지난번 거절하신 해지 제안(부산화명 헬스클럽 자동결제)은 이번에도 다시 올리지 않았습니다.
```

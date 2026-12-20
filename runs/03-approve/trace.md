# 실행 기록 · 03-approve

- 이벤트: `ev-03` (approval) 수신 2027-01-01T21:32:00+09:00
- 명세서: `-`
- 판정: **approved**
- 알림 줄 수: 2

## 도구 호출

| # | 도구 | 입력 | 결과(요약) |
| --- | --- | --- | --- |
| 1 | `read_profile` | `{}` | { "source": "profile.json", "name": "김도윤", "monthly_savings_target_krw": 150000, "income": { "payday_window": [ 5, 22 ], |
| 2 | `send_draft` | `{"draft_id": "draft-20270101090500-skt-통신요금-자동이체"}` | { "sent": true, "receipt_id": "rcpt-draft-20270101090500-skt-통신요금-자동이체", "to": "SKT 통신요금 자동이체 고객센터 1:1 문의", "subject": " |

## 승인/거절

- `send_draft` → **approve**

## 사용자에게 간 메시지

```
보냈습니다: SKT 통신요금 자동이체 고객센터 1:1 문의 · SKT 통신요금 자동이체 납부일 변경 요청
영수증 rcpt-draft-20270101090500-skt-통신요금-자동이체
```

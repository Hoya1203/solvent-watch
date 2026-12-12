# Solvent Watch

**A personal cash-flow watcher that only speaks when something actually changed.**

2026 LangChain Personal Agent Hackathon · 팀 `호야1203`

> 통장 명세서가 도착할 때마다 60일 현금흐름을 다시 계산하고, **결론이 실제로 달라졌을 때만**
> 말을 겁니다. 달라지지 않았으면 0줄로 끝납니다.

| 자료 | 위치 |
| --- | --- |
| 공개 소스 저장소 | <https://github.com/Hoya1203/solvent-watch> — 제출본 고정 커밋 `v1.0.1` |
| 10쪽 이내 설명서 | [`docs/Solvent_Watch_Guide.pdf`](docs/Solvent_Watch_Guide.pdf) · [`docs/guide.md`](docs/guide.md) |
| 3분 이내 데모 영상 (2:23) | [`submission/demo.mp4`](submission/demo.mp4) |
| 핵심 실행 기록 8건 | [`runs/`](runs) — 각 `trace.json` / `trace.md` / `notify.md` |
| 구조도 | [`docs/architecture.svg`](docs/architecture.svg) |

이 저장소가 제출본과 같은 내용입니다. 제출본 ZIP 루트의 `SOLVENT_WATCH_COMMIT.txt`에
고정 커밋 해시(`v1.0.1`)가 적혀 있습니다.

---

## 왜 만들었나

이주호 님은 아르바이트생입니다. 급여는 6일·21일 전후로 두 번 들어오지만 하루이틀 밀리고,
용돈은 날짜가 들쭉날쭉합니다. 고정 지출은 통신비(15일)·넷플릭스(8일)·쿠팡와우(20일)·
헬스장(5일). 명세서가 올 때마다 통장 앱을 열어 반복 결제를 손으로 표시하고 다음 급여일까지
쓸 돈을 암산합니다 — 30분, 매번, 바뀐 게 없어도.

개인 에이전트가 실패하는 방식은 대개 말을 안 해서가 아니라 **매일 비슷한 말을 해서**입니다.
그래서 이 작품은 "언제 말하지 않을지"를 먼저 정했습니다.

## 8개 장면 (실제 실행 기록)

| # | 장면 | 판정 | 알림 |
| --- | --- | --- | --- |
| 1 | 첫 명세서 도착 | 기준선 저장 | **0줄** |
| 2 | 새 구독 + 요금 인상 + 위험일 31일 앞당김 | 경보 | 9줄 (+납부일 변경 초안) |
| 3 | 사용자가 초안 발송 승인 | 실행 | 영수증 1건 |
| 4 | 위험일 28일 늦춰짐 | 해결 | 1줄 |
| 5 | 은행이 같은 달을 적요만 고쳐 재발급 | 침묵 | **0줄** |
| 6 | 같은 파일 재도착 | 중복 | **0줄** |
| 7 | 방학으로 급여 감소 → 해지 제안 | 경보 | 7줄 → 사용자 **거절** 기록 |
| 8 | 새 구독 등장, 거절한 해지는 다시 묻지 않음 | 경보 | 6줄 |

`runs/05-silence/notify.md`는 **0바이트 파일**입니다. 침묵도 산출물입니다.

## 빠른 시작

```bash
git clone https://github.com/Hoya1203/solvent-watch.git && cd solvent-watch
# 또는 제출본 ZIP으로: unzip solvent-watch-submission.zip && cd solvent-watch
pip install -r requirements.txt
python -m solvent_watch demo     # 8개 장면을 빈 상태에서 다시 실행 (약 2분)
python -m pytest -q              # 58개 테스트 (약 1분)
```

API 키가 필요 없습니다. 판단은 결정적 로컬 정책 모델(`solvent_watch/policy_model.py`)이
수행하고, 아래처럼 실제 LLM으로 같은 하네스를 돌릴 수도 있습니다.

```bash
SOLVENT_MODEL=anthropic:claude-sonnet-4-5 ANTHROPIC_API_KEY=... python -m solvent_watch demo
```

## 어떻게 동작하나

```
events/*.csv ──▶ 이벤트 수신기(runner) ──▶ create_deep_agent 그래프
                                              │
        ┌─────────────────────────────────────┴────────────────────────────┐
        │ read_profile → read_statement → read_last_report → list_recurring │
        │ → simulate_60d → compare_with_last_report(diff gate)              │
        │ → propose_fix → write_weekly_card → draft_message                 │
        │ → send_draft / cancel_subscription  ← interrupt_on (승인 게이트)   │
        └─────────────────────────────────────┬────────────────────────────┘
                                              ▼
                         state/ (보고서·결정·초안·영수증) + runs/<id>/trace.*
```

| 도구 | 종류 | 역할 |
| --- | --- | --- |
| `read_profile` | 읽기 | 저축 목표·선호·침묵 기준 |
| `read_statement` | 읽기 | 명세서 **원문** 파싱(기간·행 수·못 읽은 행·앞뒤 거래) |
| `read_last_report` | 읽기 | 사용자가 마지막으로 본 보고서 |
| `list_recurring` | 읽기 | 반복 결제·소득과 근거(간격·금액·신뢰도) |
| `simulate_60d` | 계산 | 1,200경로 p10·중간값·0원 도달일·이번 주 상한 |
| `compare_with_last_report` | 판단 | 변화 판정기 — 말할지 말지 |
| `propose_fix` | 계산 | 가장 싼 해결책 탐색(선호·주당 하한 반영) |
| `write_weekly_card` | 로컬 쓰기 | 이번 주 상한 카드 |
| `draft_message` | 로컬 쓰기 | 나갈 메시지 초안(아직 발송 아님) |
| `send_draft` | **승인 필요** | 초안 발송 |
| `cancel_subscription` | **승인 필요** | 구독 해지 요청 |

### 판단 규칙

| 조건 | 결과 |
| --- | --- |
| 명세서 내용 지문이 이미 처리한 것과 같음 | 중복 — 재계산 없음, 0줄 |
| 비교할 이전 보고 없음 | 기준선 저장, 0줄 |
| 0원 도달까지 남은 날이 **3일 이상** 줄어듦 | 경보 |
| 커밋 성격 청구가 처음 관측됨 | 경보(이후 반복 없음) |
| 반복 결제가 **1,000원 & 3%** 이상 인상 | 경보 |
| 월 저축 속도가 프로필 목표(15만 원) 새로 미달 | 경보 |
| 이전 위험 사라짐 | 해결 한 줄 |
| 그 밖의 모든 경우 | **0줄** |

위험은 달력 날짜가 아니라 **남은 일수**로 비교하고, 시뮬레이션 난수는 실행 시점이 아니라
**절대 날짜**에 고정했습니다. 명세서가 일주일 늦게 도착해도 판정기가 없는 변화를 만들지
않도록 하기 위해서입니다.

### 개인화

`profile.json`(숫자)과 `AGENTS.md`(Deep Agents 메모리, 사람) 두 곳에 사용자가 있습니다.

| 값을 바꾸면 | 행동이 이렇게 바뀝니다 |
| --- | --- |
| `subscription_cancel: last_resort → allowed` | 같은 명세서에서 첫 제안이 납부일 변경 → **해지**로 |
| `weekly_cap_floor_krw: 70000 → 500000` | 지출 상한 제안이 사라짐(그 아래로는 못 산다고 했으므로) |
| `silence.zero_date_shift_days: 3 → 10` | 3~9일 변화는 침묵 |
| `monthly_savings_target_krw: 150000 → 0` | 저축 목표 경보 규칙 자체가 사라짐 |

### 통제와 추적

- `interrupt_on={"send_draft": True, "cancel_subscription": True}` — 승인 전 실행 없음
- 승인 1건 = `state/receipts/` 영수증 1건, 거절은 `state/decisions.jsonl`에 사유까지 기록
- 해지처럼 되돌리기 어려운 제안은 거절 후 60일 동안 다시 묻지 않음
- 실행마다 `runs/<id>/trace.json` (LangSmith run 스키마), `trace.md`, `notify.md`
- `LANGCHAIN_TRACING_V2=true` + `LANGSMITH_API_KEY`면 같은 실행이 LangSmith로도 올라감

## 저장소 구조

```
solvent_watch/          에이전트 (agent, tools, gate, planner, forecast, ledger, trace, runner)
  policy_model.py       API 키 없이 재현되는 결정적 정책 모델
events/                 예제 명세서 6종 (합성 데이터, 고정 시드)
runs/                   8건 실행 기록 + final-state(결정·영수증·초안)
docs/                   설명서(md/pdf/html), 구조도(svg)
submission/             demo.mp4
scripts/                make_example_data.py · build_docs.py · make_demo_video.py
tests/                  58개 테스트
profile.json AGENTS.md  사용자 프로필과 메모리
```

## 기존 자산과 새로 구현한 범위

- **재사용**: Solvent v1 (`Hoya1203/solvent-cashflow`, MIT) — 관대한 CSV 리더, 14개 카테고리
  분류 체계, 간격 기반 반복 결제 탐지, 1,200경로 몬테카를로·공통난수 설계. Python으로 이식.
- **신규**: Deep Agents 하네스와 11개 도구, 이벤트 수신기, **변화 판정기**(상대 위험일 비교·
  중복 지문·새 구독/인상 임계·해결 1줄), 프로필 기반 개인화와 저축 목표 규칙, 해지 쿨다운,
  승인 게이트·영수증, 달력 고정 난수, LangSmith 스키마 트레이스, 58개 테스트.

## 알려진 한계

- 예제 명세서는 실제 계좌가 아닌 **합성 데이터**입니다(`scripts/make_example_data.py`, 고정 시드).
- `LocalEffectAdapter`는 실제 발송·해지 대신 영수증을 남깁니다. 실배포 시 어댑터 교체 필요.
- 기본 경로는 로컬 정책 모델입니다(키 없이 재현 우선). 실제 LLM 경로는 같은 그래프에서 동작.
- 현금 거래·카드 할부·공동 지출·마이너스 통장은 모델에 없습니다.
- 알림 채널은 파일/CLI입니다. 카카오톡·메일 발송은 어댑터로 붙일 수 있습니다.

## 라이선스

MIT. Solvent v1(`Hoya1203/solvent-cashflow`) 코드와 설계를 재사용했으며, 원저작자는 본
저장소와 동일합니다.

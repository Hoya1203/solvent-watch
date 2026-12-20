# Solvent Watch

**변화가 있을 때만 말하는 개인 현금흐름 감시자**

2026 LangChain Personal Agent Hackathon · 팀 `호야1203`

> 통장 명세서가 도착할 때마다 60일 현금흐름을 다시 계산하고, **결론이 실제로 달라졌을 때만** 말을 겁니다.
> 달라지지 않았으면 0줄로 끝납니다.

| 자료 | 위치 |
| --- | --- |
| 공개 소스 저장소 | <https://github.com/Hoya1203/solvent-watch> — 제출본 고정 태그 `v1.1.0` (전체 해시는 ZIP 루트 `SOLVENT_WATCH_COMMIT.txt`) |
| 설명서 (10쪽 PDF) | [`docs/Solvent_Watch_Guide.pdf`](docs/Solvent_Watch_Guide.pdf) · [`docs/guide.md`](docs/guide.md) |
| 시연 영상 (2:34, 음성 해설·자막) | [`submission/demo.mp4`](submission/demo.mp4) · 대본 [`submission/narration.json`](submission/narration.json) |
| 핵심 실행 기록 8건 | [`runs/`](runs) — 각 `trace.json` / `trace.md` / `notify.md` |
| 검증 세트 30건 | [`eval/cases.json`](eval/cases.json) · 결과 [`eval/results.json`](eval/results.json) |
| 구조도 | [`docs/architecture.svg`](docs/architecture.svg) · [`docs/flow.svg`](docs/flow.svg) |
| 화면 캡처 | [`docs/shots/`](docs/shots) — 실제 CLI 출력과 산출물에서 렌더링 |
| 제출 메타데이터 | [`submission.json`](submission.json) |

예제 인물 김도윤과 거래처·금액은 모두 가상의 합성 데이터이며 실제 계좌가 아닙니다. 이 저장소가 제출본과
같은 내용입니다.

---

## 개요

Solvent Watch는 한 사람의 통장 명세서를 받아 60일 현금흐름을 다시 계산하고, 사용자가 마지막으로 본 보고서와
비교해 결론이 실제로 달라졌을 때만 말을 거는 개인 에이전트입니다. 변화가 없으면 아무 메시지도 보내지 않고
0줄로 끝납니다. 말할 때는 이번 주 지출 상한 카드와 승인만 하면 나가는 초안을 함께 준비합니다.

| 항목 | 내용 |
| --- | --- |
| 주요 기능 | 명세서 변화 감시, 60일 현금흐름 시뮬레이션, 주간 지출 상한 카드, 납부일 변경·구독 해지 초안 |
| 변화 감시 | 0원 도달일이 3일 이상 앞당겨지거나 새 정기결제·요금 인상·저축 목표 미달이 처음 잡힐 때만 알림. 이전 위험이 사라지면 해결 한 줄 |
| 통제 | `send_draft`, `cancel_subscription`은 `interrupt_on` 승인 게이트 뒤에 있음. 거절한 제안은 60일 동안 다시 올리지 않음 |
| 기반 기술 | LangChain Deep Agents(`create_deep_agent`), LangGraph, LangSmith run 스키마 기록, 결정적 로컬 정책 모델 |
| 검증 | 검증 세트 30/30 일치(판정 17, 개인화 5, 예제 8장면 8), 자동 테스트 59개 통과 |

## 빠른 시작

```bash
git clone https://github.com/Hoya1203/solvent-watch.git && cd solvent-watch
# 또는 제출본 ZIP으로: unzip solvent-watch-submission.zip && cd solvent-watch
pip install -r requirements.txt
python -m solvent_watch demo     # 8개 장면을 빈 상태에서 다시 실행
python -m solvent_watch report   # runs/index.json 요약 출력
python eval/run_eval.py          # 검증 세트 30/30 실행
python -m pytest -q              # 자동 테스트 59개
```

API 키가 필요 없습니다. 판단은 결정적 로컬 정책 모델(`solvent_watch/policy_model.py`)이 수행하고,
아래처럼 실제 LLM이나 LangSmith 추적으로 같은 하네스를 돌릴 수도 있습니다.

```bash
SOLVENT_MODEL=anthropic:claude-sonnet-4-5 ANTHROPIC_API_KEY=... python -m solvent_watch demo
LANGCHAIN_TRACING_V2=true LANGSMITH_API_KEY=... python -m solvent_watch demo
```

## 서비스 구성

```
events/*.csv ──▶ 이벤트 수신기(runner) ──▶ create_deep_agent 그래프
                                             │
   ┌─────────────────────────────────────────┴─────────────────────────────┐
   │ read_profile → read_statement → read_last_report → list_recurring     │
   │ → simulate_60d → compare_with_last_report (변화 판정기)               │
   │ → propose_fix → write_weekly_card → draft_message                     │
   │ → send_draft / cancel_subscription  ← interrupt_on (승인 게이트)      │
   └─────────────────────────────────────────┬─────────────────────────────┘
                                             ▼
                   state/ (보고서·결정·초안·영수증) + runs/<id>/trace.*
```

| 구성 요소 | 역할 | 코드 |
| --- | --- | --- |
| 이벤트 수신기 | 이벤트 JSON을 읽어 그래프 실행, 승인 응답이 있으면 재개, 기록과 알림 저장 | `runner.py`, `scenarios.py` |
| Deep Agents 하네스 | `create_deep_agent`로 계획·도구 호출·관찰 루프, memory, FilesystemBackend, interrupt_on, checkpointer 구성 | `agent.py` |
| 도구 11개 | 읽기 4, 판단 1(변화 판정기), 계산 2, 로컬 쓰기 2, 승인 필요 2 | `tools.py`, `gate.py`, `planner.py` |
| 정책 모델 | API 키 없이 재현되는 LocalPolicyModel. `SOLVENT_MODEL`로 실제 LLM 사용 | `policy_model.py` |
| 상태 저장소 | reports·notified(비교 기준), processed(명세서 지문), decisions(승인·거절), outbox·receipts | `store.py` |
| 실행 기록 | LangSmith run 스키마(`trace.json`), `trace.md`, `notify.md` | `trace.py` |

## 화면과 실행 흐름

| 화면 | 파일 |
| --- | --- |
| 실제 CLI 실행 출력 (02-alert) | [`docs/shots/terminal_alert.jpg`](docs/shots/terminal_alert.jpg) |
| 알림 카드 (notify.md) | [`docs/shots/notify_alert.jpg`](docs/shots/notify_alert.jpg) |
| 침묵 화면 (0바이트 notify.md) | [`docs/shots/silence.jpg`](docs/shots/silence.jpg) |
| 주간 카드·승인 게이트 | [`docs/shots/weekly_card.jpg`](docs/shots/weekly_card.jpg), [`docs/shots/approval.jpg`](docs/shots/approval.jpg) |

12월 명세서(02-alert) 한 건에서 실제 실행 기록(`runs/02-alert/trace.json`)이 지나간 순서입니다.

1. `read_profile` — 목표(월 15만 원 저축)와 선호(구독 해지는 마지막 수단)
2. `read_statement` — 12월 명세서 원문: 131행, 2026-09-01~12-31
3. `read_last_report` — 11월 30일 기준선: 0원 도달까지 46일
4. `list_recurring` — 고정 지출 4건, 소득 2건, 새 구독 후보 1건
5. `simulate_60d` — 1,200경로: 이제 0원 도달까지 15일
6. `compare_with_last_report` — 판정 `alert` (31일 앞당겨짐, 새 구독, 인상, 저축 목표 미달)
7. `propose_fix` — 납부일 변경(15일→22일) / 지출 상한 / 요금제 하향
8. `write_weekly_card` — 이번 주 상한 131,955원 카드
9. `draft_message` → `send_draft`(승인 대기)

## 변화 감시 기능

| # | 조건 | 결과 |
| --- | --- | --- |
| 1 | 명세서 내용 지문이 이미 처리한 것과 같음 | 중복 — 재계산 없음, 0줄 |
| 2 | 비교할 이전 보고 없음 | 기준선 저장, 0줄 (이미 30일 안에 0원이고 확률 50% 이상이면 경보) |
| 3 | 0원 도달까지 남은 날이 **3일 이상** 줄어듦 | 경보 |
| 4 | 커밋 성격의 청구가 처음 관측됨 | 경보 (이후 반복 없음) |
| 5 | 반복 결제가 **1,000원 & 3%** 이상 인상 | 경보 |
| 6 | 월 저축 속도가 프로필 목표(15만 원) 미달로 새로 떨어짐 | 경보 (프로필이 켠 규칙) |
| 7 | 이전에 보고한 위험이 사라짐 | 해결 한 줄 |
| 8 | 그 밖의 모든 경우 | 0줄 |

위험은 달력 날짜가 아니라 남은 일수로 비교하고, 시뮬레이션 난수는 실행 시점이 아니라 절대 날짜에 고정했습니다.

## Deep Agents 활용

| 기능 | 적용 내용 | 코드 |
| --- | --- | --- |
| `create_deep_agent` | 계획·도구 호출·관찰 루프, 미들웨어(HumanInTheLoopMiddleware 포함), 체크포인터 | `agent.py` |
| `tools` 11개 | 읽기 4, 판단 1, 계산 2, 로컬 쓰기 2, 승인 필요 2 | `tools.py` |
| `memory` | `memory=["AGENTS.md"]` — 사용자 말투·선호·고정 지출을 시스템 프롬프트에 넣음 | `agent.py`, `AGENTS.md` |
| `FilesystemBackend` | 저장소의 실제 파일에서 읽고 `state/` 아래에 씀 | `agent.py` |
| `interrupt_on` | `send_draft`·`cancel_subscription`은 승인 전 실행 금지, checkpointer가 대기 상태 보존 | `agent.py`, `runner.py` |
| LangSmith 추적 | `graph.invoke` config에 `run_name`·`tags`·`metadata` 전달, `trace.py`가 LangSmith run 스키마로 저장. `LANGCHAIN_TRACING_V2=true`면 같은 실행이 LangSmith로 전송 | `runner.py`, `trace.py` |
| 모델 교체 | 기본 `LocalPolicyModel`, `SOLVENT_MODEL`을 지정하면 `init_chat_model`로 실제 LLM 실행 | `agent.py`, `policy_model.py` |

서브에이전트나 스킬은 사용하지 않았고, 명시적인 변화 판정기와 승인 게이트에 통제를 집중했습니다.

## 대표 사례

김도윤(가상 인물)은 급여가 매달 6일과 21일 전후로 들어오는 대학생입니다. 12월 명세서에서 유튜브 프리미엄
14,900원이 새로 잡혔고 넷플릭스가 13,500원에서 17,000원으로 올랐으며, 0원 도달일이 46일에서 15일로
31일 앞당겨졌습니다. 에이전트는 네 가지 근거로 경보 9줄을 보내고, 이번 주 지출 상한 131,955원 카드와
SKT 통신요금 납부일을 15일에서 22일로 옮기는 초안을 승인 대기로 남겼습니다. 승인(03-approve) 뒤 실행
영수증 1건이 생겼고, 거절한 해지 제안(07-reject)은 08-no-reproposal에서 다시 나오지 않았습니다.

## 알림 판단과 통제

- `interrupt_on={"send_draft": True, "cancel_subscription": True}` — 승인 전 실행 없음
- 승인 1건 = `state/receipts/` 영수증 1건, 거절은 `state/decisions.jsonl`에 사유까지 기록
- 해지처럼 되돌리기 어려운 제안은 거절 후 60일 동안 다시 묻지 않음
- 실행마다 `runs/<id>/trace.json`(LangSmith run 스키마), `trace.md`, `notify.md`
- 침묵한 실행(01-baseline, 05-silence, 06-duplicate)의 `notify.md`는 0바이트

## 개인화와 판단 정확성

| 값을 바꾸면 | 행동이 이렇게 바뀝니다 |
| --- | --- |
| `preferences.subscription_cancel`: `last_resort → allowed` | 같은 명세서에서 첫 제안이 납부일 변경 → **해지**로 |
| `preferences.weekly_cap_floor_krw`: 70,000 → 500,000 | 지출 상한 제안이 후보에서 사라짐 |
| `silence.zero_date_shift_days`: 3 → 10 | 3~9일 앞당겨진 변화는 침묵 |
| `monthly_savings_target_krw`: 150,000 → 0 | 저축 목표 경보 규칙 자체가 사라짐 |
| `AGENTS.md` 메모리 | 시스템 프롬프트와 초안 문구가 바뀜 |

검증 세트는 `eval/cases.json`에 30건(판정 17, 개인화 5, 예제 8장면 8)이 있으며 `python eval/run_eval.py`가
실제 `gate.evaluate`·`planner.propose`·`runs/index.json`을 실행해 `eval/results.json`을 씁니다. 테스트 59개는
명세서 파싱 7, 반복 결제·급여 탐지 8, 시뮬레이션 6, 변화 판정기 11, 해결책 탐색 9, 실제 그래프 8장면 11,
프로필·결정 저장소 8, 검증 세트 1입니다.

## 저장소 구조

```
solvent_watch/          에이전트 (agent, tools, gate, planner, forecast, ledger, trace, runner)
  policy_model.py       API 키 없이 재현되는 결정적 정책 모델
events/                 예제 명세서 7개 파일 (합성 데이터, 고정 시드)
runs/                   8건 실행 기록 + final-state(결정·영수증·초안)
eval/                   검증 세트 30건(cases.json), 실행기(run_eval.py), 결과(results.json)
docs/                   10쪽 설명서(pdf/md/html), 구조도·절차도(svg), shots/(화면 캡처)
submission/             demo.mp4, narration.json, narration.review.md
scripts/                make_example_data.py · make_screens.py · build_docs.py · make_demo_video.py
tests/                  59개 테스트
profile.json AGENTS.md  사용자 프로필과 메모리
```

## 기존 자산과 새로 구현한 범위

- **재사용**: Solvent v1 (`Hoya1203/solvent-cashflow`, MIT) — 관대한 CSV 리더, 14개 카테고리 분류 체계,
  간격 기반 반복 결제 탐지, 1,200경로 몬테카를로·공통난수 설계, "가장 싼 해결책" 탐색 개념을 Python으로 이식.
- **신규**: Deep Agents 하네스와 11개 도구, 이벤트 수신기, 변화 판정기(상대 위험일 비교·중복 지문·새
  구독/인상 임계·해결 한 줄), 프로필 기반 개인화와 저축 목표 규칙, 해지 쿨다운과 거절 기록, 승인 게이트와
  영수증, 달력 고정 난수, LangSmith 스키마 트레이스, 검증 세트 30건과 테스트 59개.

## 재현

```bash
git clone https://github.com/Hoya1203/solvent-watch.git && cd solvent-watch
pip install -r requirements.txt
python -m solvent_watch demo        # 8개 장면을 빈 상태에서 다시 실행
python -m solvent_watch report      # runs/index.json 요약 출력
python eval/run_eval.py             # 검증 세트 30/30
python -m pytest -q                 # 자동 테스트 59개
python scripts/make_screens.py      # 화면 캡처 재생성 (playwright, markdown)
python scripts/build_docs.py        # 10쪽 설명서 PDF 재생성 (playwright)
python scripts/make_demo_video.py   # 시연 영상 재생성 (ffmpeg, speech TTS, Pillow)
```

## 알려진 한계

- **데이터**: 예제 명세서는 실제 계좌가 아니라 가상 인물 김도윤에 맞춘 합성 데이터입니다
  (`scripts/make_example_data.py`, 고정 시드). 판정 로직은 실데이터 형식만 맞으면 그대로 동작합니다.
- **외부 효과**: `LocalEffectAdapter`는 실제 발송·해지 대신 수신자·본문·시각을 영수증으로 남깁니다.
- **모델**: 기본 경로는 API 키 없이 재현되는 로컬 정책 모델입니다. 실제 LLM 경로는 같은 하네스에 연결되어
  있지만, 이 제출본의 실행 기록 8건은 로컬 경로로 만들었습니다.
- **모델링**: 현금 거래, 공동 지출, 카드 할부, 마이너스 통장은 모델에 없습니다.
- **알림 채널**: 파일과 명령줄 출력입니다. 카카오톡·메일 발송은 어댑터 교체로 붙일 수 있습니다.
- **검증 범위**: 검증 세트 30건과 정답은 자체 작성했습니다. 실제 사용자 명세서에 대한 정확도와 LangSmith 웹
  UI 화면은 확인하지 않았습니다.

## 라이선스

MIT. Solvent v1(`Hoya1203/solvent-cashflow`) 코드와 설계를 재사용했으며, 원저작자는 본 저장소와 동일합니다.

# Solvent Watch

**변화가 있을 때만 말하는 개인 현금흐름 감시자**

> 이 문서는 10쪽 설명서 `docs/Solvent_Watch_Guide.pdf`의 Markdown 원문입니다. PDF는 `scripts/build_docs.py`가
> 생성하며, 화면 캡처는 `scripts/make_screens.py`가 실제 CLI 출력·산출물에서 렌더링합니다.

| 항목 | 내용 |
| --- | --- |
| 작품명 | Solvent Watch (솔벤트 워치) |
| 팀명 | 호야1203 (개인 참가) |
| 대상 | 아르바이트 급여일이 불규칙한 대학생 1인 — 예제 인물 김도윤(가상) |
| 핵심 기능 | 명세서 변화 감시, 60일 현금흐름 전망, 주간 지출 상한 카드, 승인 게이트 |
| 기반 | LangChain Deep Agents, LangGraph, LangSmith run 스키마 |
| 저장소 | https://github.com/Hoya1203/solvent-watch — 제출본 고정 태그 `v1.1.0` |

본 산출물은 LangChain KR(랭체인코리아)이 주최하고 AIFactory(인공지능팩토리)가 주관하는 “2026 LangChain
Personal Agent Hackathon”에 제출하기 위해 작성했습니다. 예제 인물, 거래처와 금액은 모두 가상의 합성
데이터이며 실제 계좌가 아닙니다.

## 1. 개요

Solvent Watch는 한 사람의 통장 명세서를 받아 60일 현금흐름을 다시 계산하고, 사용자가 마지막으로 본
보고서와 비교해 결론이 실제로 달라졌을 때만 말을 거는 개인 에이전트입니다. 변화가 없으면 아무 메시지도
보내지 않고 0줄로 끝납니다. 말할 때는 이번 주 지출 상한 카드와 승인만 하면 나가는 초안을 함께 준비합니다.

### 서비스 개요

| 항목 | 내용 |
| --- | --- |
| 주요 기능 | 명세서 변화 감시, 60일 현금흐름 시뮬레이션, 주간 지출 상한 카드, 납부일 변경·구독 해지 초안 |
| 변화 감시 | 0원 도달일이 3일 이상 앞당겨지거나 새 정기결제·요금 인상·저축 목표 미달이 처음 잡힐 때만 알림. 이전 위험이 사라지면 해결 한 줄 |
| 통제 | `send_draft`와 `cancel_subscription`은 `interrupt_on` 승인 게이트 뒤에 있음. 거절한 제안은 60일 동안 다시 올리지 않음 |
| 기반 기술 | LangChain Deep Agents(`create_deep_agent`), LangGraph, LangSmith run 스키마 기록, 결정적 로컬 정책 모델 |
| 제출 대회 | 2026 LangChain Personal Agent Hackathon |
| 실행 방법 | `pip install -r requirements.txt && python -m solvent_watch demo` |

### 대회 주제

> 내가 매번 묻지 않아도 무엇을 해야 하는지 알아차리고, 실제로 도움이 되는 다음 단계까지 준비할 수 있는가?

- 감지: 도착한 명세서를 사용자가 마지막으로 본 보고서와 비교해 임계를 넘는 변화만 식별합니다.
- 다음 단계: 주간 지출 상한 카드와 납부일 변경 초안을 만들어 사용자 승인 대기 상태로 멈춥니다.

### 요구 사항별 구현 내용

| 요구 사항 | 구현 내용 | 쪽 |
| --- | --- | --- |
| 사용자 | 급여일이 불규칙한 1인. 월 저축 목표 15만 원, 구독 해지는 마지막 수단, 침묵 기준 3일을 profile.json과 AGENTS.md에 설정 | 2, 5, 9 |
| 입력 | events/ 명세서 CSV와 승인 응답 JSON. 러너가 로컬 이벤트를 재생하고 같은 명령이 모든 장면을 처리 | 3, 4 |
| 판단 | Deep Agents가 읽기 도구 4개와 simulate_60d·compare_with_last_report로 원문과 이전 상태를 확인 | 6, 7 |
| 결과 | 주간 지출 상한 카드(state/cards), 납부일 변경 초안(state/outbox), 경보·해결·침묵 알림 | 4, 7 |
| 통제 | interrupt_on으로 두 외부 도구를 막음. 승인 1건이 실행 영수증 1건. 거절은 기록되고 재제안 금지 | 8 |
| 기록 | 실행마다 trace.json(LangSmith 스키마), trace.md, notify.md. 침묵이면 notify.md 0바이트 | 4, 6, 10 |

### 결과 요약

- 검증 세트 30/30 일치(판정 17/17, 개인화 5/5, 예제 8장면 8/8) — 자체 작성
- 자동 테스트 59개 통과
- 실행 기록 8건 — 경보 3, 해결 1, 승인 실행 1, 기준선 1, 침묵 1, 중복 1
- 0줄 침묵 실행 3건의 notify.md 크기 0바이트

## 2. 서비스 구성

Solvent Watch는 Python 패키지 하나와 로컬 파일 저장소로 구성했습니다. 이벤트가 도착하면 이벤트 수신기가
Deep Agents 그래프를 실행하고, 에이전트는 도구로 프로필·명세서 원문·이전 보고서를 확인한 뒤 변화 판정기로
말할지 말지를 정합니다. 외부로 나가는 두 도구는 승인 게이트에서 멈춥니다.

구조도: `docs/architecture.svg` (PDF 3쪽)

| 구성 요소 | 역할 | 코드 |
| --- | --- | --- |
| 이벤트 수신기 | 이벤트 JSON을 읽어 그래프를 실행하고, 승인 응답이 있으면 재개. 실행 기록과 알림 파일을 저장 | runner.py, scenarios.py |
| Deep Agents 하네스 | create_deep_agent로 계획·도구 호출·관찰 루프, memory, FilesystemBackend, interrupt_on, checkpointer 구성 | agent.py |
| 도구 11개 | 읽기 4, 판단 1(변화 판정기), 계산 2(시뮬레이션·해결책 탐색), 로컬 쓰기 2(카드·초안), 승인 필요 2 | tools.py, gate.py, planner.py |
| 정책 모델 | API 키 없이 재현되는 결정적 LocalPolicyModel. SOLVENT_MODEL을 지정하면 같은 그래프를 실제 LLM으로 실행 | policy_model.py |
| 상태 저장소 | reports·notified(비교 기준), processed(명세서 지문), decisions(승인·거절), outbox·receipts | store.py |
| 실행 기록 | LangSmith run 스키마(trace.json), trace.md, notify.md | trace.py |

## 3. 화면과 실행 흐름

에이전트는 명령줄에서 실행하고, 사용자에게 보이는 것은 알림 메시지와 주간 카드입니다.

- `docs/shots/terminal_alert.jpg` — 실제 CLI 실행 출력 (02-alert)
- `docs/shots/notify_alert.jpg` — runs/02-alert/notify.md 알림 카드
- `docs/shots/silence.jpg` — wc -c runs/*/notify.md와 05-silence 침묵 화면

12월 명세서(02-alert)에서 실제 실행 기록(`runs/02-alert/trace.json`)이 지나간 도구 호출 순서입니다.

1. read_profile
2. read_statement
3. read_last_report
4. list_recurring
5. simulate_60d
6. compare_with_last_report
7. propose_fix
8. write_weekly_card
9. draft_message → 승인 대기(send_draft)

## 4. 변화 감시 기능

### 필요성

- 급여일이 하루이틀 밀리고 용돈 날짜가 들쭉날쭉해 매 명세서마다 같은 계산을 다시 해야 합니다.
- 새 구독, 조용히 오른 요금, 잔고가 바닥나는 날이 사흘 앞당겨진 사실은 명세서를 훑는 것만으로 잘 보이지 않습니다.
- 변화가 없을 때도 말을 걸면 사용자는 알림을 무시하게 되므로, 침묵을 기본값으로 두었습니다.

### 도입 전후 비교

| 상황 | 도입 전 | 도입 후 |
| --- | --- | --- |
| 명세서 도착 | 통장 앱을 열어 30분 동안 반복 결제와 잔고를 계산 | 변화가 없으면 아무것도 하지 않고 0줄로 기록 |
| 새 구독·요금 인상 | 우연히 발견하거나 몇 달 뒤 발견 | 처음 잡힌 명세서에서 한 번만 경보 |
| 잔고 위험 | 체감으로 판단 | 1,200경로 시뮬레이션의 하위 10%가 0원에 닿는 날로 판단 |
| 할 일 | “아껴 써야겠다”는 다짐 | 이번 주 지출 상한 금액과 납부일 변경 초안 |
| 거절한 제안 | 다음 알림에서 같은 제안이 다시 나옴 | 거절 사유를 기록하고 60일 동안 다시 묻지 않음 |

처리 절차도: `docs/flow.svg` (PDF 5쪽)

## 5. Deep Agents 활용

| 기능 | 적용 내용 | 코드 |
| --- | --- | --- |
| create_deep_agent | 계획·도구 호출·관찰 루프와 미들웨어 스택(HumanInTheLoopMiddleware 포함), 체크포인터 구성 | agent.py |
| tools 11개 | 읽기 read_profile·read_statement·read_last_report·list_recurring, 판단 compare_with_last_report, 계산 simulate_60d·propose_fix, 로컬 쓰기 write_weekly_card·draft_message, 승인 필요 send_draft·cancel_subscription | tools.py |
| memory | `memory=["AGENTS.md"]`로 사용자 말투·선호·고정 지출을 시스템 프롬프트에 넣음 | agent.py, AGENTS.md |
| FilesystemBackend | 저장소의 실제 파일에서 프로필과 명세서를 읽고 카드와 초안을 state/ 아래에 씀 | agent.py |
| interrupt_on | `GATED_TOOLS = {"send_draft": True, "cancel_subscription": True}`. 승인 전까지 도구가 실행되지 않고 checkpointer가 대기 상태를 보존 | agent.py, runner.py |
| LangSmith 추적 | graph.invoke config에 run_name·tags·metadata를 넘기고 trace.py가 run_type·inputs·outputs·child_runs를 LangSmith 스키마로 저장. `LANGCHAIN_TRACING_V2=true`면 같은 실행이 LangSmith로 전송 | runner.py, trace.py |
| 모델 교체 | 기본 LocalPolicyModel은 결정적이며 API 키가 필요 없음. SOLVENT_MODEL을 지정하면 init_chat_model로 같은 그래프를 실제 LLM으로 실행 | agent.py, policy_model.py |

서브에이전트나 스킬은 사용하지 않았고, 명시적인 변화 판정기와 승인 게이트에 통제를 집중했습니다.

## 6. 대표 사례

예제 가운데 12월 명세서 한 건을 처음부터 끝까지 설명합니다.

- 사용자: 김도윤(가상 인물). 급여가 매달 6일과 21일 전후로 두 번 들어오는 대학생. 월 15만 원 저축이 목표이고 구독 해지는 마지막 수단.
- 입력: 12월 명세서(131행, 2026-09-01~12-31). 유튜브 프리미엄 14,900원이 새로 잡혔고 넷플릭스가 13,500원에서 17,000원으로 올랐습니다.
- 판단: 0원 도달일이 46일에서 15일로 31일 앞당겨짐, 새 정기결제 첫 관측, 넷플릭스 인상, 월 저축 목표 미달의 4가지 근거로 경보.
- 결과: 경보 9줄, 이번 주 지출 상한 131,955원 카드, SKT 통신요금 납부일을 15일에서 22일로 옮기는 초안(승인 대기).

화면: `docs/shots/weekly_card.jpg`, `docs/shots/approval.jpg` (PDF 7쪽)

## 7. 알림 판단과 통제

### 판단 규칙

| 조건 | 결과 |
| --- | --- |
| 명세서 내용 지문이 이미 처리한 것과 같음 | 중복 — 다시 계산하지 않고 0줄 |
| 비교할 이전 보고가 없음 | 기준선 저장, 0줄 (이미 30일 안에 0원이고 확률 50% 이상이면 경보) |
| 0원 도달까지 남은 날이 3일 이상 줄어듦 | 경보 |
| 커밋 성격의 청구가 처음 관측됨 | 경보 (이후 같은 건은 반복하지 않음) |
| 반복 결제가 1,000원 & 3% 이상 인상 | 경보 |
| 월 저축 속도가 프로필 목표(15만 원) 미달로 새로 떨어짐 | 경보 (프로필이 켠 규칙) |
| 이전에 보고한 위험이 사라짐 | 해결 한 줄 |
| 그 밖의 모든 경우 | 0줄 |

### 통제

- interrupt_on으로 send_draft와 cancel_subscription을 막습니다. 에이전트가 호출하면 그래프가 실행 직전에 멈추고 checkpointer가 대기 상태를 보존합니다.
- 승인 1건은 실행 영수증 1건과 짝을 이룹니다. 승인 없는 자동 발송 경로는 코드에 없습니다.
- 거절하면 도구는 실행되지 않고 사유가 decisions.jsonl에 남으며, 해지처럼 되돌리기 어려운 제안은 60일 동안 다시 묻지 않습니다.
- 모든 숫자는 도구가 계산한 값만 씁니다. 판정 결과와 근거는 trace.json의 outputs.reasons에 그대로 남습니다.

화면: `docs/shots/reject.jpg` (PDF 8쪽)

## 8. 개인화와 판단 정확성

| 프로필 값 | 바꾸면 | 같은 12월 명세서에서 |
| --- | --- | --- |
| preferences.subscription_cancel | last_resort → allowed | 첫 제안이 납부일 변경에서 해지로 바뀜 |
| preferences.weekly_cap_floor_krw | 70,000 → 500,000 | 지출 상한 제안이 후보에서 사라짐 |
| silence.zero_date_shift_days | 3일 → 10일 | 3~9일 앞당겨진 변화는 침묵 |
| monthly_savings_target_krw | 150,000 → 0 | 저축 목표 경보 규칙 자체가 사라짐 |
| AGENTS.md 메모리 | 말투·선호·고정 지출을 수정 | 시스템 프롬프트와 초안 문구가 바뀜 |

### 검증 세트 결과 (eval/cases.json)

| 묶음 | 건수 | 일치 | 내용 |
| --- | --- | --- | --- |
| 판정 | 17 | 17 / 17 | 중복·기준선·임계 경계·새 정기결제·요금 인상·저축 목표·해결·억제·프로필 침묵 기준 |
| 개인화 | 5 | 5 / 5 | 프로필 값을 바꿨을 때 첫 제안·후보·재제안이 달라지는지 |
| 예제 8장면 | 8 | 8 / 8 | runs/index.json의 판정과 알림 줄 수 |
| 합계 | 30 | 30 / 30 | python eval/run_eval.py |

자동 테스트: `python -m pytest -q` 59개 통과.

## 9. 재현 방법과 한계

| 실행 기록 | 판정 | 알림 | 입력 |
| --- | --- | --- | --- |
| runs/01-baseline | 기준선 | 0줄 | statement_2026-11-30.csv |
| runs/02-alert | 경보 | 9줄 | statement_2026-12-31.csv |
| runs/03-approve | 승인 실행 | 2줄 | 승인 응답 ev-03 |
| runs/04-resolved | 해결 | 1줄 | statement_2027-01-31.csv |
| runs/05-silence | 침묵 | 0줄 | statement_2027-01-31_reissue.csv |
| runs/06-duplicate | 중복 | 0줄 | statement_2027-01-31_reissue_resend.csv |
| runs/07-reject | 경보 | 7줄 | statement_2027-02-28.csv |
| runs/08-no-reproposal | 경보 | 6줄 | statement_2027-03-31.csv |

```bash
git clone https://github.com/Hoya1203/solvent-watch.git && cd solvent-watch
pip install -r requirements.txt
python -m solvent_watch demo        # 8개 장면을 빈 상태에서 다시 실행
python -m solvent_watch report      # runs/index.json 요약 출력
python eval/run_eval.py             # 검증 세트 30/30
python -m pytest -q                 # 자동 테스트 59개
SOLVENT_MODEL=anthropic:claude-sonnet-4-5 ANTHROPIC_API_KEY=... python -m solvent_watch demo
LANGCHAIN_TRACING_V2=true LANGSMITH_API_KEY=... python -m solvent_watch demo
```

### 한계

- 데이터: 예제 명세서는 실제 계좌가 아니라 가상 인물 김도윤에 맞춘 합성 데이터입니다(고정 시드).
- 외부 효과: LocalEffectAdapter는 실제 발송·해지 대신 영수증을 남깁니다.
- 모델: 기본 경로는 로컬 정책 모델이고, 이 제출본의 실행 기록은 로컬 경로로 만들었습니다.
- 모델링: 현금 거래, 공동 지출, 카드 할부, 마이너스 통장은 모델에 없습니다.
- 알림 채널: 파일과 명령줄 출력입니다.
- 검증 범위: 검증 세트 30건과 정답은 자체 작성했습니다. 실제 사용자 명세서에 대한 정확도와 LangSmith 웹 UI 화면은 확인하지 않았습니다.

---
문의: 팀 호야1203 · 저장소 https://github.com/Hoya1203/solvent-watch (제출본 고정 태그 `v1.1.0`)

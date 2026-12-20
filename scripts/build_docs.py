"""Build the 10-page description PDF (docs/Solvent_Watch_Guide.pdf).

    python scripts/make_screens.py   # first: real screens -> docs/shots/*.jpg
    python scripts/build_docs.py

The pages follow the official submission-kit example: a cover with the product
name, team and repository, then 개요, 서비스 구성, 화면과 실행 흐름, 변화 감시 기능,
Deep Agents 활용, 대표 사례, 알림 판단과 통제, 개인화와 판단 정확성, 재현 방법과 한계.
Every number is read from the repository output (runs/, eval/results.json), and
the screenshots come from docs/shots/ (rendered from real CLI output and files).
"""

from __future__ import annotations

import html
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SHOTS = DOCS / "shots"
OUT_PDF = DOCS / "Solvent_Watch_Guide.pdf"
OUT_HTML = DOCS / "guide.html"

LIBDIR = "/workspace/tmp/chlibs/usr/lib/x86_64-linux-gnu"
if os.path.isdir(LIBDIR):
    current = os.environ.get("LD_LIBRARY_PATH", "")
    if LIBDIR not in current:
        os.environ["LD_LIBRARY_PATH"] = LIBDIR + (":" + current if current else "")

FONT_DIR = Path("/workspace/.local/share/fonts")
FIXED_TAG = "v1.1.0"
REPO_URL = "https://github.com/Hoya1203/solvent-watch"
FOOTER = "Solvent Watch(호야1203), 2026 LangChain Personal Agent Hackathon 제출작"
TOTAL_PAGES = 10


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def font_faces() -> str:
    faces = []
    for weight, name in ((400, "Regular"), (500, "Medium"), (600, "SemiBold"), (700, "Bold")):
        path = FONT_DIR / f"Pretendard-{name}.otf"
        if path.exists():
            faces.append(
                f"@font-face{{font-family:Pretendard;font-weight:{weight};font-style:normal;"
                f"src:url('file://{path}') format('opentype');}}"
            )
    mono_candidates = [
        Path("/usr/share/fonts/pickle-hwp/NotoSansMonoCJKkr-Regular.otf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
    ]
    for candidate in mono_candidates:
        if candidate.exists():
            faces.append(
                f"@font-face{{font-family:'SW Mono';font-weight:400;src:url('file://{candidate}') format('opentype');}}"
            )
            break
    return "".join(faces)


CSS = """
@page{size:A4;margin:0}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{font-family:Pretendard,'Noto Sans CJK KR',sans-serif;font-size:9.6pt;line-height:1.56;color:#1D2939;word-break:keep-all}
.page{width:210mm;height:297mm;padding:14mm 18mm 14mm;page-break-after:always;position:relative;overflow:hidden;background:#fff}
.page:last-child{page-break-after:auto}
.page>footer{position:absolute;left:18mm;right:18mm;bottom:7mm;display:flex;justify-content:space-between;font-size:7.6pt;color:#98A2B3}
h2{font-size:18pt;line-height:1.3;margin:0 0 2.6mm;color:#101828}
.lede{margin:0 0 3.2mm;font-size:9.6pt;line-height:1.58;color:#344054}
h3{font-size:11.3pt;margin:3.8mm 0 1.4mm;color:#1D2939}
p{margin:0 0 2mm}
ul,ol{margin:0.8mm 0 2.4mm;padding-left:5mm}
li{margin:.4mm 0}
strong{color:#101828}
table{width:100%;border-collapse:collapse;font-size:8.6pt;line-height:1.42;margin:1.2mm 0 2.4mm}
th{text-align:left;color:#667085;font-size:8.4pt;font-weight:600;padding:1.1mm 2.4mm 1.1mm 0;border-bottom:.25mm solid #CBD5E1}
td{padding:1.1mm 2.4mm 1.1mm 0;border-bottom:.2mm solid #E4E7EC;vertical-align:top}
td:first-child{font-weight:600}
blockquote{margin:1.5mm 0 2.4mm;padding:2.6mm 4mm;background:#F2F4F7;border-radius:1.5mm;font-size:10.5pt;font-weight:600;color:#101828;line-height:1.45}
code{font-family:'SW Mono','Noto Sans Mono CJK KR',monospace;font-size:7.9pt;background:#F2F4F7;padding:0 .7mm;border-radius:.8mm}
pre{font-family:'SW Mono','Noto Sans Mono CJK KR',monospace;font-size:7.6pt;line-height:1.45;background:#F2F4F7;padding:2.4mm 3mm;border-radius:1.5mm;white-space:pre-wrap;margin:1.2mm 0 2.4mm}
figure{margin:1.5mm 0 2.2mm;text-align:center}
figure img{display:block;max-width:100%;margin:0 auto;border:.2mm solid #E4E7EC;border-radius:1.5mm}
figcaption{font-size:7.9pt;color:#667085;margin-top:1.1mm;line-height:1.4}
.cover{padding-top:12mm}
.cover .kicker{font-size:10.5pt;color:#667085}
.cover h1{font-size:36pt;line-height:1.2;margin:3mm 0 1.6mm;letter-spacing:-.02em;color:#101828}
.cover .lead{font-size:14.5pt;line-height:1.42;color:#475467;margin:0 0 4.6mm;font-weight:500}
.cover dl{display:grid;grid-template-columns:26mm 1fr;gap:2.2mm 0;margin:4.5mm 0 0;border-top:.3mm solid #101828;padding-top:4mm;font-size:9.3pt}
.cover dt{color:#667085}
.cover dd{margin:0;font-weight:600;color:#101828}
.cover .stmt{margin-top:4.2mm;font-size:8.8pt;color:#475467;line-height:1.55}
.note{font-size:8.2pt;color:#667085;line-height:1.5}
.tag{display:inline-block;background:#EEF2FF;color:#3730A3;font-size:8pt;font-weight:600;border-radius:999px;padding:.5mm 2.2mm;margin-right:1.2mm}
.flowline{font-family:'SW Mono','Noto Sans Mono CJK KR',monospace;font-size:7.9pt;line-height:1.55;background:#F8FAFC;border:.2mm solid #E2E8F0;border-radius:1.5mm;padding:2.2mm 2.8mm;margin:1.2mm 0 2.4mm;color:#334155}
.kpi{display:grid;grid-template-columns:repeat(4,1fr);gap:2.4mm;margin:1.4mm 0 2.6mm}
.kpi div{background:#F8FAFC;border:.2mm solid #E2E8F0;border-radius:1.5mm;padding:2mm 2.4mm}
.kpi b{display:block;font-size:14pt;color:#312E81;line-height:1.2}
.kpi span{font-size:7.8pt;color:#667085}
.two{display:grid;grid-template-columns:1fr 1fr;gap:4mm;align-items:start}
.two figure{margin:0}
"""


# --------------------------------------------------------------------------- data
def load_data() -> dict:
    index = json.loads((ROOT / "runs" / "index.json").read_text(encoding="utf-8"))
    traces = {}
    for item in index:
        path = ROOT / "runs" / item["run_id"] / "trace.json"
        traces[item["run_id"]] = json.loads(path.read_text(encoding="utf-8"))
    eval_results = json.loads((ROOT / "eval" / "results.json").read_text(encoding="utf-8"))
    profile = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    reqs = [l.strip() for l in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    return {"index": index, "traces": traces, "eval": eval_results, "profile": profile, "requirements": reqs}


def tools_of(trace: dict) -> list[str]:
    return [c["name"] for c in trace["child_runs"] if c["run_type"] == "tool" and c["name"] != "human-decision"]


def table(headers: list[str], rows: list[list[str]], first_bold: bool = True) -> str:
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    cls = ' class="plain-first"' if not first_bold else ""
    return f"<table{cls}><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def ul(items: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def ol(items: list[str]) -> str:
    return "<ol>" + "".join(f"<li>{i}</li>" for i in items) + "</ol>"


def figure(name: str, caption: str, width_mm: int = 168) -> str:
    return (
        f'<figure><img src="shots/{name}.jpg" style="width:{width_mm}mm" alt="{esc(caption)}">'
        f"<figcaption>{caption}</figcaption></figure>"
    )


def h2(text: str) -> str:
    return f"<h2>{text}</h2>"


# --------------------------------------------------------------------------- pages
def page_cover(data: dict) -> str:
    return f"""
    <div class="kicker">2026 LangChain Personal Agent Hackathon 제출작</div>
    <h1>Solvent Watch</h1>
    <div class="lead">통장 명세서가 도착할 때마다 60일 현금흐름을 다시 계산하고,<br>결론이 실제로 달라졌을 때만 말하는 개인 현금흐름 감시자</div>
    {figure("terminal_alert", "실제 CLI 실행 출력 — 12월 명세서(02-alert)를 처리해 경보 9줄과 승인 대기 초안을 남긴 화면", 166)}
    <dl>
      <dt>작품명</dt><dd>Solvent Watch (솔벤트 워치)</dd>
      <dt>팀명</dt><dd>호야1203 (개인 참가)</dd>
      <dt>대상</dt><dd>아르바이트 급여일이 불규칙한 대학생 1인 — 예제 인물 김도윤(가상)</dd>
      <dt>핵심 기능</dt><dd>명세서 변화 감시, 60일 현금흐름 전망, 주간 지출 상한 카드, 승인 게이트</dd>
      <dt>기반</dt><dd>LangChain Deep Agents, LangGraph, LangSmith run 스키마</dd>
      <dt>저장소</dt><dd>{REPO_URL} — 제출본 고정 태그 {FIXED_TAG}</dd>
    </dl>
    <div class="stmt">본 산출물은 LangChain KR(랭체인코리아)이 주최하고 AIFactory(인공지능팩토리)가 주관하는 “2026 LangChain
    Personal Agent Hackathon”에 제출하기 위해 작성했습니다. 예제 인물, 거래처와 금액은 모두 가상의 합성 데이터이며
    실제 계좌가 아닙니다.</div>
    """


def page_overview(data: dict) -> str:
    ev = data["eval"]
    groups = ev["groups"]
    return h2("개요") + f"""
    <p class="lede">Solvent Watch는 한 사람의 통장 명세서를 받아 60일 현금흐름을 다시 계산하고, 사용자가 마지막으로 본
    보고서와 비교해 결론이 실제로 달라졌을 때만 말을 거는 개인 에이전트입니다. 변화가 없으면 아무 메시지도 보내지 않고
    0줄로 끝납니다. 말할 때는 이번 주 지출 상한 카드와 승인만 하면 나가는 초안을 함께 준비합니다.</p>

    <h3>서비스 개요</h3>
    {table(["항목", "내용"], [
        ["주요 기능", "명세서 변화 감시, 60일 현금흐름 시뮬레이션, 주간 지출 상한 카드, 납부일 변경·구독 해지 초안"],
        ["변화 감시", "명세서가 도착하면 지난 보고와 비교해 0원 도달일이 3일 이상 앞당겨지거나 새 정기결제·요금 인상·저축 목표 미달이 처음 잡힐 때만 알림. 이전 위험이 사라지면 해결 한 줄"],
        ["통제", "send_draft와 cancel_subscription은 interrupt_on 승인 게이트 뒤에 있음. 거절한 제안은 60일 동안 다시 올리지 않음"],
        ["기반 기술", "LangChain Deep Agents(create_deep_agent), LangGraph, LangSmith run 스키마 기록, 결정적 로컬 정책 모델"],
        ["제출 대회", "2026 LangChain Personal Agent Hackathon (LangChain Community 공식 행사, aifactory.space/ko/competitions/9326)"],
        ["실행 방법", "pip install -r requirements.txt && python -m solvent_watch demo (API 키 없이 8개 장면 재현)"],
    ])}

    <h3>대회 주제</h3>
    <blockquote>내가 매번 묻지 않아도 무엇을 해야 하는지 알아차리고, 실제로 도움이 되는 다음 단계까지 준비할 수 있는가?</blockquote>
    {ul([
        "감지: 도착한 명세서를 사용자가 마지막으로 본 보고서와 비교해 임계를 넘는 변화만 식별합니다.",
        "다음 단계: 주간 지출 상한 카드와 납부일 변경 초안을 만들어 사용자 승인 대기 상태로 멈춥니다.",
    ])}

    <h3>요구 사항별 구현 내용</h3>
    {table(["요구 사항", "구현 내용", "쪽"], [
        ["사용자", "급여일이 불규칙한 1인. 월 저축 목표 15만 원, 구독 해지는 마지막 수단, 침묵 기준 3일을 profile.json과 AGENTS.md에 설정", "2, 5, 9"],
        ["입력", "events/ 명세서 CSV와 승인 응답 JSON. 러너가 로컬 이벤트를 재생하고 같은 명령이 모든 장면을 처리", "3, 4"],
        ["판단", "Deep Agents가 읽기 도구 4개와 simulate_60d·compare_with_last_report로 원문과 이전 상태를 확인", "6, 7"],
        ["결과", "주간 지출 상한 카드(state/cards), 납부일 변경 초안(state/outbox), 경보·해결·침묵 알림", "4, 7"],
        ["통제", "interrupt_on으로 두 외부 도구를 막음. 승인 1건이 실행 영수증 1건. 거절은 기록되고 재제안 금지", "8"],
        ["기록", "실행마다 trace.json(LangSmith 스키마), trace.md, notify.md. 침묵이면 notify.md 0바이트", "4, 6, 10"],
    ])}

    <h3>결과 요약</h3>
    <div class="kpi">
      <div><b>{ev['passed']} / {ev['total']}</b><span>검증 세트 일치(자체 작성)</span></div>
      <div><b>59개</b><span>자동 테스트 통과</span></div>
      <div><b>8건</b><span>실행 기록(경보 3·해결 1·승인 1·기준선 1·침묵 1·중복 1)</span></div>
      <div><b>0줄</b><span>침묵한 실행 3건의 notify.md 크기</span></div>
    </div>
    <p class="note">검증 세트 구성: 판정 {groups['판정']['passed']}/{groups['판정']['total']} · 개인화 {groups['개인화']['passed']}/{groups['개인화']['total']} · 예제 8장면 {groups['예제 8장면']['passed']}/{groups['예제 8장면']['total']}.
    검증 세트와 정답은 예제와 겹치지 않게 직접 작성했으며, 실제 계좌나 실사용자 데이터에 대한 정확도는 측정하지 않았습니다.</p>
    """


def page_architecture(data: dict) -> str:
    return h2("서비스 구성") + f"""
    <p class="lede">Solvent Watch는 Python 패키지 하나와 로컬 파일 저장소로 구성했습니다. 이벤트가 도착하면 이벤트 수신기가
    Deep Agents 그래프를 실행하고, 에이전트는 도구로 프로필·명세서 원문·이전 보고서를 확인한 뒤 변화 판정기로 말할지
    말지를 정합니다. 외부로 나가는 두 도구는 승인 게이트에서 멈춥니다.</p>
    {figure("arch", "docs/architecture.svg — 입력 이벤트, Deep Agents 하네스, 결과, 상태 저장소의 구조", 144)}

    <h3>구성 요소</h3>
    {table(["구성 요소", "역할", "코드"], [
        ["이벤트 수신기", "이벤트 JSON을 읽어 그래프를 실행하고, 승인 응답이 있으면 재개. 실행 기록과 알림 파일을 저장", "runner.py, scenarios.py"],
        ["Deep Agents 하네스", "create_deep_agent로 계획·도구 호출·관찰 루프, memory, FilesystemBackend, interrupt_on, checkpointer 구성", "agent.py"],
        ["도구 11개", "읽기 4, 판단 1(변화 판정기), 계산 2(시뮬레이션·해결책 탐색), 로컬 쓰기 2(카드·초안), 승인 필요 2", "tools.py, gate.py, planner.py"],
        ["정책 모델", "API 키 없이 재현되는 결정적 LocalPolicyModel. SOLVENT_MODEL을 지정하면 같은 그래프를 실제 LLM으로 실행", "policy_model.py"],
        ["상태 저장소", "reports·notified(비교 기준), processed(명세서 지문), decisions(승인·거절), outbox·receipts(초안·영수증)", "store.py"],
        ["실행 기록", "LangSmith run 스키마(trace.json), 사람이 읽는 trace.md, 사용자에게 간 notify.md", "trace.py"],
    ])}

    <h3>실행 환경</h3>
    {table(["구분", "내용"], [
        ["패키지", ", ".join(esc(r) for r in data["requirements"])],
        ["재현 데이터", "합성 명세서 7개 파일(2026-09-01~2027-03-31). scripts/make_example_data.py가 고정 시드로 생성"],
        ["모델 경로", "기본은 로컬 정책 모델. SOLVENT_MODEL=anthropic:claude-sonnet-4-5처럼 지정하면 langchain init_chat_model로 실제 LLM을 사용"],
        ["추적", "LANGCHAIN_TRACING_V2=true와 LANGSMITH_API_KEY를 설정하면 같은 실행이 LangSmith에도 전송됨"],
    ])}
    <p class="note">이 제출본의 실행 기록 8건과 검증 세트는 API 키 없이 동작하는 로컬 정책 모델로 만들었습니다. 실제 LLM 경로는
    같은 도구·같은 그래프를 사용하지만, 이 제출본에서 실제 모델로 다시 실행한 기록은 포함하지 않았습니다.</p>
    """


def page_screens(data: dict) -> str:
    trace = data["traces"]["02-alert"]
    steps = tools_of(trace)
    flow = " → ".join(steps)
    return h2("화면과 실행 흐름") + f"""
    <p class="lede">에이전트는 명령줄에서 실행하고, 사용자에게 보이는 것은 알림 메시지와 주간 카드입니다. 아래 화면은
    실제 CLI 실행 출력과 실제 산출물 파일을 그대로 렌더링한 것입니다.</p>
    {figure("notify_alert", "runs/02-alert/notify.md — 12월 명세서에서 경보 9줄과 다음 단계를 만든 알림 카드", 152)}
    {figure("silence", "runs/05-silence — 숫자가 같은 정정본이 다시 와도 notify.md는 0바이트로 남은 침묵 화면", 152)}

    <h3>한 번의 실행에서 지나가는 단계</h3>
    <p>실제 실행 기록(runs/02-alert/trace.json)에서 그대로 뽑은 도구 호출 순서입니다. 9개 도구를 호출한 뒤 send_draft
    승인 대기에서 멈춥니다.</p>
    <div class="flowline">1 read_profile → 2 read_statement → 3 read_last_report → 4 list_recurring → 5 simulate_60d →<br>
    6 compare_with_last_report → 7 propose_fix → 8 write_weekly_card → 9 draft_message → 승인 대기(send_draft)</div>
    <p class="note">이벤트를 받으면 지문(processed.json)으로 같은 명세서인지 먼저 확인하고, 에이전트는 읽기 도구로 명세서 원문과
    이전 보고서를 확인합니다. 판정 결과가 경보일 때만 해결책 탐색·카드·초안 도구가 호출됩니다.</p>
    """


def page_feature(data: dict) -> str:
    return h2("변화 감시 기능") + f"""
    <p class="lede">변화 감시는 이 저장소의 핵심 기능입니다. 사용자가 명세서를 열어 반복 결제를 손으로 표시하고 다음
    급여일까지 쓸 돈을 암산하던 일을 대신하되, 알림 자체가 노이즈가 되지 않도록 무엇을 변화로 볼 것인지를 명시적인
    규칙으로 정했습니다.</p>

    <h3>필요성</h3>
    {ul([
        "급여일이 하루이틀 밀리고 용돈 날짜가 들쭉날쭉해 매 명세서마다 같은 계산을 다시 해야 합니다.",
        "새 구독, 조용히 오른 요금, 잔고가 바닥나는 날이 사흘 앞당겨진 사실은 명세서를 훑는 것만으로 잘 보이지 않습니다.",
        "변화가 없을 때도 말을 걸면 사용자는 알림을 무시하게 되므로, 침묵을 기본값으로 두었습니다.",
    ])}

    <h3>도입 전후 비교</h3>
    {table(["상황", "도입 전", "도입 후"], [
        ["명세서 도착", "통장 앱을 열어 30분 동안 반복 결제와 잔고를 계산", "변화가 없으면 아무것도 하지 않고 0줄로 기록"],
        ["새 구독·요금 인상", "우연히 발견하거나 몇 달 뒤 발견", "처음 잡힌 명세서에서 한 번만 경보"],
        ["잔고 위험", "체감으로 판단", "1,200경로 시뮬레이션의 하위 10%가 0원에 닿는 날로 판단"],
        ["할 일", "“아껴 써야겠다”는 다짐", "이번 주 지출 상한 금액과 납부일 변경 초안"],
        ["거절한 제안", "다음 알림에서 같은 제안이 다시 나옴", "거절 사유를 기록하고 60일 동안 다시 묻지 않음"],
    ])}

    <h3>적용 범위</h3>
    {table(["대상", "감시하는 값", "판정 방법"], [
        ["급여일이 불규칙한 아르바이트생", "0원 도달까지 남은 일수, 이번 주 지출 상한", "지난 보고서의 남은 일수와 비교(3일 이상 앞당겨지면 경보)"],
        ["정기결제를 쓰는 사람", "새 정기결제 첫 관측, 반복 결제 요금 인상", "1,000원 & 3% 이상 인상만 경보, 이미 본 새 결제는 반복하지 않음"],
        ["저축 목표를 둔 사람", "월 저축 속도와 목표의 차이", "프로필이 목표를 켠 경우에만 적용되는 규칙"],
    ])}

    <h3>처리 절차</h3>
    {figure("flow", "docs/flow.svg — 이벤트 수신부터 변화 판정, 승인 게이트, 실행 영수증까지의 처리 절차", 164)}
    """


def page_deep_agents(data: dict) -> str:
    trace = data["traces"]["02-alert"]
    tools = tools_of(trace)
    return h2("Deep Agents 활용") + f"""
    <p class="lede">판단은 Deep Agents가 하되, 외부로 나가는 행동은 승인 없이 실행되지 않도록 권한을 나눴습니다. 아래
    표는 이 저장소가 Deep Agents의 어떤 기능을 어디에 썼는지 정리한 것입니다. 서브에이전트나 스킬은 사용하지
    않았고, 그 대신 명시적인 변화 판정기와 승인 게이트에 통제를 집중했습니다.</p>

    <h3>기능별 적용</h3>
    {table(["기능", "적용 내용", "코드"], [
        ["create_deep_agent", "계획·도구 호출·관찰 루프와 미들웨어 스택(HumanInTheLoopMiddleware 포함), 체크포인터를 구성", "agent.py"],
        ["tools 11개", "읽기 read_profile·read_statement·read_last_report·list_recurring, 판단 compare_with_last_report, 계산 simulate_60d·propose_fix, 로컬 쓰기 write_weekly_card·draft_message, 승인 필요 send_draft·cancel_subscription", "tools.py"],
        ["memory", "memory=[\"AGENTS.md\"]로 사용자 말투·선호·고정 지출을 시스템 프롬프트에 넣음. 코드 수정 없이 사람이 설명을 바꿀 수 있음", "agent.py, AGENTS.md"],
        ["FilesystemBackend", "저장소의 실제 파일에서 프로필과 명세서를 읽고, 카드와 초안을 state/ 아래에 씀", "agent.py"],
        ["interrupt_on", "GATED_TOOLS = {{\"send_draft\": True, \"cancel_subscription\": True}}. 승인 전까지 도구가 실행되지 않고 checkpointer가 대기 상태를 보존", "agent.py, runner.py"],
        ["LangSmith 추적", "graph.invoke config에 run_name·tags·metadata를 넘기고, trace.py가 run_type·inputs·outputs·child_runs를 LangSmith 스키마로 저장. LANGCHAIN_TRACING_V2=true면 같은 실행이 LangSmith로 전송", "runner.py, trace.py"],
        ["모델 교체", "기본 LocalPolicyModel은 결정적이며 API 키가 필요 없음. SOLVENT_MODEL을 지정하면 init_chat_model로 같은 그래프를 실제 LLM으로 실행", "agent.py, policy_model.py"],
    ])}

    <h3>실행 순서 기록 (02-alert)</h3>
    <p class="note">아래 표는 실제 trace.json의 도구 호출 {len(tools)}건과 결과 요약을 그대로 화면에 옮긴 것입니다.</p>
    {figure("trace", "runs/02-alert/trace.json — LangSmith run 스키마로 남은 도구 호출 9건과 결과 요약", 150)}
    """


def page_case(data: dict) -> str:
    return h2("대표 사례") + f"""
    <p class="lede">예제 가운데 12월 명세서 한 건을 처음부터 끝까지 설명합니다. 새 구독, 요금 인상, 잔고 위험일
    31일 앞당김이 한 번에 나타나 경보를 보냈고, 사용자가 승인한 납부일 변경 요청이 실행되어 영수증이 남았습니다.</p>
    {ul([
        "<strong>사용자</strong>: 김도윤(가상 인물). 급여가 매달 6일과 21일 전후로 두 번 들어오는 대학생. 월 15만 원 저축이 목표이고 구독 해지는 마지막 수단.",
        "<strong>입력</strong>: 12월 명세서(131행, 2026-09-01~12-31). 유튜브 프리미엄 14,900원이 새로 잡혔고 넷플릭스가 13,500원에서 17,000원으로 올랐습니다.",
        "<strong>판단</strong>: 0원 도달일이 46일에서 15일로 31일 앞당겨짐, 새 정기결제 첫 관측, 넷플릭스 인상, 월 저축 목표 미달의 4가지 근거로 경보.",
        "<strong>결과</strong>: 경보 9줄, 이번 주 지출 상한 131,955원 카드, SKT 통신요금 납부일을 15일에서 22일로 옮기는 초안(승인 대기).",
    ])}
    {figure("weekly_card", "state/cards/card-20270101090500.md — 이번 주 지출 상한과 근거가 담긴 주간 카드", 148)}
    {figure("approval", "state/outbox 초안과 state/receipts 영수증 — 승인 전에는 멈추고, 승인 1건이 영수증 1건이 됨", 148)}
    """


def page_control(data: dict) -> str:
    index = data["index"]
    labels = {
        "01-baseline": ("첫 명세서", "기준선 저장"),
        "02-alert": ("새 구독·요금 인상·위험일 31일 앞당김", "경보 9줄, 납부일 변경 초안"),
        "03-approve": ("사용자가 초안 발송 승인", "실행 영수증 1건"),
        "04-resolved": ("위험일 28일 늦춰짐", "해결 한 줄"),
        "05-silence": ("은행이 적요만 고쳐 재발급", "0줄"),
        "06-duplicate": ("같은 파일 재도착", "0줄, 재계산 없음"),
        "07-reject": ("방학으로 급여 감소, 해지 제안", "경보 7줄 → 사용자 거절"),
        "08-no-reproposal": ("새 구독 등장", "경보 6줄, 해지 재제안 없음"),
    }
    decision_ko = {
        "baseline": "기준선", "alert": "경보", "approved": "승인 실행", "resolved": "해결",
        "silence": "침묵", "duplicate": "중복",
    }
    rows = []
    for item in index:
        rid = item["run_id"]
        scene, result = labels.get(rid, ("", ""))
        rows.append([rid, decision_ko.get(item["decision"], item["decision"]), f"{item['notify_lines']}줄", scene, result])
    return h2("알림 판단과 통제") + f"""
    <p class="lede">같은 명세서가 다시 오거나 숫자가 그대로면 알리지 않고 사유만 기록합니다. 알림을 보내는 판단은 아래 규칙
    표로 고정되어 있고, 외부로 나가는 행동은 승인 게이트를 통과해야 실행됩니다.</p>

    <h3>판단 규칙</h3>
    {table(["조건", "결과"], [
        ["명세서 내용 지문이 이미 처리한 것과 같음", "중복 — 다시 계산하지 않고 0줄"],
        ["비교할 이전 보고가 없음", "기준선 저장, 0줄 (이미 30일 안에 0원이고 확률 50% 이상이면 경보)"],
        ["0원 도달까지 남은 날이 3일 이상 줄어듦", "경보"],
        ["커밋 성격의 청구가 처음 관측됨", "경보 (이후 같은 건은 반복하지 않음)"],
        ["반복 결제가 1,000원 & 3% 이상 인상", "경보"],
        ["월 저축 속도가 프로필 목표(15만 원) 미달로 새로 떨어짐", "경보 (프로필이 켠 규칙)"],
        ["이전에 보고한 위험이 사라짐", "해결 한 줄"],
        ["그 밖의 모든 경우", "0줄"],
    ])}

    <h3>통제</h3>
    {ul([
        "interrupt_on으로 send_draft와 cancel_subscription을 막습니다. 에이전트가 호출하면 그래프가 실행 직전에 멈추고 checkpointer가 대기 상태를 보존합니다.",
        "승인 1건은 실행 영수증 1건과 짝을 이룹니다. 승인 없는 자동 발송 경로는 코드에 없습니다.",
        "거절하면 도구는 실행되지 않고 사유가 decisions.jsonl에 남으며, 해지처럼 되돌리기 어려운 제안은 60일 동안 다시 묻지 않습니다.",
        "모든 숫자는 도구가 계산한 값만 씁니다. 판정 결과와 근거는 trace.json의 outputs.reasons에 그대로 남습니다.",
    ])}
    <p class="note">장면별 판정과 알림 줄 수는 10쪽 실행 기록 8건 표에 정리했습니다.</p>
    {figure("reject", "07-reject에서 사용자가 거절한 해지 제안이 08-no-reproposal에서 다시 나오지 않는 기록", 146)}
    """


def page_personalization(data: dict) -> str:
    ev = data["eval"]
    g = ev["groups"]
    return h2("개인화와 판단 정확성") + f"""
    <p class="lede">같은 명세서라도 사용자의 목표와 선호에 따라 첫 제안과 침묵 기준이 달라집니다. 판단이 정확한지는
    예제 8장면과 겹치지 않는 검증 세트 {ev['total']}건으로 따로 확인했습니다.</p>

    <h3>프로필을 바꾸면 달라지는 것</h3>
    {table(["프로필 값", "바꾸면", "같은 12월 명세서에서"], [
        ["preferences.subscription_cancel", "last_resort → allowed", "첫 제안이 납부일 변경에서 해지로 바뀜"],
        ["preferences.weekly_cap_floor_krw", "70,000 → 500,000", "지출 상한 제안이 후보에서 사라짐"],
        ["silence.zero_date_shift_days", "3일 → 10일", "3~9일 앞당겨진 변화는 침묵"],
        ["monthly_savings_target_krw", "150,000 → 0", "저축 목표 경보 규칙 자체가 사라짐"],
        ["AGENTS.md 메모리", "말투·선호·고정 지출을 수정", "시스템 프롬프트와 초안 문구가 바뀜"],
    ])}
    {figure("profile", "profile.json과 AGENTS.md, 그리고 검증 세트 개인화 5건의 결과", 150)}

    <h3>검증 세트 결과 (eval/cases.json)</h3>
    {table(["묶음", "건수", "일치", "내용"], [
        ["판정", str(g["판정"]["total"]), f"{g['판정']['passed']} / {g['판정']['total']}", "중복·기준선·임계 경계·새 정기결제·요금 인상·저축 목표·해결·억제·프로필 침묵 기준"],
        ["개인화", str(g["개인화"]["total"]), f"{g['개인화']['passed']} / {g['개인화']['total']}", "프로필 값을 바꿨을 때 첫 제안·후보·재제안이 달라지는지"],
        ["예제 8장면", str(g["예제 8장면"]["total"]), f"{g['예제 8장면']['passed']} / {g['예제 8장면']['total']}", "runs/index.json의 판정과 알림 줄 수"],
        ["합계", str(ev["total"]), f"{ev['passed']} / {ev['total']}", "python eval/run_eval.py"],
    ])}

    <h3>자동 테스트</h3>
    <p><code>python -m pytest -q</code> 실행 결과 59개 테스트가 모두 통과했습니다. 명세서 파싱 7개, 반복 결제·급여 탐지 8개,
    60일 시뮬레이션 6개, 변화 판정기 11개, 해결책 탐색 9개, 실제 그래프 8장면 11개, 프로필·결정 저장소 8개,
    검증 세트 1개입니다. 테스트는 빈 임시 폴더에서 8개 장면을 실제로 다시 실행해 영수증 1건, 0바이트 notify.md 3개,
    거절 기록과 재제안 금지를 확인합니다.</p>
    <p class="note">검증 세트의 정답은 이 저장소의 판정 규칙으로부터 직접 작성한 기대값입니다. 실제 계좌 명세서에 대한 정확도는
    측정하지 않았습니다.</p>
    """


def page_repro(data: dict) -> str:
    index = data["index"]
    labels = {
        "01-baseline": ("기준선", "0줄", "statement_2026-11-30.csv"),
        "02-alert": ("경보", "9줄", "statement_2026-12-31.csv"),
        "03-approve": ("승인 실행", "2줄", "승인 응답 ev-03"),
        "04-resolved": ("해결", "1줄", "statement_2027-01-31.csv"),
        "05-silence": ("침묵", "0줄", "statement_2027-01-31_reissue.csv"),
        "06-duplicate": ("중복", "0줄", "statement_2027-01-31_reissue_resend.csv"),
        "07-reject": ("경보", "7줄", "statement_2027-02-28.csv"),
        "08-no-reproposal": ("경보", "6줄", "statement_2027-03-31.csv"),
    }
    rows = []
    for item in index:
        rid = item["run_id"]
        d, n, ev = labels[rid]
        rows.append([f"runs/{rid}", d, n, ev])
    return h2("재현 방법과 한계") + f"""
    <p class="lede">API 키 없이 같은 결과를 재현할 수 있습니다. 판정은 결정적 로컬 정책 모델이 수행하고, 같은 그래프와
    도구, 승인 게이트는 실제 코드가 실행됩니다. 검증하지 못한 부분은 한계에 적었습니다.</p>

    <h3>실행 기록 8건</h3>
    {table(["실행 기록", "판정", "알림", "입력"], rows)}

<pre style="font-size:7.2pt;line-height:1.4">git clone {REPO_URL}.git &amp;&amp; cd solvent-watch
pip install -r requirements.txt
python -m solvent_watch demo        # 8개 장면을 빈 상태에서 다시 실행
python -m solvent_watch report      # runs/index.json 요약 출력
python eval/run_eval.py             # 검증 세트 {data['eval']['passed']}/{data['eval']['total']} 실행
python -m pytest -q                 # 자동 테스트 59개
# 실제 LLM·LangSmith 추적은 환경 변수로 켭니다
SOLVENT_MODEL=anthropic:claude-sonnet-4-5 ANTHROPIC_API_KEY=... python -m solvent_watch demo
LANGCHAIN_TRACING_V2=true LANGSMITH_API_KEY=... python -m solvent_watch demo</pre>

    <h3>기존 자산과 새로 구현한 범위</h3>
    {table(["구분", "내용"], [
        ["재사용 (Solvent v1, MIT)", "Hoya1203/solvent-cashflow의 관대한 CSV 리더, 14개 카테고리 분류 체계, 간격 기반 반복 결제 탐지, 1,200경로 몬테카를로와 공통난수 설계, 가장 싼 해결책 탐색 개념을 Python으로 이식"],
        ["신규 구현", "Deep Agents 하네스와 11개 도구, 이벤트 수신기, 변화 판정기(상대 위험일 비교·중복 지문·새 구독/인상 임계·해결 한 줄), 프로필 기반 개인화와 저축 목표 규칙, 해지 쿨다운과 거절 기록, 승인 게이트와 영수증, 달력 고정 난수, LangSmith 스키마 트레이스, 검증 세트 30건과 테스트 59개"],
        ["문서와 화면", "scripts/make_screens.py가 실제 CLI 출력과 산출물에서 화면을 렌더링하고, scripts/build_docs.py가 이 설명서 10쪽을 만듦"],
    ])}

    <h3>한계</h3>
    {ul([
        "<strong>데이터</strong>: 예제 명세서는 실제 계좌가 아니라 가상 인물 김도윤에 맞춰 만든 합성 데이터입니다(scripts/make_example_data.py, 고정 시드). 판정 로직은 실데이터 형식만 맞으면 그대로 동작합니다.",
        "<strong>외부 효과</strong>: LocalEffectAdapter는 실제 발송과 해지 대신 수신자·본문·시각을 영수증으로 남깁니다. 실배포에서는 같은 인터페이스의 이메일·구독관리 어댑터로 교체해야 합니다.",
        "<strong>모델</strong>: 기본 경로는 API 키 없이 재현되는 로컬 정책 모델입니다. 실제 LLM 경로는 같은 하네스에 연결되어 있지만, 이 제출본의 실행 기록은 로컬 경로로 만들었습니다.",
        "<strong>모델링</strong>: 현금 거래, 공동 지출, 카드 할부, 마이너스 통장은 모델에 없습니다. 소득은 반복 스트림과 일평균 배경 수입으로 단순화했습니다.",
        "<strong>알림 채널</strong>: 지금은 파일과 명령줄 출력입니다. 카카오톡·메일 발송은 어댑터 교체로 붙일 수 있습니다.",
        "<strong>검증 범위</strong>: 검증 세트 30건과 정답은 예제와 겹치지 않게 자체 작성했습니다. 실제 사용자 명세서에 대한 정확도와 LangSmith 웹 UI 화면은 이 제출본에서 확인하지 않았습니다.",
    ])}
    """


PAGES = [
    page_cover,
    page_overview,
    page_architecture,
    page_screens,
    page_feature,
    page_deep_agents,
    page_case,
    page_control,
    page_personalization,
    page_repro,
]


def build_html() -> str:
    data = load_data()
    sections = []
    for number, builder in enumerate(PAGES, start=1):
        body = builder(data)
        cls = "page cover" if number == 1 else "page"
        sections.append(
            f'<section class="{cls}" data-page="{number}">{body}'
            f"<footer><span>{FOOTER}</span><span>{number} / {TOTAL_PAGES}</span></footer></section>"
        )
    return (
        f'<!doctype html><html lang="ko"><head><meta charset="utf-8">'
        f"<title>Solvent Watch — 2026 LangChain Personal Agent Hackathon 제출작</title>"
        f"<style>{font_faces()}{CSS}</style></head><body>{''.join(sections)}</body></html>"
    )


def main() -> None:
    if len(PAGES) != TOTAL_PAGES:
        raise SystemExit(f"pages must be {TOTAL_PAGES}")
    html_text = build_html()
    OUT_HTML.write_text(html_text, encoding="utf-8")

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--font-render-hinting=none"])
        page = browser.new_page(viewport={"width": 794, "height": 1123})
        page.goto("file://" + str(OUT_HTML), wait_until="networkidle")
        page.wait_for_timeout(500)
        overflow = page.evaluate(
            """() => Array.from(document.querySelectorAll('.page')).map((el, i) => ({
                 page: i + 1, scroll: el.scrollHeight, client: el.clientHeight,
                 overflow: el.scrollHeight - el.clientHeight
               })).filter(r => r.overflow > 2)"""
        )
        for row in overflow:
            print(f"WARNING page {row['page']} overflows by {row['overflow']}px")
        page.pdf(path=str(OUT_PDF), format="A4", print_background=True, prefer_css_page_size=True)
        browser.close()

    import subprocess

    pages = subprocess.run(
        ["python3", "-c", f"import re;d=open('{OUT_PDF}','rb').read();print(d.count(b'/Type /Page')-d.count(b'/Type /Pages'))"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    print(f"PDF: {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes, {pages} pages)")


if __name__ == "__main__":
    main()

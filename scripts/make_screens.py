"""Render the real screens used by the description PDF and the demo video.

    python scripts/make_screens.py

Every screen is built from what the repository actually produced:

* ``terminal_alert``   the real CLI output of ``python -m solvent_watch run runs/02-alert/event.json``
  captured in a throw-away copy of the workspace (01-baseline first, then 02-alert)
* ``notify_alert``     ``runs/02-alert/notify.md``
* ``weekly_card``      ``runs/final-state/cards/card-20270101090500.md``
* ``approval``         the draft in ``runs/final-state/outbox`` and its receipt in ``runs/final-state/receipts``
* ``silence``          ``wc -c runs/*/notify.md`` and the tools in ``runs/05-silence/trace.json``
* ``trace``            the tool calls in ``runs/02-alert/trace.json``
* ``reject``           ``runs/final-state/decisions.jsonl`` and ``runs/08-no-reproposal/notify.md``
* ``profile``          ``profile.json``, ``AGENTS.md`` and the personalization results from eval/results.json
* ``title``, ``summary``  dark title / closing slides for the video
* ``arch``, ``flow``   the two SVG diagrams rendered at 1280 x 720

Screenshots are written to ``docs/shots/<name>.jpg`` (1280 x 720).
"""

from __future__ import annotations

import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "shots"
FONT_DIR = Path("/workspace/.local/share/fonts")
LIBDIR = "/workspace/tmp/chlibs/usr/lib/x86_64-linux-gnu"
if os.path.isdir(LIBDIR):
    current = os.environ.get("LD_LIBRARY_PATH", "")
    if LIBDIR not in current:
        os.environ["LD_LIBRARY_PATH"] = LIBDIR + (":" + current if current else "")

W, H = 1280, 720


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def font_faces() -> str:
    faces = []
    for weight, name in ((400, "Regular"), (500, "Medium"), (600, "SemiBold"), (700, "Bold")):
        path = FONT_DIR / f"Pretendard-{name}.otf"
        if path.exists():
            faces.append(
                f"@font-face{{font-family:Pretendard;font-weight:{weight};font-style:normal;"
                f"src:url('file://{path}') format('opentype');}}"
            )
    return "".join(faces)


BASE_CSS = """
*{box-sizing:border-box}
html,body{margin:0;padding:0;width:1280px;height:720px;overflow:hidden}
body{font-family:Pretendard,'Noto Sans CJK KR',sans-serif;color:#101828;-webkit-font-smoothing:antialiased}
.screen{position:relative;width:1280px;height:720px;overflow:hidden;background:#f4f6fa}
.pad{padding:44px 56px}
.badge{position:absolute;right:24px;bottom:18px;font-size:12.5px;font-weight:600;color:#475467;
  background:rgba(255,255,255,.92);border:1px solid #d0d5dd;border-radius:999px;padding:5px 12px}
.badge.dark{background:rgba(15,23,42,.82);border-color:#334155;color:#cbd5e1}
.kicker{font-size:13.5px;font-weight:700;letter-spacing:.04em;color:#6366f1}
"""


def page(body: str, extra_css: str = "", dark: bool = False) -> str:
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
{font_faces()}{BASE_CSS}{extra_css}</style></head><body><div class="screen {'dark' if dark else ''}">{body}</div></body></html>"""


# --------------------------------------------------------------------------- data
def capture_cli_outputs() -> dict[str, str]:
    """Run the real CLI in a throw-away copy of the workspace (nothing is written here)."""
    tmp = Path(tempfile.mkdtemp(prefix="sw-cli-"))
    for name in ("profile.json", "AGENTS.md"):
        shutil.copy2(ROOT / name, tmp / name)
    for name in ("events", "solvent_watch"):
        shutil.copytree(ROOT / name, tmp / name, ignore=shutil.ignore_patterns("__pycache__"))
    for run_id in ("01-baseline", "02-alert"):
        (tmp / "runs" / run_id).mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "runs" / run_id / "event.json", tmp / "runs" / run_id / "event.json")
    env = dict(os.environ, PYTHONPATH=str(tmp))
    outputs = {}
    for run_id in ("01-baseline", "02-alert"):
        proc = subprocess.run(
            [sys.executable, "-m", "solvent_watch", "run", f"runs/{run_id}/event.json"],
            cwd=tmp,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        text = (proc.stdout + proc.stderr).replace(str(tmp) + "/", "")
        outputs[run_id] = text.strip("\n")
    shutil.rmtree(tmp, ignore_errors=True)
    return outputs


# ------------------------------------------------------------------------- screens
def screen_terminal_alert(cli: dict[str, str]) -> str:
    out = cli["02-alert"].splitlines()
    lines_html = []
    for i, line in enumerate(out):
        cls = "ln"
        if i == 0:
            cls += " head"
        elif line.startswith("승인 대기"):
            cls += " warn"
        elif line.startswith("기록"):
            cls += " dim"
        elif line.startswith("-" * 20):
            cls += " dim"
        lines_html.append(f'<div class="{cls}">{esc(line) or "&nbsp;"}</div>')
    css = """
    .screen{background:#0b1220}
    .term{position:absolute;left:24px;top:20px;right:24px;bottom:20px;background:#0f172a;border:1px solid #263248;
      border-radius:14px;overflow:hidden;box-shadow:0 20px 50px rgba(0,0,0,.45)}
    .bar{height:40px;background:#162033;display:flex;align-items:center;gap:8px;padding:0 16px;border-bottom:1px solid #263248}
    .dot{width:11px;height:11px;border-radius:50%;display:inline-block}
    .r{background:#f87171}.y{background:#fbbf24}.g{background:#34d399}
    .bar span.t{margin-left:10px;color:#94a3b8;font-size:13px}
    pre{margin:0;padding:14px 22px;font-family:'Noto Sans Mono CJK KR','DejaVu Sans Mono',monospace;
      font-size:13.2px;line-height:1.5;color:#dbe4f0;white-space:pre-wrap;word-break:break-all}
    .ln{color:#cbd5e1}
    .ln.head{color:#34d399;font-weight:700}
    .ln.warn{color:#fbbf24}
    .ln.dim{color:#64748b}
    .prompt{color:#818cf8;font-weight:700}
    """
    body = f"""
    <div class="term">
      <div class="bar"><span class="dot r"></span><span class="dot y"></span><span class="dot g"></span>
        <span class="t">solvent-watch — python3 -m solvent_watch run runs/02-alert/event.json</span></div>
      <pre><span class="prompt">$ python -m solvent_watch run runs/02-alert/event.json</span>
{''.join(lines_html)}</pre>
    </div>
    <div class="badge dark">실제 CLI 실행 출력 · 로컬 정책 모델</div>
    """
    return page(body, css, dark=True)


def screen_notify_alert() -> str:
    text = (ROOT / "runs" / "02-alert" / "notify.md").read_text(encoding="utf-8").strip()
    lines = text.splitlines()
    head = lines[0]
    bullets, rest = [], []
    phase = "bullets"
    for line in lines[1:]:
        if not line.strip():
            phase = "rest"
            rest.append("")
            continue
        if phase == "bullets" and line.startswith("·"):
            bullets.append(line[1:].strip())
        else:
            rest.append(line)
    # rest: "", "이번 주 지출 상한 ...", "", "준비한 다음 단계", bullets..., "", "초안을 ..."
    rest_clean = [r for r in rest if r.strip()]
    summary_line = rest_clean[0]
    steps_title = rest_clean[1]
    steps = [s[1:].strip() for s in rest_clean[2:-1] if s.startswith("·")]
    closing = rest_clean[-1]
    css = """
    .screen{background:#eef2f8}
    .card{position:absolute;left:64px;top:32px;width:1152px;height:656px;background:#fff;border-radius:18px;
      border:1px solid #d5dbe6;box-shadow:0 14px 40px rgba(16,24,40,.10);padding:34px 46px}
    .top{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px}
    .brand{font-size:15px;font-weight:700;color:#4f46e5}
    .meta{font-size:13px;color:#667085}
    .lead{font-size:25px;line-height:1.45;font-weight:700;color:#101828;margin:8px 0 16px}
    ul{margin:0 0 14px;padding-left:22px}
    li{font-size:19px;line-height:1.7;color:#344054;margin:3px 0}
    .metric{display:flex;gap:14px;align-items:baseline;background:#eef2ff;border:1px solid #c7d2fe;border-radius:12px;
      padding:15px 22px;margin:14px 0 18px}
    .metric b{font-size:25px;color:#312e81}
    .metric span{font-size:17px;color:#475467}
    .step-title{font-size:17px;font-weight:700;color:#065f46;margin:4px 0 8px}
    .steps li{font-size:18px;color:#1f2937}
    .close{margin-top:14px;padding-top:14px;border-top:1px dashed #cbd5e1;font-size:18px;font-weight:600;color:#b45309}
    """
    body = f"""
    <div class="card">
      <div class="top"><span class="brand">SOLVENT WATCH · 알림</span><span class="meta">runs/02-alert/notify.md · 2027-01-01 09:05</span></div>
      <div class="lead">{esc(head)}</div>
      <ul>{''.join(f'<li>{esc(b)}</li>' for b in bullets)}</ul>
      <div class="metric"><b>{esc(summary_line.split('·')[0].strip())}</b><span>· {esc(summary_line.split('·',1)[1].strip())}</span></div>
      <div class="step-title">{esc(steps_title)}</div>
      <ul class="steps">{''.join(f'<li>{esc(s)}</li>' for s in steps)}</ul>
      <div class="close">{esc(closing)}</div>
    </div>
    """
    return page(body, css)


def screen_weekly_card() -> str:
    text = (ROOT / "runs" / "final-state" / "cards" / "card-20270101090500.md").read_text(encoding="utf-8")
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    title = lines[0].lstrip("# ").strip()
    big = lines[1].replace("- **", "").replace("**", "")
    sub1 = lines[2].lstrip("- ")
    sub2 = lines[3].lstrip("- ").replace("**", "")
    bills, incomes = [], []
    section = None
    for line in lines[4:]:
        if line.startswith("근거 — 다음 고정 지출"):
            section = bills
            continue
        if line.startswith("근거 — 다음 입금"):
            section = incomes
            continue
        if line.startswith("_"):
            note = line.strip("_")
            continue
        if line.startswith("- ") and section is not None:
            section.append(line[2:].strip())
    css = """
    .screen{background:#0e1726}
    .card{position:absolute;left:60px;top:40px;width:1160px;height:640px;border-radius:20px;background:#131f33;
      border:1px solid #2a3a55;padding:30px 38px;color:#e6edf7;box-shadow:0 20px 50px rgba(0,0,0,.4)}
    .k{font-size:15px;font-weight:700;color:#818cf8;letter-spacing:.03em}
    h1{font-size:28px;margin:8px 0 14px;color:#f1f5f9}
    .big{font-size:76px;font-weight:800;color:#34d399;line-height:1.12;margin:8px 0 8px}
    .sub{font-size:21px;color:#cbd5e1;margin:5px 0}
    .cols{display:grid;grid-template-columns:1fr 1fr;gap:30px;margin-top:28px}
    .col h3{font-size:17px;color:#94a3b8;margin:0 0 10px;font-weight:700}
    .row{display:flex;justify-content:space-between;font-size:18px;padding:12px 0;border-bottom:1px solid #24344d;color:#e2e8f0}
    .row b{color:#f8fafc;font-weight:600}
    .note{position:absolute;left:38px;right:38px;bottom:20px;font-size:13px;color:#64748b}
    """
    def rows(items):
        out = []
        for it in items:
            parts = it.split(": ", 1)
            name = parts[0]
            detail = parts[1] if len(parts) > 1 else ""
            amt, _, when = detail.partition(", 다음 ")
            if when:
                out.append(f'<div class="row"><span>{esc(name)}</span><span><b>{esc(amt)}</b> · 다음 {esc(when)}</span></div>')
            else:
                amt2, _, when2 = detail.partition(", 예정 ")
                out.append(f'<div class="row"><span>{esc(name)}</span><span><b>{esc(amt2)}</b> · 예정 {esc(when2)}</span></div>')
        return "".join(out)
    body = f"""
    <div class="card">
      <div class="k">주간 카드 · state/cards/</div>
      <h1>{esc(title)}</h1>
      <div class="big">{esc(big.replace('이번 주 지출 상한: ', ''))}</div>
      <div class="sub">{esc(sub1)}</div>
      <div class="sub">{esc(sub2)}</div>
      <div class="cols">
        <div class="col"><h3>근거 — 다음 고정 지출</h3>{rows(bills)}</div>
        <div class="col"><h3>근거 — 다음 입금</h3>{rows(incomes)}</div>
      </div>
      <div class="note">{esc(note)}</div>
    </div>
    <div class="badge dark">실제 산출물 렌더링 · runs/final-state/cards/</div>
    """
    return page(body, css, dark=True)


def screen_approval() -> str:
    draft_path = next((ROOT / "runs" / "final-state" / "outbox").glob("draft-*.json"))
    receipt_path = next((ROOT / "runs" / "final-state" / "receipts").glob("*.json"))
    draft = json.loads(draft_path.read_text(encoding="utf-8"))
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    body_lines = [l for l in draft["body"].splitlines() if l.strip()][:8]
    css = """
    .screen{background:#eff3f9}
    .wrap{padding:36px 48px}
    .h{font-size:15px;font-weight:700;color:#4f46e5;margin-bottom:8px}
    h1{font-size:27px;margin:0 0 20px;color:#101828}
    .cols{display:grid;grid-template-columns:1fr 1fr;gap:24px}
    .panel{background:#fff;border:1px solid #d5dbe6;border-radius:16px;padding:26px 28px;height:540px;box-shadow:0 10px 28px rgba(16,24,40,.08);position:relative}
    .tag{display:inline-block;font-size:14px;font-weight:700;border-radius:999px;padding:5px 12px;margin-bottom:12px}
    .wait{background:#fef3c7;color:#92400e}
    .done{background:#d1fae5;color:#065f46}
    .field{font-size:14.5px;color:#667085;margin:14px 0 3px}
    .val{font-size:18px;color:#101828;font-weight:600}
    .body{margin-top:14px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:14px 16px;
      font-size:16px;line-height:1.68;color:#344054;white-space:pre-wrap}
    .mono{font-family:'Noto Sans Mono CJK KR',monospace;font-size:14px;color:#475467;word-break:break-all}
    .arrow{position:absolute;left:calc(50% - 18px);top:280px;width:36px;height:36px;border-radius:50%;background:#4f46e5;color:#fff;
      display:flex;align-items:center;justify-content:center;font-size:18px;font-weight:700;box-shadow:0 6px 14px rgba(79,70,229,.4)}
    .gate{display:flex;gap:10px;margin-bottom:14px}
    .pill{border:1px solid #f59e0b;background:#fffbeb;color:#92400e;border-radius:999px;padding:5px 12px;font-size:12.5px;font-weight:600}
    """
    body = f"""
    <div class="wrap">
      <div class="h">승인 게이트 · interrupt_on</div>
      <h1>초안은 승인 대기에서 멈추고, 승인 1건이 실행 영수증 1건이 됩니다</h1>
      <div class="gate"><span class="pill">send_draft</span><span class="pill">cancel_subscription</span><span class="pill">승인 전 실행 금지</span></div>
      <div class="cols">
        <div class="panel">
          <span class="tag wait">승인 대기 · 02-alert</span>
          <div class="field">받는 곳</div><div class="val">{esc(draft['to'])}</div>
          <div class="field">제목</div><div class="val">{esc(draft['subject'])}</div>
          <div class="field">본문 (초안)</div>
          <div class="body">{esc(chr(10).join(body_lines))}</div>
        </div>
        <div class="panel">
          <span class="tag done">승인 후 실행 · 03-approve</span>
          <div class="field">영수증</div><div class="mono">{esc(receipt['receipt_id'])}</div>
          <div class="field">실행 시각</div><div class="val">{esc(receipt['at'])}</div>
          <div class="field">채널</div><div class="val">{esc(receipt['channel'])} · {esc(receipt['status'])}</div>
          <div class="field">제목</div><div class="val">{esc(receipt['subject'])}</div>
          <div class="field">비고</div><div class="body">{esc(receipt['note'])}</div>
        </div>
      </div>
      <div class="arrow">→</div>
    </div>
    <div class="badge">실제 outbox·receipts 렌더링 · runs/final-state/</div>
    """
    return page(body, css)


def screen_silence() -> str:
    sizes = []
    for path in sorted((ROOT / "runs").glob("*/notify.md")):
        size = path.stat().st_size
        sizes.append((size, f"runs/{path.parent.name}/notify.md"))
    total = sum(s for s, _ in sizes)
    wc_lines = [f"{s:>7} {p}" for s, p in sizes] + [f"{total:>7} total"]
    wc_html = []
    for line in wc_lines:
        cls = "zero" if line.split()[0] == "0" else ""
        wc_html.append(f'<div class="{cls}">{esc(line)}</div>')
    trace = json.loads((ROOT / "runs" / "05-silence" / "trace.json").read_text(encoding="utf-8"))
    tools = [c["name"] for c in trace["child_runs"] if c["run_type"] == "tool" and c["name"] != "human-decision"]
    tool_html = "".join(f'<div class="tool"><span>{i}</span>{esc(t)}</div>' for i, t in enumerate(tools, 1))
    css = """
    .screen{background:#0b1220}
    .cols{display:grid;grid-template-columns:520px 1fr;gap:28px;padding:34px 40px}
    .term{background:#0f172a;border:1px solid #263248;border-radius:14px;padding:18px 22px;height:640px}
    .term h3{font-size:14px;color:#94a3b8;margin:0 0 12px;font-weight:600}
    .mono{font-family:'Noto Sans Mono CJK KR',monospace;font-size:17px;line-height:2.15;color:#cbd5e1;white-space:pre}
    .zero{color:#34d399;font-weight:700}
    .prompt{color:#818cf8}
    .right h1{font-size:56px;color:#f8fafc;margin:8px 0 6px}
    .right p{font-size:21px;color:#cbd5e1;line-height:1.6;margin:8px 0 24px}
    .box{background:#111d31;border:1px solid #26395a;border-radius:14px;padding:22px 24px;margin-bottom:20px}
    .box h3{font-size:15.5px;color:#94a3b8;margin:0 0 12px}
    .tool{display:flex;gap:10px;font-family:'Noto Sans Mono CJK KR',monospace;font-size:17px;color:#cbd5e1;padding:5px 0}
    .tool span{color:#64748b;width:18px;text-align:right}
    .result{border:1px solid #34d399;background:rgba(52,211,153,.08);color:#6ee7b7;border-radius:12px;padding:18px 22px;
      font-size:20px;font-weight:700}
    """
    body = f"""
    <div class="cols">
      <div class="term">
        <h3>terminal</h3>
        <div class="mono"><span class="prompt">$ wc -c runs/*/notify.md</span>
{''.join(wc_html)}</div>
      </div>
      <div class="right">
        <div class="kicker" style="color:#818cf8">침묵도 결과입니다</div>
        <h1>0줄</h1>
        <p>정정본이 다시 와도 숫자가 같으면, 에이전트는 아무 메시지도 보내지 않습니다.<br>notify.md는 0바이트로 남습니다.</p>
        <div class="box"><h3>runs/05-silence/trace.json — 도구 {len(tools)}단계</h3>{tool_html}</div>
        <div class="result">compare_with_last_report → decision: silence · lines: 0</div>
      </div>
    </div>
    <div class="badge dark">실제 파일 크기·실행 기록 렌더링 · 로컬 정책 모델</div>
    """
    return page(body, css, dark=True)


def screen_trace() -> str:
    trace = json.loads((ROOT / "runs" / "02-alert" / "trace.json").read_text(encoding="utf-8"))
    children = [c for c in trace["child_runs"] if c["run_type"] == "tool" and c["name"] != "human-decision"]
    dash = {"": "—"}

    def short(text: str, n: int) -> str:
        text = " ".join(str(text).split())
        return text if len(text) <= n else text[: n - 1] + "…"

    rows = []
    for i, child in enumerate(children, 1):
        args = json.dumps(child["inputs"].get("args", {}), ensure_ascii=False)
        result = child["outputs"].get("result", "")
        rows.append(
            f'<tr><td class="n">{i}</td><td class="tool">{esc(child["name"])}</td>'
            f'<td class="mono">{esc(short(args, 42))}</td><td class="mono">{esc(short(result, 78))}</td></tr>'
        )
    total_children = len(trace["child_runs"])
    css = """
    .screen{background:#f4f6fa}
    .wrap{padding:30px 44px}
    .kicker{font-size:13px;font-weight:700;color:#4f46e5}
    h1{font-size:29px;margin:6px 0 6px;color:#101828}
    .meta{font-size:15px;color:#667085;margin-bottom:16px}
    table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #d5dbe6;border-radius:12px;overflow:hidden}
    th{background:#eef2ff;color:#3730a3;font-size:14px;text-align:left;padding:12px 12px}
    td{padding:12px 12px;border-top:1px solid #e6eaf2;vertical-align:top;font-size:15px;color:#344054}
    td.n{color:#667085;width:36px;text-align:right}
    td.tool{font-weight:700;color:#101828;width:220px}
    td.mono{font-family:'Noto Sans Mono CJK KR',monospace;font-size:13.2px;line-height:1.5;color:#475467}
    """
    body = f"""
    <div class="wrap">
      <div class="kicker">실행 기록 · LangSmith run 스키마</div>
      <h1>runs/02-alert/trace.json — 도구 호출 {len(children)}건 · 전체 노드 {total_children}개</h1>
      <div class="meta">run_type chain · child_runs: llm/tool · inputs.event → outputs.decision / notify / reasons</div>
      <table>
        <thead><tr><th>#</th><th>도구</th><th>입력</th><th>결과 (요약)</th></tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
    </div>
    <div class="badge">실제 trace.json 렌더링</div>
    """
    return page(body, css)


def screen_reject() -> str:
    entries = [
        json.loads(line)
        for line in (ROOT / "runs" / "final-state" / "decisions.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    rejected = next(e for e in entries if e["status"] == "rejected")
    notify = (ROOT / "runs" / "08-no-reproposal" / "notify.md").read_text(encoding="utf-8").strip().splitlines()
    last = notify[-1]
    alert07 = (ROOT / "runs" / "07-reject" / "notify.md").read_text(encoding="utf-8").strip().splitlines()
    css = """
    .screen{background:#eef2f8}
    .wrap{padding:56px 52px}
    .kicker{font-size:15px;font-weight:700;color:#4f46e5}
    h1{font-size:29px;margin:6px 0 26px;color:#101828}
    .flow{display:grid;grid-template-columns:1fr 60px 1fr 60px 1fr;gap:10px;align-items:stretch}
    .step{background:#fff;border:1px solid #d5dbe6;border-radius:14px;padding:24px 24px;box-shadow:0 8px 20px rgba(16,24,40,.06)}
    .step .cap{font-size:14px;font-weight:700;color:#667085;margin-bottom:10px}
    .step .big{font-size:21px;font-weight:700;color:#101828;line-height:1.45}
    .step .sm{font-size:15px;color:#475467;line-height:1.6;margin-top:12px}
    .arrow{display:flex;align-items:center;justify-content:center;font-size:24px;color:#94a3b8}
    .rej{border-color:#fca5a5;background:#fef2f2}
    .ok{border-color:#6ee7b7;background:#ecfdf5}
    code{font-family:'Noto Sans Mono CJK KR',monospace;font-size:13.5px;color:#475467;word-break:break-all}
    """
    body = f"""
    <div class="wrap">
      <div class="kicker">거절은 학습됩니다</div>
      <h1>한 번 거절한 제안은 다시 묻지 않습니다 — 07-reject → 08-no-reproposal</h1>
      <div class="flow">
        <div class="step"><div class="cap">2027-03-01 · 07-reject</div>
          <div class="big">경보 7줄<br>해지 제안 1건</div>
          <div class="sm">{esc(alert07[0])}</div></div>
        <div class="arrow">→</div>
        <div class="step rej"><div class="cap">사용자 거절 · decisions.jsonl</div>
          <div class="big">“{esc(rejected['message'])}”</div>
          <div class="sm"><code>signature: {esc(rejected['signature'])}</code><br><code>status: {esc(rejected['status'])} · at: {esc(rejected['at'])}</code></div></div>
        <div class="arrow">→</div>
        <div class="step ok"><div class="cap">2027-04-01 · 08-no-reproposal</div>
          <div class="big">새 구독 경보 6줄<br>해지 재제안 없음</div>
          <div class="sm">{esc(last)}</div></div>
      </div>
      <div style="margin-top:22px;font-size:14px;color:#667085">해지처럼 되돌리기 어려운 제안은 거절 후 60일 동안 다시 올리지 않습니다. 결정과 사유는 state/decisions.jsonl에 남습니다.</div>
    </div>
    <div class="badge">실제 decisions.jsonl · notify.md 렌더링</div>
    """
    return page(body, css)


def screen_profile() -> str:
    profile = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    eval_results = json.loads((ROOT / "eval" / "results.json").read_text(encoding="utf-8"))
    rows = []
    for c in eval_results["cases"]:
        if c["group"] == "개인화":
            rows.append(f'<tr><td>{esc(c["title"])}</td><td>{"통과" if c["ok"] else "실패"}</td></tr>')
    pref = profile["preferences"]
    css = """
    .screen{background:#f4f6fa}
    .wrap{padding:36px 48px}
    .kicker{font-size:13px;font-weight:700;color:#4f46e5}
    h1{font-size:25px;margin:4px 0 16px;color:#101828}
    .cols{display:grid;grid-template-columns:430px 1fr;gap:26px}
    .panel{background:#fff;border:1px solid #d5dbe6;border-radius:14px;padding:18px 20px;box-shadow:0 8px 20px rgba(16,24,40,.06)}
    .panel h3{font-size:14px;color:#4f46e5;margin:0 0 10px}
    .kv{display:flex;justify-content:space-between;font-size:14px;padding:6px 0;border-bottom:1px solid #eef0f4}
    .kv span{color:#667085}.kv b{color:#101828}
    .mono{font-family:'Noto Sans Mono CJK KR',monospace;font-size:12.5px;line-height:1.65;color:#344054;white-space:pre-wrap;margin-top:12px}
    table{width:100%;border-collapse:collapse}
    td{padding:4px 6px;border-bottom:1px solid #eef0f4;font-size:13.5px;color:#344054;vertical-align:top}
    td:last-child{width:56px;text-align:right;color:#059669;font-weight:700}
    """
    ag = (ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines()
    ag_excerpt = "\n".join(ag[5:14])
    body = f"""
    <div class="wrap">
      <div class="kicker">개인화 · 같은 명세서, 다른 행동</div>
      <h1>profile.json과 AGENTS.md를 바꾸면 판단과 첫 제안이 달라집니다</h1>
      <div class="cols">
        <div class="panel">
          <h3>profile.json (판정기가 읽는 숫자)</h3>
          <div class="kv"><span>월 저축 목표</span><b>{profile['monthly_savings_target_krw']:,}원</b></div>
          <div class="kv"><span>구독 해지 정책</span><b>{esc(pref['subscription_cancel'])}</b></div>
          <div class="kv"><span>주당 지출 하한</span><b>{pref['weekly_cap_floor_krw']:,}원</b></div>
          <div class="kv"><span>침묵 기준 (0원 도달일)</span><b>{profile['silence']['zero_date_shift_days']}일</b></div>
          <div class="kv"><span>요금 인상 임계</span><b>{profile['silence']['min_price_increase_krw']:,}원 · {int(profile['silence']['min_price_increase_pct']*100)}%</b></div>
          <h3 style="margin-top:16px">AGENTS.md (Deep Agents 메모리)</h3>
          <div class="mono">{esc(ag_excerpt)}</div>
        </div>
        <div class="panel">
          <h3>검증 세트 개인화 5건 — 바꾸면 이렇게 달라집니다</h3>
          <table>{''.join(rows)}</table>
          <div style="margin-top:14px;font-size:13px;color:#667085">전체 검증 세트 {eval_results['passed']}/{eval_results['total']} 일치 · 판정 {eval_results['groups'].get('판정',{}).get('passed',0)}/{eval_results['groups'].get('판정',{}).get('total',0)} · 개인화 {eval_results['groups'].get('개인화',{}).get('passed',0)}/{eval_results['groups'].get('개인화',{}).get('total',0)} · 예제 8장면 {eval_results['groups'].get('예제 8장면',{}).get('passed',0)}/{eval_results['groups'].get('예제 8장면',{}).get('total',0)}</div>
        </div>
      </div>
    </div>
    <div class="badge">eval/results.json · 실행 결과</div>
    """
    return page(body, css)


def screen_title() -> str:
    css = """
    .screen{background:radial-gradient(1200px 600px at 18% 10%,#1e2a52 0%,#0b1220 58%,#070c16 100%);color:#f1f5f9}
    .inner{position:absolute;left:92px;top:150px;right:92px}
    .tag{display:inline-block;font-size:14px;font-weight:600;color:#a5b4fc;border:1px solid #3f4b7a;border-radius:999px;padding:6px 14px;background:rgba(30,41,82,.55)}
    h1{font-size:92px;line-height:1.05;margin:26px 0 14px;letter-spacing:-0.02em;font-weight:800}
    .sub{font-size:29px;color:#93c5fd;font-weight:600;margin-bottom:20px}
    .desc{font-size:21px;color:#cbd5e1;line-height:1.6;max-width:900px}
    .foot{position:absolute;left:92px;bottom:54px;font-size:15px;color:#64748b}
    """
    body = """
    <div class="inner">
      <span class="tag">2026 LangChain Personal Agent Hackathon · 팀 호야1203</span>
      <h1>Solvent Watch</h1>
      <div class="sub">변화가 있을 때만 말하는 개인 현금흐름 감시자</div>
      <div class="desc">통장 명세서가 도착할 때마다 60일 현금흐름을 다시 계산하고,<br>결론이 실제로 달라졌을 때만 알림과 다음 단계를 준비합니다.</div>
    </div>
    <div class="foot">LangChain Deep Agents · LangGraph · LangSmith run 스키마</div>
    """
    return page(body, css, dark=True)


def screen_summary() -> str:
    css = """
    .screen{background:radial-gradient(1100px 560px at 82% 12%,#1b2a4e 0%,#0b1220 60%,#070c16 100%);color:#e2e8f0}
    .inner{position:absolute;left:80px;top:80px;right:80px}
    .k{font-size:15px;font-weight:700;color:#818cf8}
    h1{font-size:46px;margin:10px 0 26px;color:#f8fafc}
    .grid{display:grid;grid-template-columns:1fr 1fr;gap:16px 22px}
    .cell{background:rgba(17,29,49,.85);border:1px solid #26395a;border-radius:14px;padding:16px 20px}
    .cell b{display:block;font-size:19px;color:#f1f5f9;margin-bottom:4px}
    .cell span{font-size:14.5px;color:#94a3b8;line-height:1.5}
    .links{position:absolute;left:80px;right:80px;bottom:44px;font-size:15px;color:#64748b}
    """
    body = """
    <div class="inner">
      <div class="k">Solvent Watch · 요약</div>
      <h1>평소에는 0줄, 달라졌을 때만 한 장</h1>
      <div class="grid">
        <div class="cell"><b>11개 도구 · 1,200경로 시뮬레이션</b><span>읽기 4개로 원문·이전 보고를 확인하고 simulate_60d가 0원 도달일을 계산합니다.</span></div>
        <div class="cell"><b>변화 판정기</b><span>지난 보고와 비교해 임계를 넘을 때만 경보하고, 해결은 한 줄, 변화가 없으면 0줄입니다.</span></div>
        <div class="cell"><b>승인 게이트</b><span>send_draft · cancel_subscription은 승인 전 실행되지 않고, 거절한 제안은 60일 다시 묻지 않습니다.</span></div>
        <div class="cell"><b>LangSmith run 스키마 기록</b><span>실행마다 trace.json · trace.md · notify.md. LANGCHAIN_TRACING_V2로 같은 실행이 LangSmith에도 올라갑니다.</span></div>
      </div>
    </div>
    <div class="links">github.com/Hoya1203/solvent-watch · 팀 호야1203 · 2026 LangChain Personal Agent Hackathon</div>
    """
    return page(body, css, dark=True)


def screen_diagram(svg_path: Path, name: str, width: int = 1120, height: int = 600) -> str:
    svg = svg_path.read_text(encoding="utf-8")
    css = """
    .screen{background:#ffffff;display:flex;align-items:center;justify-content:center}
    .holder{width:1180px}
    .holder svg{width:1180px;height:auto;display:block}
    """
    body = f'<div class="holder">{svg}</div><div class="badge">docs/' + name + '</div>'
    return page(body, css)


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    cli = capture_cli_outputs()
    screens = {
        "terminal_alert": screen_terminal_alert(cli),
        "notify_alert": screen_notify_alert(),
        "weekly_card": screen_weekly_card(),
        "approval": screen_approval(),
        "silence": screen_silence(),
        "trace": screen_trace(),
        "reject": screen_reject(),
        "profile": screen_profile(),
        "title": screen_title(),
        "summary": screen_summary(),
        "arch": screen_diagram(ROOT / "docs" / "architecture.svg", "architecture.svg"),
        "flow": screen_diagram(ROOT / "docs" / "flow.svg", "flow.svg"),
    }

    from playwright.sync_api import sync_playwright

    tmp_dir = Path(tempfile.mkdtemp(prefix="sw-shots-"))
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--font-render-hinting=none"])
        page_obj = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        for name, html_text in screens.items():
            html_path = tmp_dir / f"{name}.html"
            html_path.write_text(html_text, encoding="utf-8")
            page_obj.goto("file://" + str(html_path), wait_until="networkidle")
            page_obj.wait_for_timeout(250)
            out = SHOTS / f"{name}.jpg"
            page_obj.screenshot(path=str(out), type="jpeg", quality=90)
            print(f"{out.relative_to(ROOT)} ({out.stat().st_size:,} bytes)")
        browser.close()
    shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()

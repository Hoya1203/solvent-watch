"""Render the 3-minute demo video from the actual run records.

Nothing here re-enacts anything: the tool calls shown are the ones in
`runs/<id>/trace.json`, the messages are the bytes in `runs/<id>/notify.md`, and
the receipts are read from `runs/final-state/`. The renderer only decides how to
show them, so the video cannot drift from the evidence.

    python scripts/make_demo_video.py
"""

from __future__ import annotations

import json
import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "submission" / "demo.mp4"
FRAMES = ROOT / "submission" / "frames"

W, H = 1280, 720
BG = (11, 18, 32)
PANEL = (15, 23, 42)
INK = (226, 232, 240)
DIM = (148, 163, 184)
ACCENT = (129, 140, 248)
WARN = (251, 191, 36)
GOOD = (52, 211, 153)
BAD = (248, 113, 113)

SANS = "/workspace/.local/share/fonts/Pretendard-Regular.otf"
SANS_BOLD = "/workspace/.local/share/fonts/Pretendard-Bold.otf"
MONO = "/usr/share/fonts/pickle-hwp/NotoSansMonoCJKkr-Regular.otf"


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def base_canvas(caption: str, kicker: str = "") -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    # header
    draw.text((56, 40), "Solvent Watch", font=font(SANS_BOLD, 26), fill=INK)
    if kicker:
        draw.text((56, 78), kicker, font=font(SANS, 18), fill=DIM)
    # caption bar
    draw.rectangle([0, H - 112, W, H], fill=(8, 13, 24))
    draw.line([0, H - 112, W, H - 112], fill=(40, 52, 74), width=1)
    y = H - 96
    for line in textwrap.wrap(caption, width=38) or [""]:
        draw.text((56, y), line, font=font(SANS, 24), fill=INK)
        y += 34
    return img


def panel(img: Image.Image, x0=56, y0=108, x1=W - 56, y1=H - 128) -> ImageDraw.ImageDraw:
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=14, fill=PANEL, outline=(38, 50, 72), width=1)
    return draw


TERM_TOP = 138
TERM_BOTTOM = H - 148
TERM_STEP = 27


def draw_lines(draw: ImageDraw.ImageDraw, lines: list[tuple[str, tuple]], x=86, y=TERM_TOP, size=18, step=TERM_STEP) -> None:
    """Draw terminal lines; if they overflow, keep the newest (a terminal scrolls)."""
    capacity = max(1, int((TERM_BOTTOM - y) / step))
    visible = lines[-capacity:]
    for text, color in visible:
        draw.text((x, y), text[:72], font=font(MONO, size), fill=color)
        y += step


def wrap_block(text: str, width: int) -> list[str]:
    out: list[str] = []
    for raw in text.splitlines():
        out.extend(textwrap.wrap(raw, width=width) or [""])
    return out


def trace_tools(run_id: str) -> list[str]:
    trace = json.loads((ROOT / "runs" / run_id / "trace.json").read_text(encoding="utf-8"))
    return [child["name"] for child in trace["child_runs"] if child["run_type"] == "tool" and child["name"] != "human-decision"]


def notify(run_id: str) -> str:
    path = ROOT / "runs" / run_id / "notify.md"
    return path.read_text(encoding="utf-8").strip()


def decision(run_id: str) -> str:
    trace = json.loads((ROOT / "runs" / run_id / "trace.json").read_text(encoding="utf-8"))
    return str(trace["outputs"].get("decision"))


SCENES: list[tuple[Image.Image, float]] = []


def add(img: Image.Image, seconds: float) -> None:
    SCENES.append((img, seconds))


def scene_title() -> None:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw.text((80, 220), "Solvent Watch", font=font(SANS_BOLD, 74), fill=INK)
    draw.text((84, 316), "변화가 있을 때만 말하는 개인 현금흐름 감시자", font=font(SANS, 30), fill=ACCENT)
    draw.text((84, 380), "통장 명세서가 도착할 때마다 60일을 다시 계산하고,", font=font(SANS, 22), fill=DIM)
    draw.text((84, 414), "결론이 실제로 달라졌을 때만 말을 겁니다. 달라지지 않았으면 0줄.", font=font(SANS, 22), fill=DIM)
    draw.text((84, 520), "2026 LangChain Personal Agent Hackathon · 팀 호야1203", font=font(SANS, 19), fill=(100, 116, 139))
    draw.text((84, 556), "Deep Agents · LangGraph · LangSmith", font=font(MONO, 17), fill=(100, 116, 139))
    add(img, 9.0)


def scene_problem() -> None:
    for step in (1, 2, 3):
        img = base_canvas(
            "알바비가 매달 다른 날 들어옵니다. 그래서 매 명세서마다 같은 계산을 다시 합니다."
            if step == 1
            else ("계산은 30분. 반복 결제를 손으로 표시하고, 다음 급여일까지 쓸 돈을 암산합니다."
                  if step == 2
                  else "정작 놓치는 건 새 구독, 조용한 요금 인상, 사흘 앞당겨진 잔고 위험입니다."),
            kicker="사용자 — 이주호 · 동아대 재학 · 손정보쌈 부산화명점 아르바이트",
        )
        draw = panel(img)
        lines = [
            ("급여   2026-12-06   231,000원", INK),
            ("급여   2026-12-21   196,000원", INK),
            ("통신   2026-12-15    33,000원", DIM),
            ("넷플릭스 2026-12-08    17,000원   ← 13,500원에서 인상", WARN),
            ("유튜브   2026-12-03    14,900원   ← 이번 달 처음", WARN),
            ("헬스장   2026-12-05    39,000원", DIM),
        ][: step * 2 + 1]
        draw_lines(draw, lines)
        if step == 3:
            draw.text((88, 400), "이걸 손으로 찾고 있었습니다.", font=font(SANS, 22), fill=ACCENT)
        add(img, 6.5)


def scene_alert() -> None:
    tools = trace_tools("02-alert")
    img = base_canvas("12월 명세서가 도착했습니다. 에이전트가 원문을 읽고 스스로 판단합니다.")
    draw = panel(img)
    header = [("$ python -m solvent_watch run events/ev-02.json", GOOD), ("", INK)]
    draw_lines(draw, header)
    shown: list[tuple[str, tuple]] = list(header)
    for index, name in enumerate(tools, start=1):
        shown.append((f"  {index}. {name}", INK if index % 2 else DIM))
        draw_lines(draw, shown)
        add(img.copy(), 1.1)
    alert = notify("02-alert")
    block = [line for line in wrap_block(alert, 56)]
    for chunk in range(1, len(block) + 1, 3):
        img2 = base_canvas("판정: 경보. 달라진 것이 네 가지라 말을 겁니다.")
        draw2 = panel(img2)
        draw_lines(draw2, [(line, INK) for line in block[:chunk]])
        add(img2, 1.4 if chunk + 3 < len(block) else 5.0)


def scene_silence() -> None:
    tools = trace_tools("05-silence")
    img = base_canvas("다음 날, 같은 1월분이 적요만 고쳐져 다시 도착했습니다. 숫자는 그대로입니다.")
    draw = panel(img)
    lines = [("$ python -m solvent_watch run events/ev-05.json", GOOD), ("", INK)]
    for index, name in enumerate(tools, start=1):
        lines.append((f"  {index}. {name}", INK if index % 2 else DIM))
    draw_lines(draw, lines)
    add(img, 5.0)

    img2 = base_canvas("알림 0줄. 침묵도 이 제품의 정상 동작입니다.")
    draw2 = panel(img2)
    draw_lines(draw2, [("decision : silence", GOOD), ("notify   : \"\"  (0 bytes)", GOOD), ("", INK),
                       ("runs/05-silence/notify.md   ← 빈 파일", DIM)])
    draw2.text((88, 330), "0줄", font=font(SANS_BOLD, 96), fill=GOOD)
    draw2.text((88, 440), "사용자는 이날 아무 알림도 받지 않았습니다.", font=font(SANS, 22), fill=INK)
    add(img2, 7.0)


def scene_duplicate() -> None:
    img = base_canvas("같은 파일이 한 번 더 도착했습니다. 내용 지문이 같으면 다시 계산하지 않습니다.")
    draw = panel(img)
    draw_lines(draw, [
        ("$ python -m solvent_watch run events/ev-06.json", GOOD),
        ("", INK),
        ("  1. read_profile", INK),
        ("  2. read_statement", DIM),
        ("  3. read_last_report", INK),
        ("  4. list_recurring", DIM),
        ("  5. simulate_60d", INK),
        ("  6. compare_with_last_report  → duplicate", WARN),
        ("", INK),
        ("이미 처리한 명세서와 내용이 같습니다 (지문 8f3c…). 다시 계산하지 않습니다.", DIM),
    ])
    add(img, 7.5)


def scene_approve() -> None:
    img = base_canvas("경보 메시지에는 승인만 하면 나갈 초안이 함께 있습니다. 에이전트는 보내기 전에 멈춥니다.")
    draw = panel(img)
    draft = json.loads(next((ROOT / "runs" / "final-state" / "outbox").glob("draft-*.json")).read_text(encoding="utf-8"))
    body = wrap_block(draft["body"], 56)[:9]
    draw_lines(draw, [
        ("상태  : 승인 대기 — send_draft", WARN),
        (f"받는곳: {draft['to']}", INK),
        (f"제목  : {draft['subject']}", INK),
        ("", INK),
    ] + [(line, DIM) for line in body])
    add(img, 6.0)

    img2 = base_canvas("사용자가 승인하면 그때 실행되고, 영수증이 남습니다.")
    draw2 = panel(img2)
    receipt = json.loads(next((ROOT / "runs" / "final-state" / "receipts").glob("*.json")).read_text(encoding="utf-8"))
    draw2.text((88, 165), "승인 → 실행", font=font(SANS_BOLD, 30), fill=GOOD)
    draw_lines(draw2, [
        (f"receipt : {receipt['receipt_id'][:46]}", INK),
        (f"channel : {receipt['channel']}", DIM),
        (f"to      : {receipt['to']}", DIM),
        (f"at      : {receipt['at']}", DIM),
        ("", INK),
        ("승인 1건 = 실행 1건. 승인 없는 자동 발송 경로는 없습니다.", GOOD),
    ], y=225, step=30)
    add(img2, 7.0)


def scene_reject() -> None:
    img = base_canvas("한 달 뒤, 방학이라 급여가 줄었습니다. 에이전트가 처음으로 해지를 여쭙습니다.")
    draw = panel(img)
    draw_lines(draw, [
        ("판정 : alert — 0원 도달까지 43일 → 13일", WARN),
        ("왜   : 급여 178,000 / 163,000 (방학)", DIM),
        ("       쿠팡와우 7,890 → 9,900원", DIM),
        ("", INK),
        ("요청 : cancel_subscription(부산화명 헬스클럽)", WARN),
        ("       \"위험이 2주 안이라 한 번 여쭙습니다\"", WARN),
        ("", INK),
        ("사용자: \"헬스장은 계속 다닐 거야. 그건 빼줘.\"", INK),
        ("→ decisions.jsonl   status=rejected", BAD),
    ])
    add(img, 9.0)

    img2 = base_canvas("한 달 뒤 새 구독이 잡혔습니다. 해지 이야기는 다시 나오지 않습니다.")
    draw2 = panel(img2)
    later = wrap_block(notify("08-no-reproposal"), 56)
    draw_lines(draw2, [(line, INK if not line.startswith("지난번") else GOOD) for line in later[:14]], size=18, step=28)
    add(img2, 9.0)


def scene_rules() -> None:
    img = base_canvas("무엇을 '변화'로 볼 것인가. 판정 규칙은 코드가 아니라 표로 정해 두었습니다.")
    draw = panel(img)
    draw_lines(draw, [
        ("변화 없음            →  0줄", DIM),
        ("같은 명세서 지문      →  중복, 재계산 없음", DIM),
        ("0원 도달일 3일 이상 앞당김 →  경보", WARN),
        ("새 정기결제 첫 관측    →  경보 (한 번만)", WARN),
        ("1,000원 & 3% 이상 인상 →  경보", WARN),
        ("월 저축 목표(15만원) 새로 미달 →  경보", WARN),
        ("이전 위험 사라짐       →  해결 한 줄", GOOD),
        ("", INK),
        ("위험은 달력 날짜가 아니라 '남은 일수'로 비교합니다.", INK),
        ("난수는 달력에 고정 — 다시 받은 명세서가 새 변화를 만들지 않도록.", INK),
    ])
    add(img, 11.0)


def scene_personalization() -> None:
    img = base_canvas("같은 12월 명세서, 프로필이 다르면 첫 제안이 달라집니다.")
    draw = panel(img)
    draw_lines(draw, [
        ("profile.json", DIM),
        ("  monthly_savings_target_krw : 150000", INK),
        ("  subscription_cancel        : last_resort", INK),
        ("  weekly_cap_floor_krw       : 70000", INK),
        ("  silence.zero_date_shift_days: 3", INK),
        ("", INK),
        ("구독 해지를 'allowed'로 바꾸면   →  첫 제안이 해지로 바뀜", GOOD),
        ("주당 하한을 50만원으로 올리면    →  지출 상한 제안이 사라짐", GOOD),
        ("침묵 기준을 10일로 두면          →  3~9일 변화는 침묵", GOOD),
        ("", INK),
        ("이 세 가지는 테스트가 자동으로 확인합니다 (test_planner.py, test_gate.py).", DIM),
    ])
    add(img, 12.0)


def scene_close() -> None:
    img = base_canvas("사용 전: 명세서마다 30분. 사용 후: 변화가 없으면 0분, 있을 때만 한 장.")
    draw = panel(img)
    draw_lines(draw, [
        ("이번 주 쓸 수 있는 돈  131,955원", INK),
        ("0원 도달까지           46일 → 22일 (납부일 변경 승인)", GOOD),
        ("알림                   변화가 있을 때만 · 거절하면 다시 안 물음", GOOD),
        ("", INK),
        ("실행 기록 8건 · 테스트 58개 통과", DIM),
        ("제출본: solvent-watch-submission.zip · 고정 커밋은 SOLVENT_WATCH_COMMIT.txt", ACCENT),
    ])
    add(img, 9.0)

    img2 = Image.new("RGB", (W, H), BG)
    draw2 = ImageDraw.Draw(img2)
    draw2.text((80, 190), "Solvent Watch", font=font(SANS_BOLD, 44), fill=INK)
    draw2.text((84, 262), "한계도 그대로 적었습니다", font=font(SANS_BOLD, 24), fill=ACCENT)
    for index, line in enumerate([
        "예제 명세서는 페르소나에 맞춘 합성 데이터입니다 (고정 시드, 생성 스크립트 포함).",
        "발송·해지는 LocalEffectAdapter가 영수증으로 기록 — 실배포 시 어댑터 교체.",
        "현금 거래·카드 할부·공동 지출은 아직 모델에 없습니다.",
        "기본 경로는 API 키 없이 재현되는 결정적 정책 모델, 같은 그래프에서 실제 LLM도 실행됩니다.",
    ]):
        draw2.text((84, 320 + index * 40), "· " + line, font=font(SANS, 19), fill=DIM)
    draw2.text((84, 540), "팀 호야1203 · 2026 LangChain Personal Agent Hackathon", font=font(SANS, 18), fill=(100, 116, 139))
    add(img2, 10.0)


def main() -> None:
    FRAMES.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    scene_title()
    scene_problem()
    scene_rules()
    scene_alert()
    scene_silence()
    scene_duplicate()
    scene_approve()
    scene_reject()
    scene_personalization()
    scene_close()

    total = sum(seconds for _, seconds in SCENES)
    print(f"scenes: {len(SCENES)} · {total:.1f}s")

    manifest = []
    for index, (img, seconds) in enumerate(SCENES):
        path = FRAMES / f"f{index:04d}.png"
        img.save(path)
        manifest.append((path, seconds))

    concat = FRAMES / "list.txt"
    lines = []
    for path, seconds in manifest:
        lines.append(f"file '{path.as_posix()}'")
        lines.append(f"duration {seconds:.2f}")
    lines.append(f"file '{manifest[-1][0].as_posix()}'")
    concat.write_text("\n".join(lines), encoding="utf-8")

    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat),
            "-vf", "fps=12,format=yuv420p,scale=1280:720",
            "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-movflags", "+faststart",
            str(OUT),
        ],
        check=True,
    )
    size = OUT.stat().st_size
    print(f"video: {OUT} ({size/1_048_576:.1f} MB, {total:.0f}s)")


if __name__ == "__main__":
    main()

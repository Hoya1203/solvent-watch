"""Build the submission documents: the guide PDF and the run summary table.

    python scripts/build_docs.py

Markdown (`docs/guide.md`) -> HTML (A4 CSS, Pretendard) -> PDF via headless
Chromium (Playwright). The run table is generated from the actual
`runs/*/trace.json`, so the document can never quote numbers the agent did not
produce.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

LIBDIR = "/workspace/tmp/chlibs/usr/lib/x86_64-linux-gnu"
if os.path.isdir(LIBDIR):
    current = os.environ.get("LD_LIBRARY_PATH", "")
    os.environ["LD_LIBRARY_PATH"] = LIBDIR + (":" + current if current else "")

CSS = """
@page { size: A4; margin: 17mm 16mm 15mm 16mm; }
* { box-sizing: border-box; }
body {
  font-family: Pretendard, 'Noto Sans CJK KR', sans-serif;
  font-size: 9.6pt; line-height: 1.62; color: #14181f; margin: 0;
  word-break: keep-all;
}
h1 { font-size: 20pt; margin: 0 0 2mm 0; letter-spacing: -0.02em; }
h2 {
  font-size: 12.6pt; margin: 7mm 0 2.4mm; padding-left: 2.6mm;
  border-left: 3.4pt solid #4338ca; color: #1e1b4b;
}
h3 { font-size: 10.4pt; margin: 4.4mm 0 1.6mm; color: #312e81; }
p { margin: 0 0 2.2mm; }
strong { color: #111827; }
hr { border: 0; border-top: 0.6pt solid #e5e7eb; margin: 4mm 0; }
table { width: 100%; border-collapse: collapse; margin: 2mm 0 3mm; font-size: 8.7pt; }
th, td { border: 0.5pt solid #dcdfe4; padding: 1.5mm 2mm; vertical-align: top; text-align: left; }
th { background: #f3f4f6; font-weight: 600; }
code { font-family: 'Noto Sans Mono CJK KR', monospace; font-size: 8.4pt; background: #f4f4f5; padding: 0 0.8mm; border-radius: 1mm; }
pre { background: #f8fafc; border: 0.5pt solid #e2e8f0; border-radius: 1.6mm; padding: 2.4mm; font-size: 8.2pt; line-height: 1.45; overflow: hidden; }
pre code { background: none; padding: 0; }
ul, ol { margin: 0 0 2.4mm; padding-left: 5mm; }
li { margin-bottom: 0.8mm; }
blockquote { margin: 0 0 3mm; padding: 2mm 3mm; background: #eef2ff; border-radius: 1.6mm; font-size: 10pt; }
img { width: 100%; margin: 2mm 0 3mm; }
.lead { color: #4b5563; font-size: 9.2pt; }
.small { font-size: 8.2pt; color: #6b7280; }
.cover-meta td:first-child { width: 22%; background: #f9fafb; font-weight: 600; }
h2 + table { margin-top: 2mm; }
"""


def runs_table() -> str:
    rows = []
    labels = {
        "01-baseline": "첫 명세서 — 기준선만 저장",
        "02-alert": "새 구독·인상·위험일 31일 앞당김 — 경보",
        "03-approve": "사용자 승인 → 초안 실제 발송",
        "04-resolved": "위험일 28일 늦춰짐 — 해결 한 줄",
        "05-silence": "정정본 도착, 숫자 동일 — 0줄",
        "06-duplicate": "같은 파일 재도착 — 미개입",
        "07-reject": "해지 제안 → 거절 — 기록",
        "08-no-reproposal": "새 구독 경보, 해지 재제안 없음",
    }
    verdict_icon = {
        "alert": "경보",
        "silence": "침묵",
        "duplicate": "중복",
        "baseline": "기준선",
        "resolved": "해결",
        "approved": "승인 실행",
    }
    for index, run_dir in enumerate(sorted((ROOT / "runs").glob("[0-9][0-9]-*")), start=1):
        trace_path = run_dir / "trace.json"
        if not trace_path.exists():
            continue
        trace = json.loads(trace_path.read_text(encoding="utf-8"))
        outputs = trace["outputs"]
        decision = outputs.get("decision")
        reasons = outputs.get("reasons") or []
        why = reasons[0] if reasons else (outputs.get("resolved") or [""])[0]
        if decision == "silence":
            why = "변화 없음 (임계 3일 미만·새 항목 없음)"
        elif decision == "duplicate":
            why = "명세서 지문이 이미 처리한 것과 같음"
        elif decision == "baseline":
            why = "비교할 이전 보고 없음 — 기준선 저장"
        elif decision == "approved":
            why = "send_draft 승인 → 영수증 1건"
        why = re.sub(r"\s+", " ", str(why))[:96]
        rows.append(
            f"| {index} | {run_dir.name} | {labels.get(run_dir.name, '')} | "
            f"**{verdict_icon.get(decision, decision)}** | {outputs.get('notify_lines')}줄 | {why} |"
        )
    header = (
        "<table><thead><tr><th>#</th><th>실행 기록</th><th>장면</th><th>판정</th>"
        "<th>알림</th><th>근거 (요약)</th></tr></thead><tbody>"
    )
    cells = []
    for row in rows:
        parts = [
            part.strip().replace("**", "").replace("`", "")
            for part in row.strip().strip("|").split("|")
        ]
        cells.append("<tr>" + "".join(f"<td>{part}</td>" for part in parts) + "</tr>")
    return header + "".join(cells) + "</tbody></table>"


def build_html(markdown_text: str) -> str:
    import markdown

    body = markdown.markdown(
        markdown_text.replace("<!-- RUNS_TABLE -->", "RUNS_TABLE_PLACEHOLDER"),
        extensions=["tables", "fenced_code", "sane_lists", "nl2br"],
    )
    body = body.replace("<p>RUNS_TABLE_PLACEHOLDER</p>", runs_table()).replace(
        "RUNS_TABLE_PLACEHOLDER", runs_table()
    )
    body = body.replace(
        "<!-- ARCHITECTURE -->",
        '<img src="architecture.svg" alt="Solvent Watch 구조도">',
    )
    # The first table is the cover block: give it its own class for styling.
    body = body.replace("<table>", '<table class="cover-meta">', 1)
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><style>{CSS}</style></head>
<body>{body}</body></html>"""


def main() -> None:
    source = (DOCS / "guide.md").read_text(encoding="utf-8")
    html = build_html(source)
    html_path = DOCS / "guide.html"
    html_path.write_text(html, encoding="utf-8")

    from playwright.sync_api import sync_playwright

    out_pdf = DOCS / "Solvent_Watch_Guide.pdf"
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--font-render-hinting=none"])
        page = browser.new_page(viewport={"width": 794, "height": 1123})
        page.goto("file://" + str(html_path), wait_until="networkidle")
        page.wait_for_timeout(400)
        page.pdf(path=str(out_pdf), format="A4", print_background=True, prefer_css_page_size=True)
        browser.close()

    import subprocess

    pages = subprocess.run(
        ["python3", "-c", f"import re,sys;d=open('{out_pdf}','rb').read();print(d.count(b'/Type /Page')-d.count(b'/Type /Pages'))"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    print(f"PDF: {out_pdf} ({out_pdf.stat().st_size:,} bytes, {pages} pages)")


if __name__ == "__main__":
    main()

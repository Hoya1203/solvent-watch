"""Everything the agent must remember between one statement and the next.

A file store, on purpose: the judge can open `state/` and see exactly what the
agent knew, what it already told the user, what the user refused, and what was
sent. There is no hidden database and no wall-clock dependency — every record is
written with the event's own timestamp.

Layout
------
state/
  reports/rep-<id>.json     every report the agent produced (baseline included)
  notified.json             the last report the user actually saw -> the diff gate's baseline
  processed.json            statement fingerprint -> report id (duplicate detection)
  decisions.jsonl           approve / reject decisions, append-only
  outbox/draft-<id>.json    prepared messages that have not been sent
  receipts/<id>.json        what an approved external action did
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Iterable


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    os.replace(temp, path)


def _read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _slug(text: str) -> str:
    cleaned = re.sub(r"[^0-9a-zA-Z가-힣]+", "-", text).strip("-").lower()
    return cleaned[:40] or "item"


class Store:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.state = self.root / "state"
        (self.state / "reports").mkdir(parents=True, exist_ok=True)
        (self.state / "outbox").mkdir(parents=True, exist_ok=True)
        (self.state / "receipts").mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ reports
    def save_report(self, report: dict) -> dict:
        _write_json(self.state / "reports" / f"{report['report_id']}.json", report)
        return report

    def get_report(self, report_id: str) -> dict | None:
        return _read_json(self.state / "reports" / f"{report_id}.json")

    def reports(self) -> list[dict]:
        return [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((self.state / "reports").glob("rep-*.json"))
        ]

    def last_report(self) -> dict | None:
        items = self.reports()
        return items[-1] if items else None

    # ----------------------------------------------------------------- notified
    def last_notified(self) -> dict | None:
        """The last report the user actually saw — the diff gate compares to this."""
        payload = _read_json(self.state / "notified.json")
        if not payload:
            return None
        return payload

    def mark_notified(self, report: dict) -> None:
        _write_json(self.state / "notified.json", report)

    # ---------------------------------------------------------------- processed
    def processed(self) -> dict:
        return _read_json(self.state / "processed.json", default={}) or {}

    def is_processed(self, fingerprint: str) -> bool:
        return fingerprint in self.processed()

    def mark_processed(self, fingerprint: str, report_id: str) -> None:
        data = self.processed()
        data[fingerprint] = report_id
        _write_json(self.state / "processed.json", data)

    # ---------------------------------------------------------------- decisions
    def record_decision(self, *, signature: str, status: str, message: str, run_id: str, at: str, detail: dict | None = None) -> None:
        path = self.state / "decisions.jsonl"
        entry = {
            "signature": signature,
            "status": status,
            "message": message,
            "run_id": run_id,
            "at": at,
            "detail": detail or {},
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def decisions(self) -> list[dict]:
        path = self.state / "decisions.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def rejected_signatures(self) -> set[str]:
        return {d["signature"] for d in self.decisions() if d["status"] == "rejected"}

    def approved_signatures(self) -> set[str]:
        return {d["signature"] for d in self.decisions() if d["status"] == "approved"}

    def cancel_refused_recently(self, at: str, days: int = 60) -> bool:
        """True when a cancellation was refused by the user inside the cooldown.

        A refusal is about one proposal, but asking again the next month about a
        different subscription reads as "the agent did not listen". Cancellations
        are hard to undo, so they stay off the table for a while.
        """
        from .util import to_day

        cutoff = to_day(at[:10]) - days
        for entry in self.decisions():
            if entry["status"] != "rejected":
                continue
            if not entry["signature"].startswith("cancel:"):
                continue
            try:
                if to_day(entry["at"][:10]) >= cutoff:
                    return True
            except ValueError:
                continue
        return False

    def decision_for(self, signature: str) -> dict | None:
        for entry in reversed(self.decisions()):
            if entry["signature"] == signature:
                return entry
        return None

    # ------------------------------------------------------------------- outbox
    def create_draft(self, draft: dict) -> dict:
        _write_json(self.state / "outbox" / f"{draft['draft_id']}.json", draft)
        return draft

    def get_draft(self, draft_id: str) -> dict | None:
        return _read_json(self.state / "outbox" / f"{draft_id}.json")

    def drafts(self) -> list[dict]:
        return [
            json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((self.state / "outbox").glob("draft-*.json"))
        ]

    def mark_draft_sent(self, draft_id: str, receipt_id: str) -> None:
        draft = self.get_draft(draft_id)
        if not draft:
            return
        draft["status"] = "sent"
        draft["receipt_id"] = receipt_id
        self.create_draft(draft)

    # ----------------------------------------------------------------- receipts
    def add_receipt(self, receipt: dict) -> dict:
        _write_json(self.state / "receipts" / f"{receipt['receipt_id']}.json", receipt)
        return receipt

    def receipts(self) -> list[dict]:
        return [
            json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((self.state / "receipts").glob("*.json"))
        ]

    # -------------------------------------------------------------------- misc
    def snapshot(self) -> dict:
        return {
            "reports": [r["report_id"] for r in self.reports()],
            "notified": (self.last_notified() or {}).get("report_id"),
            "processed": sorted(self.processed()),
            "decisions": self.decisions(),
            "drafts": [{"draft_id": d["draft_id"], "status": d.get("status")} for d in self.drafts()],
            "receipts": [r["receipt_id"] for r in self.receipts()],
        }


def new_id(prefix: str, at: str, suffix: str = "") -> str:
    stamp = re.sub(r"[^0-9]", "", at)[:14]
    tail = f"-{_slug(suffix)}" if suffix else ""
    return f"{prefix}-{stamp}{tail}"


def unique(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out

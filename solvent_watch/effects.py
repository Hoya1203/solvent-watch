"""External effects, behind one seam.

The point of the hackathon entry is the approval gate, not a specific provider
API. Every outbound action therefore goes through an adapter: the shipped
``LocalEffectAdapter`` records what *would* leave — the exact text, recipient and
timestamp — in ``state/receipts/`` and marks the draft sent, so a demo and a
judge's replay are honest and repeatable. A real deployment swaps in an email or
messaging adapter implementing the same two methods.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol

from .store import Store


class EffectAdapter(Protocol):
    def send_message(self, draft: dict) -> dict: ...

    def cancel_subscription(self, *, merchant: str, target_key: str, reason: str) -> dict: ...


class LocalEffectAdapter:
    """Records the action locally instead of contacting a third party."""

    def __init__(self, store: Store, *, at: str | None = None):
        self.store = store
        self.at = at or datetime.now(timezone.utc).isoformat(timespec="seconds")

    def send_message(self, draft: dict) -> dict:
        receipt_id = f"rcpt-{draft['draft_id']}"
        receipt = {
            "receipt_id": receipt_id,
            "kind": "message",
            "status": "delivered(local)",
            "at": self.at,
            "channel": draft.get("channel"),
            "to": draft.get("to"),
            "subject": draft.get("subject"),
            "body": draft.get("body"),
            "draft_id": draft["draft_id"],
            "signature": draft.get("signature"),
            "note": "LocalEffectAdapter: 실제 발송 대신 outbox 기록. 실배포 시 이메일/메시징 어댑터로 교체.",
        }
        self.store.add_receipt(receipt)
        self.store.mark_draft_sent(draft["draft_id"], receipt_id)
        return receipt

    def cancel_subscription(self, *, merchant: str, target_key: str, reason: str) -> dict:
        receipt = {
            "receipt_id": f"rcpt-cancel-{target_key.replace(' ', '-')}",
            "kind": "cancel",
            "status": "requested(local)",
            "at": self.at,
            "merchant": merchant,
            "target_key": target_key,
            "reason": reason,
            "signature": f"cancel:{target_key}",
            "note": "LocalEffectAdapter: 실제 해지 요청 대신 기록. 실배포 시 구독 관리 API로 교체.",
        }
        self.store.add_receipt(receipt)
        return receipt

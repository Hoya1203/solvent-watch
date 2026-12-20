"""The profile, the memory file, and the store's bookkeeping."""

from __future__ import annotations

import json

from solvent_watch.profile import DEFAULTS, Profile, _merge, load_agents_md, load_profile
from solvent_watch.store import Store


def test_profile_loads_the_shipped_knobs(profile):
    assert profile.name == "김도윤"
    assert profile.savings_target == 150000
    assert profile.zero_date_shift_days == 3
    assert profile.cancel_policy == "last_resort"
    assert profile.ranked_actions[0] == "bill_date_shift"


def test_missing_profile_falls_back_to_defaults():
    assert DEFAULTS["preferences"]["subscription_cancel"] == "last_resort"
    merged = _merge(DEFAULTS, {"monthly_savings_target_krw": 5})
    assert merged["monthly_savings_target_krw"] == 5
    assert merged["silence"]["zero_date_shift_days"] == 3


def test_changelog_lists_what_changes_behaviour(profile):
    text = "\n".join(profile.changelog())
    assert "150,000원" in text
    assert "last_resort" in text


def test_agents_md_is_shipped_as_memory(repo_root):
    memory = load_agents_md(repo_root / "AGENTS.md")
    assert "별빛마트" in memory
    assert "마지막 수단" in memory


def test_store_tracks_reports_decisions_and_duplicates(tmp_path):
    store = Store(tmp_path)
    report = {"report_id": "rep-1", "statement": {"fingerprint": "fp-1"}, "as_of": "2027-01-31"}
    store.save_report(report)
    assert store.last_report()["report_id"] == "rep-1"
    assert store.last_notified() is None
    store.mark_notified(report)
    assert store.last_notified()["report_id"] == "rep-1"

    assert store.is_processed("fp-1") is False
    store.mark_processed("fp-1", "rep-1")
    assert store.is_processed("fp-1") is True

    store.record_decision(signature="cancel:x", status="rejected", message="싫어", run_id="r", at="2027-02-28T10:00:00+09:00")
    assert store.rejected_signatures() == {"cancel:x"}
    assert store.cancel_refused_recently("2027-03-31T09:00:00+09:00") is True
    assert store.cancel_refused_recently("2027-09-01T09:00:00+09:00") is False


def test_cancel_cooldown_ignores_other_refusals(tmp_path):
    store = Store(tmp_path)
    store.record_decision(signature="bill_date_shift:x", status="rejected", message="나중에", run_id="r", at="2027-02-28T10:00:00+09:00")
    assert store.cancel_refused_recently("2027-03-01T09:00:00+09:00") is False


def test_draft_lifecycle(tmp_path):
    store = Store(tmp_path)
    draft = {"draft_id": "draft-1", "signature": "bill_date_shift:x", "status": "draft"}
    store.create_draft(draft)
    assert store.get_draft("draft-1")["status"] == "draft"
    store.mark_draft_sent("draft-1", "rcpt-1")
    assert store.get_draft("draft-1")["status"] == "sent"
    assert store.get_draft("draft-1")["receipt_id"] == "rcpt-1"


def test_profile_round_trip_as_dict(profile):
    payload = json.loads(json.dumps(profile.as_dict(), ensure_ascii=False))
    assert payload["name"] == "김도윤"
    assert Profile(data=_merge(DEFAULTS, payload), source="t").savings_target == 150000

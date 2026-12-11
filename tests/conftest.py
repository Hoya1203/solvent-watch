"""Shared fixtures: an isolated workspace, the shipped example statements."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from solvent_watch.profile import load_profile  # noqa: E402
from solvent_watch.statement import parse_file  # noqa: E402


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def profile():
    return load_profile(ROOT / "profile.json")


@pytest.fixture()
def workspace(tmp_path: Path) -> dict:
    """A throw-away base dir with data, profile and memory, like a judge's checkout."""
    base = tmp_path / "repo"
    (base / "events").mkdir(parents=True)
    for path in (ROOT / "events").iterdir():
        if path.suffix == ".csv":
            shutil.copy2(path, base / "events" / path.name)
    shutil.copy2(ROOT / "profile.json", base / "profile.json")
    shutil.copy2(ROOT / "AGENTS.md", base / "AGENTS.md")
    return {"base": base}


@pytest.fixture(scope="session")
def statement_nov():
    return parse_file(ROOT / "events" / "statement_2026-11-30.csv")


@pytest.fixture(scope="session")
def statement_dec():
    return parse_file(ROOT / "events" / "statement_2026-12-31.csv")


@pytest.fixture(scope="session")
def statement_feb():
    return parse_file(ROOT / "events" / "statement_2027-02-28.csv")


@pytest.fixture(scope="session")
def demo(tmp_path_factory):
    """Run the eight-event story once; every assertion about it reads this."""
    from solvent_watch.scenarios import run_demo

    base = tmp_path_factory.mktemp("demo")
    (base / "events").mkdir()
    for path in (ROOT / "events").iterdir():
        if path.suffix == ".csv":
            shutil.copy2(path, base / "events" / path.name)
    shutil.copy2(ROOT / "profile.json", base / "profile.json")
    shutil.copy2(ROOT / "AGENTS.md", base / "AGENTS.md")
    outcomes = run_demo(base)
    return {"base": base, "outcomes": {o.run_id: o for o in outcomes}, "list": outcomes}

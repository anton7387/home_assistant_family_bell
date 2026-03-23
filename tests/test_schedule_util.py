"""Unit tests for schedule calculation (no Home Assistant install required)."""

from __future__ import annotations

import importlib.util
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FB = ROOT / "custom_components" / "family_bell"


@pytest.fixture(scope="module", autouse=True)
def _load_family_bell_submodules():
    """Load integration submodules without importing integration __init__ (avoids voluptuous)."""
    cc = types.ModuleType("custom_components")
    cc.__path__ = [str(ROOT / "custom_components")]
    fb = types.ModuleType("custom_components.family_bell")
    fb.__path__ = [str(FB)]
    sys.modules["custom_components"] = cc
    sys.modules["custom_components.family_bell"] = fb
    for name, fname in (
        ("const", "const.py"),
        ("models", "models.py"),
        ("schedule_util", "schedule_util.py"),
    ):
        fq = f"custom_components.family_bell.{name}"
        spec = importlib.util.spec_from_file_location(fq, FB / fname)
        mod = importlib.util.module_from_spec(spec)
        assert spec.loader
        sys.modules[fq] = mod
        spec.loader.exec_module(mod)
    yield


def test_next_fire_weekdays_future_today():
    from custom_components.family_bell.const import SCHEDULE_WEEKDAYS
    from custom_components.family_bell.models import Bell, BellSchedule
    from custom_components.family_bell.schedule_util import next_fire_utc

    sched = BellSchedule(
        schedule_type=SCHEDULE_WEEKDAYS,
        time="23:59:59",
        days_of_week=[0, 1, 2, 3, 4],
    )
    b = Bell(
        bell_id="1",
        title="T",
        message="m",
        target_entity_id="media_player.x",
        schedule=sched,
    )
    now = datetime(2026, 3, 23, 12, 0, 0, tzinfo=timezone.utc)
    nxt = next_fire_utc(b, now, "UTC")
    assert nxt is not None
    assert nxt.weekday() < 5


def test_next_fire_once_past_returns_none():
    from custom_components.family_bell.const import SCHEDULE_ONCE
    from custom_components.family_bell.models import Bell, BellSchedule
    from custom_components.family_bell.schedule_util import next_fire_utc

    sched = BellSchedule(
        schedule_type=SCHEDULE_ONCE,
        time="08:00:00",
        once_date="2020-01-01",
    )
    b = Bell(
        bell_id="1",
        title="T",
        message="m",
        target_entity_id="media_player.x",
        schedule=sched,
    )
    now = datetime(2026, 3, 23, 12, 0, 0, tzinfo=timezone.utc)
    assert next_fire_utc(b, now, "UTC") is None

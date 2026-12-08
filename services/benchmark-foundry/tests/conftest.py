"""Shared foundry test fixtures."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from foundry.scenarios import SCENARIOS, get_scenario

FIXED_NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def fixed_now() -> datetime:
    return FIXED_NOW


@pytest.fixture(params=sorted(SCENARIOS))
def any_scenario(request):
    return get_scenario(request.param)

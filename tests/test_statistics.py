"""Home Assistant's own statistics for the cost totals that Kurve resets."""

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
    do_adhoc_statistics,
    statistics_during_period,
)

from homeassistant.components.recorder import Recorder
from homeassistant.core import HomeAssistant

from .conftest import make_dashboard
from .test_sensor import TODAY_COST_ID, _poll_at, _setup, _utc


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock: Recorder, enable_custom_integrations):
    """Start the recorder before Home Assistant, which it requires."""
    yield


async def test_statistics_sum_does_not_go_negative(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_api,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Home Assistant's own statistics see Kurve's midnight reset as a new period.

    Before this fix, 1.70 -> 0 -> 0.012 was recorded as a sum of -1.688.
    """
    freezer.move_to(_utc("2026-12-07T23:50:00+00:00"))
    mock_api.get_dashboard.return_value = make_dashboard(todays_cost=1.70)
    await _setup(hass)

    mock_api.get_dashboard.return_value = make_dashboard(todays_cost=0.0)
    await _poll_at(hass, freezer, "2026-12-08T00:01:00+00:00")
    mock_api.get_dashboard.return_value = make_dashboard(todays_cost=0.012)
    await _poll_at(hass, freezer, "2026-12-08T00:21:00+00:00")
    await async_wait_recording_done(hass)

    for start in ("2026-12-07T23:50:00+00:00", "2026-12-08T00:00:00+00:00", "2026-12-08T00:20:00+00:00"):
        do_adhoc_statistics(hass, start=_utc(start))
        await async_wait_recording_done(hass)

    stats = await hass.async_add_executor_job(
        statistics_during_period,
        hass,
        _utc("2026-12-07T23:00:00+00:00"),
        None,
        {TODAY_COST_ID},
        "5minute",
    )
    sums = [round(row["sum"], 6) for row in stats[TODAY_COST_ID]]
    assert sums == [0.0, 0.0, 0.012]

"""Tests for the price sensor and the cost totals that Kurve resets."""

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    mock_restore_cache_with_extra_data,
)

from custom_components.mykurve_energy.const import DOMAIN
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import make_consumption, make_dashboard

TODAY_COST = "mykurve_energy_todays_usage_cost_gbp"
MONTH_COST = "mykurve_energy_monthly_consumption_cost_gbp"
TODAY_COST_ID = "sensor.mykurve_today_s_usage_cost"
MONTH_COST_ID = "sensor.mykurve_monthly_usage_cost"


def _utc(text: str) -> datetime:
    return dt_util.parse_datetime(text)


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    """Set up the entry, with the cost sensors under the entity IDs they have today."""
    await hass.config.async_set_time_zone("Europe/London")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="MyKurve Energy: user@example.com",
        data={CONF_USERNAME: "user@example.com", CONF_PASSWORD: "secret"},
        unique_id=f"{DOMAIN}_user@example.com",
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    for unique_id, entity_id in ((TODAY_COST, TODAY_COST_ID), (MONTH_COST, MONTH_COST_ID)):
        registry.async_get_or_create(
            "sensor",
            DOMAIN,
            unique_id,
            suggested_object_id=entity_id.removeprefix("sensor."),
            config_entry=entry,
        )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _poll_at(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, when: str
) -> None:
    """Move the clock to `when` and let both coordinators poll."""
    freezer.move_to(_utc(when))
    # Past the 5 minute poll interval, so the coordinators' timers fire.
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=5, seconds=1))
    await hass.async_block_till_done()


def _last_reset(hass: HomeAssistant, entity_id: str) -> str | None:
    return hass.states.get(entity_id).attributes.get("last_reset")


async def test_price_is_per_kwh(hass: HomeAssistant, mock_api) -> None:
    """The unit rate is a price per kWh, which the Energy dashboard accepts."""
    await _setup(hass)
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, "mykurve_energy_price_gbp")
    state = hass.states.get(entity_id)
    assert state.state == "0.25"
    assert state.attributes["unit_of_measurement"] == "GBP/kWh"
    assert "device_class" not in state.attributes
    assert "state_class" not in state.attributes


async def test_first_run_starts_at_period_start(
    hass: HomeAssistant, mock_api, freezer: FrozenDateTimeFactory
) -> None:
    """With nothing restored, the current day and month began at local midnight."""
    freezer.move_to(_utc("2026-12-08T10:00:00+00:00"))
    await _setup(hass)

    assert _last_reset(hass, TODAY_COST_ID) == "2026-12-08T00:00:00+00:00"
    assert _last_reset(hass, MONTH_COST_ID) == "2026-12-01T00:00:00+00:00"


async def test_first_run_uses_local_time(
    hass: HomeAssistant, mock_api, freezer: FrozenDateTimeFactory
) -> None:
    """In British Summer Time the day starts at 23:00 UTC the evening before."""
    freezer.move_to(_utc("2026-07-01T00:30:00+01:00"))
    await _setup(hass)

    assert _last_reset(hass, TODAY_COST_ID) == "2026-07-01T00:00:00+01:00"
    assert _last_reset(hass, MONTH_COST_ID) == "2026-07-01T00:00:00+01:00"


async def test_reset_starts_new_period(
    hass: HomeAssistant, mock_api, freezer: FrozenDateTimeFactory
) -> None:
    """A drop to near zero moves last_reset; rises and small corrections don't."""
    freezer.move_to(_utc("2026-12-07T23:50:00+00:00"))
    mock_api.get_dashboard.return_value = make_dashboard(todays_cost=1.70)
    await _setup(hass)
    first = _last_reset(hass, TODAY_COST_ID)
    assert first == "2026-12-07T00:00:00+00:00"

    # Kurve sets today's cost to zero just after midnight.
    mock_api.get_dashboard.return_value = make_dashboard(todays_cost=0.0)
    await _poll_at(hass, freezer, "2026-12-08T00:01:00+00:00")
    assert _last_reset(hass, TODAY_COST_ID) == "2026-12-08T00:01:00+00:00"

    # Usage during the day, then a correction of less than 10%: same period.
    mock_api.get_dashboard.return_value = make_dashboard(todays_cost=1.00)
    await _poll_at(hass, freezer, "2026-12-08T08:00:00+00:00")
    mock_api.get_dashboard.return_value = make_dashboard(todays_cost=0.95)
    await _poll_at(hass, freezer, "2026-12-08T08:10:00+00:00")
    assert _last_reset(hass, TODAY_COST_ID) == "2026-12-08T00:01:00+00:00"
    # The monthly cost didn't change, so its period didn't either.
    assert _last_reset(hass, MONTH_COST_ID) == "2026-12-01T00:00:00+00:00"


async def test_monthly_reset_starts_new_period(
    hass: HomeAssistant, mock_api, freezer: FrozenDateTimeFactory
) -> None:
    """The monthly cost works the same way when Kurve starts a new month."""
    freezer.move_to(_utc("2026-12-31T23:50:00+00:00"))
    mock_api.get_consumption_graph.return_value = make_consumption(cost=80.0)
    await _setup(hass)
    assert _last_reset(hass, MONTH_COST_ID) == "2026-12-01T00:00:00+00:00"

    mock_api.get_consumption_graph.return_value = make_consumption(cost=0.0)
    await _poll_at(hass, freezer, "2027-01-01T00:02:00+00:00")
    assert _last_reset(hass, MONTH_COST_ID) == "2027-01-01T00:02:00+00:00"


@pytest.mark.parametrize(
    ("cost_now", "expected_last_reset"),
    [
        # Kurve reset while Home Assistant was off: a new period from now.
        (0.0, "2026-12-08T00:10:00+00:00"),
        # Still the same day: keep the restored period.
        (1.80, "2026-12-07T00:00:00+00:00"),
    ],
)
async def test_restart_keeps_period(
    hass: HomeAssistant,
    mock_api,
    freezer: FrozenDateTimeFactory,
    cost_now: float,
    expected_last_reset: str,
) -> None:
    """The previous value and last_reset survive a restart."""
    freezer.move_to(_utc("2026-12-08T00:10:00+00:00"))
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(TODAY_COST_ID, "1.7"),
                {"previous": 1.70, "last_reset": "2026-12-07T00:00:00+00:00"},
            )
        ],
    )
    mock_api.get_dashboard.return_value = make_dashboard(todays_cost=cost_now)
    await _setup(hass)

    assert _last_reset(hass, TODAY_COST_ID) == expected_last_reset


async def test_restart_while_unavailable_keeps_previous(
    hass: HomeAssistant, mock_api, freezer: FrozenDateTimeFactory
) -> None:
    """The previous value is restored even if the sensor was unavailable at shutdown."""
    freezer.move_to(_utc("2026-12-08T00:10:00+00:00"))
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(TODAY_COST_ID, "unavailable"),
                {"previous": 1.70, "last_reset": "2026-12-07T00:00:00+00:00"},
            )
        ],
    )
    mock_api.get_dashboard.return_value = make_dashboard(todays_cost=0.0)
    await _setup(hass)

    assert _last_reset(hass, TODAY_COST_ID) == "2026-12-08T00:10:00+00:00"

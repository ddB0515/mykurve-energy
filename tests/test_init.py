"""Tests for setup, polling and recovery."""

from datetime import timedelta

import httpx
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.mykurve_energy.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import make_dashboard

ALL_KEYS = [
    "mykurve_energy_usage_kwh",
    "mykurve_energy_price_gbp",
    "mykurve_energy_remaining_balance_gbp",
    "mykurve_energy_todays_usage_kwh",
    "mykurve_energy_todays_usage_cost_gbp",
    "mykurve_energy_monthly_consumption_kwh",
    "mykurve_energy_monthly_consumption_cost_gbp",
]

NEW_SENSOR_KEYS = [
    "mykurve_energy_valve_status",
    "mykurve_energy_emergency_credit_remaining_gbp",
    "mykurve_energy_emergency_credit_allowance_gbp",
    "mykurve_energy_credit_threshold_gbp",
    "mykurve_energy_last_meter_reading",
    "mykurve_energy_standing_charge",
]

DISABLED_SENSOR_KEYS = [
    "mykurve_energy_last_payment_gbp",
    "mykurve_energy_debt_amount_gbp",
    "mykurve_energy_payment_plan",
]

BINARY_SENSOR_KEYS = [
    "mykurve_energy_emergency_credit_active",
    "mykurve_energy_emergency_credit_available",
]


def _entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="MyKurve Energy: user@example.com",
        data={CONF_USERNAME: "user@example.com", CONF_PASSWORD: "secret"},
        unique_id=f"{DOMAIN}_user@example.com",
    )
    entry.add_to_hass(hass)
    return entry


def _state(hass: HomeAssistant, unique_id: str, platform: str = "sensor"):
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id)
    assert entity_id is not None, unique_id
    return hass.states.get(entity_id)


async def _poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=5, seconds=1))
    await hass.async_block_till_done()


async def test_setup_creates_all_sensors(hass: HomeAssistant, mock_api) -> None:
    """All 7 sensors keep their unique IDs and share 2 API calls."""
    entry = _entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    states = {key: _state(hass, key).state for key in ALL_KEYS}
    assert states == {
        "mykurve_energy_usage_kwh": "1500.5",
        "mykurve_energy_price_gbp": "0.25",
        "mykurve_energy_remaining_balance_gbp": "12.34",
        "mykurve_energy_todays_usage_kwh": "4.2",
        "mykurve_energy_todays_usage_cost_gbp": "1.05",
        "mykurve_energy_monthly_consumption_kwh": "88.0",
        "mykurve_energy_monthly_consumption_cost_gbp": "22.0",
    }
    # One call per data source, not one per sensor.
    assert mock_api.get_dashboard.await_count == 1
    assert mock_api.get_consumption_graph.await_count == 1


async def test_dashboard_detail_sensors(hass: HomeAssistant, mock_api) -> None:
    """The extra dashboard sensors read their fields; rarely used ones start disabled."""
    entry = _entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    states = {key: _state(hass, key).state for key in NEW_SENSOR_KEYS}
    assert states == {
        "mykurve_energy_valve_status": "Connected",
        "mykurve_energy_emergency_credit_remaining_gbp": "5.0",
        "mykurve_energy_emergency_credit_allowance_gbp": "5.0",
        "mykurve_energy_credit_threshold_gbp": "0.0",
        "mykurve_energy_last_meter_reading": "2026-12-02T18:32:55+00:00",
        "mykurve_energy_standing_charge": "0.782",
    }
    binary = {
        key: _state(hass, key, "binary_sensor").state for key in BINARY_SENSOR_KEYS
    }
    assert binary == {
        "mykurve_energy_emergency_credit_active": "off",
        "mykurve_energy_emergency_credit_available": "on",
    }

    registry = er.async_get(hass)
    for key in DISABLED_SENSOR_KEYS:
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, key)
        assert entity_id is not None, key
        assert registry.async_get(entity_id).disabled_by is er.RegistryEntryDisabler.INTEGRATION
        assert hass.states.get(entity_id) is None
    # All dashboard entities still share one request.
    assert mock_api.get_dashboard.await_count == 1


async def test_setup_retries_when_api_is_down(hass: HomeAssistant, mock_api) -> None:
    """A timeout during startup puts the entry in retry instead of dropping sensors."""
    mock_api.get_dashboard.side_effect = httpx.ReadTimeout("slow")
    entry = _entry(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_sensors_recover_after_failed_poll(hass: HomeAssistant, mock_api) -> None:
    """Sensors go unavailable on a failed poll and come back on the next good one."""
    entry = _entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    mock_api.get_dashboard.side_effect = httpx.ReadTimeout("slow")
    await _poll(hass)
    assert _state(hass, "mykurve_energy_remaining_balance_gbp").state == STATE_UNAVAILABLE
    assert _state(hass, "mykurve_energy_todays_usage_kwh").state == STATE_UNAVAILABLE
    # The consumption sensors use a separate request, so they stay up.
    assert _state(hass, "mykurve_energy_monthly_consumption_kwh").state == "88.0"

    mock_api.get_dashboard.side_effect = None
    mock_api.get_dashboard.return_value = make_dashboard(balance=9.99)
    await _poll(hass)
    assert _state(hass, "mykurve_energy_remaining_balance_gbp").state == "9.99"
    assert entry.state is ConfigEntryState.LOADED


async def test_unload(hass: HomeAssistant, mock_api) -> None:
    """The entry unloads cleanly."""
    entry = _entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED

"""Shared entity helpers for MyKurve Energy."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity import DeviceInfo

from .const import DOMAIN


def mykurve_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Device info shared by all MyKurve entities so they group under one device."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="MyKurve",
    )

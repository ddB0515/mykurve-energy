"""Binary sensors for MyKurve emergency credit."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from mykurve.data_classes import Dashboard

from .const import DOMAIN
from .coordinator import MyKurveDashboardCoordinator, MyKurveData
from .entity import mykurve_device_info


@dataclass(frozen=True, kw_only=True)
class MyKurveBinarySensorEntityDescription(BinarySensorEntityDescription):
    """MyKurve Energy binary sensor description."""
    value_fn: Callable[[Dashboard], bool | None]


BINARY_SENSOR_TYPES = (
    MyKurveBinarySensorEntityDescription(
        key=f"{DOMAIN}_emergency_credit_active",
        icon="mdi:cash-lock-open",
        name="Emergency credit active",
        value_fn=lambda res: res.emergencyCreditIsActive,
    ),
    MyKurveBinarySensorEntityDescription(
        key=f"{DOMAIN}_emergency_credit_available",
        icon="mdi:cash-check",
        name="Emergency credit available",
        value_fn=lambda res: res.isEmergencyCreditAvailable,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up MyKurve Energy binary sensors."""
    data: MyKurveData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        MyKurveBinarySensor(data.dashboard, entry, description)
        for description in BINARY_SENSOR_TYPES
    )


class MyKurveBinarySensor(
    CoordinatorEntity[MyKurveDashboardCoordinator], BinarySensorEntity
):
    """Binary sensor read from the MyKurve dashboard."""

    entity_description: MyKurveBinarySensorEntityDescription

    def __init__(
        self,
        coordinator: MyKurveDashboardCoordinator,
        entry: ConfigEntry,
        description: MyKurveBinarySensorEntityDescription,
    ) -> None:
        """Set up the binary sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = description.key
        self._attr_name = description.name
        self._attr_device_info = mykurve_device_info(entry)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Return the state of the binary sensor."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

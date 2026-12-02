"""Support for MyKurve Energy Pricing data"""

from __future__ import annotations
from datetime import datetime
import logging
from dataclasses import dataclass
from collections.abc import Callable

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription, SensorDeviceClass, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from mykurve.data_classes import ConsumptionGraph, Dashboard

from .const import DOMAIN
from .coordinator import (
    MyKurveConsumptionCoordinator,
    MyKurveDashboardCoordinator,
    MyKurveData,
)

_LOGGER = logging.getLogger(__name__)


def _device_info(entry: ConfigEntry) -> DeviceInfo:
    """Device info shared by all MyKurve sensors so they group under one device."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="MyKurve",
    )

@dataclass(frozen=True, kw_only=True)
class MyKurveSensorEntityDescription(SensorEntityDescription):
    """MyKurve Energy sensor description."""
    value_fn: Callable[[Dashboard], StateType | datetime]

ENERGY_METER_SENSOR_TYPES = (
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_usage_kwh",
        icon="mdi:fire",
        name="Energy usage kWh",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda res: res.lastMeterReading,
    ),
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_price_gbp",
        icon="mdi:cash-multiple",
        name="Energy price usage",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="GBP",
        value_fn=lambda res: res.tariffHistory.tariffInForceNow.rate,
    ),
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_remaining_balance_gbp",
        icon="mdi:cash",
        name="Remaining balance",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="GBP",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda res: res.combinedBalance,
    ),
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_todays_usage_kwh",
        icon="mdi:lightning-bolt",
        name="Today's usage",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda res: res.todaysUsage,
    ),
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_todays_usage_cost_gbp",
        icon="mdi:cash-clock",
        name="Today's usage cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="GBP",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda res: res.todaysUsageCost,
    ),
)

@dataclass(frozen=True, kw_only=True)
class MyKurveConsumptionSensorEntityDescription(SensorEntityDescription):
    """MyKurve Energy monthly consumption sensor description."""
    value_fn: Callable[[ConsumptionGraph], StateType | datetime]

MONTHLY_CONSUMPTION_SENSOR_TYPES = (
    MyKurveConsumptionSensorEntityDescription(
        key=f"{DOMAIN}_monthly_consumption_kwh",
        icon="mdi:lightning-bolt",
        name="Monthly usage",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda res: res.consumptionMeter.totalPagedConsumptionValue,
    ),
    MyKurveConsumptionSensorEntityDescription(
        key=f"{DOMAIN}_monthly_consumption_cost_gbp",
        icon="mdi:cash-clock",
        name="Monthly usage cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="GBP",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda res: res.consumptionMeter.totalPagedConsumptionCost,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """MyKurve Energy Sensor Setup"""
    data: MyKurveData = hass.data[DOMAIN][entry.entry_id]

    # The coordinators already hold data from their first refresh, so the sensors
    # don't need to update before being added.
    async_add_entities(
        MyKurveSensor(data.dashboard, entry, description)
        for description in ENERGY_METER_SENSOR_TYPES
    )
    async_add_entities(
        MyKurveConsumptionSensor(data.consumption, entry, description)
        for description in MONTHLY_CONSUMPTION_SENSOR_TYPES
    )

class MyKurveSensor(CoordinatorEntity[MyKurveDashboardCoordinator], SensorEntity):
    """Entity object for MyKurve Energy sensor"""

    entity_description: MyKurveSensorEntityDescription

    def __init__(
        self,
        coordinator: MyKurveDashboardCoordinator,
        entry: ConfigEntry,
        description: MyKurveSensorEntityDescription,
    ) -> None:
        """Set up the sensor with the initial values."""
        super().__init__(coordinator)
        self._attr_unique_id = description.key
        self._attr_name = description.name
        self._attr_device_info = _device_info(entry)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | datetime:
        """Return the state of the sensor."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)


class MyKurveConsumptionSensor(
    CoordinatorEntity[MyKurveConsumptionCoordinator], SensorEntity
):
    """Entity object for MyKurve Energy monthly consumption sensor"""

    entity_description: MyKurveConsumptionSensorEntityDescription

    def __init__(
        self,
        coordinator: MyKurveConsumptionCoordinator,
        entry: ConfigEntry,
        description: MyKurveConsumptionSensorEntityDescription,
    ) -> None:
        """Set up the sensor with the initial values."""
        super().__init__(coordinator)
        self._attr_unique_id = description.key
        self._attr_name = description.name
        self._attr_device_info = _device_info(entry)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | datetime:
        """Return the state of the sensor."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

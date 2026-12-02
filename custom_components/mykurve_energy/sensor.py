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
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util
from mykurve.data_classes import ConsumptionGraph, Dashboard

from .const import DOMAIN
from .coordinator import (
    MyKurveConsumptionCoordinator,
    MyKurveDashboardCoordinator,
    MyKurveData,
)
from .entity import mykurve_device_info

_LOGGER = logging.getLogger(__name__)


def _timestamp(value: str | datetime | None) -> datetime | None:
    """Kurve sends dates as ISO strings; the library passes them through unparsed."""
    if value is None or isinstance(value, datetime):
        return value
    return dt_util.parse_datetime(value)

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
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_valve_status",
        icon="mdi:valve",
        name="Valve status",
        value_fn=lambda res: res.valveStatus,
    ),
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_emergency_credit_remaining_gbp",
        icon="mdi:cash-lock-open",
        name="Emergency credit remaining",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="GBP",
        value_fn=lambda res: res.emergencyCreditRemaining,
    ),
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_emergency_credit_allowance_gbp",
        icon="mdi:cash-lock",
        name="Emergency credit allowance",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="GBP",
        value_fn=lambda res: res.emergencyCreditAllowance,
    ),
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_credit_threshold_gbp",
        icon="mdi:cash-minus",
        name="Credit threshold",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="GBP",
        value_fn=lambda res: res.creditThreshold,
    ),
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_last_meter_reading",
        icon="mdi:clock-check-outline",
        name="Last meter reading",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda res: _timestamp(res.lastMeterReadingDate),
    ),
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_standing_charge",
        icon="mdi:cash-sync",
        name="Standing charge",
        # A daily rate, not an amount of money, so no MONETARY device class.
        native_unit_of_measurement="GBP/day",
        value_fn=lambda res: res.tariffHistory.tariffInForceNow.standingCharge,
    ),
    # Empty for most accounts, so off until someone turns them on.
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_last_payment_gbp",
        icon="mdi:cash-plus",
        name="Last payment",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="GBP",
        entity_registry_enabled_default=False,
        value_fn=lambda res: res.lastPayAmount,
    ),
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_debt_amount_gbp",
        icon="mdi:cash-remove",
        name="Debt amount",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="GBP",
        entity_registry_enabled_default=False,
        value_fn=lambda res: res.agedDebtAmount,
    ),
    MyKurveSensorEntityDescription(
        key=f"{DOMAIN}_payment_plan",
        icon="mdi:calendar-clock",
        name="Payment plan",
        entity_registry_enabled_default=False,
        value_fn=lambda res: res.paymentPlan,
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
        self._attr_device_info = mykurve_device_info(entry)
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
        self._attr_device_info = mykurve_device_info(entry)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | datetime:
        """Return the state of the sensor."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

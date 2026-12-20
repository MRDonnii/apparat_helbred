"""Sensor platform for Apparat- & Kompressor-Helbredsvagt."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CYCLE_STATUS_OPTIONS, DOMAIN, STATUS_OPTIONS
from .coordinator import ApparatHelbredCoordinator
from .entity import ApparatHelbredApplianceEntity, ApparatHelbredGlobalEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensor entities."""
    coordinator: ApparatHelbredCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = [GlobalProblemsCountSensor(coordinator)]
    for appliance_id, analyzer in coordinator.analyzers.items():
        entities.extend(
            [
                ApplianceStatusSensor(coordinator, appliance_id),
                ApplianceDutyCycleSensor(coordinator, appliance_id),
                ApplianceDailyEnergySensor(coordinator, appliance_id),
            ]
        )
        if analyzer.config.cycle_kwh > 0:
            entities.extend(
                [
                    ApplianceCycleStatusSensor(coordinator, appliance_id),
                    ApplianceEstimatedPriceSensor(coordinator, appliance_id),
                    AppliancePriceNowSensor(coordinator, appliance_id),
                    AppliancePriceRemainingSensor(coordinator, appliance_id),
                    ApplianceEstimatedEndTimeSensor(coordinator, appliance_id),
                ]
            )
    async_add_entities(entities)


class GlobalProblemsCountSensor(ApparatHelbredGlobalEntity, SensorEntity):
    """Global sensor reporting the count of active appliance problems."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:counter"

    def __init__(self, coordinator: ApparatHelbredCoordinator) -> None:
        super().__init__(coordinator, key="global_problems", platform="sensor", entity_slug="problemer")

    @property
    def native_value(self) -> int:
        return self.coordinator.problem_count

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "appliances_monitored": len(self.coordinator.analyzers),
            "active_alarms": self.coordinator.active_alarms,
        }


class ApplianceStatusSensor(ApparatHelbredApplianceEntity, SensorEntity):
    """Per-appliance health status enum sensor."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUS_OPTIONS
    _attr_icon = "mdi:heart-pulse"

    def __init__(self, coordinator: ApparatHelbredCoordinator, appliance_id: str) -> None:
        super().__init__(coordinator, appliance_id=appliance_id, key="appliance_status")

    @property
    def native_value(self) -> str | None:
        ev = self.evaluation
        return ev.status if ev is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ev = self.evaluation
        if ev is None:
            return {}
        return {
            "appliance_id": ev.appliance_id,
            "appliance_type": ev.appliance_type,
            "is_running": ev.is_running,
            "current_power_w": ev.current_power_w,
            "current_run_minutes": ev.current_run_minutes,
            "current_idle_hours": ev.current_idle_hours,
            "avg_run_minutes": ev.avg_run_minutes,
            "avg_pause_minutes": ev.avg_pause_minutes,
            "cycles_count": ev.cycles_count,
            "learning_complete": ev.learning_complete,
            "learning_progress_pct": ev.learning_progress_pct,
            "anomaly_reason": ev.anomaly_reason,
            "is_snoozed": ev.is_snoozed,
            "snoozed_until": ev.snoozed_until,
        }


class ApplianceDutyCycleSensor(ApparatHelbredApplianceEntity, SensorEntity):
    """Per-appliance compressor duty cycle sensor (%)."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:gauge"

    def __init__(self, coordinator: ApparatHelbredCoordinator, appliance_id: str) -> None:
        super().__init__(coordinator, appliance_id=appliance_id, key="appliance_duty_cycle")

    @property
    def native_value(self) -> float | None:
        ev = self.evaluation
        return ev.duty_cycle_pct if ev is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ev = self.evaluation
        if ev is None:
            return {}
        return {
            "avg_run_minutes": ev.avg_run_minutes,
            "avg_pause_minutes": ev.avg_pause_minutes,
            "cycles_count": ev.cycles_count,
            "is_running": ev.is_running,
        }


class ApplianceDailyEnergySensor(ApparatHelbredApplianceEntity, SensorEntity):
    """Per-appliance estimated daily kWh and baseline deviation sensor."""

    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_icon = "mdi:lightning-bolt-circle"

    def __init__(self, coordinator: ApparatHelbredCoordinator, appliance_id: str) -> None:
        super().__init__(coordinator, appliance_id=appliance_id, key="appliance_daily_energy")

    @property
    def native_value(self) -> float | None:
        ev = self.evaluation
        return ev.estimated_daily_kwh if ev is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ev = self.evaluation
        if ev is None:
            return {}
        return {
            "rolling_7d_daily_kwh": ev.rolling_7d_daily_kwh,
            "baseline_daily_kwh": ev.baseline_daily_kwh,
            "baseline_deviation_pct": ev.baseline_deviation_pct,
            "learning_complete": ev.learning_complete,
            "learning_progress_pct": ev.learning_progress_pct,
        }


class ApplianceCycleStatusSensor(ApparatHelbredApplianceEntity, SensorEntity):
    """Per-appliance cycle status sensor (Kører / Klar / Slukket)."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = CYCLE_STATUS_OPTIONS
    _attr_icon = "mdi:state-machine"

    def __init__(self, coordinator: ApparatHelbredCoordinator, appliance_id: str) -> None:
        super().__init__(
            coordinator,
            appliance_id=appliance_id,
            key="cycle_status",
            platform="sensor",
            entity_slug="status",
        )

    @property
    def native_value(self) -> str | None:
        ev = self.evaluation
        return ev.cycle_status if ev is not None else None


class ApplianceEstimatedPriceSensor(ApparatHelbredApplianceEntity, SensorEntity):
    """Per-appliance estimated full cycle price sensor (kr)."""

    _attr_native_unit_of_measurement = "kr"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:cash"

    def __init__(self, coordinator: ApparatHelbredCoordinator, appliance_id: str) -> None:
        super().__init__(
            coordinator,
            appliance_id=appliance_id,
            key="estimated_price",
            platform="sensor",
            entity_slug="estimeret_pris",
        )

    @property
    def native_value(self) -> float | None:
        ev = self.evaluation
        return ev.cycle_estimated_price if ev is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        cfg = self.coordinator.analyzers[self._appliance_id].config
        return {
            "kwh_pr_koersel": cfg.cycle_kwh,
            "varighed_min": cfg.cycle_duration_min,
        }


class AppliancePriceNowSensor(ApparatHelbredApplianceEntity, SensorEntity):
    """Per-appliance accrued cycle price so far sensor (kr)."""

    _attr_native_unit_of_measurement = "kr"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:cash-clock"

    def __init__(self, coordinator: ApparatHelbredCoordinator, appliance_id: str) -> None:
        super().__init__(
            coordinator,
            appliance_id=appliance_id,
            key="price_now",
            platform="sensor",
            entity_slug="pris_nu",
        )

    @property
    def native_value(self) -> float | None:
        ev = self.evaluation
        return ev.cycle_price_now if ev is not None else None


class AppliancePriceRemainingSensor(ApparatHelbredApplianceEntity, SensorEntity):
    """Per-appliance remaining cycle price sensor (kr)."""

    _attr_native_unit_of_measurement = "kr"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:cash-fast"

    def __init__(self, coordinator: ApparatHelbredCoordinator, appliance_id: str) -> None:
        super().__init__(
            coordinator,
            appliance_id=appliance_id,
            key="price_remaining",
            platform="sensor",
            entity_slug="pris_tilbage",
        )

    @property
    def native_value(self) -> float | None:
        ev = self.evaluation
        return ev.cycle_price_remaining if ev is not None else None


class ApplianceEstimatedEndTimeSensor(ApparatHelbredApplianceEntity, SensorEntity):
    """Per-appliance estimated cycle end time sensor (HH:MM or '—')."""

    _attr_icon = "mdi:clock-end"

    def __init__(self, coordinator: ApparatHelbredCoordinator, appliance_id: str) -> None:
        super().__init__(
            coordinator,
            appliance_id=appliance_id,
            key="estimated_end_time",
            platform="sensor",
            entity_slug="estimeret_sluttid",
        )

    @property
    def native_value(self) -> str | None:
        ev = self.evaluation
        return ev.cycle_estimated_end_time if ev is not None else None

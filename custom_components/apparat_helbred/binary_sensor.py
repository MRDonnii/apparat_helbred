"""Binary sensor platform for Apparat- & Kompressor-Helbredsvagt."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import ApparatHelbredCoordinator
from .entity import ApparatHelbredApplianceEntity, ApparatHelbredGlobalEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up binary sensor entities."""
    coordinator: ApparatHelbredCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[BinarySensorEntity] = [GlobalProblemBinarySensor(coordinator)]
    for appliance_id, analyzer in coordinator.analyzers.items():
        entities.append(ApplianceAnomalyBinarySensor(coordinator, appliance_id))
        if analyzer.config.cycle_kwh > 0:
            entities.append(ApplianceCycleRunningBinarySensor(coordinator, appliance_id))
    async_add_entities(entities)


class GlobalProblemBinarySensor(ApparatHelbredGlobalEntity, BinarySensorEntity):
    """Global binary sensor indicating whether any appliance has an active anomaly."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:alert-circle-check-outline"

    def __init__(self, coordinator: ApparatHelbredCoordinator) -> None:
        super().__init__(coordinator, key="global_problem", platform="binary_sensor", entity_slug="problem")

    @property
    def is_on(self) -> bool:
        return self.coordinator.has_problem

    @property
    def icon(self) -> str:
        return "mdi:alert-circle" if self.is_on else "mdi:check-circle-outline"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "problem_count": self.coordinator.problem_count,
            "appliances_monitored": len(self.coordinator.analyzers),
            "active_alarms": self.coordinator.active_alarms,
        }


class ApplianceAnomalyBinarySensor(ApparatHelbredApplianceEntity, BinarySensorEntity):
    """Per-appliance anomaly binary sensor."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: ApparatHelbredCoordinator, appliance_id: str) -> None:
        super().__init__(coordinator, appliance_id=appliance_id, key="appliance_anomaly")

    @property
    def is_on(self) -> bool:
        ev = self.evaluation
        return bool(ev.is_anomaly) if ev is not None else False

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ev = self.evaluation
        if ev is None:
            return {}
        return {
            "appliance_id": ev.appliance_id,
            "appliance_type": ev.appliance_type,
            "status": ev.status,
            "anomalies": ev.anomalies,
            "suppressed_anomalies": ev.suppressed_anomalies,
            "anomaly_reason": ev.anomaly_reason,
            "is_snoozed": ev.is_snoozed,
            "snoozed_until": ev.snoozed_until,
        }


class ApplianceCycleRunningBinarySensor(ApparatHelbredApplianceEntity, BinarySensorEntity):
    """Per-appliance running binary sensor with delay_off cooldown (when cycle_kwh > 0)."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: ApparatHelbredCoordinator, appliance_id: str) -> None:
        super().__init__(
            coordinator,
            appliance_id=appliance_id,
            key="cycle_running",
            platform="binary_sensor",
            entity_slug="korer",
        )

    @property
    def is_on(self) -> bool:
        ev = self.evaluation
        return bool(ev.cycle_running) if ev is not None else False

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        cfg = self.coordinator.analyzers[self._appliance_id].config
        ev = self.evaluation
        return {
            "cycle_started_at": ev.cycle_started_at if ev is not None else None,
            "delay_off_minutes": cfg.delay_off_minutes,
            "running_entity": cfg.running_entity,
            "switch_entity": cfg.switch_entity,
        }

"""Button platform for Apparat- & Kompressor-Helbredsvagt."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import ApparatHelbredCoordinator
from .entity import ApparatHelbredApplianceEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up button entities."""
    coordinator: ApparatHelbredCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [ApplianceResetBaselineButton(coordinator, appliance_id) for appliance_id in coordinator.analyzers]
    async_add_entities(entities)


class ApplianceResetBaselineButton(ApparatHelbredApplianceEntity, ButtonEntity):
    """Button to reset the learned baseline for an appliance."""

    _attr_icon = "mdi:restart"

    def __init__(self, coordinator: ApparatHelbredCoordinator, appliance_id: str) -> None:
        super().__init__(coordinator, appliance_id=appliance_id, key="reset_baseline")

    async def async_press(self) -> None:
        """Reset the appliance baseline."""
        await self.coordinator.async_reset_baseline(self._appliance_id)

"""Base entity classes for Apparat- & Kompressor-Helbredsvagt."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .analyzer import ApplianceEvaluation
from .const import DOMAIN, NAME
from .coordinator import ApparatHelbredCoordinator


class ApparatHelbredGlobalEntity(Entity):
    """Base entity attached to the global Apparat- & Kompressor-Helbredsvagt service device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, coordinator: ApparatHelbredCoordinator, key: str, platform: str, entity_slug: str) -> None:
        self.coordinator = coordinator
        self._key = key
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}"
        self._attr_translation_key = key
        self.entity_id = f"{platform}.{DOMAIN}_{entity_slug}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name=NAME,
            manufacturer="MRDonnii",
            model=NAME,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self.coordinator.signal_name, self._handle_update)
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()


class ApparatHelbredApplianceEntity(Entity):
    """Base entity attached to a specific monitored appliance device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        coordinator: ApparatHelbredCoordinator,
        appliance_id: str,
        key: str,
        platform: str | None = None,
        entity_slug: str | None = None,
    ) -> None:
        self.coordinator = coordinator
        self._appliance_id = appliance_id
        self._key = key
        analyzer = coordinator.analyzers[appliance_id]
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{appliance_id}_{key}"
        self._attr_translation_key = key
        if platform is not None and entity_slug is not None:
            self.entity_id = f"{platform}.{DOMAIN}_{appliance_id}_{entity_slug}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{coordinator.entry.entry_id}_{appliance_id}")},
            name=analyzer.config.name,
            manufacturer="MRDonnii",
            model=f"{NAME} ({analyzer.config.appliance_type})",
            via_device=(DOMAIN, coordinator.entry.entry_id),
        )

    @property
    def evaluation(self) -> ApplianceEvaluation | None:
        return self.coordinator.evaluations.get(self._appliance_id)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self.coordinator.signal_name, self._handle_update)
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

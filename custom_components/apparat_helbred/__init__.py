"""Integration setup for Apparat- & Kompressor-Helbredsvagt."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr

from .const import (
    ATTR_APPLIANCE_ID,
    ATTR_DURATION_MINUTES,
    DEFAULT_SNOOZE_MINUTES,
    DOMAIN,
    PLATFORMS,
    SERVICE_RESET_BASELINE,
    SERVICE_SNOOZE_APPLIANCE,
)
from .coordinator import ApparatHelbredCoordinator

SERVICE_RESET_BASELINE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_APPLIANCE_ID): cv.string,
    }
)

SERVICE_SNOOZE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_APPLIANCE_ID): cv.string,
        vol.Optional(ATTR_DURATION_MINUTES, default=DEFAULT_SNOOZE_MINUTES): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=10080)
        ),
    }
)


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


def _async_cleanup_removed_devices(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator: ApparatHelbredCoordinator,
) -> None:
    """Remove stale appliance devices that were deleted in options."""
    dev_reg = dr.async_get(hass)
    valid_identifiers = {
        (DOMAIN, entry.entry_id),
        *{(DOMAIN, f"{entry.entry_id}_{app_id}") for app_id in coordinator.analyzers},
    }
    for device in dr.async_entries_for_config_entry(dev_reg, entry.entry_id):
        if not (device.identifiers & valid_identifiers):
            dev_reg.async_remove_device(device.id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Apparat- & Kompressor-Helbredsvagt from a config entry."""
    coordinator = ApparatHelbredCoordinator(hass, entry)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await coordinator.async_start()
    _async_cleanup_removed_devices(hass, entry, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    if not hass.services.has_service(DOMAIN, SERVICE_RESET_BASELINE):

        async def handle_reset_baseline(call: ServiceCall) -> None:
            appliance_id = call.data.get(ATTR_APPLIANCE_ID)
            for coord in list(hass.data.get(DOMAIN, {}).values()):
                if isinstance(coord, ApparatHelbredCoordinator):
                    await coord.async_reset_baseline(appliance_id=appliance_id)

        hass.services.async_register(
            DOMAIN,
            SERVICE_RESET_BASELINE,
            handle_reset_baseline,
            schema=SERVICE_RESET_BASELINE_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SNOOZE_APPLIANCE):

        async def handle_snooze_appliance(call: ServiceCall) -> None:
            appliance_id = call.data[ATTR_APPLIANCE_ID]
            duration_minutes = call.data[ATTR_DURATION_MINUTES]
            for coord in list(hass.data.get(DOMAIN, {}).values()):
                if isinstance(coord, ApparatHelbredCoordinator) and appliance_id in coord.analyzers:
                    await coord.async_snooze_appliance(appliance_id, duration_minutes)

        hass.services.async_register(
            DOMAIN,
            SERVICE_SNOOZE_APPLIANCE,
            handle_snooze_appliance,
            schema=SERVICE_SNOOZE_SCHEMA,
        )

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    coordinator: ApparatHelbredCoordinator | None = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if coordinator is not None:
        await coordinator.async_stop()

    if not hass.data.get(DOMAIN):
        hass.services.async_remove(DOMAIN, SERVICE_RESET_BASELINE)
        hass.services.async_remove(DOMAIN, SERVICE_SNOOZE_APPLIANCE)

    return unload_ok

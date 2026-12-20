"""Config flow and options flow for Apparat- & Kompressor-Helbredsvagt."""

from __future__ import annotations

import copy
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.util import slugify

from .const import (
    APPLIANCE_PRESETS,
    APPLIANCE_TYPE_FREEZER,
    APPLIANCE_TYPE_OTHER,
    APPLIANCE_TYPES,
    CONF_ACTIVE_THRESHOLD_W,
    CONF_APPLIANCE_ID,
    CONF_APPLIANCE_NAME,
    CONF_APPLIANCE_TYPE,
    CONF_APPLIANCES,
    CONF_CONSUMPTION_INCREASE_PCT,
    CONF_CYCLE_DURATION_MIN,
    CONF_CYCLE_KWH,
    CONF_DELAY_OFF_MINUTES,
    CONF_ENERGY_ENTITY,
    CONF_LEARNING_DAYS,
    CONF_MAX_CONTINUOUS_RUN_MINUTES,
    CONF_MAX_IDLE_HOURS,
    CONF_MAX_POWER_W,
    CONF_NOTIFY_SERVICES,
    CONF_PERSISTENT_NOTIFICATION,
    CONF_POWER_ENTITY,
    CONF_PRICE_ENTITY,
    CONF_QUIET_END,
    CONF_QUIET_HOURS_ENABLED,
    CONF_QUIET_START,
    CONF_RUNNING_ENTITY,
    CONF_SWITCH_ENTITY,
    DEFAULT_CYCLE_DURATION_MIN,
    DEFAULT_CYCLE_KWH,
    DEFAULT_DELAY_OFF_MINUTES,
    DEFAULT_NOTIFY_SERVICES,
    DEFAULT_PERSISTENT_NOTIFICATION,
    DEFAULT_QUIET_END,
    DEFAULT_QUIET_HOURS_ENABLED,
    DEFAULT_QUIET_START,
    DOMAIN,
    NAME,
)


def _generate_unique_id(name: str, existing_ids: set[str]) -> str:
    base = slugify(name) or "apparat"
    candidate = base
    suffix = 2
    while candidate in existing_ids:
        candidate = f"{base}_{suffix}"
        suffix += 1
    return candidate


def _appliance_basic_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Required(CONF_APPLIANCE_NAME, default=d.get(CONF_APPLIANCE_NAME, "")): selector.TextSelector(),
            vol.Required(
                CONF_APPLIANCE_TYPE,
                default=d.get(CONF_APPLIANCE_TYPE, APPLIANCE_TYPE_FREEZER),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=list(APPLIANCE_TYPES),
                    translation_key="appliance_type",
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_POWER_ENTITY,
                default=d.get(CONF_POWER_ENTITY, vol.UNDEFINED),
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="power")
            ),
            vol.Optional(
                CONF_ENERGY_ENTITY,
                description={"suggested_value": d.get(CONF_ENERGY_ENTITY)},
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="energy")
            ),
            vol.Optional(
                CONF_RUNNING_ENTITY,
                description={"suggested_value": d.get(CONF_RUNNING_ENTITY) or None},
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="binary_sensor")
            ),
            vol.Optional(
                CONF_SWITCH_ENTITY,
                description={"suggested_value": d.get(CONF_SWITCH_ENTITY) or None},
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="switch")
            ),
        }
    )


def _normalize_cycle_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Normalize numeric cycle fields from NumberSelector floats to clean types."""
    normalized = dict(data)
    if CONF_CYCLE_KWH in normalized and normalized[CONF_CYCLE_KWH] is not None:
        normalized[CONF_CYCLE_KWH] = float(normalized[CONF_CYCLE_KWH])
    if CONF_CYCLE_DURATION_MIN in normalized and normalized[CONF_CYCLE_DURATION_MIN] is not None:
        normalized[CONF_CYCLE_DURATION_MIN] = max(0, int(round(float(normalized[CONF_CYCLE_DURATION_MIN]))))
    if CONF_DELAY_OFF_MINUTES in normalized and normalized[CONF_DELAY_OFF_MINUTES] is not None:
        normalized[CONF_DELAY_OFF_MINUTES] = max(0, int(round(float(normalized[CONF_DELAY_OFF_MINUTES]))))
    return normalized


def _appliance_thresholds_schema(appliance_type: str, defaults: dict[str, Any] | None = None) -> vol.Schema:
    preset = APPLIANCE_PRESETS.get(appliance_type, APPLIANCE_PRESETS[APPLIANCE_TYPE_OTHER])
    d = defaults or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_ACTIVE_THRESHOLD_W,
                default=d.get(CONF_ACTIVE_THRESHOLD_W, preset[CONF_ACTIVE_THRESHOLD_W]),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=500, step=1, unit_of_measurement="W", mode="box")
            ),
            vol.Required(
                CONF_MAX_CONTINUOUS_RUN_MINUTES,
                default=d.get(CONF_MAX_CONTINUOUS_RUN_MINUTES, preset[CONF_MAX_CONTINUOUS_RUN_MINUTES]),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=1440, step=5, unit_of_measurement="min", mode="box")
            ),
            vol.Required(
                CONF_MAX_IDLE_HOURS,
                default=d.get(CONF_MAX_IDLE_HOURS, preset[CONF_MAX_IDLE_HOURS]),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=168, step=0.5, unit_of_measurement="h", mode="box")
            ),
            vol.Required(
                CONF_CONSUMPTION_INCREASE_PCT,
                default=d.get(CONF_CONSUMPTION_INCREASE_PCT, preset[CONF_CONSUMPTION_INCREASE_PCT]),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=5, max=200, step=5, unit_of_measurement="%", mode="box")
            ),
            vol.Required(
                CONF_MAX_POWER_W,
                default=d.get(CONF_MAX_POWER_W, preset[CONF_MAX_POWER_W]),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=10000, step=10, unit_of_measurement="W", mode="box")
            ),
            vol.Required(
                CONF_LEARNING_DAYS,
                default=d.get(CONF_LEARNING_DAYS, preset[CONF_LEARNING_DAYS]),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=30, step=1, unit_of_measurement="d", mode="box")
            ),
            vol.Optional(
                CONF_CYCLE_KWH,
                default=d.get(CONF_CYCLE_KWH, DEFAULT_CYCLE_KWH),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=50, step=0.05, unit_of_measurement="kWh", mode="box")
            ),
            vol.Optional(
                CONF_CYCLE_DURATION_MIN,
                default=d.get(CONF_CYCLE_DURATION_MIN, DEFAULT_CYCLE_DURATION_MIN),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=1440, step=1, unit_of_measurement="min", mode="box")
            ),
            vol.Optional(
                CONF_DELAY_OFF_MINUTES,
                default=(
                    d.get(CONF_DELAY_OFF_MINUTES)
                    if d.get(CONF_DELAY_OFF_MINUTES) is not None
                    else DEFAULT_DELAY_OFF_MINUTES
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=60, step=1, unit_of_measurement="min", mode="box")
            ),
        }
    )


def _notifications_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Optional(
                CONF_NOTIFY_SERVICES,
                default=d.get(CONF_NOTIFY_SERVICES, DEFAULT_NOTIFY_SERVICES),
            ): selector.TextSelector(),
            vol.Required(
                CONF_PERSISTENT_NOTIFICATION,
                default=d.get(CONF_PERSISTENT_NOTIFICATION, DEFAULT_PERSISTENT_NOTIFICATION),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_QUIET_HOURS_ENABLED,
                default=d.get(CONF_QUIET_HOURS_ENABLED, DEFAULT_QUIET_HOURS_ENABLED),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_QUIET_START,
                default=d.get(CONF_QUIET_START, DEFAULT_QUIET_START),
            ): selector.TimeSelector(),
            vol.Required(
                CONF_QUIET_END,
                default=d.get(CONF_QUIET_END, DEFAULT_QUIET_END),
            ): selector.TimeSelector(),
            vol.Optional(
                CONF_PRICE_ENTITY,
                description={"suggested_value": d.get(CONF_PRICE_ENTITY) or None},
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            ),
        }
    )


class ApparatHelbredConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle initial setup of Apparat- & Kompressor-Helbredsvagt."""

    VERSION = 1

    def __init__(self) -> None:
        self._draft_appliance: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 1: Add the first appliance to monitor."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input.get(CONF_APPLIANCE_NAME, "")).strip()
            if not name:
                errors[CONF_APPLIANCE_NAME] = "name_required"
            else:
                self._draft_appliance = {
                    CONF_APPLIANCE_ID: _generate_unique_id(name, set()),
                    CONF_APPLIANCE_NAME: name,
                    CONF_APPLIANCE_TYPE: user_input[CONF_APPLIANCE_TYPE],
                    CONF_POWER_ENTITY: user_input[CONF_POWER_ENTITY],
                    CONF_ENERGY_ENTITY: user_input.get(CONF_ENERGY_ENTITY) or "",
                    CONF_RUNNING_ENTITY: user_input.get(CONF_RUNNING_ENTITY) or None,
                    CONF_SWITCH_ENTITY: user_input.get(CONF_SWITCH_ENTITY) or None,
                }
                return await self.async_step_thresholds()

        return self.async_show_form(
            step_id="user",
            data_schema=_appliance_basic_schema(user_input),
            errors=errors,
        )

    async def async_step_thresholds(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 2: Configure thresholds for the first appliance."""
        if user_input is not None:
            self._draft_appliance.update(_normalize_cycle_fields(user_input))
            return await self.async_step_notifications()

        appliance_type = self._draft_appliance.get(CONF_APPLIANCE_TYPE, APPLIANCE_TYPE_OTHER)
        return self.async_show_form(
            step_id="thresholds",
            data_schema=_appliance_thresholds_schema(appliance_type),
        )

    async def async_step_notifications(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 3: Configure notifications and quiet hours."""
        if user_input is not None:
            data = {
                CONF_APPLIANCES: [self._draft_appliance],
                CONF_NOTIFY_SERVICES: user_input.get(CONF_NOTIFY_SERVICES, DEFAULT_NOTIFY_SERVICES),
                CONF_PERSISTENT_NOTIFICATION: user_input.get(
                    CONF_PERSISTENT_NOTIFICATION, DEFAULT_PERSISTENT_NOTIFICATION
                ),
                CONF_QUIET_HOURS_ENABLED: user_input.get(CONF_QUIET_HOURS_ENABLED, DEFAULT_QUIET_HOURS_ENABLED),
                CONF_QUIET_START: user_input.get(CONF_QUIET_START, DEFAULT_QUIET_START),
                CONF_QUIET_END: user_input.get(CONF_QUIET_END, DEFAULT_QUIET_END),
                CONF_PRICE_ENTITY: user_input.get(CONF_PRICE_ENTITY) or None,
            }
            return self.async_create_entry(title=NAME, data=data)

        return self.async_show_form(
            step_id="notifications",
            data_schema=_notifications_schema(),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return ApparatHelbredOptionsFlow()


class ApparatHelbredOptionsFlow(OptionsFlow):
    """Options flow menu for managing appliances and notifications."""

    def __init__(self) -> None:
        self._draft_appliance: dict[str, Any] = {}
        self._selected_appliance_id: str | None = None

    def _current_config(self) -> dict[str, Any]:
        return copy.deepcopy({**self.config_entry.data, **self.config_entry.options})

    def _appliances(self) -> list[dict[str, Any]]:
        return list(self._current_config().get(CONF_APPLIANCES, []))

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show main options menu."""
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "add_appliance",
                "edit_appliance",
                "remove_appliance",
                "notifications",
            ],
        )

    async def async_step_add_appliance(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add a new appliance (step 1: basic info)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input.get(CONF_APPLIANCE_NAME, "")).strip()
            if not name:
                errors[CONF_APPLIANCE_NAME] = "name_required"
            else:
                existing_ids = {a[CONF_APPLIANCE_ID] for a in self._appliances() if CONF_APPLIANCE_ID in a}
                self._draft_appliance = {
                    CONF_APPLIANCE_ID: _generate_unique_id(name, existing_ids),
                    CONF_APPLIANCE_NAME: name,
                    CONF_APPLIANCE_TYPE: user_input[CONF_APPLIANCE_TYPE],
                    CONF_POWER_ENTITY: user_input[CONF_POWER_ENTITY],
                    CONF_ENERGY_ENTITY: user_input.get(CONF_ENERGY_ENTITY) or "",
                    CONF_RUNNING_ENTITY: user_input.get(CONF_RUNNING_ENTITY) or None,
                    CONF_SWITCH_ENTITY: user_input.get(CONF_SWITCH_ENTITY) or None,
                }
                return await self.async_step_add_thresholds()

        return self.async_show_form(
            step_id="add_appliance",
            data_schema=_appliance_basic_schema(user_input),
            errors=errors,
        )

    async def async_step_add_thresholds(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add a new appliance (step 2: thresholds)."""
        if user_input is not None:
            cfg = self._current_config()
            appliances = list(cfg.get(CONF_APPLIANCES, []))
            self._draft_appliance.update(_normalize_cycle_fields(user_input))
            appliances.append(self._draft_appliance)
            cfg[CONF_APPLIANCES] = appliances
            return self.async_create_entry(title="", data=cfg)

        appliance_type = self._draft_appliance.get(CONF_APPLIANCE_TYPE, APPLIANCE_TYPE_OTHER)
        return self.async_show_form(
            step_id="add_thresholds",
            data_schema=_appliance_thresholds_schema(appliance_type),
        )

    async def async_step_edit_appliance(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose which appliance to edit."""
        appliances = self._appliances()
        if not appliances:
            return self.async_abort(reason="no_appliances")

        if user_input is not None:
            self._selected_appliance_id = user_input[CONF_APPLIANCE_ID]
            return await self.async_step_edit_appliance_details()

        options = [
            selector.SelectOptionDict(value=a[CONF_APPLIANCE_ID], label=a[CONF_APPLIANCE_NAME])
            for a in appliances
        ]
        schema = vol.Schema(
            {
                vol.Required(CONF_APPLIANCE_ID): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.DROPDOWN)
                )
            }
        )
        return self.async_show_form(step_id="edit_appliance", data_schema=schema)

    async def async_step_edit_appliance_details(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Edit all settings for the selected appliance."""
        cfg = self._current_config()
        appliances = list(cfg.get(CONF_APPLIANCES, []))
        target = next((a for a in appliances if a.get(CONF_APPLIANCE_ID) == self._selected_appliance_id), None)
        if target is None:
            return self.async_abort(reason="no_appliances")

        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input.get(CONF_APPLIANCE_NAME, "")).strip()
            if not name:
                errors[CONF_APPLIANCE_NAME] = "name_required"
            else:
                updated = {
                    **target,
                    **_normalize_cycle_fields(user_input),
                    CONF_APPLIANCE_NAME: name,
                    CONF_ENERGY_ENTITY: user_input.get(CONF_ENERGY_ENTITY) or "",
                    CONF_RUNNING_ENTITY: user_input.get(CONF_RUNNING_ENTITY) or None,
                    CONF_SWITCH_ENTITY: user_input.get(CONF_SWITCH_ENTITY) or None,
                }
                cfg[CONF_APPLIANCES] = [
                    updated if a.get(CONF_APPLIANCE_ID) == self._selected_appliance_id else a
                    for a in appliances
                ]
                return self.async_create_entry(title="", data=cfg)

        basic_fields = _appliance_basic_schema(target).schema
        threshold_fields = _appliance_thresholds_schema(
            target.get(CONF_APPLIANCE_TYPE, APPLIANCE_TYPE_OTHER), target
        ).schema
        combined_schema = vol.Schema({**basic_fields, **threshold_fields})
        return self.async_show_form(
            step_id="edit_appliance_details",
            data_schema=combined_schema,
            errors=errors,
        )

    async def async_step_remove_appliance(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Remove an existing appliance."""
        appliances = self._appliances()
        if not appliances:
            return self.async_abort(reason="no_appliances")

        if user_input is not None:
            remove_id = user_input[CONF_APPLIANCE_ID]
            cfg = self._current_config()
            cfg[CONF_APPLIANCES] = [a for a in appliances if a.get(CONF_APPLIANCE_ID) != remove_id]
            return self.async_create_entry(title="", data=cfg)

        options = [
            selector.SelectOptionDict(value=a[CONF_APPLIANCE_ID], label=a[CONF_APPLIANCE_NAME])
            for a in appliances
        ]
        schema = vol.Schema(
            {
                vol.Required(CONF_APPLIANCE_ID): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.DROPDOWN)
                )
            }
        )
        return self.async_show_form(step_id="remove_appliance", data_schema=schema)

    async def async_step_notifications(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Edit global notification & quiet-hours settings."""
        cfg = self._current_config()
        if user_input is not None:
            cfg.update(user_input)
            cfg[CONF_PRICE_ENTITY] = user_input.get(CONF_PRICE_ENTITY) or None
            return self.async_create_entry(title="", data=cfg)

        return self.async_show_form(
            step_id="notifications",
            data_schema=_notifications_schema(cfg),
        )

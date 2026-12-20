"""Tests for config flow and options flow."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.apparat_helbred.const import (
    APPLIANCE_TYPE_FREEZER,
    APPLIANCE_TYPE_FRIDGE,
    APPLIANCE_TYPE_OTHER,
    CONF_ACTIVE_THRESHOLD_W,
    CONF_APPLIANCE_ID,
    CONF_APPLIANCE_NAME,
    CONF_APPLIANCE_TYPE,
    CONF_APPLIANCES,
    CONF_CONSUMPTION_INCREASE_PCT,
    CONF_CYCLE_DURATION_MIN,
    CONF_CYCLE_KWH,
    CONF_DELAY_OFF_MINUTES,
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
    DOMAIN,
)


async def test_config_flow_complete(hass: HomeAssistant) -> None:
    """Test 3-step initial config flow creates an entry with one appliance."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_APPLIANCE_NAME: "Utility Freezer",
            CONF_APPLIANCE_TYPE: APPLIANCE_TYPE_FREEZER,
            CONF_POWER_ENTITY: "sensor.freezer_power",
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "thresholds"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_ACTIVE_THRESHOLD_W: 15,
            CONF_MAX_CONTINUOUS_RUN_MINUTES: 120,
            CONF_MAX_IDLE_HOURS: 6,
            CONF_CONSUMPTION_INCREASE_PCT: 25,
            CONF_MAX_POWER_W: 350,
            CONF_LEARNING_DAYS: 3,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "notifications"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_NOTIFY_SERVICES: "notify.mobile_app_test",
            CONF_PERSISTENT_NOTIFICATION: True,
            CONF_QUIET_HOURS_ENABLED: True,
            CONF_QUIET_START: "22:00:00",
            CONF_QUIET_END: "07:00:00",
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert len(result["data"][CONF_APPLIANCES]) == 1
    assert result["data"][CONF_APPLIANCES][0][CONF_APPLIANCE_ID] == "utility_freezer"
    assert result["data"][CONF_QUIET_HOURS_ENABLED] is True


async def test_options_flow_add_edit_remove_and_notifications(hass: HomeAssistant) -> None:
    """Test full options menu: add, edit, remove appliance and update notifications."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_APPLIANCES: [
                {
                    CONF_APPLIANCE_ID: "freezer_1",
                    CONF_APPLIANCE_NAME: "Freezer 1",
                    CONF_APPLIANCE_TYPE: APPLIANCE_TYPE_FREEZER,
                    CONF_POWER_ENTITY: "sensor.freezer_1_power",
                    CONF_ACTIVE_THRESHOLD_W: 15,
                    CONF_MAX_CONTINUOUS_RUN_MINUTES: 120,
                    CONF_MAX_IDLE_HOURS: 6,
                    CONF_CONSUMPTION_INCREASE_PCT: 25,
                    CONF_MAX_POWER_W: 350,
                    CONF_LEARNING_DAYS: 3,
                }
            ],
            CONF_NOTIFY_SERVICES: "",
            CONF_PERSISTENT_NOTIFICATION: True,
            CONF_QUIET_HOURS_ENABLED: False,
            CONF_QUIET_START: "22:00:00",
            CONF_QUIET_END: "07:00:00",
        },
    )
    entry.add_to_hass(hass)

    # 1. Add a second appliance
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.MENU

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "add_appliance"}
    )
    assert result["step_id"] == "add_appliance"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_APPLIANCE_NAME: "Kitchen Fridge",
            CONF_APPLIANCE_TYPE: APPLIANCE_TYPE_FRIDGE,
            CONF_POWER_ENTITY: "sensor.fridge_power",
        },
    )
    assert result["step_id"] == "add_thresholds"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ACTIVE_THRESHOLD_W: 15,
            CONF_MAX_CONTINUOUS_RUN_MINUTES: 90,
            CONF_MAX_IDLE_HOURS: 8,
            CONF_CONSUMPTION_INCREASE_PCT: 25,
            CONF_MAX_POWER_W: 300,
            CONF_LEARNING_DAYS: 3,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert len(entry.options[CONF_APPLIANCES]) == 2

    # 2. Edit the second appliance
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "edit_appliance"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_APPLIANCE_ID: "kitchen_fridge"}
    )
    assert result["step_id"] == "edit_appliance_details"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_APPLIANCE_NAME: "Kitchen Fridge Updated",
            CONF_APPLIANCE_TYPE: APPLIANCE_TYPE_FRIDGE,
            CONF_POWER_ENTITY: "sensor.fridge_power",
            CONF_ACTIVE_THRESHOLD_W: 20,
            CONF_MAX_CONTINUOUS_RUN_MINUTES: 100,
            CONF_MAX_IDLE_HOURS: 8,
            CONF_CONSUMPTION_INCREASE_PCT: 30,
            CONF_MAX_POWER_W: 320,
            CONF_LEARNING_DAYS: 4,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    edited = next(a for a in entry.options[CONF_APPLIANCES] if a[CONF_APPLIANCE_ID] == "kitchen_fridge")
    assert edited[CONF_APPLIANCE_NAME] == "Kitchen Fridge Updated"
    assert edited[CONF_ACTIVE_THRESHOLD_W] == 20

    # 3. Remove the first appliance
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "remove_appliance"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_APPLIANCE_ID: "freezer_1"}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert len(entry.options[CONF_APPLIANCES]) == 1
    assert entry.options[CONF_APPLIANCES][0][CONF_APPLIANCE_ID] == "kitchen_fridge"

    # 4. Update notifications
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "notifications"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_NOTIFY_SERVICES: "mobile_app_demo",
            CONF_PERSISTENT_NOTIFICATION: False,
            CONF_QUIET_HOURS_ENABLED: True,
            CONF_QUIET_START: "23:00:00",
            CONF_QUIET_END: "06:30:00",
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_NOTIFY_SERVICES] == "mobile_app_demo"
    assert entry.options[CONF_PERSISTENT_NOTIFICATION] is False


async def test_options_flow_cycle_and_price_fields(hass: HomeAssistant) -> None:
    """Verify optional cycle_kwh, cycle_duration_min, running/switch entities, delay_off, and price_entity."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_APPLIANCES: [],
            CONF_NOTIFY_SERVICES: "",
            CONF_PERSISTENT_NOTIFICATION: True,
            CONF_QUIET_HOURS_ENABLED: False,
            CONF_QUIET_START: "22:00:00",
            CONF_QUIET_END: "07:00:00",
        },
    )
    entry.add_to_hass(hass)

    # Add appliance with cycle/running/switch fields
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "add_appliance"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_APPLIANCE_NAME: "Dishwasher",
            CONF_APPLIANCE_TYPE: APPLIANCE_TYPE_OTHER,
            CONF_POWER_ENTITY: "sensor.dishwasher_power",
            CONF_RUNNING_ENTITY: "binary_sensor.dishwasher_running",
            CONF_SWITCH_ENTITY: "switch.dishwasher_plug",
        },
    )
    assert result["step_id"] == "add_thresholds"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ACTIVE_THRESHOLD_W: 10,
            CONF_MAX_CONTINUOUS_RUN_MINUTES: 240,
            CONF_MAX_IDLE_HOURS: 0,
            CONF_CONSUMPTION_INCREASE_PCT: 25,
            CONF_MAX_POWER_W: 2500,
            CONF_LEARNING_DAYS: 3,
            CONF_CYCLE_KWH: 1.3,
            CONF_CYCLE_DURATION_MIN: 167,
            CONF_DELAY_OFF_MINUTES: 3,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    app = entry.options[CONF_APPLIANCES][0]
    assert app[CONF_RUNNING_ENTITY] == "binary_sensor.dishwasher_running"
    assert app[CONF_SWITCH_ENTITY] == "switch.dishwasher_plug"
    assert app[CONF_CYCLE_KWH] == 1.3
    assert app[CONF_CYCLE_DURATION_MIN] == 167
    assert app[CONF_DELAY_OFF_MINUTES] == 3

    # Edit appliance and update delay_off_minutes
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "edit_appliance"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_APPLIANCE_ID: "dishwasher"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_APPLIANCE_NAME: "Dishwasher",
            CONF_APPLIANCE_TYPE: APPLIANCE_TYPE_OTHER,
            CONF_POWER_ENTITY: "sensor.dishwasher_power",
            CONF_RUNNING_ENTITY: "binary_sensor.dishwasher_running",
            CONF_SWITCH_ENTITY: "switch.dishwasher_plug",
            CONF_ACTIVE_THRESHOLD_W: 10,
            CONF_MAX_CONTINUOUS_RUN_MINUTES: 240,
            CONF_MAX_IDLE_HOURS: 0,
            CONF_CONSUMPTION_INCREASE_PCT: 25,
            CONF_MAX_POWER_W: 2500,
            CONF_LEARNING_DAYS: 3,
            CONF_CYCLE_KWH: 1.4,
            CONF_CYCLE_DURATION_MIN: 170,
            CONF_DELAY_OFF_MINUTES: 0,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    edited = entry.options[CONF_APPLIANCES][0]
    assert edited[CONF_CYCLE_KWH] == 1.4
    assert edited[CONF_CYCLE_DURATION_MIN] == 170
    assert edited[CONF_DELAY_OFF_MINUTES] == 0

    # Set global price_entity
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "notifications"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_NOTIFY_SERVICES: "",
            CONF_PERSISTENT_NOTIFICATION: True,
            CONF_QUIET_HOURS_ENABLED: False,
            CONF_QUIET_START: "22:00:00",
            CONF_QUIET_END: "07:00:00",
            CONF_PRICE_ENTITY: "sensor.electricity_price",
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_PRICE_ENTITY] == "sensor.electricity_price"

"""Integration tests for entities, notifications, quiet hours, and services."""

from __future__ import annotations

from datetime import datetime

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.apparat_helbred.const import (
    APPLIANCE_TYPE_FREEZER,
    ATTR_APPLIANCE_ID,
    ATTR_DURATION_MINUTES,
    CONF_ACTIVE_THRESHOLD_W,
    CONF_APPLIANCE_ID,
    CONF_APPLIANCE_NAME,
    CONF_APPLIANCE_TYPE,
    CONF_APPLIANCES,
    CONF_CONSUMPTION_INCREASE_PCT,
    CONF_LEARNING_DAYS,
    CONF_MAX_CONTINUOUS_RUN_MINUTES,
    CONF_MAX_IDLE_HOURS,
    CONF_MAX_POWER_W,
    CONF_NOTIFY_SERVICES,
    CONF_PERSISTENT_NOTIFICATION,
    CONF_POWER_ENTITY,
    CONF_QUIET_END,
    CONF_QUIET_HOURS_ENABLED,
    CONF_QUIET_START,
    DOMAIN,
    SERVICE_RESET_BASELINE,
    SERVICE_SNOOZE_APPLIANCE,
    STATUS_HIGH_POWER,
    STATUS_LEARNING,
)
from custom_components.apparat_helbred.coordinator import is_in_quiet_hours


def _make_entry(**option_overrides) -> MockConfigEntry:
    data = {
        CONF_APPLIANCES: [
            {
                CONF_APPLIANCE_ID: "freezer_box",
                CONF_APPLIANCE_NAME: "Freezer Box",
                CONF_APPLIANCE_TYPE: APPLIANCE_TYPE_FREEZER,
                CONF_POWER_ENTITY: "sensor.freezer_box_power",
                CONF_ACTIVE_THRESHOLD_W: 15.0,
                CONF_MAX_CONTINUOUS_RUN_MINUTES: 120.0,
                CONF_MAX_IDLE_HOURS: 6.0,
                CONF_CONSUMPTION_INCREASE_PCT: 25.0,
                CONF_MAX_POWER_W: 300.0,
                CONF_LEARNING_DAYS: 3,
            }
        ],
        CONF_NOTIFY_SERVICES: "notify.mobile_app_demo",
        CONF_PERSISTENT_NOTIFICATION: True,
        CONF_QUIET_HOURS_ENABLED: False,
        CONF_QUIET_START: "22:00:00",
        CONF_QUIET_END: "07:00:00",
    }
    data.update(option_overrides)
    return MockConfigEntry(domain=DOMAIN, data=data)


async def test_entities_alarm_notifications_and_services(hass: HomeAssistant) -> None:
    """Verify global + per-appliance entities, notifications, snooze, and reset_baseline."""
    hass.states.async_set("sensor.freezer_box_power", "85.0", {"unit_of_measurement": "W"})
    notify_calls = async_mock_service(hass, "notify", "mobile_app_demo")
    persistent_create = async_mock_service(hass, "persistent_notification", "create")
    persistent_dismiss = async_mock_service(hass, "persistent_notification", "dismiss")

    entry = _make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Global entities exist and report no problem initially
    global_problem = hass.states.get("binary_sensor.apparat_helbred_problem")
    assert global_problem is not None
    assert global_problem.state == "off"

    global_count = hass.states.get("sensor.apparat_helbred_problemer")
    assert global_count is not None
    assert global_count.state == "0"
    assert global_count.attributes["active_alarms"] == []

    # Per-appliance entities exist
    status_state = hass.states.get("sensor.freezer_box_status")
    assert status_state is not None
    assert status_state.state == STATUS_LEARNING

    duty_state = hass.states.get("sensor.freezer_box_duty_cycle")
    assert duty_state is not None

    energy_state = hass.states.get("sensor.freezer_box_estimeret_dagsforbrug")
    if energy_state is None:
        # In English test locale, translation_key resolves to English name
        energy_state = hass.states.get("sensor.freezer_box_estimated_daily_energy")
    assert energy_state is not None

    # Trigger high_power anomaly via sensor update
    hass.states.async_set("sensor.freezer_box_power", "450.0", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()

    assert hass.states.get("binary_sensor.apparat_helbred_problem").state == "on"
    assert hass.states.get("sensor.apparat_helbred_problemer").state == "1"
    assert hass.states.get("sensor.freezer_box_status").state == STATUS_HIGH_POWER
    assert len(notify_calls) == 1
    assert len(persistent_create) == 1

    # Snooze via service suppresses alarm and dismisses persistent notification
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SNOOZE_APPLIANCE,
        {ATTR_APPLIANCE_ID: "freezer_box", ATTR_DURATION_MINUTES: 90},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert hass.states.get("binary_sensor.apparat_helbred_problem").state == "off"
    assert hass.states.get("sensor.apparat_helbred_problemer").state == "0"
    assert hass.states.get("sensor.freezer_box_status").attributes["is_snoozed"] is True
    assert len(persistent_dismiss) == 1

    # Reset baseline via service
    await hass.services.async_call(
        DOMAIN,
        SERVICE_RESET_BASELINE,
        {ATTR_APPLIANCE_ID: "freezer_box"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert hass.states.get("sensor.freezer_box_status").state == STATUS_LEARNING

    # Reset baseline via button press
    button_entity = (
        "button.freezer_box_nulstil_baseline"
        if hass.states.get("button.freezer_box_nulstil_baseline") is not None
        else "button.freezer_box_reset_baseline"
    )
    assert hass.states.get(button_entity) is not None
    await hass.services.async_call("button", "press", {"entity_id": button_entity}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.freezer_box_status").state == STATUS_LEARNING

    # Unload cleanly
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert not hass.services.has_service(DOMAIN, SERVICE_RESET_BASELINE)


def test_quiet_hours_helper() -> None:
    """Verify quiet hours logic across midnight and daytime windows."""
    tz = dt_util.get_default_time_zone()
    # Midnight-wrapping window 22:00 -> 07:00
    assert is_in_quiet_hours(datetime(2026, 1, 1, 23, 30, tzinfo=tz), True, "22:00:00", "07:00:00") is True
    assert is_in_quiet_hours(datetime(2026, 1, 1, 6, 15, tzinfo=tz), True, "22:00:00", "07:00:00") is True
    assert is_in_quiet_hours(datetime(2026, 1, 1, 12, 0, tzinfo=tz), True, "22:00:00", "07:00:00") is False
    assert is_in_quiet_hours(datetime(2026, 1, 1, 23, 30, tzinfo=tz), False, "22:00:00", "07:00:00") is False

    # Same-day window 13:00 -> 15:00
    assert is_in_quiet_hours(datetime(2026, 1, 1, 14, 0, tzinfo=tz), True, "13:00:00", "15:00:00") is True
    assert is_in_quiet_hours(datetime(2026, 1, 1, 16, 0, tzinfo=tz), True, "13:00:00", "15:00:00") is False

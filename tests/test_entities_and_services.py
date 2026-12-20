"""Integration tests for entities, notifications, quiet hours, and services."""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed, async_mock_service

from custom_components.apparat_helbred.const import (
    APPLIANCE_TYPE_FREEZER,
    APPLIANCE_TYPE_OTHER,
    ATTR_APPLIANCE_ID,
    ATTR_DURATION_MINUTES,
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
    CYCLE_STATUS_OFF,
    CYCLE_STATUS_READY,
    CYCLE_STATUS_RUNNING,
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


async def test_cycle_entities_not_created_when_cycle_kwh_zero(hass: HomeAssistant) -> None:
    """Appliances without cycle_kwh > 0 must not expose cycle/price entities."""
    hass.states.async_set("sensor.freezer_box_power", "50.0", {"unit_of_measurement": "W"})
    entry = _make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("binary_sensor.apparat_helbred_freezer_box_korer") is None
    assert hass.states.get("sensor.apparat_helbred_freezer_box_status") is None
    assert hass.states.get("sensor.apparat_helbred_freezer_box_estimeret_pris") is None
    assert hass.states.get("sensor.apparat_helbred_freezer_box_pris_nu") is None
    assert hass.states.get("sensor.apparat_helbred_freezer_box_pris_tilbage") is None
    assert hass.states.get("sensor.apparat_helbred_freezer_box_estimeret_sluttid") is None


async def test_cycle_and_price_entities_lifecycle(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Verify cycle running, delay_off, price sensors, end time, and switch-off status."""
    hass.states.async_set("sensor.electricity_price", "2.50", {"unit_of_measurement": "kr/kWh"})
    hass.states.async_set("sensor.washer_power", "1.0", {"unit_of_measurement": "W"})
    hass.states.async_set("binary_sensor.washer_running", "off")
    hass.states.async_set("switch.washer_plug", "on")

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_APPLIANCES: [
                {
                    CONF_APPLIANCE_ID: "washer",
                    CONF_APPLIANCE_NAME: "Washer",
                    CONF_APPLIANCE_TYPE: APPLIANCE_TYPE_OTHER,
                    CONF_POWER_ENTITY: "sensor.washer_power",
                    CONF_RUNNING_ENTITY: "binary_sensor.washer_running",
                    CONF_SWITCH_ENTITY: "switch.washer_plug",
                    CONF_ACTIVE_THRESHOLD_W: 10.0,
                    CONF_MAX_CONTINUOUS_RUN_MINUTES: 0,
                    CONF_MAX_IDLE_HOURS: 0,
                    CONF_CONSUMPTION_INCREASE_PCT: 25.0,
                    CONF_MAX_POWER_W: 0,
                    CONF_LEARNING_DAYS: 3,
                    CONF_CYCLE_KWH: 2.0,
                    CONF_CYCLE_DURATION_MIN: 120,
                    CONF_DELAY_OFF_MINUTES: 2,
                }
            ],
            CONF_PRICE_ENTITY: "sensor.electricity_price",
            CONF_NOTIFY_SERVICES: "",
            CONF_PERSISTENT_NOTIFICATION: False,
            CONF_QUIET_HOURS_ENABLED: False,
            CONF_QUIET_START: "22:00:00",
            CONF_QUIET_END: "07:00:00",
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Initial idle state
    assert hass.states.get("binary_sensor.apparat_helbred_washer_korer").state == "off"
    assert hass.states.get("sensor.apparat_helbred_washer_status").state == CYCLE_STATUS_READY
    est_state = hass.states.get("sensor.apparat_helbred_washer_estimeret_pris")
    assert float(est_state.state) == 5.0
    assert est_state.attributes["kwh_pr_koersel"] == 2.0
    assert est_state.attributes["varighed_min"] == 120
    assert float(hass.states.get("sensor.apparat_helbred_washer_pris_nu").state) == 0.0
    assert float(hass.states.get("sensor.apparat_helbred_washer_pris_tilbage").state) == 0.0
    assert hass.states.get("sensor.apparat_helbred_washer_estimeret_sluttid").state == "—"

    # Start cycle via external running sensor
    start_utc = dt_util.utcnow()
    hass.states.async_set("binary_sensor.washer_running", "on")
    await hass.async_block_till_done()

    assert hass.states.get("binary_sensor.apparat_helbred_washer_korer").state == "on"
    assert hass.states.get("sensor.apparat_helbred_washer_status").state == CYCLE_STATUS_RUNNING
    expected_end = dt_util.as_local(start_utc + timedelta(minutes=120)).strftime("%H:%M")
    assert hass.states.get("sensor.apparat_helbred_washer_estimeret_sluttid").state == expected_end
    assert float(hass.states.get("sensor.apparat_helbred_washer_pris_tilbage").state) == 5.0

    # Advance 60 minutes (halfway through 120 min cycle)
    freezer.tick(timedelta(minutes=60))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.apparat_helbred_washer_pris_nu").state) == 2.5
    assert float(hass.states.get("sensor.apparat_helbred_washer_pris_tilbage").state) == 2.5

    # Price entity updates -> price sensors recalculate immediately
    hass.states.async_set("sensor.electricity_price", "3.00", {"unit_of_measurement": "kr/kWh"})
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.apparat_helbred_washer_estimeret_pris").state) == 6.0
    assert float(hass.states.get("sensor.apparat_helbred_washer_pris_nu").state) == 3.0
    assert float(hass.states.get("sensor.apparat_helbred_washer_pris_tilbage").state) == 3.0

    # Stop external running -> delay_off keeps korer ON for 2 minutes, then turns OFF
    hass.states.async_set("binary_sensor.washer_running", "off")
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.apparat_helbred_washer_korer").state == "on"

    freezer.tick(timedelta(minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.apparat_helbred_washer_korer").state == "on"

    freezer.tick(timedelta(minutes=1, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.apparat_helbred_washer_korer").state == "off"
    assert hass.states.get("sensor.apparat_helbred_washer_status").state == CYCLE_STATUS_READY
    assert float(hass.states.get("sensor.apparat_helbred_washer_pris_nu").state) == 0.0
    assert float(hass.states.get("sensor.apparat_helbred_washer_pris_tilbage").state) == 0.0
    assert hass.states.get("sensor.apparat_helbred_washer_estimeret_sluttid").state == "—"

    # Turn smart plug switch off -> status becomes Slukket
    hass.states.async_set("switch.washer_plug", "off")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.apparat_helbred_washer_status").state == CYCLE_STATUS_OFF
    assert hass.states.get("binary_sensor.apparat_helbred_washer_korer").state == "off"

    assert await hass.config_entries.async_unload(entry.entry_id)

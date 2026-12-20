"""Constants for Apparat- & Kompressor-Helbredsvagt."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "apparat_helbred"
NAME = "Apparat- & Kompressor-Helbredsvagt"

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.BUTTON,
]

SIGNAL_UPDATE = f"{DOMAIN}_update"
STORAGE_KEY = f"{DOMAIN}_state"
STORAGE_VERSION = 1

# Top-level config / options keys
CONF_APPLIANCES = "appliances"
CONF_NOTIFY_SERVICES = "notify_services"
CONF_PERSISTENT_NOTIFICATION = "persistent_notification"
CONF_QUIET_HOURS_ENABLED = "quiet_hours_enabled"
CONF_QUIET_START = "quiet_start"
CONF_QUIET_END = "quiet_end"

# Per-appliance config keys
CONF_APPLIANCE_ID = "id"
CONF_APPLIANCE_NAME = "name"
CONF_APPLIANCE_TYPE = "appliance_type"
CONF_POWER_ENTITY = "power_entity"
CONF_ENERGY_ENTITY = "energy_entity"
CONF_ACTIVE_THRESHOLD_W = "active_threshold_w"
CONF_MAX_CONTINUOUS_RUN_MINUTES = "max_continuous_run_minutes"
CONF_MAX_IDLE_HOURS = "max_idle_hours"
CONF_CONSUMPTION_INCREASE_PCT = "consumption_increase_pct"
CONF_MAX_POWER_W = "max_power_w"
CONF_LEARNING_DAYS = "learning_days"

# Appliance types
APPLIANCE_TYPE_FREEZER = "freezer"
APPLIANCE_TYPE_FRIDGE = "fridge"
APPLIANCE_TYPE_HEAT_PUMP = "heat_pump"
APPLIANCE_TYPE_POOL_PUMP = "pool_pump"
APPLIANCE_TYPE_OTHER = "other"

APPLIANCE_TYPES: tuple[str, ...] = (
    APPLIANCE_TYPE_FREEZER,
    APPLIANCE_TYPE_FRIDGE,
    APPLIANCE_TYPE_HEAT_PUMP,
    APPLIANCE_TYPE_POOL_PUMP,
    APPLIANCE_TYPE_OTHER,
)

# Status values
STATUS_OK = "ok"
STATUS_LEARNING = "learning"
STATUS_CONTINUOUS_RUN = "continuous_run"
STATUS_IDLE_TOO_LONG = "idle_too_long"
STATUS_HIGH_CONSUMPTION = "high_consumption"
STATUS_HIGH_POWER = "high_power"

STATUS_OPTIONS: list[str] = [
    STATUS_OK,
    STATUS_LEARNING,
    STATUS_CONTINUOUS_RUN,
    STATUS_IDLE_TOO_LONG,
    STATUS_HIGH_CONSUMPTION,
    STATUS_HIGH_POWER,
]

# Defaults for notifications & quiet hours
DEFAULT_NOTIFY_SERVICES = ""
DEFAULT_PERSISTENT_NOTIFICATION = True
DEFAULT_QUIET_HOURS_ENABLED = False
DEFAULT_QUIET_START = "22:00:00"
DEFAULT_QUIET_END = "07:00:00"
DEFAULT_LEARNING_DAYS = 3
DEFAULT_SNOOZE_MINUTES = 60

# Presets per appliance type
APPLIANCE_PRESETS: dict[str, dict[str, float | int]] = {
    APPLIANCE_TYPE_FREEZER: {
        CONF_ACTIVE_THRESHOLD_W: 15.0,
        CONF_MAX_CONTINUOUS_RUN_MINUTES: 120,
        CONF_MAX_IDLE_HOURS: 6.0,
        CONF_CONSUMPTION_INCREASE_PCT: 25.0,
        CONF_MAX_POWER_W: 350.0,
        CONF_LEARNING_DAYS: 3,
    },
    APPLIANCE_TYPE_FRIDGE: {
        CONF_ACTIVE_THRESHOLD_W: 15.0,
        CONF_MAX_CONTINUOUS_RUN_MINUTES: 90,
        CONF_MAX_IDLE_HOURS: 8.0,
        CONF_CONSUMPTION_INCREASE_PCT: 25.0,
        CONF_MAX_POWER_W: 300.0,
        CONF_LEARNING_DAYS: 3,
    },
    APPLIANCE_TYPE_HEAT_PUMP: {
        CONF_ACTIVE_THRESHOLD_W: 50.0,
        CONF_MAX_CONTINUOUS_RUN_MINUTES: 360,
        CONF_MAX_IDLE_HOURS: 48.0,
        CONF_CONSUMPTION_INCREASE_PCT: 30.0,
        CONF_MAX_POWER_W: 3500.0,
        CONF_LEARNING_DAYS: 7,
    },
    APPLIANCE_TYPE_POOL_PUMP: {
        CONF_ACTIVE_THRESHOLD_W: 40.0,
        CONF_MAX_CONTINUOUS_RUN_MINUTES: 600,
        CONF_MAX_IDLE_HOURS: 36.0,
        CONF_CONSUMPTION_INCREASE_PCT: 25.0,
        CONF_MAX_POWER_W: 1800.0,
        CONF_LEARNING_DAYS: 5,
    },
    APPLIANCE_TYPE_OTHER: {
        CONF_ACTIVE_THRESHOLD_W: 15.0,
        CONF_MAX_CONTINUOUS_RUN_MINUTES: 180,
        CONF_MAX_IDLE_HOURS: 24.0,
        CONF_CONSUMPTION_INCREASE_PCT: 25.0,
        CONF_MAX_POWER_W: 2500.0,
        CONF_LEARNING_DAYS: 3,
    },
}

# Services
SERVICE_RESET_BASELINE = "reset_baseline"
SERVICE_SNOOZE_APPLIANCE = "snooze_appliance"

ATTR_APPLIANCE_ID = "appliance_id"
ATTR_DURATION_MINUTES = "duration_minutes"

# Evaluation cadence and limits
UPDATE_INTERVAL_SECONDS = 60
MAX_CYCLE_HISTORY = 120
MAX_DAILY_BUCKETS = 30
ROLLING_WINDOW_DAYS = 7
MIN_HOURS_FOR_VALID_DAY = 12.0
MIN_ABSOLUTE_CONSUMPTION_DELTA_KWH = 0.05

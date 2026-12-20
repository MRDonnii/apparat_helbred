"""Unit tests for the compressor-cycle and health analyzer."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.apparat_helbred.analyzer import ApplianceAnalyzer, ApplianceConfig
from custom_components.apparat_helbred.const import (
    APPLIANCE_TYPE_FREEZER,
    STATUS_CONTINUOUS_RUN,
    STATUS_HIGH_CONSUMPTION,
    STATUS_HIGH_POWER,
    STATUS_IDLE_TOO_LONG,
    STATUS_LEARNING,
    STATUS_OK,
)


def _freezer_config(**overrides) -> ApplianceConfig:
    defaults = {
        "appliance_id": "freezer_1",
        "name": "Test Freezer",
        "appliance_type": APPLIANCE_TYPE_FREEZER,
        "power_entity": "sensor.freezer_power",
        "active_threshold_w": 15.0,
        "max_continuous_run_minutes": 120.0,
        "max_idle_hours": 6.0,
        "consumption_increase_pct": 25.0,
        "max_power_w": 350.0,
        "learning_days": 3,
    }
    defaults.update(overrides)
    return ApplianceConfig(**defaults)


def test_cycle_tracking_and_duty_cycle() -> None:
    """Verify on/off cycle tracking, averages, and duty cycle calculation."""
    analyzer = ApplianceAnalyzer(_freezer_config())
    t = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)

    # 3 cycles: 30 min ON (100 W), 60 min OFF (2 W) -> duty cycle 33.3%
    for _ in range(3):
        analyzer.record_sample(t, power_w=100.0)
        t += timedelta(minutes=30)
        analyzer.record_sample(t, power_w=2.0)
        t += timedelta(minutes=60)

    ev = analyzer.record_sample(t, power_w=100.0)
    assert ev.cycles_count == 3
    assert ev.avg_run_minutes == 30.0
    assert ev.avg_pause_minutes == 60.0
    assert ev.duty_cycle_pct == 33.3
    assert ev.status == STATUS_LEARNING
    assert ev.is_anomaly is False


def test_continuous_run_anomaly() -> None:
    """Running longer than max_continuous_run_minutes triggers continuous_run."""
    analyzer = ApplianceAnalyzer(_freezer_config(max_continuous_run_minutes=90.0))
    t = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)

    ev1 = analyzer.record_sample(t, power_w=120.0)
    assert ev1.is_anomaly is False

    ev2 = analyzer.record_sample(t + timedelta(minutes=89), power_w=120.0)
    assert ev2.is_anomaly is False

    ev3 = analyzer.record_sample(t + timedelta(minutes=95), power_w=120.0)
    assert ev3.is_anomaly is True
    assert ev3.status == STATUS_CONTINUOUS_RUN
    assert STATUS_CONTINUOUS_RUN in ev3.anomalies


def test_idle_too_long_anomaly() -> None:
    """Staying below active threshold longer than max_idle_hours triggers idle_too_long."""
    analyzer = ApplianceAnalyzer(_freezer_config(max_idle_hours=6.0))
    t = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)

    analyzer.record_sample(t, power_w=1.5)
    ev_mid = analyzer.record_sample(t + timedelta(hours=5, minutes=30), power_w=1.0)
    assert ev_mid.is_anomaly is False

    ev_alarm = analyzer.record_sample(t + timedelta(hours=6, minutes=15), power_w=0.0)
    assert ev_alarm.is_anomaly is True
    assert ev_alarm.status == STATUS_IDLE_TOO_LONG


def test_high_power_anomaly() -> None:
    """Exceeding max_power_w triggers high_power immediately."""
    analyzer = ApplianceAnalyzer(_freezer_config(max_power_w=350.0))
    t = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    ev = analyzer.record_sample(t, power_w=420.0)
    assert ev.is_anomaly is True
    assert ev.status == STATUS_HIGH_POWER
    assert ev.current_power_w == 420.0


def test_baseline_learning_and_high_consumption_anomaly() -> None:
    """After learning baseline over N days, a >25% increase triggers high_consumption."""
    analyzer = ApplianceAnalyzer(
        _freezer_config(
            learning_days=3,
            consumption_increase_pct=25.0,
            max_continuous_run_minutes=0,  # disable run limit for steady power test
        )
    )
    t = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)

    # 3 learning days at 50 W steady -> 1.2 kWh/day
    for _hour in range(72):
        analyzer.record_sample(t, power_w=50.0)
        t += timedelta(hours=1)

    ev_learned = analyzer.evaluate(t)
    assert ev_learned.learning_complete is True
    assert ev_learned.status == STATUS_OK
    assert ev_learned.baseline_daily_kwh is not None
    assert 1.1 <= ev_learned.baseline_daily_kwh <= 1.3

    # Next 7 days at 90 W steady -> 2.16 kWh/day (+80% above baseline)
    for _hour in range(7 * 24):
        analyzer.record_sample(t, power_w=90.0)
        t += timedelta(hours=1)

    ev_high = analyzer.evaluate(t)
    assert ev_high.is_anomaly is True
    assert ev_high.status == STATUS_HIGH_CONSUMPTION
    assert ev_high.baseline_deviation_pct is not None
    assert ev_high.baseline_deviation_pct > 25.0


def test_energy_sensor_and_meter_reset() -> None:
    """Energy sensor deltas are used when available, handling negative meter resets gracefully."""
    analyzer = ApplianceAnalyzer(_freezer_config(energy_entity="sensor.freezer_energy", max_continuous_run_minutes=0))
    t = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)

    analyzer.record_sample(t, power_w=100.0, energy_kwh=10.0)
    t += timedelta(hours=1)
    analyzer.record_sample(t, power_w=100.0, energy_kwh=10.15)
    # Simulate meter reset to 0.0 -> should fall back to power integration instead of negative delta
    t += timedelta(hours=1)
    ev = analyzer.record_sample(t, power_w=100.0, energy_kwh=0.0)
    assert ev.estimated_daily_kwh is not None
    assert ev.estimated_daily_kwh > 0


def test_snooze_and_reset_baseline_and_persistence() -> None:
    """Snooze suppresses active alarm until expiry; state survives dict round-trip."""
    cfg = _freezer_config(max_power_w=300.0)
    analyzer = ApplianceAnalyzer(cfg)
    t = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    ev_alarm = analyzer.record_sample(t, power_w=400.0)
    assert ev_alarm.is_anomaly is True

    analyzer.snooze(t + timedelta(minutes=60))
    ev_snoozed = analyzer.evaluate(t + timedelta(minutes=30))
    assert ev_snoozed.is_snoozed is True
    assert ev_snoozed.is_anomaly is False
    assert STATUS_HIGH_POWER in ev_snoozed.suppressed_anomalies

    # Persistence round-trip
    saved = analyzer.to_dict()
    restored = ApplianceAnalyzer(cfg)
    restored.restore_from_dict(saved)

    ev_after_expiry = restored.evaluate(t + timedelta(minutes=65))
    assert ev_after_expiry.is_snoozed is False
    assert ev_after_expiry.is_anomaly is True
    assert ev_after_expiry.status == STATUS_HIGH_POWER

    # Reset baseline clears learned data
    restored.reset_baseline()
    assert restored.evaluate(t + timedelta(minutes=65)).learning_complete is False

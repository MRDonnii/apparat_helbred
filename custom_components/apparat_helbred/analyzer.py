"""Core compressor cycle & appliance health analysis engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from .const import (
    APPLIANCE_PRESETS,
    APPLIANCE_TYPE_OTHER,
    CONF_ACTIVE_THRESHOLD_W,
    CONF_APPLIANCE_ID,
    CONF_APPLIANCE_NAME,
    CONF_APPLIANCE_TYPE,
    CONF_CONSUMPTION_INCREASE_PCT,
    CONF_CYCLE_DURATION_MIN,
    CONF_CYCLE_KWH,
    CONF_DELAY_OFF_MINUTES,
    CONF_ENERGY_ENTITY,
    CONF_LEARNING_DAYS,
    CONF_MAX_CONTINUOUS_RUN_MINUTES,
    CONF_MAX_IDLE_HOURS,
    CONF_MAX_POWER_W,
    CONF_POWER_ENTITY,
    CONF_RUNNING_ENTITY,
    CONF_SWITCH_ENTITY,
    CYCLE_STATUS_OFF,
    CYCLE_STATUS_READY,
    CYCLE_STATUS_RUNNING,
    DEFAULT_CYCLE_DURATION_MIN,
    DEFAULT_CYCLE_KWH,
    DEFAULT_DELAY_OFF_MINUTES,
    MAX_CYCLE_HISTORY,
    MAX_DAILY_BUCKETS,
    MIN_ABSOLUTE_CONSUMPTION_DELTA_KWH,
    MIN_HOURS_FOR_VALID_DAY,
    ROLLING_WINDOW_DAYS,
    STATUS_CONTINUOUS_RUN,
    STATUS_HIGH_CONSUMPTION,
    STATUS_HIGH_POWER,
    STATUS_IDLE_TOO_LONG,
    STATUS_LEARNING,
    STATUS_OK,
)

MAX_INTEGRATION_GAP_SECONDS = 3600.0
MIN_CYCLE_DURATION_MINUTES = 0.1


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _fmt_dt(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


@dataclass(slots=True)
class ApplianceConfig:
    """Configuration for a single monitored appliance."""

    appliance_id: str
    name: str
    appliance_type: str = APPLIANCE_TYPE_OTHER
    power_entity: str = ""
    energy_entity: str | None = None
    active_threshold_w: float = 15.0
    max_continuous_run_minutes: float = 180.0
    max_idle_hours: float = 24.0
    consumption_increase_pct: float = 25.0
    max_power_w: float = 2500.0
    learning_days: int = 3
    cycle_kwh: float = DEFAULT_CYCLE_KWH
    cycle_duration_min: int = DEFAULT_CYCLE_DURATION_MIN
    running_entity: str | None = None
    switch_entity: str | None = None
    delay_off_minutes: int = DEFAULT_DELAY_OFF_MINUTES

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ApplianceConfig:
        """Create an ApplianceConfig from a config dict with type preset fallbacks."""
        appliance_type = str(data.get(CONF_APPLIANCE_TYPE, APPLIANCE_TYPE_OTHER))
        preset = APPLIANCE_PRESETS.get(appliance_type, APPLIANCE_PRESETS[APPLIANCE_TYPE_OTHER])
        energy = data.get(CONF_ENERGY_ENTITY) or None
        running_entity = data.get(CONF_RUNNING_ENTITY) or None
        switch_entity = data.get(CONF_SWITCH_ENTITY) or None
        raw_delay = data.get(CONF_DELAY_OFF_MINUTES)
        delay_off_minutes = (
            DEFAULT_DELAY_OFF_MINUTES
            if raw_delay is None
            else max(0, int(round(float(raw_delay))))
        )
        return cls(
            appliance_id=str(data[CONF_APPLIANCE_ID]),
            name=str(data[CONF_APPLIANCE_NAME]),
            appliance_type=appliance_type,
            power_entity=str(data.get(CONF_POWER_ENTITY, "")),
            energy_entity=str(energy) if energy else None,
            active_threshold_w=float(data.get(CONF_ACTIVE_THRESHOLD_W, preset[CONF_ACTIVE_THRESHOLD_W])),
            max_continuous_run_minutes=float(
                data.get(CONF_MAX_CONTINUOUS_RUN_MINUTES, preset[CONF_MAX_CONTINUOUS_RUN_MINUTES])
            ),
            max_idle_hours=float(data.get(CONF_MAX_IDLE_HOURS, preset[CONF_MAX_IDLE_HOURS])),
            consumption_increase_pct=float(
                data.get(CONF_CONSUMPTION_INCREASE_PCT, preset[CONF_CONSUMPTION_INCREASE_PCT])
            ),
            max_power_w=float(data.get(CONF_MAX_POWER_W, preset[CONF_MAX_POWER_W])),
            learning_days=max(1, int(data.get(CONF_LEARNING_DAYS, preset[CONF_LEARNING_DAYS]))),
            cycle_kwh=max(0.0, float(data.get(CONF_CYCLE_KWH, DEFAULT_CYCLE_KWH) or 0.0)),
            cycle_duration_min=max(
                0, int(round(float(data.get(CONF_CYCLE_DURATION_MIN, DEFAULT_CYCLE_DURATION_MIN) or 0)))
            ),
            running_entity=str(running_entity) if running_entity else None,
            switch_entity=str(switch_entity) if switch_entity else None,
            delay_off_minutes=delay_off_minutes,
        )


@dataclass(slots=True)
class ApplianceEvaluation:
    """Computed health snapshot for a single appliance."""

    appliance_id: str
    name: str
    appliance_type: str
    status: str = STATUS_LEARNING
    is_anomaly: bool = False
    anomalies: list[str] = field(default_factory=list)
    suppressed_anomalies: list[str] = field(default_factory=list)
    anomaly_reason: str | None = None
    current_power_w: float | None = None
    is_running: bool = False
    current_run_minutes: float = 0.0
    current_idle_hours: float = 0.0
    duty_cycle_pct: float = 0.0
    avg_run_minutes: float | None = None
    avg_pause_minutes: float | None = None
    cycles_count: int = 0
    estimated_daily_kwh: float | None = None
    rolling_7d_daily_kwh: float | None = None
    baseline_daily_kwh: float | None = None
    baseline_deviation_pct: float | None = None
    learning_complete: bool = False
    learning_progress_pct: float = 0.0
    is_snoozed: bool = False
    snoozed_until: str | None = None
    cycle_running: bool = False
    cycle_status: str = CYCLE_STATUS_READY
    cycle_started_at: str | None = None
    cycle_estimated_price: float = 0.0
    cycle_price_now: float = 0.0
    cycle_price_remaining: float = 0.0
    cycle_estimated_end_time: str = "—"


class ApplianceAnalyzer:
    """Stateful compressor-cycle and consumption analyzer for one appliance."""

    def __init__(self, config: ApplianceConfig) -> None:
        self.config = config
        self._last_sample_time: datetime | None = None
        self._last_power_w: float | None = None
        self._last_energy_kwh: float | None = None

        self._is_running: bool | None = None
        self._state_since: datetime | None = None

        self._run_durations_min: list[float] = []
        self._pause_durations_min: list[float] = []
        self._cycles_count: int = 0
        self._observed_run_seconds: float = 0.0
        self._observed_total_seconds: float = 0.0

        # date str ("YYYY-MM-DD") -> {"kwh": float, "hours": float}
        self._daily_buckets: dict[str, dict[str, float]] = {}
        self._baseline_daily_kwh: float | None = None
        self._snoozed_until: datetime | None = None

        # Cycle & price tracking state (used when cycle_kwh > 0)
        self._cycle_running: bool = False
        self._cycle_started_at: datetime | None = None
        self._cycle_inactive_since: datetime | None = None
        self._last_raw_cycle_active: bool = False
        self._last_switch_is_off: bool = False
        self._last_price: float = 0.0

    @property
    def cycle_cooldown_deadline(self) -> datetime | None:
        """Return timestamp when delay_off expires if currently cooling down."""
        if (
            self._cycle_running
            and self._cycle_inactive_since is not None
            and self.config.delay_off_minutes > 0
        ):
            return self._cycle_inactive_since + timedelta(minutes=self.config.delay_off_minutes)
        return None

    def update_config(self, config: ApplianceConfig) -> None:
        """Update appliance configuration without losing learned state."""
        self.config = config

    def reset_baseline(self) -> None:
        """Clear learned baseline and daily energy history so learning restarts."""
        self._baseline_daily_kwh = None
        self._daily_buckets.clear()
        self._last_energy_kwh = None

    def snooze(self, until: datetime) -> None:
        """Snooze anomaly alerts for this appliance until the given timestamp."""
        self._snoozed_until = until

    def clear_snooze(self) -> None:
        """Clear any active snooze."""
        self._snoozed_until = None

    def record_sample(
        self,
        now: datetime,
        power_w: float | None,
        energy_kwh: float | None = None,
        external_running: bool | None = None,
        switch_is_off: bool = False,
        price: float | None = None,
    ) -> ApplianceEvaluation:
        """Ingest a power/energy observation and return the updated evaluation."""
        day_key = now.date().isoformat()
        bucket = self._daily_buckets.setdefault(day_key, {"kwh": 0.0, "hours": 0.0})

        if self._last_sample_time is not None:
            dt_seconds = (now - self._last_sample_time).total_seconds()
            if dt_seconds > 0:
                capped_dt = min(dt_seconds, MAX_INTEGRATION_GAP_SECONDS)
                if self._is_running is not None:
                    self._observed_total_seconds += capped_dt
                    if self._is_running:
                        self._observed_run_seconds += capped_dt
                bucket["hours"] += capped_dt / 3600.0

                energy_delta: float | None = None
                if energy_kwh is not None and self._last_energy_kwh is not None:
                    diff = energy_kwh - self._last_energy_kwh
                    if diff >= 0:
                        energy_delta = diff
                if energy_delta is None and self._last_power_w is not None and capped_dt > 0:
                    avg_w = (self._last_power_w + power_w) / 2.0 if power_w is not None else self._last_power_w
                    energy_delta = max(0.0, avg_w) * (capped_dt / 3600.0) / 1000.0

                if energy_delta is not None and energy_delta > 0:
                    bucket["kwh"] += energy_delta

        self._prune_daily_buckets()

        if power_w is not None:
            running_now = power_w >= self.config.active_threshold_w
            if self._is_running is None:
                self._is_running = running_now
                self._state_since = now
            elif running_now != self._is_running:
                if self._state_since is not None:
                    elapsed_min = max(0.0, (now - self._state_since).total_seconds() / 60.0)
                    if elapsed_min >= MIN_CYCLE_DURATION_MINUTES:
                        if self._is_running:
                            self._run_durations_min.append(elapsed_min)
                            self._run_durations_min = self._run_durations_min[-MAX_CYCLE_HISTORY:]
                            self._cycles_count += 1
                        else:
                            self._pause_durations_min.append(elapsed_min)
                            self._pause_durations_min = self._pause_durations_min[-MAX_CYCLE_HISTORY:]
                self._is_running = running_now
                self._state_since = now

            self._last_power_w = power_w

        if energy_kwh is not None:
            self._last_energy_kwh = energy_kwh

        if self._last_sample_time is None or now >= self._last_sample_time:
            self._last_sample_time = now

        self._last_switch_is_off = switch_is_off
        if price is not None:
            self._last_price = price
        power_active = power_w is not None and power_w >= self.config.active_threshold_w
        raw_cycle_active = (not switch_is_off) and (bool(external_running) or power_active)
        self._last_raw_cycle_active = raw_cycle_active
        self._update_cycle_state(now, raw_cycle_active=raw_cycle_active, switch_is_off=switch_is_off)

        self._maybe_finalize_baseline()
        return self.evaluate(now, price=price)

    def _update_cycle_state(self, now: datetime, raw_cycle_active: bool, switch_is_off: bool) -> None:
        if switch_is_off:
            self._cycle_running = False
            self._cycle_started_at = None
            self._cycle_inactive_since = None
            return
        if raw_cycle_active:
            if not self._cycle_running:
                self._cycle_running = True
                self._cycle_started_at = now
            self._cycle_inactive_since = None
            return
        if self._cycle_running:
            delay_sec = max(0, self.config.delay_off_minutes) * 60.0
            if delay_sec <= 0:
                self._cycle_running = False
                self._cycle_started_at = None
                self._cycle_inactive_since = None
                return
            if self._cycle_inactive_since is None:
                self._cycle_inactive_since = now
            if (now - self._cycle_inactive_since).total_seconds() >= delay_sec:
                self._cycle_running = False
                self._cycle_started_at = None
                self._cycle_inactive_since = None

    def _prune_daily_buckets(self) -> None:
        if len(self._daily_buckets) > MAX_DAILY_BUCKETS:
            sorted_days = sorted(self._daily_buckets.keys())
            for old_day in sorted_days[: len(sorted_days) - MAX_DAILY_BUCKETS]:
                del self._daily_buckets[old_day]

    def _normalized_daily_values(self) -> list[tuple[str, float]]:
        """Return (day_key, normalized_daily_kwh) for days with enough coverage."""
        valid: list[tuple[str, float]] = []
        for day_key in sorted(self._daily_buckets.keys()):
            entry = self._daily_buckets[day_key]
            hours = entry.get("hours", 0.0)
            kwh = entry.get("kwh", 0.0)
            if hours >= MIN_HOURS_FOR_VALID_DAY:
                normalized = kwh * (24.0 / hours) if hours < 23.5 else kwh
                valid.append((day_key, normalized))
        return valid

    def _maybe_finalize_baseline(self) -> None:
        if self._baseline_daily_kwh is not None:
            return
        valid_days = self._normalized_daily_values()
        if len(valid_days) >= self.config.learning_days:
            baseline_slice = [val for _, val in valid_days[: self.config.learning_days]]
            self._baseline_daily_kwh = round(sum(baseline_slice) / len(baseline_slice), 4)

    def _compute_learning_progress(self) -> float:
        if self._baseline_daily_kwh is not None:
            return 100.0
        total_day_equiv = 0.0
        for entry in self._daily_buckets.values():
            hours = entry.get("hours", 0.0)
            total_day_equiv += min(1.0, hours / MIN_HOURS_FOR_VALID_DAY)
        return round(min(99.0, (total_day_equiv / max(1, self.config.learning_days)) * 100.0), 1)

    def _compute_duty_cycle(self) -> float:
        if self._run_durations_min and self._pause_durations_min:
            avg_run = sum(self._run_durations_min) / len(self._run_durations_min)
            avg_pause = sum(self._pause_durations_min) / len(self._pause_durations_min)
            total = avg_run + avg_pause
            if total > 0:
                return round((avg_run / total) * 100.0, 1)
        if self._observed_total_seconds > 0:
            return round((self._observed_run_seconds / self._observed_total_seconds) * 100.0, 1)
        return 0.0

    def evaluate(self, now: datetime, price: float | None = None) -> ApplianceEvaluation:
        """Evaluate current appliance health without mutating sample history."""
        if self._cycle_running and self._cycle_inactive_since is not None:
            delay_sec = max(0, self.config.delay_off_minutes) * 60.0
            if (now - self._cycle_inactive_since).total_seconds() >= delay_sec:
                self._cycle_running = False
                self._cycle_started_at = None
                self._cycle_inactive_since = None

        is_running = bool(self._is_running)
        current_run_min = 0.0
        current_idle_hours = 0.0
        if self._state_since is not None and now >= self._state_since:
            elapsed_sec = (now - self._state_since).total_seconds()
            if is_running:
                current_run_min = round(elapsed_sec / 60.0, 1)
            else:
                current_idle_hours = round(elapsed_sec / 3600.0, 2)

        avg_run = (
            round(sum(self._run_durations_min) / len(self._run_durations_min), 1)
            if self._run_durations_min
            else None
        )
        avg_pause = (
            round(sum(self._pause_durations_min) / len(self._pause_durations_min), 1)
            if self._pause_durations_min
            else None
        )
        duty_cycle = self._compute_duty_cycle()

        valid_days = self._normalized_daily_values()
        rolling_7d: float | None = None
        if valid_days:
            recent = [val for _, val in valid_days[-ROLLING_WINDOW_DAYS:]]
            rolling_7d = round(sum(recent) / len(recent), 3)

        estimated_daily_kwh = rolling_7d
        today_key = now.date().isoformat()
        today_bucket = self._daily_buckets.get(today_key)
        if today_bucket and today_bucket["hours"] >= 1.0:
            today_est = today_bucket["kwh"] * (24.0 / today_bucket["hours"])
            if estimated_daily_kwh is None or today_bucket["hours"] >= MIN_HOURS_FOR_VALID_DAY:
                estimated_daily_kwh = round(today_est, 3)

        baseline_deviation_pct: float | None = None
        if self._baseline_daily_kwh is not None and self._baseline_daily_kwh > 0 and rolling_7d is not None:
            baseline_deviation_pct = round(
                ((rolling_7d - self._baseline_daily_kwh) / self._baseline_daily_kwh) * 100.0,
                1,
            )

        # Detect all 4 anomaly types
        raw_anomalies: list[str] = []
        reasons: list[str] = []

        if (
            self._last_power_w is not None
            and self.config.max_power_w > 0
            and self._last_power_w > self.config.max_power_w
        ):
            raw_anomalies.append(STATUS_HIGH_POWER)
            reasons.append(f"Effekt {self._last_power_w:.0f} W overstiger maks {self.config.max_power_w:.0f} W")

        if (
            is_running
            and self.config.max_continuous_run_minutes > 0
            and current_run_min >= self.config.max_continuous_run_minutes
        ):
            raw_anomalies.append(STATUS_CONTINUOUS_RUN)
            reasons.append(
                f"Kontinuerlig drift i {current_run_min:.0f} min "
                f"(grænse {self.config.max_continuous_run_minutes:.0f} min)"
            )

        if (
            self._is_running is False
            and self.config.max_idle_hours > 0
            and current_idle_hours >= self.config.max_idle_hours
        ):
            raw_anomalies.append(STATUS_IDLE_TOO_LONG)
            reasons.append(
                f"Inaktiv i {current_idle_hours:.1f} timer (grænse {self.config.max_idle_hours:.1f} timer)"
            )

        if (
            self._baseline_daily_kwh is not None
            and self._baseline_daily_kwh > 0
            and rolling_7d is not None
            and baseline_deviation_pct is not None
            and baseline_deviation_pct >= self.config.consumption_increase_pct
            and (rolling_7d - self._baseline_daily_kwh) >= MIN_ABSOLUTE_CONSUMPTION_DELTA_KWH
        ):
            raw_anomalies.append(STATUS_HIGH_CONSUMPTION)
            reasons.append(
                f"7-dages forbrug ({rolling_7d:.2f} kWh/døgn) er +{baseline_deviation_pct:.1f}% "
                f"over baseline ({self._baseline_daily_kwh:.2f} kWh/døgn)"
            )

        # Handle snooze
        is_snoozed = self._snoozed_until is not None and now < self._snoozed_until
        if self._snoozed_until is not None and now >= self._snoozed_until:
            self._snoozed_until = None

        learning_complete = self._baseline_daily_kwh is not None
        base_status = STATUS_OK if learning_complete else STATUS_LEARNING

        if is_snoozed:
            active_anomalies: list[str] = []
            suppressed = raw_anomalies
            status = base_status
            is_anomaly = False
            anomaly_reason = None
        else:
            active_anomalies = raw_anomalies
            suppressed = []
            is_anomaly = bool(active_anomalies)
            status = active_anomalies[0] if active_anomalies else base_status
            anomaly_reason = "; ".join(reasons) if reasons else None

        effective_price = self._last_price if price is None else price
        cycle_estimated_price = round(self.config.cycle_kwh * effective_price, 2) if self.config.cycle_kwh > 0 else 0.0
        if self._last_switch_is_off:
            cycle_status = CYCLE_STATUS_OFF
        elif self._cycle_running:
            cycle_status = CYCLE_STATUS_RUNNING
        else:
            cycle_status = CYCLE_STATUS_READY

        cycle_price_now = 0.0
        cycle_price_remaining = 0.0
        cycle_estimated_end_time = "—"
        if self.config.cycle_kwh > 0 and self._cycle_running:
            if self._cycle_started_at is not None and self.config.cycle_duration_min > 0:
                total_seconds = self.config.cycle_duration_min * 60.0
                elapsed_seconds = (now - self._cycle_started_at).total_seconds()
                frac = max(0.0, min(1.0, elapsed_seconds / total_seconds))
                cycle_price_now = round(self.config.cycle_kwh * frac * effective_price, 2)
                end_dt = self._cycle_started_at + timedelta(minutes=self.config.cycle_duration_min)
                local_end = dt_util.as_local(end_dt) if end_dt.tzinfo is not None else end_dt
                cycle_estimated_end_time = local_end.strftime("%H:%M")
            cycle_price_remaining = round(max(0.0, cycle_estimated_price - cycle_price_now), 2)

        return ApplianceEvaluation(
            appliance_id=self.config.appliance_id,
            name=self.config.name,
            appliance_type=self.config.appliance_type,
            status=status,
            is_anomaly=is_anomaly,
            anomalies=active_anomalies,
            suppressed_anomalies=suppressed,
            anomaly_reason=anomaly_reason,
            current_power_w=round(self._last_power_w, 1) if self._last_power_w is not None else None,
            is_running=is_running,
            current_run_minutes=current_run_min,
            current_idle_hours=current_idle_hours,
            duty_cycle_pct=duty_cycle,
            avg_run_minutes=avg_run,
            avg_pause_minutes=avg_pause,
            cycles_count=self._cycles_count,
            estimated_daily_kwh=estimated_daily_kwh,
            rolling_7d_daily_kwh=rolling_7d,
            baseline_daily_kwh=round(self._baseline_daily_kwh, 3) if self._baseline_daily_kwh is not None else None,
            baseline_deviation_pct=baseline_deviation_pct,
            learning_complete=learning_complete,
            learning_progress_pct=self._compute_learning_progress(),
            is_snoozed=is_snoozed,
            snoozed_until=_fmt_dt(self._snoozed_until),
            cycle_running=self._cycle_running,
            cycle_status=cycle_status,
            cycle_started_at=_fmt_dt(self._cycle_started_at),
            cycle_estimated_price=cycle_estimated_price,
            cycle_price_now=cycle_price_now,
            cycle_price_remaining=cycle_price_remaining,
            cycle_estimated_end_time=cycle_estimated_end_time,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize internal state for Home Assistant Store persistence."""
        return {
            "last_sample_time": _fmt_dt(self._last_sample_time),
            "last_power_w": self._last_power_w,
            "last_energy_kwh": self._last_energy_kwh,
            "is_running": self._is_running,
            "state_since": _fmt_dt(self._state_since),
            "run_durations_min": list(self._run_durations_min),
            "pause_durations_min": list(self._pause_durations_min),
            "cycles_count": self._cycles_count,
            "observed_run_seconds": self._observed_run_seconds,
            "observed_total_seconds": self._observed_total_seconds,
            "daily_buckets": {
                day: {"kwh": round(vals.get("kwh", 0.0), 6), "hours": round(vals.get("hours", 0.0), 6)}
                for day, vals in self._daily_buckets.items()
            },
            "baseline_daily_kwh": self._baseline_daily_kwh,
            "snoozed_until": _fmt_dt(self._snoozed_until),
            "cycle_running": self._cycle_running,
            "cycle_started_at": _fmt_dt(self._cycle_started_at),
            "cycle_inactive_since": _fmt_dt(self._cycle_inactive_since),
            "last_raw_cycle_active": self._last_raw_cycle_active,
            "last_switch_is_off": self._last_switch_is_off,
            "last_price": self._last_price,
        }

    def restore_from_dict(self, data: dict[str, Any]) -> None:
        """Restore persisted analyzer state."""
        if not isinstance(data, dict):
            return
        self._last_sample_time = _parse_dt(data.get("last_sample_time"))
        self._last_power_w = data.get("last_power_w")
        self._last_energy_kwh = data.get("last_energy_kwh")
        self._is_running = data.get("is_running")
        self._state_since = _parse_dt(data.get("state_since"))
        self._run_durations_min = [float(x) for x in data.get("run_durations_min", [])][-MAX_CYCLE_HISTORY:]
        self._pause_durations_min = [float(x) for x in data.get("pause_durations_min", [])][-MAX_CYCLE_HISTORY:]
        self._cycles_count = int(data.get("cycles_count", 0))
        self._observed_run_seconds = float(data.get("observed_run_seconds", 0.0))
        self._observed_total_seconds = float(data.get("observed_total_seconds", 0.0))
        raw_buckets = data.get("daily_buckets", {})
        if isinstance(raw_buckets, dict):
            self._daily_buckets = {
                str(day): {
                    "kwh": float(vals.get("kwh", 0.0)),
                    "hours": float(vals.get("hours", 0.0)),
                }
                for day, vals in raw_buckets.items()
                if isinstance(vals, dict)
            }
        baseline = data.get("baseline_daily_kwh")
        self._baseline_daily_kwh = float(baseline) if baseline is not None else None
        self._snoozed_until = _parse_dt(data.get("snoozed_until"))
        self._cycle_running = bool(data.get("cycle_running", False))
        self._cycle_started_at = _parse_dt(data.get("cycle_started_at"))
        self._cycle_inactive_since = _parse_dt(data.get("cycle_inactive_since"))
        self._last_raw_cycle_active = bool(data.get("last_raw_cycle_active", False))
        self._last_switch_is_off = bool(data.get("last_switch_is_off", False))
        self._last_price = float(data.get("last_price", 0.0) or 0.0)
        self._prune_daily_buckets()

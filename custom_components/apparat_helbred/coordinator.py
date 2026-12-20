"""Coordinator for Apparat- & Kompressor-Helbredsvagt."""

from __future__ import annotations

import logging
from datetime import datetime, time, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, State, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_track_point_in_time,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .analyzer import ApplianceAnalyzer, ApplianceConfig, ApplianceEvaluation
from .const import (
    CONF_APPLIANCES,
    CONF_NOTIFY_SERVICES,
    CONF_PERSISTENT_NOTIFICATION,
    CONF_PRICE_ENTITY,
    CONF_QUIET_END,
    CONF_QUIET_HOURS_ENABLED,
    CONF_QUIET_START,
    DEFAULT_NOTIFY_SERVICES,
    DEFAULT_PERSISTENT_NOTIFICATION,
    DEFAULT_QUIET_END,
    DEFAULT_QUIET_HOURS_ENABLED,
    DEFAULT_QUIET_START,
    DOMAIN,
    NAME,
    SIGNAL_UPDATE,
    STORAGE_KEY,
    STORAGE_VERSION,
    UPDATE_INTERVAL_SECONDS,
)

_LOGGER = logging.getLogger(__name__)
NOTIFICATION_ID = f"{DOMAIN}_alarm"
SAVE_INTERVAL_SECONDS = 300


def _parse_float(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    try:
        return float(str(state.state).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _parse_notify_services(raw: Any) -> list[str]:
    if not raw:
        return []
    items = raw if isinstance(raw, list) else str(raw).split(",")
    cleaned: list[str] = []
    for item in items:
        svc = str(item).strip()
        if not svc:
            continue
        if svc.startswith("notify."):
            svc = svc.split(".", 1)[1]
        if svc not in cleaned:
            cleaned.append(svc)
    return cleaned


def _parse_time(value: Any, fallback: time) -> time:
    if isinstance(value, time):
        return value
    if not value:
        return fallback
    text = str(value).strip()
    parts = text.split(":")
    try:
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0
        second = int(parts[2]) if len(parts) > 2 else 0
        return time(hour=hour, minute=minute, second=second)
    except (TypeError, ValueError):
        return fallback


def is_in_quiet_hours(now: datetime, enabled: bool, start_str: str, end_str: str) -> bool:
    """Return True if local time of `now` falls inside configured quiet hours."""
    if not enabled:
        return False
    start_t = _parse_time(start_str, time(22, 0))
    end_t = _parse_time(end_str, time(7, 0))
    current_t = dt_util.as_local(now).time()
    if start_t == end_t:
        return False
    if start_t < end_t:
        return start_t <= current_t < end_t
    # Wraps over midnight (e.g. 22:00 -> 07:00)
    return current_t >= start_t or current_t < end_t


class ApparatHelbredCoordinator:
    """Manages appliance analyzers, state listeners, persistence, and notifications."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.signal_name = f"{SIGNAL_UPDATE}_{entry.entry_id}"
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{STORAGE_KEY}_{entry.entry_id}")
        self._unsubs: list[CALLBACK_TYPE] = []
        self._delay_off_unsubs: dict[str, CALLBACK_TYPE] = {}
        self._last_save: datetime | None = None

        self.analyzers: dict[str, ApplianceAnalyzer] = {}
        self.evaluations: dict[str, ApplianceEvaluation] = {}
        self._last_notified_anomalies: dict[str, tuple[str, ...]] = {}
        self._persistent_active: bool = False

        self._load_config()

    def _merged_config(self) -> dict[str, Any]:
        return {**self.entry.data, **self.entry.options}

    def _load_config(self) -> None:
        cfg = self._merged_config()
        raw_appliances = cfg.get(CONF_APPLIANCES, [])
        new_analyzers: dict[str, ApplianceAnalyzer] = {}
        for item in raw_appliances:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            app_cfg = ApplianceConfig.from_dict(item)
            existing = self.analyzers.get(app_cfg.appliance_id)
            if existing is not None:
                existing.update_config(app_cfg)
                new_analyzers[app_cfg.appliance_id] = existing
            else:
                new_analyzers[app_cfg.appliance_id] = ApplianceAnalyzer(app_cfg)
        self.analyzers = new_analyzers

    @property
    def notify_services(self) -> list[str]:
        cfg = self._merged_config()
        return _parse_notify_services(cfg.get(CONF_NOTIFY_SERVICES, DEFAULT_NOTIFY_SERVICES))

    @property
    def persistent_notification_enabled(self) -> bool:
        cfg = self._merged_config()
        return bool(cfg.get(CONF_PERSISTENT_NOTIFICATION, DEFAULT_PERSISTENT_NOTIFICATION))

    @property
    def quiet_hours_enabled(self) -> bool:
        cfg = self._merged_config()
        return bool(cfg.get(CONF_QUIET_HOURS_ENABLED, DEFAULT_QUIET_HOURS_ENABLED))

    @property
    def quiet_start(self) -> str:
        cfg = self._merged_config()
        return str(cfg.get(CONF_QUIET_START, DEFAULT_QUIET_START))

    @property
    def quiet_end(self) -> str:
        cfg = self._merged_config()
        return str(cfg.get(CONF_QUIET_END, DEFAULT_QUIET_END))

    @property
    def price_entity(self) -> str | None:
        cfg = self._merged_config()
        raw = cfg.get(CONF_PRICE_ENTITY)
        return str(raw) if raw else None

    @property
    def active_alarms(self) -> list[dict[str, Any]]:
        """Return structured list of currently active appliance alarms."""
        alarms: list[dict[str, Any]] = []
        for ev in self.evaluations.values():
            if ev.is_anomaly:
                alarms.append(
                    {
                        "appliance_id": ev.appliance_id,
                        "name": ev.name,
                        "appliance_type": ev.appliance_type,
                        "status": ev.status,
                        "anomalies": list(ev.anomalies),
                        "reason": ev.anomaly_reason,
                    }
                )
        return alarms

    @property
    def problem_count(self) -> int:
        return sum(1 for ev in self.evaluations.values() if ev.is_anomaly)

    @property
    def has_problem(self) -> bool:
        return self.problem_count > 0

    async def async_start(self) -> None:
        """Restore persisted data, register listeners, and perform initial evaluation."""
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            app_states = stored.get("appliances", {})
            if isinstance(app_states, dict):
                for app_id, analyzer in self.analyzers.items():
                    if app_id in app_states:
                        analyzer.restore_from_dict(app_states[app_id])

        tracked_entities: list[str] = []
        if self.price_entity:
            tracked_entities.append(self.price_entity)
        for analyzer in self.analyzers.values():
            for ent in (
                analyzer.config.power_entity,
                analyzer.config.energy_entity,
                analyzer.config.running_entity,
                analyzer.config.switch_entity,
            ):
                if ent and ent not in tracked_entities:
                    tracked_entities.append(ent)

        if tracked_entities:
            self._unsubs.append(
                async_track_state_change_event(self.hass, tracked_entities, self._async_on_state_change)
            )

        self._unsubs.append(
            async_track_time_interval(
                self.hass,
                self._async_on_timer,
                timedelta(seconds=UPDATE_INTERVAL_SECONDS),
            )
        )

        await self.async_evaluate_all(now=dt_util.utcnow(), force_save=False)

    async def async_stop(self) -> None:
        """Unsubscribe listeners and persist current state."""
        while self._unsubs:
            unsub = self._unsubs.pop()
            unsub()
        for unsub in self._delay_off_unsubs.values():
            unsub()
        self._delay_off_unsubs.clear()
        await self._async_save(force=True)

    @callback
    def _async_on_state_change(self, event: Event) -> None:
        entity_id = event.data.get("entity_id")
        if not entity_id:
            return
        now = dt_util.utcnow()
        affected: list[str] = []
        if entity_id == self.price_entity:
            affected = [
                app_id for app_id, analyzer in self.analyzers.items() if analyzer.config.cycle_kwh > 0
            ]
        else:
            affected = [
                app_id
                for app_id, analyzer in self.analyzers.items()
                if entity_id
                in (
                    analyzer.config.power_entity,
                    analyzer.config.energy_entity,
                    analyzer.config.running_entity,
                    analyzer.config.switch_entity,
                )
            ]
        if affected:
            self.hass.async_create_task(self.async_evaluate_appliances(affected, now=now))

    async def _async_on_timer(self, now: datetime) -> None:
        await self.async_evaluate_all(now=now, force_save=False)

    def _read_price(self) -> float:
        if not self.price_entity:
            return 0.0
        val = _parse_float(self.hass.states.get(self.price_entity))
        return val if val is not None else 0.0

    def _read_sensor_values(
        self, analyzer: ApplianceAnalyzer
    ) -> tuple[float | None, float | None, bool | None, bool]:
        power_state = self.hass.states.get(analyzer.config.power_entity) if analyzer.config.power_entity else None
        energy_state = self.hass.states.get(analyzer.config.energy_entity) if analyzer.config.energy_entity else None
        running_state = (
            self.hass.states.get(analyzer.config.running_entity) if analyzer.config.running_entity else None
        )
        switch_state = self.hass.states.get(analyzer.config.switch_entity) if analyzer.config.switch_entity else None
        external_running = (running_state.state == STATE_ON) if running_state is not None else None
        switch_is_off = switch_state is not None and switch_state.state == STATE_OFF
        return _parse_float(power_state), _parse_float(energy_state), external_running, switch_is_off

    def _update_delay_off_timer(self, app_id: str, analyzer: ApplianceAnalyzer) -> None:
        existing_unsub = self._delay_off_unsubs.pop(app_id, None)
        if existing_unsub is not None:
            existing_unsub()
        deadline = analyzer.cycle_cooldown_deadline
        if deadline is None:
            return

        @callback
        def _on_delay_off(fired_at: datetime) -> None:
            self._delay_off_unsubs.pop(app_id, None)
            self.hass.async_create_task(self.async_evaluate_appliances([app_id], now=fired_at))

        self._delay_off_unsubs[app_id] = async_track_point_in_time(self.hass, _on_delay_off, deadline)

    async def async_evaluate_all(self, now: datetime | None = None, force_save: bool = False) -> None:
        """Sample and evaluate all configured appliances."""
        ts = now or dt_util.utcnow()
        await self.async_evaluate_appliances(list(self.analyzers.keys()), now=ts, force_save=force_save)

    async def async_evaluate_appliances(
        self,
        appliance_ids: list[str],
        now: datetime | None = None,
        force_save: bool = False,
    ) -> None:
        """Sample and evaluate the given appliances, handle alerts, and notify entities."""
        ts = now or dt_util.utcnow()
        price = self._read_price()
        newly_triggered: list[ApplianceEvaluation] = []

        for app_id in appliance_ids:
            analyzer = self.analyzers.get(app_id)
            if analyzer is None:
                continue
            power_w, energy_kwh, external_running, switch_is_off = self._read_sensor_values(analyzer)
            evaluation = analyzer.record_sample(
                ts,
                power_w=power_w,
                energy_kwh=energy_kwh,
                external_running=external_running,
                switch_is_off=switch_is_off,
                price=price,
            )
            self.evaluations[app_id] = evaluation
            self._update_delay_off_timer(app_id, analyzer)

            prev_anomalies = self._last_notified_anomalies.get(app_id, ())
            curr_anomalies = tuple(evaluation.anomalies)
            if curr_anomalies and curr_anomalies != prev_anomalies:
                newly_triggered.append(evaluation)
            if curr_anomalies != prev_anomalies:
                self._last_notified_anomalies[app_id] = curr_anomalies

        await self._async_handle_notifications(ts, newly_triggered)
        await self._async_save(now=ts, force=force_save)
        async_dispatcher_send(self.hass, self.signal_name)

    async def _async_handle_notifications(
        self,
        now: datetime,
        newly_triggered: list[ApplianceEvaluation],
    ) -> None:
        alarms = self.active_alarms

        if self.persistent_notification_enabled:
            if alarms:
                lines = [f"- **{a['name']}**: {a['reason'] or a['status']}" for a in alarms]
                message = "\n".join(lines)
                await self.hass.services.async_call(
                    "persistent_notification",
                    "create",
                    {
                        "notification_id": NOTIFICATION_ID,
                        "title": NAME,
                        "message": message,
                    },
                    blocking=False,
                )
                self._persistent_active = True
            elif self._persistent_active:
                await self.hass.services.async_call(
                    "persistent_notification",
                    "dismiss",
                    {"notification_id": NOTIFICATION_ID},
                    blocking=False,
                )
                self._persistent_active = False

        if not newly_triggered or not self.notify_services:
            return

        if is_in_quiet_hours(now, self.quiet_hours_enabled, self.quiet_start, self.quiet_end):
            _LOGGER.debug("Skipping external notify during quiet hours (%s-%s)", self.quiet_start, self.quiet_end)
            return

        lines = [f"{ev.name}: {ev.anomaly_reason or ev.status}" for ev in newly_triggered]
        message = "\n".join(lines)
        for service_name in self.notify_services:
            try:
                await self.hass.services.async_call(
                    "notify",
                    service_name,
                    {
                        "title": NAME,
                        "message": message,
                    },
                    blocking=False,
                )
            except Exception as err:  # pragma: no cover - defensive logging
                _LOGGER.warning("Failed to call notify.%s: %s", service_name, err)

    async def _async_save(self, now: datetime | None = None, force: bool = False) -> None:
        ts = now or dt_util.utcnow()
        if not force and self._last_save is not None and (ts - self._last_save).total_seconds() < SAVE_INTERVAL_SECONDS:
            return
        payload = {
            "appliances": {app_id: analyzer.to_dict() for app_id, analyzer in self.analyzers.items()},
        }
        await self._store.async_save(payload)
        self._last_save = ts

    async def async_reset_baseline(self, appliance_id: str | None = None) -> None:
        """Reset learned baseline for one appliance or all appliances."""
        now = dt_util.utcnow()
        targets = [appliance_id] if appliance_id else list(self.analyzers.keys())
        for app_id in targets:
            analyzer = self.analyzers.get(app_id)
            if analyzer is None:
                continue
            analyzer.reset_baseline()
            self._last_notified_anomalies.pop(app_id, None)
            self.evaluations[app_id] = analyzer.evaluate(now)
        await self._async_handle_notifications(now, [])
        await self._async_save(now=now, force=True)
        async_dispatcher_send(self.hass, self.signal_name)

    async def async_snooze_appliance(self, appliance_id: str, duration_minutes: int) -> None:
        """Snooze anomaly notifications and alarm state for an appliance."""
        analyzer = self.analyzers.get(appliance_id)
        if analyzer is None:
            _LOGGER.warning("Unknown appliance_id for snooze: %s", appliance_id)
            return
        now = dt_util.utcnow()
        until = now + timedelta(minutes=max(1, int(duration_minutes)))
        analyzer.snooze(until)
        self._last_notified_anomalies[appliance_id] = ()
        self.evaluations[appliance_id] = analyzer.evaluate(now)
        await self._async_handle_notifications(now, [])
        await self._async_save(now=now, force=True)
        async_dispatcher_send(self.hass, self.signal_name)

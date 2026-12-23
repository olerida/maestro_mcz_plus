"""Recognize the timed preload command and check the stove's live readings."""

from time import time

from .recipes import Command, field_value

PRELOAD_COMMAND = Command(
    "783ff36b-04fc-47d5-92a8-12a76116dbe1", "976bab23-b65f-4434-86eb-40adc81c93f0"
)
MAX_READING_AGE = 30
LOADING_PHASES = {"feed-screw-loading", "carico coclea", "carico_coclea"}
OFF_PHASES = {"off", "stufa spenta"}
OFF_STATUS_PHASES = OFF_PHASES | {None, ""}


def get_preload_command(stove):
    """Use only the known timed preload, never motor speed or a service test."""
    if not all(callable(getattr(stove, name, None)) for name in ("activateProgram", "refresh")):
        return None
    model = getattr(stove, "Model", None)
    matches = [
        sensor
        for group in getattr(model, "model_configurations", None) or ()
        if str(getattr(group, "configuration_id", "")).lower() == PRELOAD_COMMAND.config_id
        for sensor in getattr(group, "configurations", None) or ()
        if str(getattr(sensor, "sensor_id", "")).lower() == PRELOAD_COMMAND.sensor_id
    ]
    if (
        len(matches) == 1
        and getattr(matches[0], "enabled", None) is True
        and getattr(matches[0], "type", None) == "boolean"
    ):
        return PRELOAD_COMMAND
    return None


def phase(reading, key):
    value = field_value(reading, key)
    return value.strip().casefold() if isinstance(value, str) else None


def is_zero(reading, key):
    value = field_value(reading, key)
    return type(value) in (int, float) and value == 0


def _fresh_timestamp(reading):
    stamp = field_value(reading, "status_timestamp")
    if type(stamp) is int and -2 <= time() - stamp / 1000 <= MAX_READING_AGE:
        return stamp
    return None


def fresh_snapshot_timestamp(stove):
    """Require both replies to come from the same recent, connected snapshot."""
    status, state = stove.Status, stove.State
    stamp = _fresh_timestamp(status)
    if (
        stamp is not None
        and stamp == _fresh_timestamp(state)
        and field_value(status, "is_connected") is True
        and field_value(state, "is_connected") is True
    ):
        return stamp
    return None


def preload_duration(stove):
    value = field_value(stove.Status, "t_car_pel_man")
    return value if type(value) is int and value > 0 else None


def can_start_preload(stove):
    status, state = stove.Status, stove.State
    raw_phase = field_value(status, "fase_op")
    status_phase = phase(status, "fase_op")
    power_state = field_value(status, "stato_stufa")
    generation = getattr(getattr(stove, "model_generation", None), "name", None)
    # M2+ can report 1 both during shutdown and after reaching the off phase.
    # For that code, require an explicit off phase from Status as well as State.
    power_off = type(power_state) is int and (
        power_state == 0
        or (power_state == 1 and generation == "M2_PLUS" and status_phase in OFF_PHASES)
    )
    return (
        fresh_snapshot_timestamp(stove) is not None
        and field_value(status, "is_in_error") is False
        and field_value(state, "is_in_error") is False
        and power_off
        and phase(state, "state") in OFF_PHASES
        and (raw_phase is None or isinstance(raw_phase, str))
        and status_phase in OFF_STATUS_PHASES
        and is_zero(state, "vel_real_ventola_fumi")
        and is_zero(state, "vel_real_coclea")
        and field_value(status, "com_es_car_coclea") is False
        and preload_duration(stove) is not None
    )


def is_loading(stove):
    """Treat a request or a reported loading phase as a reason to offer stop."""
    return (
        field_value(stove.Status, "com_es_car_coclea") is True
        or phase(stove.State, "state") in LOADING_PHASES
    )


def preload_confirmed(stove, start, previous_stamp):
    """An accepted write is not confirmation from the stove."""
    status, state = stove.Status, stove.State
    stamp = fresh_snapshot_timestamp(stove)
    if stamp is None or stamp <= previous_stamp:
        return False
    current_phase = phase(state, "state")
    if start:
        return current_phase in LOADING_PHASES
    return (
        field_value(status, "com_es_car_coclea") is False
        and current_phase in OFF_PHASES
        and is_zero(state, "vel_real_coclea")
    )

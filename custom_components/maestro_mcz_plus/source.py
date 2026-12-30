"""Adapt Maestro MCZ's physical stove and its active Cloud implementation."""

from homeassistant.exceptions import HomeAssistantError

# These are equivalent readings on the two transports. The keys on the right
# are the existing Plus entity suffixes.
READINGS = {
    "current_state": "state",
    "current_mode": "mode",
    "alarm": "is_in_error",
    "last_alarm": "last_alarm",
    "exhaust_temperature": "temp_fumi",
    "board_temperature": "temp_scheda",
    "water_temperature": "temp_caldaia",
    "domestic_hot_water_temperature": "temp_bollitore",
    "puffer_temperature": "temp_puffer",
    "exhaust_fan_speed": "vel_real_ventola_fumi",
    "transport_screw_speed": "vel_real_coclea",
    "next_maintenance": "ore_prox_manut",
    "start_stop": "att_eco",
    "timer": "crono_enabled",
    "manual_power": "set_pot_man",
    "tones": "toni_buzz",
    "ambient_negative_hysteresis": "ist_neg_amb",
    "ambient_positive_hysteresis": "ist_pos_amb",
    "start_stop_negative_hysteresis": "ist_eco_neg_amb",
    "start_stop_positive_hysteresis": "ist_eco_pos_amb",
    "ignition_delay": "rit_usc_standby",
    "shutdown_delay": "rit_ing_standby",
}
ROOM_TARGETS = {f"room_setpoint_{room}": f"set_amb{room}" for room in range(1, 4)}
TONE_CODES = {"silent": 0, "normal": 1, "high": 2}


class TransportStove:
    """Keep the original Plus IDs while following each stove's live transport."""

    def __init__(self, coordinator, unique_code):
        self.coordinator = coordinator
        self.UniqueCode = unique_code

    @property
    def physical(self):
        return self.coordinator.stoves.get(self.UniqueCode)

    @property
    def Name(self):
        return self.physical.Name if self.physical is not None else self.UniqueCode

    @property
    def cloud(self):
        if self.coordinator.has_cloud_stove(self.UniqueCode):
            return self.coordinator.cloud_stove(self.UniqueCode)
        return None

    @property
    def live_cloud(self):
        cloud = self.cloud
        if cloud is not None and cloud.cloud_enabled and cloud.is_connected:
            return cloud
        return None

    @property
    def cloud_connected(self):
        return self.live_cloud is not None

    @property
    def is_connected(self):
        stove = self.physical
        return stove is not None and stove.is_connected

    @property
    def Model(self):
        return cloud.Model if (cloud := self.cloud) is not None else None

    @property
    def model_generation(self):
        return cloud.model_generation if (cloud := self.cloud) is not None else None

    @property
    def Status(self):
        return cloud.Status if (cloud := self.live_cloud) is not None else None

    @property
    def State(self):
        return cloud.State if (cloud := self.live_cloud) is not None else None

    def get_device_info(self):
        from custom_components.maestro_mcz.device import get_device_info

        return get_device_info(self.physical)

    def native_readings(self):
        """Find equivalent operations already exposed by Maestro MCZ."""
        stove = self.physical
        if stove is None:
            return
        features = stove.features
        for feature in (
            *features.readings, *features.binary_readings, *features.switches,
            *features.choices, *features.numbers,
        ):
            key = READINGS.get(feature.presentation_key)
            if key is not None and feature.operation.supported:
                yield key, feature.operation

    def ble_readings(self):
        """Use only the prepared readings normally published by Maestro MCZ."""
        stove = self.physical
        if stove is None or stove.ble is None or not stove.ble.connected or self.cloud_connected:
            return {}
        readings = {}
        for key, operation in self.native_readings():
            if not operation.available:
                continue
            value = operation.value
            if key == "set_pot_man":
                # The shared select uses text options. Plus has always exposed a number.
                if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
                    continue
                value = int(value)
            elif key == "toni_buzz":
                value = TONE_CODES.get(value)
            if value is not None:
                readings[key] = value
        for feature in stove.features.climates:
            climate = feature.operation
            target = climate.capabilities.target_definition
            if target is not None and climate.available and (key := ROOM_TARGETS.get(target.key)):
                if (value := climate.state.target_temperature) is not None:
                    readings[key] = value
        return readings

    def require_cloud(self):
        if (cloud := self.live_cloud) is None:
            raise HomeAssistantError("This control requires an active Maestro Cloud connection")
        return cloud

    async def refresh(self):
        await self.require_cloud().refresh()

    async def activateProgram(self, sensor_id, configuration_id, value, *, validate=None):
        from custom_components.maestro_mcz.maestro.cloud.requests.activate_program import ProgramCommand

        def commands():
            if validate is not None:
                validate()
            return [ProgramCommand(sensor_id, value)]

        await self.require_cloud().activateProgramMultipleCommands(configuration_id, commands)

    async def activateProgramMultipleCommands(self, configuration_id, commands, callback_on_success):
        await self.require_cloud().activateProgramMultipleCommands(
            configuration_id, commands, callback_on_success
        )

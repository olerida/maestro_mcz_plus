"""Start or cancel the stove's timed feed screw preload."""

import asyncio
from time import monotonic

from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity import EntityCategory

from .auger import (
    can_start_preload,
    fresh_snapshot_timestamp,
    get_preload_command,
    is_loading,
    preload_confirmed,
    preload_duration,
)
from .const import CONF_AUGER_PRELOAD, DOMAIN
from .entity import MaestroStoveEntity

PARALLEL_UPDATES = 0  # Serialize writes per stove so stop can run during readback.


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the two controls for each stove explicitly enabled by the user."""
    selected = entry.options.get(CONF_AUGER_PRELOAD, [])
    for coordinator, stove, _ in entry.runtime_data.sources:
        if stove.UniqueCode not in selected or (command := get_preload_command(stove)) is None:
            continue
        control = AugerPreload(stove, command)
        control.buttons = [AugerButton(coordinator, control, start) for start in (True, False)]
        async_add_entities(control.buttons)


class AugerPreload:
    """Share one command lock and pending cycle between the two controls."""

    def __init__(self, stove, command):
        self.stove = stove
        self.command = command
        self.lock = asyncio.Lock()
        self.active_until = 0
        self.command_sequence = 0
        self.buttons = []

    def can_press(self, start):
        if getattr(self.stove, "is_connected", None) is not True:
            return False
        cycle_possible = self.active_until > monotonic() or is_loading(self.stove)
        if start:
            return not cycle_possible and not self.lock.locked() and can_start_preload(self.stove)
        return cycle_possible

    def _update_buttons(self):
        for button in self.buttons:
            if button.hass is not None:
                button.async_write_ha_state()

    async def press(self, start):
        if start and self.lock.locked():
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="auger_start_blocked"
            )
        async with self.lock:
            if start:
                try:
                    # The account coordinator can succeed when a different stove responds.
                    async with asyncio.timeout(10):
                        await self.stove.refresh()
                except Exception as err:
                    raise HomeAssistantError(
                        translation_domain=DOMAIN, translation_key="auger_refresh_failed"
                    ) from err
                if (
                    getattr(self.stove, "is_connected", None) is not True
                    or self.active_until > monotonic()
                    or not can_start_preload(self.stove)
                ):
                    self._update_buttons()
                    raise ServiceValidationError(
                        translation_domain=DOMAIN, translation_key="auger_start_blocked"
                    )
            elif not self.can_press(False):
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="auger_stop_unavailable"
                )

            self.command_sequence += 1
            sequence = self.command_sequence
            stamp = fresh_snapshot_timestamp(self.stove) or 0
            duration = preload_duration(self.stove) if start else None
            if duration is not None:
                # Keep Stop available even if a timeout leaves the outcome unclear.
                self.active_until = float("inf")
                self._update_buttons()
            try:
                await self.stove.activateProgram(self.command.sensor_id, self.command.config_id, start)
            except Exception as err:
                # The request may have reached the appliance despite a transport error.
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="auger_unconfirmed"
                ) from err
            finally:
                if duration is not None:
                    self.active_until = monotonic() + duration
                    self._update_buttons()

        try:
            async with asyncio.timeout(10):
                for _ in range(3):
                    await asyncio.sleep(1)
                    if sequence != self.command_sequence:
                        return
                    await self.stove.refresh()
                    if sequence != self.command_sequence:
                        return
                    if preload_confirmed(self.stove, start, stamp):
                        if not start:
                            self.active_until = 0
                        return
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="auger_unconfirmed"
            ) from err
        finally:
            self._update_buttons()

        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="auger_unconfirmed")


class AugerButton(MaestroStoveEntity, ButtonEntity):
    """A momentary control for the timed feed screw cycle."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:screw-lag"

    def __init__(self, coordinator, control, start):
        super().__init__(coordinator, control.stove)
        self.control = control
        self.start = start
        self._attr_translation_key = "auger_start" if start else "auger_stop"
        self._attr_unique_id = f"{control.stove.UniqueCode}-{self._attr_translation_key}"

    @property
    def available(self):
        return (not self.start or super().available) and self.control.can_press(self.start)

    async def async_press(self):
        await self.control.press(self.start)

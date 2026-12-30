"""Recipe adjustment numbers."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.exceptions import HomeAssistantError
from .recipe_entity import RecipeEntity, setup_recipe_entities
from .recipes import read_value


async def async_setup_entry(hass, entry, async_add_entities):
    setup_recipe_entities(entry, async_add_entities, RecipeNumber, ("pellet", "active_value"))


class RecipeNumber(RecipeEntity, NumberEntity):
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator, stove, lock, commands, key):
        super().__init__(coordinator, stove, lock, commands, key)
        self._attr_native_min_value = commands[key].minimum
        self._attr_native_max_value = commands[key].maximum
        self._attr_icon = "mdi:grain" if key == "pellet" else "mdi:tune-variant"

    @property
    def native_value(self):
        return read_value(self._stove, self.key)

    async def async_set_native_value(self, value):
        if (
            type(value) not in (int, float)
            or not self._attr_native_min_value <= value <= self._attr_native_max_value
            or value != int(value)
        ):
            raise HomeAssistantError("Invalid recipe value")
        await self.send(int(value))

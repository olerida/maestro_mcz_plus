"""Recipe switches."""
from homeassistant.components.switch import SwitchEntity
from .recipe_entity import RecipeEntity, setup_recipe_entities
from .recipes import read_value


async def async_setup_entry(hass, entry, async_add_entities):
    setup_recipe_entities(entry, async_add_entities, RecipeSwitch, ("adaptive", "active_enabled"))


class RecipeSwitch(RecipeEntity, SwitchEntity):
    _attr_icon = "mdi:toggle-switch"

    @property
    def is_on(self):
        return read_value(self._stove, self.key)

    async def async_turn_on(self, **kwargs):
        await self.send(True)

    async def async_turn_off(self, **kwargs):
        await self.send(False)

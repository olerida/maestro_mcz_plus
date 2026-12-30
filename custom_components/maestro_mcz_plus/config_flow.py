"""Select an existing Maestro MCZ account."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from . import get_sources, source_version_supported, sources_ready
from .auger import get_preload_command
from .const import CONF_ADVANCED, CONF_AUGER_PRELOAD, CONF_SOURCE_ENTRY_ID, DOMAIN, SOURCE_DOMAIN


class MaestroPlusConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Allow switching mode after setup."""
        return MaestroPlusOptionsFlow()

    @callback
    def _async_current_ids(self):
        return {entry.data.get(CONF_SOURCE_ENTRY_ID) for entry in self._async_current_entries()}

    async def async_step_user(self, user_input=None):
        errors = {}
        configured = self._async_current_ids()
        entries = {
            entry.entry_id: entry.title
            for entry in self.hass.config_entries.async_entries(SOURCE_DOMAIN)
            if entry.entry_id not in configured
        }
        if not entries:
            return self.async_abort(reason="no_source")
        if not await source_version_supported(self.hass):
            return self.async_abort(reason="unsupported_source_version")
        if user_input is not None and user_input.get(CONF_SOURCE_ENTRY_ID) in entries:
            source = user_input[CONF_SOURCE_ENTRY_ID]
            if not sources_ready(get_sources(self.hass, source)):
                errors["base"] = "source_unavailable"
            else:
                await self.async_set_unique_id(source)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=entries[source],
                    data={CONF_SOURCE_ENTRY_ID: source, CONF_ADVANCED: user_input.get(CONF_ADVANCED, False)},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_SOURCE_ENTRY_ID): vol.In(entries),
                vol.Optional(CONF_ADVANCED, default=False): bool,
            }),
            errors=errors,
        )


class MaestroPlusOptionsFlow(config_entries.OptionsFlowWithReload):
    """Change control availability without changing the source account."""

    async def async_step_init(self, user_input=None):
        sources = get_sources(self.hass, self.config_entry.data[CONF_SOURCE_ENTRY_ID])
        stoves = {
            stove.UniqueCode: stove.Name
            for _, stove in sources
            if get_preload_command(stove) is not None
        }
        selected = self.config_entry.options.get(CONF_AUGER_PRELOAD, [])
        if user_input is not None:
            options = {CONF_ADVANCED: user_input[CONF_ADVANCED]}
            if CONF_AUGER_PRELOAD in user_input:
                installed = {stove.UniqueCode for _, stove in sources}
                hidden = [key for key in selected if key in installed and key not in stoves]
                options[CONF_AUGER_PRELOAD] = hidden + [
                    key for key in user_input[CONF_AUGER_PRELOAD] if key in stoves
                ]
            elif CONF_AUGER_PRELOAD in self.config_entry.options:
                options[CONF_AUGER_PRELOAD] = self.config_entry.options[CONF_AUGER_PRELOAD]
            return self.async_create_entry(title="", data=options)
        enabled = self.config_entry.options.get(
            CONF_ADVANCED, self.config_entry.data.get(CONF_ADVANCED, False)
        )
        schema = {vol.Required(CONF_ADVANCED, default=enabled): bool}
        if stoves:
            schema[vol.Optional(CONF_AUGER_PRELOAD, default=[key for key in selected if key in stoves])] = (
                cv.multi_select(stoves)
            )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(schema),
        )

"""Telemetry and optional recipe controls for a configured Maestro MCZ account."""
import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
import re

from homeassistant import loader
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady

from .const import CONF_ADVANCED, CONF_AUGER_PRELOAD, CONF_SOURCE_ENTRY_ID, SOURCE_DOMAIN
from .source import TransportStove

READ_PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]
CONTROL_PLATFORMS = [Platform.NUMBER, Platform.SWITCH]


@dataclass
class RuntimeData:
    """Sources and the platforms actually loaded for this entry."""
    sources: list
    platforms: list


def get_sources(hass, entry_id):
    """Locate stoves by capability across known source layouts."""
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != SOURCE_DOMAIN:
        return []
    source = getattr(entry, "runtime_data", None)
    source = getattr(source, "coordinator", source)
    if source is None:
        source = hass.data.get(SOURCE_DOMAIN, {}).get(entry_id)
    if isinstance(source, Mapping):
        coordinators = source.values()
    elif isinstance(source, (list, tuple)):
        coordinators = source
    else:
        stoves = getattr(source, "stoves", None)
        if isinstance(stoves, Mapping):
            if callable(getattr(source, "cloud_stove", None)):
                return [(source, TransportStove(source, code)) for code in stoves]
            return [(source, stove) for stove in stoves.values() if stove is not None]
        coordinators = (source,)
    result = []
    for coordinator in coordinators:
        stove = getattr(coordinator, "stove", None) or getattr(coordinator, "maestroapi", None)
        if stove is not None:
            result.append((coordinator, stove))
    return result


def sources_ready(sources):
    return any(getattr(coordinator, "last_update_success", True) for coordinator, _ in sources)


async def source_version_supported(hass):
    """Home Assistant's manifest dependencies carry domains without version ranges."""
    try:
        integration = await loader.async_get_integration(hass, SOURCE_DOMAIN)
    except loader.IntegrationNotFound:
        return False
    version = integration.manifest.get("version")
    return isinstance(version, str) and re.fullmatch(r"(?:1\.9|2\.0)\.\d+", version) is not None


async def async_setup_entry(hass, entry):
    if not await source_version_supported(hass):
        raise ConfigEntryError(
            translation_domain=entry.domain, translation_key="unsupported_source_version"
        )
    sources = get_sources(hass, entry.data[CONF_SOURCE_ENTRY_ID])
    if not sources_ready(sources):
        raise ConfigEntryNotReady("Maestro MCZ source unavailable or unsupported")
    enabled = entry.options.get(CONF_ADVANCED, entry.data.get(CONF_ADVANCED, False))
    platforms = READ_PLATFORMS + CONTROL_PLATFORMS if enabled else READ_PLATFORMS
    if entry.options.get(CONF_AUGER_PRELOAD):
        platforms = [*platforms, Platform.BUTTON]
    entry.runtime_data = RuntimeData(
        [(coordinator, stove, asyncio.Lock()) for coordinator, stove in sources],
        platforms,
    )
    await hass.config_entries.async_forward_entry_setups(entry, platforms)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, entry.runtime_data.platforms)

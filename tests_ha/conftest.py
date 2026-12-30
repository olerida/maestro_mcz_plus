"""Home Assistant test fixtures."""
from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant.common import MockModule, mock_integration


@pytest.fixture(autouse=True)
def integration_in_hass_config(hass, enable_custom_integrations):
    """Keep the upstream integration offline in platform and flow tests."""
    mock_integration(hass, MockModule(
        "maestro_mcz",
        async_setup=AsyncMock(return_value=True),
        partial_manifest={"version": "2.0.0"},
    ))

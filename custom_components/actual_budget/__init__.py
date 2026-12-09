"""The Actual Budget integration."""

from collections.abc import Mapping
from typing import Any

from aioactualbudget import ActualBudgetClient
from homeassistant.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .coordinator import ActualBudgetConfigEntry, ActualBudgetCoordinator
from .entity import budget_device_info

PLATFORMS = [Platform.SENSOR]


def create_client(hass: HomeAssistant, data: Mapping[str, Any]) -> ActualBudgetClient:
    """Create an Actual Budget client from config entry data."""
    return ActualBudgetClient(
        data[CONF_URL],
        data[CONF_API_KEY],
        session=async_get_clientsession(hass, verify_ssl=data[CONF_VERIFY_SSL]),
    )


async def async_setup_entry(
    hass: HomeAssistant, entry: ActualBudgetConfigEntry
) -> bool:
    """Set up Actual Budget from a config entry."""
    coordinator = ActualBudgetCoordinator(hass, entry, create_client(hass, entry.data))
    entry.async_on_unload(coordinator.close)
    await coordinator.async_config_entry_first_refresh()
    # The child devices of the accounts and categories need the budget device.
    coordinator.device_id = (
        dr.async_get(hass)
        .async_get_or_create_from_info(
            config_entry_id=entry.entry_id,
            device_info=budget_device_info(coordinator),
        )
        .id
    )
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: ActualBudgetConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

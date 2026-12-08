"""Diagnostics support for the Actual Budget integration."""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant

from .const import CONF_ENCRYPTION_PASSWORD
from .coordinator import ActualBudgetConfigEntry

TO_REDACT = {CONF_API_KEY, CONF_ENCRYPTION_PASSWORD, CONF_URL}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ActualBudgetConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry.

    Budgets hold personal data, so this leaves out names and amounts.
    """
    coordinator = entry.runtime_data
    data = coordinator.data
    return {
        "entry_data": async_redact_data(entry.data, TO_REDACT),
        "version": coordinator.version,
        "budget_type": data.budget_type,
        "currency": data.currency,
        "accounts": [
            {"off_budget": account.off_budget, "closed": account.closed}
            for account in data.accounts.values()
        ],
        "categories": [
            {"is_income": category.is_income, "hidden": category.hidden}
            for category in data.categories.values()
        ],
    }

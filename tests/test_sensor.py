"""Tests for the Actual Budget sensor platform."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from aioactualbudget import Account, ActualBudgetConnectionError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.actual_budget.const import DOMAIN

from . import setup_integration
from .conftest import make_month

CHECKING = "sensor.my_budget_checking_balance"
GROCERIES_BALANCE = "sensor.my_budget_groceries_balance"


async def _poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(minutes=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("entity_registry_enabled_by_default", "mock_actual_client")
async def test_entities(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the sensors of the budget."""
    await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


@pytest.mark.usefixtures("mock_actual_client")
async def test_hidden_category(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test the sensors that are disabled by default."""
    await setup_integration(hass, mock_config_entry)
    for entity_id in (
        "sensor.my_budget_gifts_balance",
        "sensor.my_budget_groceries_budgeted",
        "sensor.my_budget_groceries_spent",
    ):
        entry = entity_registry.async_get(entity_id)
        assert entry is not None
        assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert hass.states.get(GROCERIES_BALANCE) is not None


async def test_currency_of_home_assistant(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_actual_client: AsyncMock,
    mock_budget: MagicMock,
) -> None:
    """Test a budget without a currency."""
    hass.config.currency = "USD"
    mock_budget.get_month.return_value = make_month(currency=None)
    await setup_integration(hass, mock_config_entry)
    state = hass.states.get(CHECKING)
    assert state is not None
    assert state.attributes["unit_of_measurement"] == "USD"


async def test_unavailable(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_actual_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that the sensors are unavailable when the sync fails."""
    await setup_integration(hass, mock_config_entry)
    mock_actual_client.sync_budget.side_effect = ActualBudgetConnectionError
    await _poll(hass, freezer)
    assert hass.states.get(CHECKING).state == STATE_UNAVAILABLE

    mock_actual_client.sync_budget.side_effect = None
    await _poll(hass, freezer)
    assert hass.states.get(CHECKING).state == "9750.00"


@pytest.mark.usefixtures("mock_actual_client")
async def test_new_and_removed_items(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_budget: MagicMock,
    entity_registry: er.EntityRegistry,
    device_registry: dr.DeviceRegistry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that new accounts get devices, and gone items lose them."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get("sensor.my_budget_savings_balance") is None

    month = make_month()
    accounts = {
        **month.accounts,
        "checking": replace(month.accounts["checking"], closed=True),
        "cash": Account(
            id="cash",
            name="Cash",
            off_budget=False,
            closed=False,
            balance=Decimal("50.00"),
        ),
    }
    categories = {
        key: value for key, value in month.categories.items() if key != "food"
    }
    mock_budget.get_month.return_value = replace(
        month, accounts=accounts, categories=categories
    )
    await _poll(hass, freezer)

    assert hass.states.get("sensor.my_budget_cash_balance").state == "50.00"
    assert entity_registry.async_get(CHECKING) is None
    assert hass.states.get(CHECKING) is None
    assert entity_registry.async_get(GROCERIES_BALANCE) is None
    assert entity_registry.async_get("sensor.my_budget_groceries_spent") is None
    for key in ("account_checking", "category_food"):
        assert (
            device_registry.async_get_child_device_by_identifier(
                (DOMAIN, key), mock_config_entry.entry_id
            )
            is None
        )
    assert hass.states.get("sensor.my_budget_total_balance").state == "-198750.00"


@pytest.mark.usefixtures("mock_actual_client")
async def test_renamed_category(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_budget: MagicMock,
    device_registry: dr.DeviceRegistry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that a renamed category renames its device."""
    await setup_integration(hass, mock_config_entry)
    month = make_month()
    categories = {
        **month.categories,
        "food": replace(month.categories["food"], name="Food"),
    }
    mock_budget.get_month.return_value = replace(month, categories=categories)
    await _poll(hass, freezer)

    device = device_registry.async_get_child_device_by_identifier(
        (DOMAIN, "category_food"), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.name == "Food"
    state = hass.states.get(GROCERIES_BALANCE)
    assert state is not None
    assert state.attributes["friendly_name"] == "Food Balance"

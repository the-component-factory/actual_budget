"""Tests for the Actual Budget integration setup."""

from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock

from aioactualbudget import (
    ActualBudgetAuthenticationError,
    ActualBudgetConnectionError,
    ActualBudgetEncryptionError,
    ActualBudgetNotFoundError,
    ActualBudgetResetError,
)
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from syrupy.assertion import SnapshotAssertion

from custom_components.actual_budget.const import CONF_ENCRYPTION_PASSWORD, DOMAIN

from . import setup_integration
from .conftest import FILE_ID


async def test_setup_and_unload(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_actual_client: AsyncMock,
    mock_budget: MagicMock,
) -> None:
    """Test setting up and unloading the integration."""
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    mock_actual_client.download_budget.assert_called_once_with(FILE_ID, None)

    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED
    mock_budget.close.assert_called_once()


async def test_encryption_password(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_actual_client: AsyncMock,
) -> None:
    """Test that the encryption password decrypts the budget."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry,
        data={**mock_config_entry.data, CONF_ENCRYPTION_PASSWORD: "password"},
    )
    await setup_integration(hass, mock_config_entry)
    mock_actual_client.download_budget.assert_called_once_with(FILE_ID, "password")


@pytest.mark.freeze_time("2026-12-31T23:30:00+00:00")
@pytest.mark.usefixtures("mock_actual_client")
async def test_current_month(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_budget: MagicMock
) -> None:
    """Test that the month is the month in the time zone of Home Assistant."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    await setup_integration(hass, mock_config_entry)
    mock_budget.get_month.assert_called_with(date(2027, 1, 1))


@pytest.mark.usefixtures("mock_actual_client")
async def test_device(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the service device of the budget."""
    await setup_integration(hass, mock_config_entry)
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, FILE_ID), mock_config_entry.entry_id
    )
    assert device == snapshot


@pytest.mark.parametrize(
    ("method", "exception", "state"),
    [
        ("get_info", ActualBudgetConnectionError, ConfigEntryState.SETUP_RETRY),
        ("download_budget", ActualBudgetConnectionError, ConfigEntryState.SETUP_RETRY),
        ("download_budget", ActualBudgetNotFoundError, ConfigEntryState.SETUP_RETRY),
        (
            "download_budget",
            ActualBudgetAuthenticationError,
            ConfigEntryState.SETUP_ERROR,
        ),
        ("download_budget", ActualBudgetEncryptionError, ConfigEntryState.SETUP_ERROR),
        ("sync_budget", ActualBudgetConnectionError, ConfigEntryState.SETUP_RETRY),
    ],
)
async def test_setup_errors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_actual_client: AsyncMock,
    mock_budget: MagicMock,
    method: str,
    exception: Exception,
    state: ConfigEntryState,
) -> None:
    """Test errors at setup."""
    getattr(mock_actual_client, method).side_effect = exception
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is state
    if state is ConfigEntryState.SETUP_ERROR:
        flows = hass.config_entries.flow.async_progress()
        assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
    if method == "sync_budget":
        mock_budget.close.assert_called_once()


async def test_reset(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_actual_client: AsyncMock,
    mock_budget: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that a reset budget is downloaded again."""
    await setup_integration(hass, mock_config_entry)
    assert mock_actual_client.download_budget.call_count == 1

    mock_actual_client.sync_budget.side_effect = ActualBudgetResetError
    freezer.tick(timedelta(minutes=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_actual_client.download_budget.call_count == 2
    mock_budget.close.assert_called_once()
    assert mock_config_entry.state is ConfigEntryState.LOADED


async def test_download_after_failed_reset(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_actual_client: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that a failed download after a reset is tried again."""
    await setup_integration(hass, mock_config_entry)
    mock_actual_client.sync_budget.side_effect = ActualBudgetResetError
    mock_actual_client.download_budget.side_effect = ActualBudgetConnectionError
    freezer.tick(timedelta(minutes=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_actual_client.download_budget.call_count == 2

    mock_actual_client.download_budget.side_effect = None
    freezer.tick(timedelta(minutes=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_actual_client.download_budget.call_count == 3
    # The new budget does not sync before its first poll.
    assert mock_actual_client.sync_budget.call_count == 2

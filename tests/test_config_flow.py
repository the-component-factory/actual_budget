"""Tests for the Actual Budget config flow."""

from unittest.mock import AsyncMock

from aioactualbudget import (
    ActualBudgetAuthenticationError,
    ActualBudgetConnectionError,
    ActualBudgetEncryptionError,
    ActualBudgetError,
    ServerInfo,
)
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.actual_budget.const import (
    CONF_ADVANCED_SETTINGS,
    CONF_ENCRYPTION_PASSWORD,
    CONF_FILE_ID,
    DOMAIN,
)

from .conftest import API_KEY, ENCRYPTED_FILE, FILE, FILE_ID, OTHER_FILE, URL

USER_INPUT = {
    CONF_URL: URL,
    CONF_API_KEY: API_KEY,
    CONF_ADVANCED_SETTINGS: {CONF_VERIFY_SSL: False},
}
ENTRY_DATA = {
    CONF_URL: URL,
    CONF_API_KEY: API_KEY,
    CONF_VERIFY_SSL: False,
    CONF_FILE_ID: FILE_ID,
}


async def _start(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}
    return result["flow_id"]


@pytest.mark.usefixtures("mock_setup_entry", "mock_actual_client")
async def test_full_flow(hass: HomeAssistant) -> None:
    """Test the flow for an API key of one budget."""
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "My Budget"
    assert result["data"] == ENTRY_DATA
    assert result["result"].unique_id == FILE_ID


@pytest.mark.usefixtures("mock_setup_entry")
async def test_select_budget(
    hass: HomeAssistant, mock_actual_client: AsyncMock
) -> None:
    """Test selecting one of the budgets of the API key."""
    mock_actual_client.get_budget_files.return_value = [OTHER_FILE, FILE]
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {**USER_INPUT, CONF_ADVANCED_SETTINGS: {}}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "budget"

    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_FILE_ID: FILE_ID}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {**ENTRY_DATA, CONF_VERIFY_SSL: True}


@pytest.mark.usefixtures("mock_setup_entry")
async def test_encrypted_budget(
    hass: HomeAssistant, mock_actual_client: AsyncMock
) -> None:
    """Test adding an encrypted budget."""
    mock_actual_client.get_budget_files.return_value = [ENCRYPTED_FILE]
    mock_actual_client.get_encryption_key.side_effect = ActualBudgetEncryptionError
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "encryption"

    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_ENCRYPTION_PASSWORD: "wrong"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_encryption_password"}

    mock_actual_client.get_encryption_key.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_ENCRYPTION_PASSWORD: "password"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {**ENTRY_DATA, CONF_ENCRYPTION_PASSWORD: "password"}
    mock_actual_client.get_encryption_key.assert_called_with(ENCRYPTED_FILE, "password")


@pytest.mark.parametrize(
    ("exception", "error"),
    [
        (ActualBudgetEncryptionError, "invalid_encryption_password"),
        (ActualBudgetAuthenticationError, "invalid_auth"),
        (ActualBudgetConnectionError, "cannot_connect"),
        (ActualBudgetError, "unknown"),
    ],
)
@pytest.mark.usefixtures("mock_setup_entry")
async def test_encryption_errors(
    hass: HomeAssistant,
    mock_actual_client: AsyncMock,
    exception: Exception,
    error: str,
) -> None:
    """Test errors while checking the encryption password."""
    mock_actual_client.get_budget_files.return_value = [ENCRYPTED_FILE]
    mock_actual_client.get_encryption_key.side_effect = exception
    flow_id = await _start(hass)
    await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_ENCRYPTION_PASSWORD: "password"}
    )
    assert result["errors"] == {"base": error}


@pytest.mark.parametrize(
    ("exception", "error"),
    [
        (ActualBudgetAuthenticationError, "invalid_auth"),
        (ActualBudgetConnectionError, "cannot_connect"),
        (ActualBudgetError, "unknown"),
    ],
)
@pytest.mark.usefixtures("mock_setup_entry")
async def test_errors(
    hass: HomeAssistant,
    mock_actual_client: AsyncMock,
    exception: Exception,
    error: str,
) -> None:
    """Test that the flow recovers from an error."""
    mock_actual_client.get_budget_files.side_effect = exception
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_actual_client.get_budget_files.side_effect = None
    result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_setup_entry")
async def test_no_budgets(hass: HomeAssistant, mock_actual_client: AsyncMock) -> None:
    """Test an API key without budgets."""
    mock_actual_client.get_budget_files.return_value = []
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["errors"] == {"base": "no_budgets"}


@pytest.mark.parametrize(
    ("version", "result_type"),
    [
        ("26.11.0", FlowResultType.FORM),
        ("26.12.0", FlowResultType.CREATE_ENTRY),
        ("27.1.0", FlowResultType.CREATE_ENTRY),
        ("development", FlowResultType.CREATE_ENTRY),
    ],
)
@pytest.mark.usefixtures("mock_setup_entry")
async def test_versions(
    hass: HomeAssistant,
    mock_actual_client: AsyncMock,
    version: str,
    result_type: FlowResultType,
) -> None:
    """Test that the flow refuses servers without API keys."""
    mock_actual_client.get_info.return_value = ServerInfo(
        name="server", version=version
    )
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is result_type
    if result_type is FlowResultType.FORM:
        assert result["errors"] == {"base": "unsupported_version"}


@pytest.mark.usefixtures("mock_actual_client")
async def test_already_configured(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test adding a budget twice."""
    mock_config_entry.add_to_hass(hass)
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.usefixtures("mock_setup_entry", "mock_actual_client")
async def test_reauth(hass: HomeAssistant, mock_config_entry: MockConfigEntry) -> None:
    """Test entering a new API key."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "actual_new"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_API_KEY] == "actual_new"
    assert CONF_ENCRYPTION_PASSWORD not in mock_config_entry.data


@pytest.mark.usefixtures("mock_setup_entry")
async def test_reauth_encrypted(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_actual_client: AsyncMock,
) -> None:
    """Test entering a new encryption password."""
    mock_actual_client.get_budget_files.return_value = [ENCRYPTED_FILE]
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)

    # An encrypted budget needs the encryption password.
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    assert result["errors"] == {"base": "invalid_encryption_password"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_API_KEY: API_KEY, CONF_ENCRYPTION_PASSWORD: "new password"},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_ENCRYPTION_PASSWORD] == "new password"


@pytest.mark.parametrize(
    ("files", "side_effect", "error"),
    [
        ([OTHER_FILE], None, "budget_not_found"),
        ([FILE], ActualBudgetAuthenticationError, "invalid_auth"),
    ],
)
@pytest.mark.usefixtures("mock_setup_entry")
async def test_reauth_errors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_actual_client: AsyncMock,
    files: list[object],
    side_effect: type[Exception] | None,
    error: str,
) -> None:
    """Test an API key that does not work for the budget."""
    mock_actual_client.get_budget_files.return_value = files
    mock_actual_client.get_budget_files.side_effect = side_effect
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "actual_other"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


@pytest.mark.usefixtures("mock_setup_entry", "mock_actual_client")
async def test_reconfigure(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test changing the URL."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_URL: "https://actual.example.com",
            CONF_ADVANCED_SETTINGS: {CONF_VERIFY_SSL: False},
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_URL] == "https://actual.example.com"
    assert mock_config_entry.data[CONF_VERIFY_SSL] is False


@pytest.mark.usefixtures("mock_setup_entry")
async def test_reconfigure_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_actual_client: AsyncMock,
) -> None:
    """Test a URL of a server without the budget."""
    mock_actual_client.get_budget_files.return_value = [OTHER_FILE]
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_URL: "https://other.example.com", CONF_ADVANCED_SETTINGS: {}},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "budget_not_found"}

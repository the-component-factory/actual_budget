"""Fixtures for the Actual Budget integration tests."""

from collections.abc import Generator
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from aioactualbudget import (
    Account,
    Budget,
    BudgetFile,
    BudgetMonth,
    BudgetType,
    Category,
    ServerInfo,
)
from homeassistant.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.actual_budget.const import CONF_FILE_ID, DOMAIN

URL = "http://192.168.1.2:5006"
API_KEY = "actual_abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG"
FILE_ID = "1c46b3cb-6a1b-4a39-8e24-1ec6b1d9e0a3"
FILE = BudgetFile(file_id=FILE_ID, name="My Budget", group_id="group-1")
ENCRYPTED_FILE = BudgetFile(
    file_id=FILE_ID, name="My Budget", group_id="group-1", encrypt_key_id="key-1"
)
OTHER_FILE = BudgetFile(file_id="other-file", name="Other budget", group_id="group-2")


def make_month(
    *, currency: str | None = "EUR", budget_type: BudgetType = BudgetType.ENVELOPE
) -> BudgetMonth:
    """Return the budget in the current month."""
    return BudgetMonth(
        budget_type=budget_type,
        currency=currency,
        accounts={
            "checking": Account(
                id="checking",
                name="Checking",
                off_budget=False,
                closed=False,
                balance=Decimal("9750.00"),
            ),
            "mortgage": Account(
                id="mortgage",
                name="Mortgage",
                off_budget=True,
                closed=False,
                balance=Decimal("-198800.00"),
            ),
            "savings": Account(
                id="savings",
                name="Savings",
                off_budget=False,
                closed=True,
                balance=Decimal("100.00"),
            ),
        },
        categories={
            "food": Category(
                id="food",
                name="Groceries",
                group_id="usual",
                group_name="Usual Expenses",
                is_income=False,
                hidden=False,
                budgeted=Decimal("250.00"),
                spent=Decimal("-160.00"),
                balance=Decimal("90.00"),
            ),
            "gifts": Category(
                id="gifts",
                name="Gifts",
                group_id="usual",
                group_name="Usual Expenses",
                is_income=False,
                hidden=True,
                budgeted=Decimal("0.00"),
                spent=Decimal("0.00"),
                balance=Decimal("40.00"),
            ),
            "income": Category(
                id="income",
                name="Income",
                group_id="income_group",
                group_name="Income",
                is_income=True,
                hidden=False,
                budgeted=None,
                spent=Decimal("3100.00"),
                balance=None,
            ),
        },
    )


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Override async_setup_entry."""
    with patch(
        "custom_components.actual_budget.async_setup_entry", return_value=True
    ) as mock_setup:
        yield mock_setup


@pytest.fixture
def mock_budget() -> MagicMock:
    """Return a downloaded budget."""
    budget = MagicMock(spec=Budget)
    budget.file = FILE
    budget.get_month = AsyncMock(return_value=make_month())
    return budget


@pytest.fixture
def mock_actual_client(mock_budget: MagicMock) -> Generator[AsyncMock]:
    """Mock the Actual Budget client."""
    with patch(
        "custom_components.actual_budget.ActualBudgetClient", autospec=True
    ) as mock_client:
        client = mock_client.return_value
        client.get_info.return_value = ServerInfo(
            name="@actual-app/sync-server", version="26.12.0"
        )
        client.get_budget_files.return_value = [FILE]
        client.get_encryption_key.return_value = b"0" * 32
        client.download_budget.return_value = mock_budget
        yield client


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return an Actual Budget config entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="My Budget",
        unique_id=FILE_ID,
        entry_id="01JACTUALBUDGET00000000000",
        data={
            CONF_URL: URL,
            CONF_API_KEY: API_KEY,
            CONF_VERIFY_SSL: True,
            CONF_FILE_ID: FILE_ID,
        },
    )

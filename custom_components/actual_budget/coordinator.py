"""Data update coordinator for the Actual Budget integration."""

from datetime import timedelta

from aioactualbudget import (
    ActualBudgetAuthenticationError,
    ActualBudgetClient,
    ActualBudgetEncryptionError,
    ActualBudgetError,
    ActualBudgetNotFoundError,
    ActualBudgetResetError,
    Budget,
    BudgetMonth,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CONF_ENCRYPTION_PASSWORD, CONF_FILE_ID, DOMAIN, LOGGER

type ActualBudgetConfigEntry = ConfigEntry[ActualBudgetCoordinator]


class ActualBudgetCoordinator(DataUpdateCoordinator[BudgetMonth]):
    """Keep a budget in sync with the Actual server.

    The data is the budget in the current month.
    """

    config_entry: ActualBudgetConfigEntry
    budget: Budget | None = None
    version: str
    # The ID of the budget device. The accounts and categories are its children.
    device_id: str

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ActualBudgetConfigEntry,
        client: ActualBudgetClient,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=5),
        )
        self.client = client

    async def _async_setup(self) -> None:
        try:
            self.version = (await self.client.get_info()).version
            self.budget = await self._async_download()
        except ActualBudgetError as err:
            raise self._error(err) from err

    async def _async_update_data(self) -> BudgetMonth:
        try:
            if self.budget is not None:
                try:
                    await self.client.sync_budget(self.budget)
                except ActualBudgetResetError:
                    # A reset on the server replaces the budget file. The
                    # local copy no longer matches it.
                    LOGGER.debug("The budget was reset on the server")
                    self.close()
            # The budget is None after a reset, or when a download failed.
            if self.budget is None:
                self.budget = await self._async_download()
            return await self.budget.get_month(dt_util.now().date())
        except ActualBudgetError as err:
            raise self._error(err) from err

    async def _async_download(self) -> Budget:
        data = self.config_entry.data
        return await self.client.download_budget(
            data[CONF_FILE_ID], data.get(CONF_ENCRYPTION_PASSWORD)
        )

    @staticmethod
    def _error(err: ActualBudgetError) -> Exception:
        if isinstance(err, ActualBudgetAuthenticationError):
            return ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            )
        if isinstance(err, ActualBudgetEncryptionError):
            return ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="invalid_encryption_password",
            )
        if isinstance(err, ActualBudgetNotFoundError):
            return UpdateFailed(
                translation_domain=DOMAIN, translation_key="budget_not_found"
            )
        return UpdateFailed(translation_domain=DOMAIN, translation_key="update_failed")

    def close(self) -> None:
        """Close the budget."""
        if self.budget is not None:
            self.budget.close()
            self.budget = None

"""Config flow for the Actual Budget integration."""

from collections.abc import Mapping
from typing import Any

from aioactualbudget import (
    ActualBudgetAuthenticationError,
    ActualBudgetConnectionError,
    ActualBudgetEncryptionError,
    ActualBudgetError,
    BudgetFile,
)
from awesomeversion import AwesomeVersion, AwesomeVersionException
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import probatio

from . import create_client
from .const import (
    CONF_ADVANCED_SETTINGS,
    CONF_ENCRYPTION_PASSWORD,
    CONF_FILE_ID,
    DOMAIN,
    LOGGER,
    MIN_VERSION,
)

ADVANCED_SETTINGS_SECTION = section(
    probatio.Schema({probatio.Required(CONF_VERIFY_SSL, default=True): bool}),
    {"collapsed": True},
)

URL_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.URL))
PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

STEP_USER_DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_URL): URL_SELECTOR,
        probatio.Required(CONF_API_KEY): PASSWORD_SELECTOR,
        probatio.Required(CONF_ADVANCED_SETTINGS): ADVANCED_SETTINGS_SECTION,
    }
)

STEP_ENCRYPTION_DATA_SCHEMA = probatio.Schema(
    {probatio.Required(CONF_ENCRYPTION_PASSWORD): PASSWORD_SELECTOR}
)

STEP_RECONFIGURE_DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_URL): URL_SELECTOR,
        probatio.Required(CONF_ADVANCED_SETTINGS): ADVANCED_SETTINGS_SECTION,
    }
)


class ActualBudgetConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Actual Budget."""

    def __init__(self) -> None:
        """Initialize the flow."""
        self._data: dict[str, Any] = {}
        self._files: list[BudgetFile] = []
        self._file: BudgetFile | None = None

    async def _async_get_files(
        self, data: Mapping[str, Any]
    ) -> tuple[list[BudgetFile], dict[str, str]]:
        """Return the budget files that the API key has access to."""
        client = create_client(self.hass, data)
        try:
            info = await client.get_info()
            try:
                if AwesomeVersion(info.version) < AwesomeVersion(MIN_VERSION):
                    return [], {"base": "unsupported_version"}
            except AwesomeVersionException:
                # A development build has no version to compare.
                LOGGER.debug("Unknown Actual version %s", info.version)
            files = await client.get_budget_files()
        except ActualBudgetAuthenticationError:
            return [], {"base": "invalid_auth"}
        except ActualBudgetConnectionError:
            return [], {"base": "cannot_connect"}
        except ActualBudgetError:
            LOGGER.exception("Unexpected error")
            return [], {"base": "unknown"}
        return files, {}

    async def _async_validate_password(
        self, data: Mapping[str, Any], file: BudgetFile, password: str
    ) -> dict[str, str]:
        """Check the encryption password of a budget."""
        try:
            await create_client(self.hass, data).get_encryption_key(file, password)
        except ActualBudgetEncryptionError:
            return {"base": "invalid_encryption_password"}
        except ActualBudgetAuthenticationError:
            return {"base": "invalid_auth"}
        except ActualBudgetConnectionError:
            return {"base": "cannot_connect"}
        except ActualBudgetError:
            LOGGER.exception("Unexpected error")
            return {"base": "unknown"}
        return {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the user step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._data = {
                CONF_URL: user_input[CONF_URL],
                CONF_API_KEY: user_input[CONF_API_KEY],
                CONF_VERIFY_SSL: user_input[CONF_ADVANCED_SETTINGS][CONF_VERIFY_SSL],
            }
            self._files, errors = await self._async_get_files(self._data)
            if not errors and not self._files:
                errors = {"base": "no_budgets"}
            if len(self._files) == 1:
                return await self._async_step_file(self._files[0])
            if self._files:
                return await self.async_step_budget()

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input
            ),
            errors=errors,
        )

    async def async_step_budget(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick one of the budgets of the API key."""
        if user_input is not None:
            file = next(
                file for file in self._files if file.file_id == user_input[CONF_FILE_ID]
            )
            return await self._async_step_file(file)

        return self.async_show_form(
            step_id="budget",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_FILE_ID): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=file.file_id, label=file.name)
                                for file in self._files
                            ]
                        )
                    )
                }
            ),
        )

    async def _async_step_file(self, file: BudgetFile) -> ConfigFlowResult:
        """Continue with the chosen budget."""
        await self.async_set_unique_id(file.file_id)
        self._abort_if_unique_id_configured()
        self._file = file
        if file.encrypted:
            return await self.async_step_encryption()
        return self._async_create_entry()

    async def async_step_encryption(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the encryption password of an encrypted budget."""
        assert self._file is not None  # noqa: S101
        errors: dict[str, str] = {}
        if user_input is not None:
            password = user_input[CONF_ENCRYPTION_PASSWORD]
            errors = await self._async_validate_password(
                self._data, self._file, password
            )
            if not errors:
                self._data[CONF_ENCRYPTION_PASSWORD] = password
                return self._async_create_entry()

        return self.async_show_form(
            step_id="encryption",
            data_schema=STEP_ENCRYPTION_DATA_SCHEMA,
            description_placeholders={"name": self._file.name},
            errors=errors,
        )

    def _async_create_entry(self) -> ConfigFlowResult:
        assert self._file is not None  # noqa: S101
        return self.async_create_entry(
            title=self._file.name,
            data={**self._data, CONF_FILE_ID: self._file.file_id},
        )

    async def _async_validate_entry(self, data: Mapping[str, Any]) -> dict[str, str]:
        """Check that the budget of an entry works with new data."""
        files, errors = await self._async_get_files(data)
        if errors:
            return errors
        file = next(
            (file for file in files if file.file_id == data[CONF_FILE_ID]), None
        )
        if file is None:
            return {"base": "budget_not_found"}
        if not file.encrypted:
            return {}
        if not (password := data.get(CONF_ENCRYPTION_PASSWORD)):
            return {"base": "invalid_encryption_password"}
        return await self._async_validate_password(data, file, password)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle a rejected API key or encryption password."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key and encryption password."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()
        if user_input is not None:
            data_updates = {CONF_API_KEY: user_input[CONF_API_KEY]}
            if password := user_input.get(CONF_ENCRYPTION_PASSWORD):
                data_updates[CONF_ENCRYPTION_PASSWORD] = password
            errors = await self._async_validate_entry(
                {**reauth_entry.data, **data_updates}
            )
            if not errors:
                return self.async_update_reload_and_abort(
                    reauth_entry, data_updates=data_updates
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_API_KEY): PASSWORD_SELECTOR,
                    probatio.Optional(CONF_ENCRYPTION_PASSWORD): PASSWORD_SELECTOR,
                }
            ),
            description_placeholders={"name": reauth_entry.title},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the URL of the Actual server."""
        errors: dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()
        if user_input is not None:
            data_updates = {
                CONF_URL: user_input[CONF_URL],
                CONF_VERIFY_SSL: user_input[CONF_ADVANCED_SETTINGS][CONF_VERIFY_SSL],
            }
            errors = await self._async_validate_entry(
                {**reconfigure_entry.data, **data_updates}
            )
            if not errors:
                return self.async_update_reload_and_abort(
                    reconfigure_entry, data_updates=data_updates
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                STEP_RECONFIGURE_DATA_SCHEMA,
                user_input
                or {
                    CONF_URL: reconfigure_entry.data[CONF_URL],
                    CONF_ADVANCED_SETTINGS: {
                        CONF_VERIFY_SSL: reconfigure_entry.data[CONF_VERIFY_SSL]
                    },
                },
            ),
            description_placeholders={"name": reconfigure_entry.title},
            errors=errors,
        )

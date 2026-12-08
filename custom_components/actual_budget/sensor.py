"""Sensors for the Actual Budget integration."""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from aioactualbudget import BudgetMonth, Category
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import ActualBudgetConfigEntry, ActualBudgetCoordinator
from .entity import ActualBudgetEntity

# The coordinator updates all entities at once.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class ActualBudgetCategorySensorEntityDescription(SensorEntityDescription):
    """Describes a sensor of a category."""

    value_fn: Callable[[Category], Decimal | None]


CATEGORY_SENSORS = (
    ActualBudgetCategorySensorEntityDescription(
        key="budgeted",
        translation_key="category_budgeted",
        value_fn=lambda category: category.budgeted,
    ),
    ActualBudgetCategorySensorEntityDescription(
        key="spent",
        translation_key="category_spent",
        value_fn=lambda category: category.spent,
    ),
    ActualBudgetCategorySensorEntityDescription(
        key="balance",
        translation_key="category_balance",
        value_fn=lambda category: category.balance,
    ),
)


def _accounts(data: BudgetMonth) -> dict[str, str]:
    """Return the names of the open accounts."""
    return {
        account.id: account.name
        for account in data.accounts.values()
        if not account.closed
    }


def _categories(data: BudgetMonth) -> dict[str, str]:
    """Return the names of the expense categories.

    Income categories have no budget in an envelope budget.
    """
    return {
        category.id: category.name
        for category in data.categories.values()
        if not category.is_income
    }


def _account_key(account_id: str) -> str:
    return f"account_{account_id}"


def _category_key(category_id: str, sensor: str) -> str:
    return f"category_{category_id}_{sensor}"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ActualBudgetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors of a budget."""
    coordinator = entry.runtime_data
    entity_registry = er.async_get(hass)
    known_accounts: dict[str, str] = {}
    known_categories: dict[str, str] = {}

    def _remove(key: str) -> None:
        if entity_id := entity_registry.async_get_entity_id(
            Platform.SENSOR, DOMAIN, f"{entry.unique_id}_{key}"
        ):
            entity_registry.async_remove(entity_id)

    @callback
    def _async_update() -> None:
        accounts = _accounts(coordinator.data)
        categories = _categories(coordinator.data)
        # The names of the entities come from Actual. A reload gives the
        # entities the new name.
        if any(
            known.get(item_id, name) != name
            for known, current in (
                (known_accounts, accounts),
                (known_categories, categories),
            )
            for item_id, name in current.items()
        ):
            hass.config_entries.async_schedule_reload(entry.entry_id)
            return

        entities: list[SensorEntity] = [
            ActualBudgetAccountSensor(coordinator, account_id, name)
            for account_id, name in accounts.items()
            if account_id not in known_accounts
        ]
        entities.extend(
            ActualBudgetCategorySensor(coordinator, description, category_id, name)
            for category_id, name in categories.items()
            if category_id not in known_categories
            for description in CATEGORY_SENSORS
        )
        async_add_entities(entities)

        for account_id in known_accounts.keys() - accounts.keys():
            _remove(_account_key(account_id))
        for category_id in known_categories.keys() - categories.keys():
            for description in CATEGORY_SENSORS:
                _remove(_category_key(category_id, description.key))

        known_accounts.clear()
        known_accounts.update(accounts)
        known_categories.clear()
        known_categories.update(categories)

    _async_update()
    entry.async_on_unload(coordinator.async_add_listener(_async_update))


class ActualBudgetSensor(ActualBudgetEntity, SensorEntity):
    """Base class for the money sensors of a budget."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 2

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the currency of the budget, or else of Home Assistant."""
        return self.coordinator.data.currency or self.hass.config.currency


class ActualBudgetAccountSensor(ActualBudgetSensor):
    """The balance of an account."""

    _attr_translation_key = "account_balance"

    def __init__(
        self, coordinator: ActualBudgetCoordinator, account_id: str, name: str
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, _account_key(account_id))
        self.account_id = account_id
        self._attr_translation_placeholders = {"account": name}

    @property
    def available(self) -> bool:
        """Return if the account still exists."""
        return super().available and self.account_id in self.coordinator.data.accounts

    @property
    def native_value(self) -> Decimal:
        """Return the balance of the account."""
        return self.coordinator.data.accounts[self.account_id].balance


class ActualBudgetCategorySensor(ActualBudgetSensor):
    """A figure of a category in the current month."""

    entity_description: ActualBudgetCategorySensorEntityDescription

    def __init__(
        self,
        coordinator: ActualBudgetCoordinator,
        description: ActualBudgetCategorySensorEntityDescription,
        category_id: str,
        name: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, _category_key(category_id, description.key))
        self.entity_description = description
        self.category_id = category_id
        self._attr_translation_placeholders = {"category": name}
        # Actual hides a hidden category in the budget.
        self._attr_entity_registry_enabled_default = not (
            coordinator.data.categories[category_id].hidden
        )

    @property
    def available(self) -> bool:
        """Return if the category still exists."""
        return (
            super().available and self.category_id in self.coordinator.data.categories
        )

    @property
    def native_value(self) -> Decimal | None:
        """Return the figure of the category."""
        return self.entity_description.value_fn(
            self.coordinator.data.categories[self.category_id]
        )

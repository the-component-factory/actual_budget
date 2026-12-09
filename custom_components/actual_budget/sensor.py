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
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import ActualBudgetConfigEntry, ActualBudgetCoordinator
from .entity import ActualBudgetEntity, ActualBudgetItemEntity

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
        entity_registry_enabled_default=False,
        value_fn=lambda category: category.budgeted,
    ),
    ActualBudgetCategorySensorEntityDescription(
        key="spent",
        translation_key="category_spent",
        entity_registry_enabled_default=False,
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


def _category_key(category_id: str) -> str:
    return f"category_{category_id}"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ActualBudgetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors of a budget."""
    coordinator = entry.runtime_data
    device_registry = dr.async_get(hass)
    known_accounts: dict[str, str] = {}
    known_categories: dict[str, str] = {}

    def _child_device(device_key: str) -> dr.ChildDeviceEntry | None:
        return device_registry.async_get_child_device_by_identifier(
            (DOMAIN, device_key), entry.entry_id
        )

    def _sync_devices(
        known: dict[str, str], current: dict[str, str], key: Callable[[str], str]
    ) -> None:
        # The devices get their names from Actual.
        for item_id, name in current.items():
            if (
                item_id in known
                and known[item_id] != name
                and (device := _child_device(key(item_id)))
            ):
                device_registry.async_update_child_device(device.id, name=name)
        # Removing a device also removes its entities.
        for item_id in known.keys() - current.keys():
            if device := _child_device(key(item_id)):
                device_registry.async_remove_device(device.id)

    @callback
    def _async_update() -> None:
        accounts = _accounts(coordinator.data)
        categories = _categories(coordinator.data)
        _sync_devices(known_accounts, accounts, _account_key)
        _sync_devices(known_categories, categories, _category_key)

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

        known_accounts.clear()
        known_accounts.update(accounts)
        known_categories.clear()
        known_categories.update(categories)

    async_add_entities([ActualBudgetTotalSensor(coordinator)])
    _async_update()
    entry.async_on_unload(coordinator.async_add_listener(_async_update))


class ActualBudgetSensor(ActualBudgetEntity, SensorEntity):
    """Base class for the money sensors of a budget."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 2

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the currency of the budget, or else of Home Assistant."""
        return self.coordinator.data.currency or self.hass.config.currency


class ActualBudgetTotalSensor(ActualBudgetSensor):
    """The total balance of the open accounts."""

    _attr_translation_key = "total_balance"

    def __init__(self, coordinator: ActualBudgetCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "total_balance")

    @property
    def native_value(self) -> Decimal:
        """Return the sum of the balances of the open accounts.

        This is "All accounts" in Actual. It includes off-budget accounts.
        """
        return sum(
            (
                account.balance
                for account in self.coordinator.data.accounts.values()
                if not account.closed
            ),
            Decimal(0),
        )


class ActualBudgetItemSensor(ActualBudgetItemEntity, ActualBudgetSensor):
    """Base class for the money sensors of an account or a category."""


class ActualBudgetAccountSensor(ActualBudgetItemSensor):
    """The balance of an account."""

    _attr_translation_key = "account_balance"

    def __init__(
        self, coordinator: ActualBudgetCoordinator, account_id: str, name: str
    ) -> None:
        """Initialize the sensor."""
        super().__init__(
            coordinator, _account_key(account_id), _account_key(account_id), name
        )
        self.account_id = account_id

    @property
    def available(self) -> bool:
        """Return if the account still exists."""
        return super().available and self.account_id in self.coordinator.data.accounts

    @property
    def native_value(self) -> Decimal:
        """Return the balance of the account."""
        return self.coordinator.data.accounts[self.account_id].balance


class ActualBudgetCategorySensor(ActualBudgetItemSensor):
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
        super().__init__(
            coordinator,
            f"{_category_key(category_id)}_{description.key}",
            _category_key(category_id),
            name,
        )
        self.entity_description = description
        self.category_id = category_id
        # Actual hides a hidden category in the budget.
        self._attr_entity_registry_enabled_default = (
            description.entity_registry_enabled_default
            and not coordinator.data.categories[category_id].hidden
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

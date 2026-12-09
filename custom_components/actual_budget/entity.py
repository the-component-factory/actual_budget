"""Base entity for the Actual Budget integration."""

from homeassistant.const import CONF_URL
from homeassistant.helpers.device_registry import (
    ChildDeviceInfo,
    DeviceEntryType,
    DeviceInfo,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ActualBudgetCoordinator


def budget_unique_id(coordinator: ActualBudgetCoordinator) -> str:
    """Return the unique ID of the budget."""
    unique_id = coordinator.config_entry.unique_id
    # The config flow sets the unique ID to the ID of the budget file.
    assert unique_id is not None  # noqa: S101
    return unique_id


def budget_device_info(coordinator: ActualBudgetCoordinator) -> DeviceInfo:
    """Return the service device of the budget."""
    entry = coordinator.config_entry
    return DeviceInfo(
        identifiers={(DOMAIN, budget_unique_id(coordinator))},
        name=entry.title,
        manufacturer="Actual",
        model="Actual Budget",
        sw_version=coordinator.version,
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=entry.data[CONF_URL],
    )


class ActualBudgetEntity(CoordinatorEntity[ActualBudgetCoordinator]):
    """Base class for the entities of a budget."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: ActualBudgetCoordinator, key: str) -> None:
        """Initialize the entity on the device of the budget."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{budget_unique_id(coordinator)}_{key}"
        self._attr_device_info = budget_device_info(coordinator)


class ActualBudgetItemEntity(ActualBudgetEntity):
    """Base class for the entities of an account or a category."""

    def __init__(
        self,
        coordinator: ActualBudgetCoordinator,
        key: str,
        device_key: str,
        name: str,
    ) -> None:
        """Initialize the entity on the child device of the item."""
        super().__init__(coordinator, key)
        self._attr_device_info = ChildDeviceInfo(
            identifiers={(DOMAIN, device_key)},
            name=name,
            parent_device_id=coordinator.device_id,
        )

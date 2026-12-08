"""Base entity for the Actual Budget integration."""

from homeassistant.const import CONF_URL
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ActualBudgetCoordinator


class ActualBudgetEntity(CoordinatorEntity[ActualBudgetCoordinator]):
    """Base class for the entities of a budget."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: ActualBudgetCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        unique_id = entry.unique_id
        # The config flow sets the unique ID to the ID of the budget file.
        assert unique_id is not None  # noqa: S101
        self._attr_unique_id = f"{unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, unique_id)},
            name=entry.title,
            manufacturer="Actual",
            model="Actual Budget",
            sw_version=coordinator.version,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=entry.data[CONF_URL],
        )

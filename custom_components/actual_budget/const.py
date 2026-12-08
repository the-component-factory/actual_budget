"""Constants for the Actual Budget integration."""

import logging

DOMAIN = "actual_budget"
LOGGER = logging.getLogger(__package__)

CONF_ADVANCED_SETTINGS = "advanced_settings"
# The ID of the budget file on the Actual server.
CONF_FILE_ID = "file_id"
CONF_ENCRYPTION_PASSWORD = "encryption_password"  # noqa: S105

# Budget API keys came in this version of Actual.
MIN_VERSION = "26.12.0"

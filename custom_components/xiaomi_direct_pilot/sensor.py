"""Camera night vision and SD card diagnostics."""

import logging
from functools import partial

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .inventory import camera_device_info, camera_feature_id
from .lan_settings import LAN_SETTINGS_SCAN_INTERVAL
from .settings import CameraSettingEntity
from .xiaomi_direct.account import AccountError
from .xiaomi_direct.miot_lan import MiotLanError, async_read_sd_card

_NIGHT_SHOT_MODES = {0: "Off", 1: "On", 2: "Auto"}
_SD_CARD_ICONS = {
    "sd_card_status": "mdi:sd",
    "sd_card_total": "mdi:database",
    "sd_card_free": "mdi:database-outline",
    "sd_card_used": "mdi:database-check",
}
_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry, async_add_entities):
    runtime = entry.runtime_data
    entities = []
    for camera in runtime.cameras:
        coordinator = runtime.settings.get(camera["device_id"])
        if coordinator is None:
            continue
        entities.append(NightVisionSensor(coordinator, camera, "night_shot"))
        entities.extend(SdCardSensor(coordinator, camera, key) for key in _SD_CARD_ICONS)
    for settings in runtime.lan_settings.values():
        entities.append(CameraSdCardStatus(hass, entry, settings))
    async_add_entities(entities)


class NightVisionSensor(CameraSettingEntity, SensorEntity):
    _attr_translation_key = "night_vision_mode"
    _attr_icon = "mdi:weather-night"

    @property
    def native_value(self):
        value = self._value
        if value is None:
            return None
        return _NIGHT_SHOT_MODES.get(value, str(value))


class SdCardSensor(CameraSettingEntity, SensorEntity):
    """Expose the unscaled MIoT value until device units are verified."""

    def __init__(self, coordinator, camera, key):
        super().__init__(coordinator, camera, key)
        self._attr_translation_key = key
        self._attr_icon = _SD_CARD_ICONS[key]

    @property
    def native_value(self):
        return self._value


class CameraSdCardCoordinator(DataUpdateCoordinator):
    """Poll an authenticated read-only SD snapshot from the local camera."""

    def __init__(self, hass, entry, settings):
        super().__init__(hass, _LOGGER, name=f"{settings.camera['name']} SD card", config_entry=entry,
                         update_interval=LAN_SETTINGS_SCAN_INTERVAL)
        self._settings = settings
        self._read_card = partial(async_read_sd_card, service=settings.profile.sd_service,
                                  capacity_max=settings.profile.sd_capacity_max)

    async def _async_update_data(self):
        try:
            data = await self._settings.async_access(self._read_card, None)
        except (AccountError, MiotLanError) as error:
            raise UpdateFailed("Could not read the SD card over MIoT LAN") from error
        return data, dt_util.utcnow().isoformat()


class CameraSdCardStatus(CoordinatorEntity, SensorEntity):
    """Present the firmware status and keep unitless capacity as diagnostics."""

    _attr_has_entity_name = True
    _attr_translation_key = "sd_card_health"
    _attr_icon = "mdi:sd"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, hass, entry, settings):
        super().__init__(CameraSdCardCoordinator(hass, entry, settings))
        camera = settings.camera
        self._states = settings.profile.sd_states
        self._attr_options = [*dict.fromkeys(self._states.values()), "unknown_status"]
        self._attr_unique_id = camera_feature_id(camera, "sd_card_health")
        self._attr_device_info = camera_device_info(camera["name"], camera["device_id"], camera["model"])

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        await self.coordinator.async_request_refresh()

    @property
    def native_value(self):
        properties, _ = self.coordinator.data or ({}, None)
        return self._states.get(properties.get("status", {}).get("value"), "unknown_status")

    @property
    def extra_state_attributes(self):
        properties, observed_at = self.coordinator.data or ({}, None)
        return {
            "source": "miot_lan",
            "observed_at": observed_at,
            "status_code": properties.get("status", {}).get("value"),
            "capacity_raw": {
                name: row["value"] for name, row in properties.items() if name != "status" and "value" in row
            },
            "capacity_unit": None,
            "property_codes": {name: row["code"] for name, row in properties.items()},
        }

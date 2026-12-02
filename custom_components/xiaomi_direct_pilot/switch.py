"""Control camera settings from Home Assistant."""

from functools import partial

from homeassistant.components.switch import SwitchEntity

from .lan_settings import LAN_SETTINGS_SCAN_INTERVAL, CameraLanSettingEntity
from .xiaomi_direct.miot_lan import async_boolean_setting


SCAN_INTERVAL = LAN_SETTINGS_SCAN_INTERVAL
_SWITCH_ICONS = {
    "indicator_light": "mdi:led-on",
    "motion_detection": "mdi:motion-sensor",
    "ai_motion_detection": "mdi:motion-sensor",
    "human_detection": "mdi:human",
    "pet_detection": "mdi:paw",
}


async def async_setup_entry(hass, entry, async_add_entities):
    entities = []
    for settings in entry.runtime_data.lan_settings.values():
        if "camera_enabled" in settings.profile.switches:
            entities.append(CameraPrivacySwitch(settings))
        entities.extend(CameraSettingSwitch(settings, key, icon) for key, icon in _SWITCH_ICONS.items()
                        if key in settings.profile.switches)
    async_add_entities(entities, update_before_add=True)


class CameraLanSwitch(CameraLanSettingEntity, SwitchEntity):
    """A writable boolean configuration property from the camera."""

    @property
    def is_on(self):
        return self._value

    async def async_turn_on(self, **kwargs):
        await self._set_value(True)

    async def async_turn_off(self, **kwargs):
        await self._set_value(False)


class CameraSettingSwitch(CameraLanSwitch):
    def __init__(self, settings, key, icon):
        operation = partial(async_boolean_setting, key, address=settings.profile.switches[key])
        super().__init__(settings, f"{key}_switch", partial(settings.async_access, operation))
        self._attr_translation_key = key
        self._attr_icon = icon


class CameraPrivacySwitch(CameraLanSwitch):
    """Switch on when the camera is put to sleep."""

    _attr_translation_key = "privacy_mode"
    _attr_icon = "mdi:camera-off"

    def __init__(self, settings):
        super().__init__(settings, "privacy_mode_switch", settings.async_access_privacy)

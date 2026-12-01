"""Control C302 settings from Home Assistant."""

from functools import partial

from homeassistant.components.switch import SwitchEntity

from .lan_settings import LAN_SETTINGS_SCAN_INTERVAL, CameraLanSettingEntity
from .xiaomi_direct.miot_lan import async_boolean_setting


SCAN_INTERVAL = LAN_SETTINGS_SCAN_INTERVAL
_SWITCH_ICONS = {
    "indicator_light": "mdi:led-on",
    "ai_motion_detection": "mdi:motion-sensor",
    "human_detection": "mdi:human",
    "pet_detection": "mdi:paw",
}


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [
            CameraSettingSwitch(settings, key, icon)
            for settings in entry.runtime_data.lan_settings.values()
            for key, icon in _SWITCH_ICONS.items()
        ],
        update_before_add=True,
    )


class CameraSettingSwitch(CameraLanSettingEntity, SwitchEntity):
    """A writable boolean configuration property from the C302."""

    def __init__(self, settings, key, icon):
        super().__init__(settings, f"{key}_switch", partial(async_boolean_setting, key))
        self._attr_translation_key = key
        self._attr_icon = icon

    @property
    def is_on(self):
        return self._value

    async def async_turn_on(self, **kwargs):
        await self._set_value(True)

    async def async_turn_off(self, **kwargs):
        await self._set_value(False)

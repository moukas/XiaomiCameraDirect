"""Control camera modes from Home Assistant."""

from functools import partial

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import ServiceValidationError

from .lan_settings import LAN_SETTINGS_SCAN_INTERVAL, CameraLanSettingEntity
from .xiaomi_direct.miot_lan import async_mode_property


SCAN_INTERVAL = LAN_SETTINGS_SCAN_INTERVAL


async def async_setup_entry(hass, entry, async_add_entities):
    entities = []
    for settings in entry.runtime_data.lan_settings.values():
        entities.append(CameraModeSelect(settings, "night_vision_mode", "mdi:weather-night", settings.profile.night))
        entities.append(CameraModeSelect(settings, "sd_recording_mode", "mdi:sd", settings.profile.recording))
    async_add_entities(entities, update_before_add=True)


class CameraModeSelect(CameraLanSettingEntity, SelectEntity):
    """Expose the choices mapped for the camera's MIoT mode property."""

    def __init__(self, settings, key, icon, mode):
        operation = partial(async_mode_property, address=mode.address, modes=mode.values)
        super().__init__(settings, f"{key}_select", partial(settings.async_access, operation))
        self._modes = mode.values
        self._values = {option: value for value, option in mode.values.items()}
        self._attr_translation_key = key
        self._attr_icon = icon
        self._attr_options = list(self._values)

    @property
    def current_option(self):
        return self._modes.get(self._value)

    async def async_select_option(self, option):
        if option not in self._values:
            raise ServiceValidationError("Choose one of the camera's supported modes")
        await self._set_value(self._values[option])

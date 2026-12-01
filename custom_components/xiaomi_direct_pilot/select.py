"""Control the C302 night vision mode from Home Assistant."""

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import ServiceValidationError

from .lan_settings import LAN_SETTINGS_SCAN_INTERVAL, CameraLanSettingEntity
from .xiaomi_direct.miot_lan import async_night_vision


SCAN_INTERVAL = LAN_SETTINGS_SCAN_INTERVAL
_MODES = {0: "off", 1: "on", 2: "auto"}
_VALUES = {option: value for value, option in _MODES.items()}


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [NightVisionMode(settings) for settings in entry.runtime_data.lan_settings.values()],
        update_before_add=True,
    )


class NightVisionMode(CameraLanSettingEntity, SelectEntity):
    """The three confirmed choices of the C302 infrared night mode."""

    _attr_translation_key = "night_vision_mode"
    _attr_icon = "mdi:weather-night"
    _attr_options = list(_VALUES)

    def __init__(self, settings):
        super().__init__(settings, "night_vision_mode_select", async_night_vision)

    @property
    def current_option(self):
        return _MODES.get(self._value)

    async def async_select_option(self, option):
        if option not in _VALUES:
            raise ServiceValidationError("Choose off, on, or auto for the night vision mode")
        await self._set_value(_VALUES[option])

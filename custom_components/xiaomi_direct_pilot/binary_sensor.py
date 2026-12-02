"""Camera diagnostics, live motion and object detection."""

from homeassistant.components.binary_sensor import BinarySensorEntity

from .camera_profiles import LAN_PROFILES
from .motion import CameraMotion
from .object_detection import OBJECT_ICONS, CameraObjectDetection, CameraObjectSensor
from .settings import CameraSettingEntity


_ICONS = {
    "camera_enabled": "mdi:cctv",
    "indicator_light": "mdi:led-on",
    "motion_detection": "mdi:motion-sensor",
    "human_detection": "mdi:human",
    "pet_detection": "mdi:paw",
}


async def async_setup_entry(hass, entry, async_add_entities):
    runtime = entry.runtime_data
    entities = [
        CameraSettingBinarySensor(runtime.settings[camera["device_id"]], camera, key)
        for camera in runtime.cameras if camera["device_id"] in runtime.settings
        for key in _ICONS
    ]
    for camera in runtime.cameras:
        if camera["model"] not in LAN_PROFILES:
            continue
        detector = CameraObjectDetection(hass, entry, camera)
        entities.append(CameraMotion(entry, camera))
        entities.extend(CameraObjectSensor(detector, camera, key) for key in OBJECT_ICONS)
    async_add_entities(entities)


class CameraSettingBinarySensor(CameraSettingEntity, BinarySensorEntity):
    """Report a setting from the camera configuration."""

    def __init__(self, coordinator, camera, key):
        super().__init__(coordinator, camera, key)
        self._attr_translation_key = key
        self._attr_icon = _ICONS[key]

    @property
    def is_on(self):
        return self._value

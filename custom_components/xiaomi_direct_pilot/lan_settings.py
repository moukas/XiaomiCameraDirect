"""Share the route, credential, and operation lock for a camera's local settings."""

import asyncio
from datetime import timedelta

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity, EntityCategory

from .inventory import camera_device_info, local_route
from .xiaomi_direct.account import AccountError
from .xiaomi_direct.miot_lan import MiotLanError


LAN_SETTINGS_SCAN_INTERVAL = timedelta(minutes=1)


class CameraLanSettings:
    def __init__(self, hass, account, camera):
        self.camera = camera
        self._hass = hass
        self._account = account
        self._lock = asyncio.Lock()
        self._token = None

    async def async_access(self, operation, value):
        async with self._lock:
            camera = self.camera
            configured_route = (camera.get("camera_ip"), camera.get("source_ip"), camera.get("camera_lan"))
            route = await local_route(self._hass, configured_route[0])
            if route is None or route != configured_route:
                raise MiotLanError("The camera's local route has changed or is unavailable")
            if self._token is None:
                self._token = await self._account.lan_device_token(camera["device_id"], camera["model"])
            try:
                return await operation(*route, camera["device_id"], self._token, value)
            except MiotLanError:
                self._token = None
                raise


class CameraLanSettingEntity(Entity):
    """Publish the camera's readback and reject an unconfirmed change."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_available = False

    def __init__(self, settings, suffix, operation):
        self._settings = settings
        self._operation = operation
        self._value = None
        camera = settings.camera
        device_id = camera["device_id"]
        self._attr_unique_id = f"xiaomi_direct_c302n_{device_id}_{suffix}"
        self._attr_device_info = camera_device_info(camera["name"], device_id, camera["model"])

    async def async_update(self):
        try:
            await self._refresh()
        except (AccountError, MiotLanError):
            pass

    async def _set_value(self, value):
        try:
            await self._refresh(value)
        except (AccountError, MiotLanError) as error:
            self.async_write_ha_state()
            raise HomeAssistantError(str(error)) from None
        self.async_write_ha_state()
        if self._value != value:
            raise HomeAssistantError("The camera did not apply the requested setting")

    async def _refresh(self, value=None):
        try:
            self._value = await self._settings.async_access(self._operation, value)
        except (AccountError, MiotLanError):
            self._attr_available = False
            raise
        self._attr_available = True

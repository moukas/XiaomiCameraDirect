"""Share the route, credential, and operation lock for a camera's local settings."""

import asyncio
from datetime import timedelta
from functools import partial

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity, EntityCategory

from .camera_profiles import LAN_PROFILES
from .inventory import camera_device_info, camera_feature_id, local_route
from .xiaomi_direct.account import AccountError
from .xiaomi_direct.miot_lan import MiotLanError, async_boolean_setting


LAN_SETTINGS_SCAN_INTERVAL = timedelta(minutes=1)


class CameraLanSettings:
    def __init__(self, hass, account, camera):
        self.camera = camera
        self.profile = LAN_PROFILES[camera["model"]]
        self._hass = hass
        self._account = account
        self._lock = asyncio.Lock()
        self._token = None
        self._privacy_lock = asyncio.Lock()
        self._media_blocked = False
        self._privacy_handler = None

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

    async def async_access_privacy(self, enabled):
        """Block HA media before the sleep command. Resume only on confirmed wake."""
        async with self._privacy_lock:
            if enabled is True:
                await self._set_media_blocked(True)
            active = await self.async_access(
                partial(async_boolean_setting, "camera_enabled", address=self.profile.switches["camera_enabled"]),
                None if enabled is None else not enabled,
            )
            await self._set_media_blocked(not active)
            return not active

    async def async_bind_privacy_handler(self, handler):
        async with self._privacy_lock:
            self._privacy_handler = handler
            if self._media_blocked:
                await handler(True)

    @callback
    def async_unbind_privacy_handler(self):
        self._privacy_handler = None

    async def _set_media_blocked(self, blocked):
        if self._media_blocked != blocked:
            self._media_blocked = blocked
            if self._privacy_handler is not None:
                await self._privacy_handler(blocked)


class CameraLanSettingEntity(Entity):
    """Publish the camera's readback and reject an unconfirmed change."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_available = False

    def __init__(self, settings, suffix, access):
        self._access = access
        self._value = None
        camera = settings.camera
        device_id = camera["device_id"]
        self._attr_unique_id = camera_feature_id(camera, suffix)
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
            self._value = await self._access(value)
        except (AccountError, MiotLanError):
            self._attr_available = False
            raise
        self._attr_available = True

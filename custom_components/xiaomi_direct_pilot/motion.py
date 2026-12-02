"""Detect motion in a shared local camera stream."""

import asyncio
from contextlib import aclosing
from statistics import median_low

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.components.ffmpeg import get_ffmpeg_manager
from homeassistant.core import callback

from .inventory import camera_device_info, camera_feature_id, camera_stream_id
from .video_frames import async_video_frames


MOTION_HOLD_SECONDS = 12
_RETRY_SECONDS = 10
_FRAME_WIDTH = 160
_FRAME_HEIGHT = 90
_FRAME_SIZE = _FRAME_WIDTH * _FRAME_HEIGHT
_PIXEL_DELTA = 12
_MIN_CHANGED_PIXELS = 48


def _image_changed(previous, current):
    # Subtract a representative brightness shift before counting local changes.
    offset = median_low([after - before for before, after in zip(previous[::8], current[::8], strict=True)])
    changed = 0
    for before, after in zip(previous, current, strict=True):
        if abs(after - before - offset) >= _PIXEL_DELTA:
            changed += 1
            if changed >= _MIN_CHANGED_PIXELS:
                return True
    return False


class CameraMotion(BinarySensorEntity):
    """Stay on briefly after motion in the camera image."""

    _attr_device_class = BinarySensorDeviceClass.MOTION
    _attr_translation_key = "motion"
    _attr_has_entity_name = True
    _attr_entity_registry_enabled_default = False
    _attr_should_poll = False
    _attr_available = False
    _attr_is_on = False
    _attr_extra_state_attributes = {"source": "local_video"}

    def __init__(self, entry, camera):
        self._entry = entry
        self._task = None
        self._clear_handle = None
        device_id = camera["device_id"]
        self._camera_key = camera_stream_id(camera["model"], device_id)
        self._attr_unique_id = camera_feature_id(camera, "motion")
        self._attr_device_info = camera_device_info(camera["name"], device_id, camera["model"])

    async def async_added_to_hass(self):
        self._task = self._entry.async_create_background_task(
            self.hass, self._watch(), f"Watch motion on {self.entity_id}",
        )

    async def async_will_remove_from_hass(self):
        self._cancel_clear()
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _watch(self):
        ffmpeg = get_ffmpeg_manager(self.hass).binary
        while True:
            source = self._entry.runtime_data.media_sources.get(self._camera_key)
            if source is not None and source.url is not None:
                try:
                    await self._watch_stream(ffmpeg, source.url)
                except (OSError, TimeoutError):
                    pass
            self._cancel_clear()
            self._attr_is_on = False
            if self._attr_available:
                self._attr_available = False
                self.async_write_ha_state()
            await asyncio.sleep(_RETRY_SECONDS)

    async def _watch_stream(self, ffmpeg, url):
        frames = async_video_frames(
            ffmpeg, url, filters=f"fps=6,scale={_FRAME_WIDTH}:{_FRAME_HEIGHT}",
            pixel_format="gray", frame_size=_FRAME_SIZE,
        )
        previous = None
        async with aclosing(frames):
            async for frame in frames:
                self._sample(previous is not None and _image_changed(previous, frame))
                previous = frame

    @callback
    def _sample(self, changed):
        if not self._attr_available:
            self._connected()
        elif changed:
            self._detected()

    @callback
    def _connected(self):
        self._attr_available = True
        self.async_write_ha_state()

    @callback
    def _detected(self):
        self._cancel_clear()
        self._clear_handle = self.hass.loop.call_later(MOTION_HOLD_SECONDS, self._clear)
        if not self._attr_is_on:
            self._attr_is_on = True
            self.async_write_ha_state()

    @callback
    def _clear(self):
        self._clear_handle = None
        self._attr_is_on = False
        self.async_write_ha_state()

    def _cancel_clear(self):
        if self._clear_handle is not None:
            self._clear_handle.cancel()
            self._clear_handle = None

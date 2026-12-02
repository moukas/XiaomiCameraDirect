"""Play Home Assistant audio clips on opted-in camera speakers."""

import asyncio
from pathlib import Path

from aiohttp import ClientError
import av
from homeassistant.components import media_source
from homeassistant.components.media_player import (
    MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.network import NoURLAvailableError, get_url
from yarl import URL

from .const import SPEAKER_OPTIONS
from .inventory import camera_device_info, camera_stream_id
from .xiaomi_direct.ha_media import TalkbackError
from .xiaomi_direct.speaker_audio import FORMATS, MAX_BYTES, PACKET_TIME, encode_clip


_LOCAL_MEDIA = "media-source://media_source"
_TTS_MEDIA = "media-source://tts/"


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.data["region"] != "de":
        return
    entities = []
    for item in entry.runtime_data.cameras:
        if (options := SPEAKER_OPTIONS.get(item["model"])) and all(
            item["device_id"] in entry.options.get(option, ()) for option in options
        ):
            entities.append(CameraSpeaker(entry.runtime_data, item))
    async_add_entities(entities)


def _read_clip(path: Path) -> bytes:
    with path.open("rb") as source:
        return source.read(MAX_BYTES + 1)


async def _fetch_tts(hass, url: str) -> bytes:
    path = URL(url)
    if path.scheme or path.host or not path.path.startswith("/api/tts_proxy/"):
        raise ServiceValidationError("Home Assistant did not provide a local TTS result")
    base = URL(get_url(hass, allow_external=False))
    data = bytearray()
    async with async_get_clientsession(hass).get(base.join(path), allow_redirects=False) as response:
        if response.status != 200:
            raise HomeAssistantError("Could not retrieve the Home Assistant TTS audio")
        async for chunk in response.content.iter_chunked(64 * 1024):
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                raise ServiceValidationError("The audio clip exceeds the upload size limit")
    return bytes(data)


class CameraSpeaker(MediaPlayerEntity):
    """Send a bounded clip over the shared MISS speaker channel."""

    _attr_device_class = MediaPlayerDeviceClass.SPEAKER
    _attr_has_entity_name = True
    _attr_translation_key = "speaker"
    _attr_should_poll = False
    _attr_state = MediaPlayerState.IDLE
    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY_MEDIA | MediaPlayerEntityFeature.STOP | MediaPlayerEntityFeature.BROWSE_MEDIA
    )

    def __init__(self, runtime, item):
        device_id = item["device_id"]
        self._runtime = runtime
        self._camera_key = camera_stream_id(item["model"], device_id)
        self._attr_unique_id = f"xiaomi_direct_speaker_{device_id}"
        self._attr_device_info = camera_device_info(item["name"], device_id, item["model"])
        self._attr_available = "source_ip" in item
        self._playback = None

    async def async_browse_media(self, media_content_type=None, media_content_id=None):
        target = media_content_id or _LOCAL_MEDIA
        if target != _LOCAL_MEDIA and not target.startswith(_LOCAL_MEDIA + "/"):
            raise ServiceValidationError("Browse local Home Assistant media for the camera speaker")
        return await media_source.async_browse_media(
            self.hass, target, content_filter=lambda item: item.media_content_type in FORMATS,
        )

    async def async_play_media(self, media_type, media_id, **kwargs):
        if not media_id.startswith((_LOCAL_MEDIA + "/", _TTS_MEDIA)):
            raise ServiceValidationError("Choose local Home Assistant audio or text-to-speech")
        if self._playback is not None:
            raise ServiceValidationError("The camera speaker is already playing")
        source = self._runtime.media_sources.get(self._camera_key)
        if source is None or source.url is None:
            raise HomeAssistantError("The camera speaker is unavailable")
        playback = self._playback = self.hass.async_create_task(
            self._play_clip(source, media_id), f"Play audio on {self.entity_id}"
        )
        try:
            await playback
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
        finally:
            self._playback = None
            self._attr_state = MediaPlayerState.IDLE
            self.async_write_ha_state()

    async def _play_clip(self, source, media_id):
        self._attr_state = MediaPlayerState.BUFFERING
        self.async_write_ha_state()
        try:
            async with asyncio.timeout(20):
                media = await media_source.async_resolve_media(self.hass, media_id, self.entity_id)
                mime_type = media.mime_type.partition(";")[0].lower()
                if mime_type not in FORMATS:
                    raise ServiceValidationError("Choose MP3, WAV, or compatible text-to-speech audio")
                if media.path is not None:
                    data = await self.hass.async_add_executor_job(_read_clip, media.path)
                elif media_id.startswith(_TTS_MEDIA):
                    data = await _fetch_tts(self.hass, media.url)
                else:
                    raise ServiceValidationError("Select an audio file from Home Assistant's local media")
                frames = await self.hass.async_add_executor_job(encode_clip, data, mime_type)
        except (media_source.Unresolvable, NoURLAvailableError, ClientError, OSError, av.FFmpegError):
            raise HomeAssistantError("Could not read the audio clip from Home Assistant") from None

        try:
            async with source.open_speaker() as token:
                self._attr_state = MediaPlayerState.PLAYING
                self.async_write_ha_state()
                loop = asyncio.get_running_loop()
                started = loop.time()
                for index, frame in enumerate(frames):
                    await asyncio.sleep(max(0, started + index * PACKET_TIME - loop.time()))
                    await source.send_talkback(token, frame)
                await asyncio.sleep(PACKET_TIME)
        except (TalkbackError, TimeoutError) as error:
            raise HomeAssistantError(f"Could not play audio on the camera: {error}") from None

    async def async_media_stop(self):
        if self._playback is not None:
            self._playback.cancel()
            await asyncio.gather(self._playback, return_exceptions=True)

    async def async_will_remove_from_hass(self):
        await self.async_media_stop()
        await super().async_will_remove_from_hass()

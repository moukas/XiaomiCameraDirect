"""Recognize people and animals in a local stream on the Home Assistant host."""

import asyncio
from contextlib import aclosing
from hashlib import sha256
import logging
from pathlib import Path

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.components.ffmpeg import get_ffmpeg_manager
from homeassistant.core import callback
from homeassistant.requirements import RequirementsNotFound, async_process_requirements

from .const import DOMAIN
from .inventory import camera_device_info, camera_feature_id, camera_stream_id
from .video_frames import async_video_frames


_LOGGER = logging.getLogger(__name__)
MODEL_FILENAME = "yolox_tiny.onnx"
_MODEL_SHA256 = "427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7"
_MODEL_RUNTIME = "onnxruntime==1.32.0"
_IMAGE_SIZE = 416
_VIDEO_FILTERS = (
    f"fps=2,scale={_IMAGE_SIZE}:{_IMAGE_SIZE}:force_original_aspect_ratio=decrease,"
    f"pad={_IMAGE_SIZE}:{_IMAGE_SIZE}:0:0:0x727272"
)
_MIN_SCORE = 0.45
_HOLD_SECONDS = 4
_RETRY_SECONDS = 10
_PERSON_CLASS = 0
_ANIMAL_CLASSES = range(14, 24)  # YOLOX COCO indices: bird, cat, dog through giraffe.
OBJECT_ICONS = {"person_detected": "mdi:human", "animal_detected": "mdi:paw"}


def _read_model(path):
    model = path.read_bytes()
    if sha256(model).hexdigest() != _MODEL_SHA256:
        raise ValueError(f"Checksum mismatch for {MODEL_FILENAME}")
    return model


class ImageClassifier:
    """Run the verified YOLOX model on one padded BGR frame at a time."""

    def __init__(self, model):
        import numpy as np
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(model, sess_options=options, providers=["CPUExecutionProvider"])
        self._numpy = np

    def detect(self, frame):
        pixels = self._numpy.frombuffer(frame, dtype=self._numpy.uint8).reshape((1, _IMAGE_SIZE, _IMAGE_SIZE, 3))
        tensor = pixels.transpose(0, 3, 1, 2).astype(self._numpy.float32, order="C")
        prediction = self._session.run(["output"], {"images": tensor})[0][0]
        # Objectness times the best class probability. The sensors only need presence.
        class_probabilities = prediction[:, 5:]
        scores = prediction[:, 4] * class_probabilities.max(axis=1)
        detected = set(class_probabilities[scores >= _MIN_SCORE].argmax(axis=1))
        return {
            "person_detected": _PERSON_CLASS in detected,
            "animal_detected": bool(detected.intersection(_ANIMAL_CLASSES)),
        }


class CameraObjectDetection:
    """Share one decoder and inference task among enabled object sensors."""

    def __init__(self, hass, entry, camera):
        self._hass = hass
        self._entry = entry
        self._camera_key = camera_stream_id(camera["model"], camera["device_id"])
        self._task = None
        self._sensors = set()

    @callback
    def async_subscribe(self, sensor):
        self._sensors.add(sensor)
        if self._task is None or self._task.done():
            self._task = self._entry.async_create_background_task(
                self._hass, self._watch(), f"Detect objects on {self._camera_key}",
            )

    async def async_unsubscribe(self, sensor):
        self._sensors.discard(sensor)
        if not self._sensors and self._task is not None:
            task, self._task = self._task, None
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _watch(self):
        model_path = Path(self._hass.config.path("xiaomi_direct_models", MODEL_FILENAME))
        try:
            model = await self._hass.async_add_executor_job(_read_model, model_path)
            await async_process_requirements(self._hass, DOMAIN, [_MODEL_RUNTIME], is_built_in=False)
            classifier = await self._hass.async_add_executor_job(ImageClassifier, model)
        except (OSError, ValueError, ImportError, RequirementsNotFound) as err:
            _LOGGER.warning("Camera object detection unavailable: %s", err)
            return
        except Exception:
            _LOGGER.exception("Could not load the camera object detection model")
            return

        ffmpeg = get_ffmpeg_manager(self._hass).binary
        inference_failed = False
        while True:
            source = self._entry.runtime_data.media_sources.get(self._camera_key)
            if source is not None and source.url is not None:
                try:
                    frames = async_video_frames(
                        ffmpeg, source.url, filters=_VIDEO_FILTERS,
                        pixel_format="bgr24", frame_size=_IMAGE_SIZE * _IMAGE_SIZE * 3,
                    )
                    last_seen = {}
                    async with aclosing(frames):
                        async for frame in frames:
                            try:
                                detected = await self._hass.async_add_executor_job(classifier.detect, frame)
                            except Exception:
                                if not inference_failed:
                                    _LOGGER.exception("Camera object inference failed")
                                inference_failed = True
                                break
                            inference_failed = False
                            now = self._hass.loop.time()
                            last_seen.update((key, now) for key, present in detected.items() if present)
                            for sensor in self._sensors:
                                seen = last_seen.get(sensor.key)
                                sensor.async_sample(True, seen is not None and now - seen < _HOLD_SECONDS)
                except (OSError, TimeoutError):
                    pass
            for sensor in self._sensors:
                sensor.async_sample(False, False)
            await asyncio.sleep(_RETRY_SECONDS)


class CameraObjectSensor(BinarySensorEntity):
    """Report one object category from the shared camera detector."""

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY
    _attr_has_entity_name = True
    _attr_entity_registry_enabled_default = False
    _attr_should_poll = False
    _attr_available = False
    _attr_is_on = False
    _attr_extra_state_attributes = {"source": "local_video"}

    def __init__(self, detector, camera, key):
        self._detector = detector
        self.key = key
        self._attr_translation_key = key
        self._attr_icon = OBJECT_ICONS[key]
        device_id = camera["device_id"]
        self._attr_unique_id = camera_feature_id(camera, key)
        self._attr_device_info = camera_device_info(camera["name"], device_id, camera["model"])

    async def async_added_to_hass(self):
        self._detector.async_subscribe(self)

    async def async_will_remove_from_hass(self):
        await self._detector.async_unsubscribe(self)

    @callback
    def async_sample(self, available, detected):
        if (available, detected) != (self._attr_available, self._attr_is_on):
            self._attr_available = available
            self._attr_is_on = detected
            self.async_write_ha_state()

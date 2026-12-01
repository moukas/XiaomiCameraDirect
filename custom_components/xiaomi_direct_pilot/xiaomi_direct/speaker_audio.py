"""Transcode short HA audio clips into the camera's raw Opus packets."""

from io import BytesIO

import av
from homeassistant.exceptions import ServiceValidationError


FORMATS = {"audio/mpeg": "mp3", "audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav"}
MAX_BYTES = 12 * 1024 * 1024
MAX_SECONDS = 29
PACKET_TIME = 0.020
_RATE = 48000


def encode_clip(data: bytes, mime_type: str) -> list[bytes]:
    """Decode in memory with fixed format and cap the number of decoded samples."""
    if not data or len(data) > MAX_BYTES:
        raise ServiceValidationError("The camera needs a nonempty audio clip up to 12 MiB")
    encoder = av.CodecContext.create("libopus", "w")
    encoder.sample_rate = _RATE
    encoder.layout = "mono"
    encoder.format = "flt"
    encoder.bit_rate = 32000
    encoder.options = {"frame_duration": "20"}
    encoder.open()
    resampler = av.AudioResampler(format="flt", layout="mono", rate=_RATE)
    fifo = av.AudioFifo()
    frames = []
    samples = 0

    with av.open(BytesIO(data), format=FORMATS[mime_type]) as source:
        if not source.streams.audio:
            raise ServiceValidationError("The file contains no audio")
        for frame in source.decode(audio=0):
            frame.pts = None
            for converted in resampler.resample(frame):
                samples += converted.samples
                if samples > _RATE * MAX_SECONDS:
                    raise ServiceValidationError("Camera clips can be at most 29 seconds long")
                fifo.write(converted)
                while fifo.samples >= encoder.frame_size:
                    frames.extend(bytes(packet) for packet in encoder.encode(fifo.read(encoder.frame_size)))
    for frame in resampler.resample(None):
        samples += frame.samples
        if samples > _RATE * MAX_SECONDS:
            raise ServiceValidationError("Camera clips can be at most 29 seconds long")
        fifo.write(frame)
    while fifo.samples:
        frames.extend(bytes(packet) for packet in encoder.encode(fifo.read(encoder.frame_size, partial=True)))
    frames.extend(bytes(packet) for packet in encoder.encode(None))
    if not samples or not frames:
        raise ServiceValidationError("The file contains no playable audio")
    return frames

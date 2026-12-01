"""Short Home Assistant clips can be decoded into camera speaker audio."""

from io import BytesIO
import unittest
import wave

import av
from homeassistant.exceptions import ServiceValidationError

from custom_components.xiaomi_direct_pilot.xiaomi_direct.speaker_audio import encode_clip


def wav_clip(duration):
    buffer = BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setparams((2, 2, 8000, 0, "NONE", "not compressed"))
        file.writeframes(b"\0" * (8000 * 4 * duration))
    return buffer.getvalue()


class SpeakerAudioTest(unittest.TestCase):
    def test_wav_is_encoded_into_raw_mono_opus_packets(self):
        frames = encode_clip(wav_clip(1), "audio/wav")
        self.assertIn(len(frames), {50, 51})
        decoder = av.CodecContext.create("opus", "r")
        decoder.sample_rate = 48000
        decoder.layout = "mono"
        decoded = decoder.decode(av.Packet(frames[0]))
        self.assertEqual(decoded[0].samples, 960)

    def test_overlong_media_is_rejected(self):
        with self.assertRaisesRegex(ServiceValidationError, "at most 29 seconds"):
            encode_clip(wav_clip(30), "audio/wav")

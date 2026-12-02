"""Constants shared by the Home Assistant platforms."""

DOMAIN = "xiaomi_direct_pilot"
NAME = "Xiaomi Camera Direct"
NATIVE_VIDEO = "native_video"
C201_MODEL = "xiaomi.camera.c201"
C701_MODEL = "chuangmi.camera.079ae2"
C201_AUDIO = "c201_audio"
C701_AUDIO = "c701_audio"
C701_SPEAKER = "c701_speaker"
C201_AUDIO_PROFILE = 2
C302_MODEL = "xiaomi.camera.c302n"
C302_AUDIO = "c302_audio"
C302_SPEAKER = "c302_speaker"
C400_MODEL = "chuangmi.camera.039a04"
C400_AUDIO = "c400_audio"
AW300_MODEL = "mxiang.camera.mod13"
AW300_AUDIO = "aw300_audio"
C400_LOW_RESOLUTION = "c400_low_resolution"
TALKBACK_MODELS = frozenset({C302_MODEL, C701_MODEL})
SPEAKER_OPTIONS = {C302_MODEL: (C302_AUDIO, C302_SPEAKER), C701_MODEL: (C701_AUDIO, C701_SPEAKER)}

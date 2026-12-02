"""Released Xiaomi MIoT properties used by the local camera controls."""

from dataclasses import dataclass

from .const import AW300_MODEL, C201_MODEL, C302_MODEL, C400_MODEL, C701_MODEL
from .xiaomi_direct.miot_lan import C302_SWITCHES


_NIGHT = {0: "off", 1: "on", 2: "auto"}
_NIGHT_INVERTED = {1: "off", 0: "on", 2: "auto"}
_RECORD = {1: "motion", 0: "continuous", 2: "off"}
_RECORD_INVERTED = {1: "motion", 2: "continuous", 0: "off"}
_SD_COMMON = {
    0: "ready", 1: "missing", 2: "not_enough_space", 3: "card_error", 4: "formatting", 5: "ejected",
}
_SD_REPAIR = {**_SD_COMMON, 6: "repairing", 7: "ejecting"}
_SD_EXTENDED = {8: "uninitialized", 9: "too_small", 10: "file_error", 11: "incompatible"}


@dataclass(frozen=True, slots=True)
class ModeProperty:
    address: tuple[int, int]
    values: dict[int, str]


@dataclass(frozen=True, slots=True)
class CameraLanProfile:
    switches: dict[str, tuple[int, int]]
    night: ModeProperty
    recording: ModeProperty
    sd_service: int
    sd_capacity_max: int
    sd_states: dict[int, str]


LAN_PROFILES = {
    C302_MODEL: CameraLanProfile(
        C302_SWITCHES, ModeProperty((2, 3), _NIGHT), ModeProperty((2, 11), _RECORD),
        3, 1 << 31, {**_SD_COMMON, **_SD_EXTENDED},
    ),
    C201_MODEL: CameraLanProfile(
        C302_SWITCHES, ModeProperty((2, 3), _NIGHT), ModeProperty((2, 11), _RECORD_INVERTED),
        3, 1 << 31, {},  # The published C201 profile gives a range without status meanings.
    ),
    C701_MODEL: CameraLanProfile(
        {"camera_enabled": (2, 1), "indicator_light": (3, 1), "ai_motion_detection": (8, 9),
         "human_detection": (8, 8), "pet_detection": (8, 5)},
        ModeProperty((2, 3), _NIGHT_INVERTED), ModeProperty((2, 11), _RECORD_INVERTED),
        4, 1 << 31, {**_SD_REPAIR, **_SD_EXTENDED, 9: "not_enough_space"},
    ),
    C400_MODEL: CameraLanProfile(
        {"camera_enabled": (2, 1), "indicator_light": (3, 1), "motion_detection": (5, 1)},
        ModeProperty((2, 3), _NIGHT_INVERTED), ModeProperty((2, 7), _RECORD),
        4, 1 << 30, _SD_REPAIR,
    ),
    AW300_MODEL: CameraLanProfile(
        {"indicator_light": (4, 1), "motion_detection": (5, 1)},
        # 2.7 appeared in AW300 profile v2. A failed read prevents writes on v1.
        ModeProperty((2, 3), _NIGHT), ModeProperty((2, 7), _RECORD),
        3, 99_999_999_999_999, _SD_COMMON,
    ),
}

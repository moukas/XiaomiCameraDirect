"""Exercise local camera settings readback and failed authentication on a mocked LAN."""

import asyncio
from collections import deque
from dataclasses import dataclass
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from custom_components.xiaomi_direct_pilot import binary_sensor, media_player, motion
from custom_components.xiaomi_direct_pilot.camera import DirectCamera, ATTR_STREAMS, STREAM_DOMAIN
from custom_components.xiaomi_direct_pilot.camera_profiles import LAN_PROFILES
from custom_components.xiaomi_direct_pilot.const import AW300_MODEL, C201_MODEL, C302_MODEL, C400_MODEL, C701_MODEL
from custom_components.xiaomi_direct_pilot.lan_settings import CameraLanSettings
from custom_components.xiaomi_direct_pilot.select import CameraModeSelect
from custom_components.xiaomi_direct_pilot.xiaomi_direct import miot_lan


class CameraSettingsLanTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        self.address = "192.168.3.116"
        self.endpoint = (self.address, 54321)
        self.token = bytes(range(16))
        self.did = 1001
        self.timestamp = 20
        key = miot_lan._digest(self.token)
        self.cipher = Cipher(algorithms.AES128(key), modes.CBC(miot_lan._digest(key + self.token)))
        self.current = True
        self.property_address = (4, 1)
        self.sd_results = None
        self.sd_service = 3
        self.read_code = 0
        self.acknowledge_writes = True
        self.valid_signature = True
        self.calls = []
        self.pending = deque()
        socket = MagicMock()
        patch.object(miot_lan, "socket", SimpleNamespace(AF_INET=2, SOCK_DGRAM=2, socket=socket)).start()
        patch.object(miot_lan, "_TIMEOUT", 0.02).start()

    async def asyncSetUp(self):
        loop = asyncio.get_running_loop()
        patch.object(loop, "sock_sendto", self.send).start()
        patch.object(loop, "sock_recvfrom", self.receive).start()

    async def send(self, sock, packet, endpoint):
        self.assertEqual(endpoint, self.endpoint)
        if len(packet) == 32:
            self.pending.append(miot_lan._HEADER.pack(0x2131, 32, self.did, self.timestamp, bytes(16)))
            return
        request = miot_lan._decode(self.did, self.token, self.cipher, packet)
        method = request["method"]
        self.calls.append(method)
        if self.sd_results is None:
            prop, = request["params"]
            self.assertEqual((prop["did"], prop["siid"], prop["piid"]), (str(self.did), *self.property_address))
            if method == "set_properties":
                self.current = prop["value"]
                if not self.acknowledge_writes:
                    return
            rows = [{**prop, "value": self.current, "code": self.read_code}]
        else:
            self.assertEqual(method, "get_properties")
            self.assertEqual(request["params"], [
                {"did": str(self.did), "siid": self.sd_service, "piid": piid} for piid in range(1, 5)
            ])
            rows = [{"did": str(self.did), "siid": self.sd_service, **row} for row in self.sd_results]
        response = {"id": request["id"], "result": rows}
        reply = miot_lan._encode(self.did, self.timestamp, self.token, self.cipher, response)
        if not self.valid_signature:
            reply = reply[:16] + bytes(16) + reply[32:]
        self.pending.append(reply)

    async def receive(self, sock, size):
        if not self.pending:
            await asyncio.Event().wait()
        return self.pending.popleft(), self.endpoint

    async def indicator(self, target=None):
        return await miot_lan.async_boolean_setting(
            "indicator_light", self.address, "192.168.3.10", "192.168.3.0/24", str(self.did), self.token, target,
        )

    async def test_no_write_when_indicator_is_already_in_requested_state(self):
        self.assertIs(await self.indicator(True), True)
        self.assertEqual(self.calls, ["get_properties"])

    async def test_lost_acknowledgement_is_followed_by_readback_and_no_second_write(self):
        self.acknowledge_writes = False
        self.assertIs(await self.indicator(False), False)
        self.assertEqual(self.calls, ["get_properties", "set_properties", "get_properties"])

    async def test_unauthenticated_read_does_not_trigger_a_write(self):
        self.valid_signature = False
        with self.assertRaises(miot_lan.MiotLanError):
            await self.indicator(False)
        self.assertEqual(self.calls, ["get_properties"])

    async def night_mode(self, target=None):
        self.property_address = (2, 3)
        return await miot_lan.async_night_vision(
            self.address, "192.168.3.10", "192.168.3.0/24", str(self.did), self.token, target,
        )

    async def test_night_vision_gets_and_sets_exact_integer(self):
        self.current = 2
        self.assertEqual(await self.night_mode(), 2)
        self.assertEqual(await self.night_mode(0), 0)
        self.assertEqual(self.calls, ["get_properties", "get_properties", "set_properties", "get_properties"])

    async def test_night_vision_rejects_unknown_mode_and_booleans_before_network(self):
        for value in (True, False, 3, "on"):
            with self.subTest(value=value), self.assertRaises(miot_lan.MiotLanError):
                await self.night_mode(value)
        self.assertEqual(self.calls, [])

    async def test_night_vision_rejects_bad_readback(self):
        self.current = False
        with self.assertRaises(miot_lan.MiotLanError):
            await self.night_mode(1)
        self.assertEqual(self.calls, ["get_properties"])

    async def test_detection_switches_use_their_own_ai_properties(self):
        for setting, address in (("ai_motion_detection", (8, 7)), ("human_detection", (8, 6)),
                                 ("pet_detection", (8, 3))):
            with self.subTest(setting=setting):
                self.property_address = address
                self.current = False
                self.calls.clear()
                self.assertIs(await miot_lan.async_boolean_setting(
                    setting, self.address, "192.168.3.10", "192.168.3.0/24", str(self.did), self.token, True,
                ), True)
                self.assertEqual(self.calls, ["get_properties", "set_properties", "get_properties"])

    async def test_sd_recording_mode_uses_camera_control_property_with_readback(self):
        self.property_address = (2, 11)
        self.current = 1
        route = (self.address, "192.168.3.10", "192.168.3.0/24", str(self.did), self.token)
        for invalid in (False, "continuous", 3):
            with self.subTest(invalid=invalid), self.assertRaises(miot_lan.MiotLanError):
                await miot_lan.async_recording_mode(*route, invalid)
        self.assertEqual(self.calls, [])
        self.assertEqual(await miot_lan.async_recording_mode(*route), 1)
        self.assertEqual(await miot_lan.async_recording_mode(*route, 0), 0)
        self.assertEqual(self.calls, ["get_properties", "get_properties", "set_properties", "get_properties"])

    async def test_sd_read_does_not_infer_values_for_missing_or_invalid_properties(self):
        self.sd_results = [
            {"piid": 1, "code": 0, "value": 3},
            {"piid": 2, "code": 0, "value": 1 << 32},
            {"piid": 3, "code": -4004, "value": 1024},
        ]
        result = await miot_lan.async_read_sd_card(
            self.address, "192.168.3.10", "192.168.3.0/24", str(self.did), self.token,
        )
        self.assertEqual(result, {"status": {"code": 0, "value": 3}, "total": {"code": 0}, "free": {"code": -4004}})
        self.assertEqual(self.calls, ["get_properties"])

    async def test_mode_entities_write_each_models_values_to_its_property(self):
        route = (self.address, "192.168.3.10", "192.168.3.0/24", str(self.did), self.token)

        async def access(operation, value):
            return await operation(*route, value)

        for model, feature, address, option, expected in (
            (C201_MODEL, "recording", (2, 11), "continuous", 2),
            (C701_MODEL, "recording", (2, 11), "off", 0),
            (C400_MODEL, "recording", (2, 7), "continuous", 0),
            (AW300_MODEL, "recording", (2, 7), "continuous", 0),
            (C701_MODEL, "night", (2, 3), "off", 1),
            (C400_MODEL, "night", (2, 3), "on", 0),
        ):
            with self.subTest(model=model, feature=feature):
                self.property_address = address
                self.current = (expected + 1) % 3
                self.calls.clear()
                settings = SimpleNamespace(camera={"name": model, "model": model, "device_id": str(self.did)},
                                           async_access=access)
                selector = CameraModeSelect(settings, feature, "mdi:sd", getattr(LAN_PROFILES[model], feature))
                with patch.object(selector, "async_write_ha_state"):
                    await selector.async_select_option(option)
                self.assertEqual(selector.current_option, option)
                self.assertEqual(self.current, expected)
                self.assertEqual(self.calls, ["get_properties", "set_properties", "get_properties"])

    async def test_old_aw300_recording_property_never_writes_without_valid_read(self):
        profile = LAN_PROFILES[AW300_MODEL].recording
        self.property_address = (2, 7)
        self.read_code = -4004
        with self.assertRaises(miot_lan.MiotLanError):
            await miot_lan.async_mode_property(
                self.address, "192.168.3.10", "192.168.3.0/24", str(self.did), self.token, 0,
                address=profile.address, modes=profile.values,
            )
        self.assertEqual(self.calls, ["get_properties"])

    async def test_c701_card_reads_storage_service_and_keeps_raw_values(self):
        profile = LAN_PROFILES[C701_MODEL]
        self.sd_service = 4
        self.sd_results = [{"piid": 1, "code": 0, "value": 6}, {"piid": 2, "code": 0, "value": 30_000_000}]
        result = await miot_lan.async_read_sd_card(
            self.address, "192.168.3.10", "192.168.3.0/24", str(self.did), self.token,
            service=profile.sd_service, capacity_max=profile.sd_capacity_max,
        )
        self.assertEqual(result, {"status": {"code": 0, "value": 6}, "total": {"code": 0, "value": 30_000_000}})
        self.assertEqual(profile.sd_states[6], "repairing")


class CameraPrivacyTest(unittest.IsolatedAsyncioTestCase):
    async def test_unconfirmed_wake_keeps_media_paused(self):
        settings = CameraLanSettings(None, None, {"model": C302_MODEL})
        handler = AsyncMock()
        await settings.async_bind_privacy_handler(handler)
        requests = []

        async def access(operation, value):
            self.assertEqual(operation.args, ("camera_enabled",))
            handler.assert_awaited_once_with(True)
            requests.append(value)
            if len(requests) == 2:
                raise miot_lan.MiotLanError("Lost readback")
            return value

        with patch.object(settings, "async_access", new=access):
            self.assertIs(await settings.async_access_privacy(True), True)
            with self.assertRaises(miot_lan.MiotLanError):
                await settings.async_access_privacy(False)
            self.assertIs(await settings.async_access_privacy(False), False)
        self.assertEqual(requests, [False, True, True])
        self.assertEqual([call.args for call in handler.await_args_list], [(True,), (False,)])

    async def test_snapshot_started_before_privacy_cannot_return_after_wake(self):
        @dataclass
        class StreamSettings:
            preload_stream: bool = True

        stream_settings = StreamSettings()
        output = MagicMock()
        snapshot_started, snapshot_ready = asyncio.Event(), asyncio.Event()

        async def snapshot(**_kwargs):
            snapshot_started.set()
            await snapshot_ready.wait()
            return b"old frame"

        stream = SimpleNamespace(access_token="old", outputs=lambda: {"hls": output}, stop=AsyncMock(),
                                 dynamic_stream_settings=stream_settings, async_get_image=snapshot)
        media = SimpleNamespace(url="local test media", async_set_paused=AsyncMock())
        camera = DirectCamera("C302", "1001", "xiaomi.camera.c302n", media, 3, lan_settings=object())
        camera.hass = SimpleNamespace(data={STREAM_DOMAIN: {ATTR_STREAMS: [stream]}})
        camera.stream = stream
        with patch.object(camera, "async_create_stream", AsyncMock(return_value=stream)), patch.object(camera, "async_write_ha_state"):
            task = asyncio.create_task(camera.async_camera_image())
            await asyncio.wait_for(snapshot_started.wait(), 1)
            await camera._async_apply_privacy(True)
            self.assertIsNone(await camera.stream_source())
            await camera._async_apply_privacy(False)
            snapshot_ready.set()
            self.assertIsNone(await task)
        self.assertIsNone(stream.access_token)
        self.assertEqual(camera.hass.data[STREAM_DOMAIN][ATTR_STREAMS], [])
        output.cleanup.assert_called_once()
        stream.stop.assert_awaited_once()
        self.assertTrue(stream_settings.preload_stream)
        self.assertFalse(stream.dynamic_stream_settings.preload_stream)


class CameraMotionTest(unittest.IsolatedAsyncioTestCase):
    async def test_entity_stays_on_only_until_the_hold_timer_expires(self):
        camera = {"name": "Test C302", "model": "xiaomi.camera.c302n", "device_id": "1001"}
        entity = motion.CameraMotion(None, camera)
        entity.hass = SimpleNamespace(loop=asyncio.get_running_loop())
        states = []
        cleared = asyncio.Event()

        def capture_state():
            states.append((entity.available, entity.is_on))
            if len(states) == 3:
                cleared.set()

        with patch.object(entity, "async_write_ha_state", side_effect=capture_state):
            with patch.object(motion, "MOTION_HOLD_SECONDS", 0.03):
                entity._sample(False)
                entity._sample(False)
                entity._sample(True)
                entity._sample(True)
                await asyncio.wait_for(cleared.wait(), 1)
        self.assertEqual(states, [(True, False), (True, True), (True, False)])

    async def test_each_active_model_registers_its_own_detection_entities(self):
        cameras = [{"device_id": str(index), "name": model, "model": model}
                   for index, model in enumerate((C302_MODEL, C201_MODEL, C701_MODEL, C400_MODEL, AW300_MODEL))]
        entry = SimpleNamespace(runtime_data=SimpleNamespace(cameras=cameras, settings={}, lan_settings={}))
        add_entities = MagicMock()
        await binary_sensor.async_setup_entry(None, entry, add_entities)
        entities = add_entities.call_args.args[0]
        self.assertEqual(len({entity.unique_id for entity in entities}), 15)
        self.assertEqual(entities[0].unique_id, "xiaomi_direct_c302n_0_motion")
        for index in range(len(cameras)):
            motion_entity, person, animal = entities[index * 3:index * 3 + 3]
            item = cameras[index]
            video = DirectCamera(item["name"], item["device_id"], item["model"], None, 0)
            self.assertEqual(motion_entity._camera_key, video.unique_id)
            if item["model"] == C201_MODEL:
                self.assertEqual(video.unique_id, "xiaomi_direct_c201_1")
            self.assertIs(person._detector, animal._detector)
            self.assertEqual(person._detector._camera_key, motion_entity._camera_key)

    async def test_c701_speaker_requires_both_options_and_never_uses_another_device(self):
        cameras = [{"device_id": "10", "model": C701_MODEL, "name": "C701"},
                   {"device_id": "11", "model": C201_MODEL, "name": "C201"}]
        entry = SimpleNamespace(data={"region": "de"}, options={"c701_audio": ["10", "11"]},
                                runtime_data=SimpleNamespace(cameras=cameras))
        add_entities = MagicMock()
        await media_player.async_setup_entry(None, entry, add_entities)
        add_entities.assert_called_once_with([])
        entry.options["c701_speaker"] = ["10", "11"]
        await media_player.async_setup_entry(None, entry, add_entities)
        speaker, = add_entities.call_args.args[0]
        self.assertEqual(speaker.unique_id, "xiaomi_direct_speaker_10")

    def test_small_local_change_is_detected_while_uniform_exposure_is_ignored(self):
        previous = bytes([50]) * motion._FRAME_SIZE
        exposed = bytearray([85]) * motion._FRAME_SIZE
        self.assertFalse(motion._image_changed(previous, exposed))
        for row in range(24, 32):
            offset = row * motion._FRAME_WIDTH + 30
            exposed[offset:offset + 8] = bytes([135]) * 8
        self.assertTrue(motion._image_changed(previous, exposed))

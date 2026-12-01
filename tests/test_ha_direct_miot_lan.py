"""Exercise C302 local settings readback and failed authentication on a mocked LAN."""

import asyncio
from collections import deque
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from custom_components.xiaomi_direct_pilot import motion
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
        prop, = request["params"]
        self.assertEqual((prop["did"], prop["siid"], prop["piid"]), (str(self.did), *self.property_address))
        if method == "set_properties":
            self.current = prop["value"]
            if not self.acknowledge_writes:
                return
        response = {"id": request["id"], "result": [{**prop, "value": self.current, "code": 0}]}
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


class CameraMotionTest(unittest.IsolatedAsyncioTestCase):
    async def test_entity_stays_on_only_until_the_hold_timer_expires(self):
        camera = {"name": "Test C302", "model": "xiaomi.camera.c302n", "device_id": "1001"}
        entity = motion.CameraMotion(None, SimpleNamespace(camera=camera))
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

    def test_small_local_change_is_detected_while_uniform_exposure_is_ignored(self):
        previous = bytes([50]) * motion._FRAME_SIZE
        exposed = bytearray([85]) * motion._FRAME_SIZE
        self.assertFalse(motion._image_changed(previous, exposed))
        for row in range(24, 32):
            offset = row * motion._FRAME_WIDTH + 30
            exposed[offset:offset + 8] = bytes([135]) * 8
        self.assertTrue(motion._image_changed(previous, exposed))

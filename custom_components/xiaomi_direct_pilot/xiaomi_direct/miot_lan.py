"""Authenticated MIoT LAN access to model-specific camera settings."""

import asyncio
from contextlib import asynccontextmanager
from hashlib import md5
from hmac import compare_digest
from ipaddress import IPv4Address, IPv4Network
import json
import secrets
import socket
from struct import Struct

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .cs2_tcp import CS2Error, validate_lan


_HEADER = Struct(">HHQI16s")
_MAGIC = 0x2131
_PORT = 54321
_TIMEOUT = 4
C302_SWITCHES = {
    "camera_enabled": (2, 1),
    "indicator_light": (4, 1),
    "ai_motion_detection": (8, 7),
    "human_detection": (8, 6),
    "pet_detection": (8, 3),
}
_SD_PROPERTIES = {1: "status", 2: "total", 3: "free", 4: "used"}


class MiotLanError(Exception):
    """The camera's LAN setting could not be verified."""


def _digest(data: bytes) -> bytes:
    # MD5 is part of the MIoT packet and key format.
    return md5(data, usedforsecurity=False).digest()


def _encode(did, timestamp, token, cipher, message):
    data = json.dumps(message, separators=(",", ":")).encode()
    padder = padding.PKCS7(128).padder()
    encryptor = cipher.encryptor()
    body = encryptor.update(padder.update(data) + padder.finalize()) + encryptor.finalize()
    header = _HEADER.pack(_MAGIC, _HEADER.size + len(body), did, timestamp, token)
    return header[:16] + _digest(header + body) + body


def _decode(did, token, cipher, packet):
    if len(packet) <= _HEADER.size or (len(packet) - _HEADER.size) % 16:
        return None
    magic, size, peer, _, signature = _HEADER.unpack_from(packet)
    body = packet[_HEADER.size:]
    if magic != _MAGIC or size != len(packet) or peer != did:
        return None
    if not compare_digest(signature, _digest(packet[:16] + token + body)):
        return None
    decryptor = cipher.decryptor()
    unpadder = padding.PKCS7(128).unpadder()
    try:
        clear = unpadder.update(decryptor.update(body) + decryptor.finalize()) + unpadder.finalize()
        result = json.loads(clear.rstrip(b"\0"))
    except ValueError:
        return None
    return result if isinstance(result, dict) else None


async def async_boolean_setting(setting, camera, source, lan, device_id, token, enabled=None, *, address=None):
    """Read or set one supported switch and return the authenticated readback."""
    return await _async_property(
        camera, source, lan, device_id, token, address or C302_SWITCHES[setting], enabled,
        lambda value: type(value) is bool,
    )


async def async_night_vision(camera, source, lan, device_id, token, mode=None):
    """Read or set the C302 night vision mode as off (0), on (1), or auto (2)."""
    return await async_mode_property(camera, source, lan, device_id, token, mode, address=(2, 3), modes=(0, 1, 2))


async def async_recording_mode(camera, source, lan, device_id, token, mode=None):
    """Read or set the C302 SD recording mode from its MIoT specification."""
    return await async_mode_property(camera, source, lan, device_id, token, mode, address=(2, 11), modes=(0, 1, 2))


async def async_mode_property(camera, source, lan, device_id, token, mode=None, *, address, modes):
    return await _async_property(
        camera, source, lan, device_id, token, address, mode,
        lambda value: type(value) is int and value in modes,
    )


async def async_read_sd_card(camera, source, lan, device_id, token, _value=None, *, service=3, capacity_max=1 << 31):
    """Read the four model-specific SD properties together and retain result codes."""
    async with _async_requests(camera, source, lan, device_id, token) as request:
        rows = await request("get_properties", [
            {"did": device_id, "siid": service, "piid": piid} for piid in _SD_PROPERTIES
        ])
    if not isinstance(rows, list):
        raise MiotLanError("The camera returned an invalid SD status response")
    results = {}
    for row in rows:
        if (not isinstance(row, dict) or row.get("did") != device_id
                or type(row.get("siid")) is not int or row["siid"] != service):
            continue
        piid, code = row.get("piid"), row.get("code")
        if type(piid) is not int or piid not in _SD_PROPERTIES or type(code) is not int:
            continue
        name = _SD_PROPERTIES[piid]
        maximum = 255 if name == "status" else capacity_max
        if name in results:
            raise MiotLanError("The camera returned duplicate SD properties")
        item = results[name] = {"code": code}
        value = row.get("value")
        if code == 0 and type(value) is int and 0 <= value <= maximum:
            item["value"] = value
    return results


@asynccontextmanager
async def _async_requests(camera, source, lan, device_id, token):
    try:
        validate_lan(IPv4Address(camera), IPv4Address(source), IPv4Network(lan))
        did = int(device_id)
        if str(did) != device_id or not 0 < did < 2**64 or len(token) != 16:
            raise ValueError
    except (CS2Error, ValueError):
        raise MiotLanError("The camera's local address or identity is invalid") from None

    loop = asyncio.get_running_loop()
    endpoint = (camera, _PORT)
    key = _digest(token)
    cipher = Cipher(algorithms.AES128(key), modes.CBC(_digest(key + token)))
    probe = b"\x21\x31\x00\x20" + b"\xff" * 12 + b"MDID" + secrets.token_bytes(8) + bytes(4)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind((source, 0))
            sock.setblocking(False)
            async with asyncio.timeout(_TIMEOUT):
                await loop.sock_sendto(sock, probe, endpoint)
                while True:
                    packet, peer = await loop.sock_recvfrom(sock, 1400)
                    if peer != endpoint or len(packet) != _HEADER.size:
                        continue
                    magic, size, reply_did, timestamp, _ = _HEADER.unpack(packet)
                    if magic == _MAGIC and size == len(packet) and reply_did == did:
                        break

            async def request(method, params):
                request_id = secrets.randbelow(2**30 - 1) + 1
                message = {"id": request_id, "method": method, "params": params}
                async with asyncio.timeout(_TIMEOUT):
                    await loop.sock_sendto(sock, _encode(did, timestamp, token, cipher, message), endpoint)
                    while True:
                        packet, peer = await loop.sock_recvfrom(sock, 1400)
                        if peer != endpoint:
                            continue
                        response = _decode(did, token, cipher, packet)
                        if response is not None and response.get("id") == request_id:
                            break
                return response.get("result")

            yield request
    except (OSError, TimeoutError):
        raise MiotLanError("The camera did not confirm the local setting") from None


async def _async_property(camera, source, lan, device_id, token, address, desired, valid):
    if desired is not None and not valid(desired):
        raise MiotLanError("The requested setting value is invalid")

    address = {"siid": address[0], "piid": address[1]}
    async with _async_requests(camera, source, lan, device_id, token) as request:
        async def setting_request(method, **properties):
            rows = await request(method, [{"did": device_id, **address, **properties}])
            if isinstance(rows, list) and len(rows) == 1:
                row = rows[0]
                if isinstance(row, dict) and row.get("did") == device_id and type(row.get("code")) is int and row["code"] == 0:
                    return row
            raise MiotLanError("The camera rejected the local setting request")

        async def read():
            row = await setting_request("get_properties")
            if not valid(row.get("value")) or any(
                type(row.get(key)) is not int or row[key] != value for key, value in address.items()
            ):
                raise MiotLanError("The camera returned an invalid setting value")
            return row["value"]

        current = await read()
        if desired is None or current == desired:
            return current
        try:
            await setting_request("set_properties", value=desired)
        except (MiotLanError, OSError, TimeoutError):
            # A lost acknowledgement is ambiguous. Read back without retrying the write.
            pass
        return await read()

"""Small asynchronous client for the AIR AMP's local volume protocol."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
import json
import math
import re

PORT = 12100
TIMEOUT = 4
MAX_LEVEL = 90
IDENTIFY = b"0599000c0000"
READ_STATE = b"05010008" + b"0607000c0000"


class ProtocolError(Exception):
    """The device did not return a usable AIR AMP reply."""


@dataclass(frozen=True)
class Status:
    volume: int
    maximum: int
    input_id: int

    @property
    def source(self) -> str:
        # Only USB has been confirmed on hardware. K17 input IDs may differ.
        return "USB" if self.input_id == 1 else f"#{self.input_id}"


async def _replies(reader, wanted):
    """Parse split and coalesced frames, ignoring unrelated notifications."""
    result = {}
    async with asyncio.timeout(TIMEOUT):
        for _ in range(32):
            head = (await reader.readexactly(8)).lower()
            if not re.fullmatch(rb"[0-9a-f]{8}", head):
                raise ProtocolError("Invalid response header")
            size = int(head[4:], 16)
            if not 8 <= size <= 16384:
                raise ProtocolError("Invalid response length")
            payload = await reader.readexactly(size - 8)
            if head[:4] in wanted:
                result[head[:4]] = payload
                if result.keys() == wanted:
                    return result
    raise ProtocolError("Missing response")


async def _read_state(reader, writer):
    writer.write(READ_STATE)
    await writer.drain()
    frames = await _replies(reader, {b"a501", b"a607"})
    try:
        config = json.loads(frames[b"a501"])
        volume, maximum = config["currentVolume"], config["maxVolume"]
        raw_input = frames[b"a607"]
    except (ValueError, KeyError, TypeError) as err:
        raise ProtocolError("Invalid configuration") from err
    if (type(volume) is not int or type(maximum) is not int
            or not 0 <= volume <= maximum or not 1 <= maximum <= MAX_LEVEL
            or not re.fullmatch(rb"[0-9a-fA-F]{4}", raw_input)):
        raise ProtocolError("Unexpected volume scale or input")
    return Status(volume, maximum, int(raw_input, 16))


class AirAmp:
    """Use short connections. Never retry a volume write."""

    def __init__(self, host, port=PORT):
        self.host = host
        self.port = port
        self._lock = asyncio.Lock()

    @asynccontextmanager
    async def _session(self):
        async with asyncio.timeout(TIMEOUT):
            reader, writer = await asyncio.open_connection(self.host, self.port)
        try:
            writer.write(IDENTIFY)
            await writer.drain()
            hello = await _replies(reader, {b"a599"})
            if hello[b"a599"] != b"0304":
                raise ProtocolError("Unknown AIR AMP identification")
            yield reader, writer
        finally:
            writer.close()
            try:
                async with asyncio.timeout(1):
                    await writer.wait_closed()
            except OSError:
                pass

    async def read(self):
        return await self._exchange()

    async def set_fraction(self, value):
        if not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError("Expected a volume between zero and one")
        return await self._exchange(fraction=value)

    async def step(self, delta):
        if delta not in (-1, 1):
            raise ValueError("Expected one volume step")
        return await self._exchange(delta=delta)

    async def _exchange(self, *, fraction=None, delta=0):
        async with self._lock, asyncio.timeout(12):
            # Once a write might have reached the device, all further attempts
            # are read-only, even if drain() or the acknowledgement failed.
            pending = None
            for delay in (0, 1, 2):
                if delay:
                    await asyncio.sleep(delay)
                try:
                    async with self._session() as (reader, writer):
                        state = await _read_state(reader, writer)
                        if pending is not None:
                            if state != pending:
                                raise ProtocolError("Volume could not be confirmed after reconnect")
                            return state
                        if fraction is None and not delta:
                            return state
                        if fraction is None:
                            target = max(0, min(state.maximum, state.volume + delta))
                        else:
                            target = round(fraction * state.maximum)
                        if target == state.volume:
                            return state
                        pending = Status(target, state.maximum, state.input_id)
                        writer.write(f"0502000c{target:04x}".encode("ascii"))
                        await writer.drain()
                        ack = await _replies(reader, {b"a502"})
                        if ack[b"a502"].lower() != f"{target:04x}".encode("ascii"):
                            raise ProtocolError("Unexpected volume acknowledgement")
                        actual = await _read_state(reader, writer)
                        if actual != pending:
                            raise ProtocolError("Volume or input changed during verification")
                        return actual
                except (ConnectionError, asyncio.IncompleteReadError):
                    if delay == 2:
                        raise

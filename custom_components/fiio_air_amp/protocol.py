"""Asynchronous local volume, mute and input control for the AIR AMP."""

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, replace
import json
import math
import re

PORT = 12100
TIMEOUT = 4
MAX_LEVEL = 90
IDENTIFY = b"0599000c0000"
READ_STATE = b"05010008" + b"0607000c0000"
# Front panel order on AIR AMP. ID 5 belongs to a different FiiO model.
SOURCES = {
    1: "USB", 2: "Optical", 3: "Coaxial", 4: "Line In",
    6: "Bluetooth", 7: "Streaming", 8: "Local playback",
}


def source_names(language: str) -> dict[int, str]:
    """Localize the receiver controls while preserving input order and IDs."""
    names = SOURCES.copy()
    if language.lower().split("-")[0] == "fr":
        names.update({2: "Optique", 4: "Entrée ligne", 8: "Lecture locale"})
    return names


class ProtocolError(Exception):
    """The device did not return a usable AIR AMP reply."""


class _InputSession(AsyncExitStack):
    """Keep one link for a source change, releasing it on failure or completion."""

    def __init__(self, amp):
        super().__init__()
        self.amp = amp
        self.link = None

    @asynccontextmanager
    async def connect(self):
        if self.link is None:
            self.link = await self.enter_async_context(self.amp._session())
        try:
            yield self.link
        except (ConnectionError, asyncio.IncompleteReadError, TimeoutError):
            self.link = None
            await self.aclose()
            raise


@dataclass(frozen=True)
class Status:
    volume: int
    maximum: int
    input_id: int
    muted: bool | None = None

    @property
    def source(self) -> str:
        return SOURCES.get(self.input_id, f"#{self.input_id}")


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
    mute = config.get("muteMode")
    muted = bool(mute) if type(mute) is int and mute in (0, 1) else None
    return Status(volume, maximum, int(raw_input, 16), muted)


class AirAmp:
    """Serialize full operations, including the readback after a disconnect."""

    def __init__(self, host, port=PORT):
        self.host = host
        self.port = port
        self._lock = asyncio.Lock()
        self._switch_after = 0.0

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
        async with self._lock:
            return await self._exchange()

    async def set_fraction(self, value):
        if not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError("Expected a volume between zero and one")
        async with self._lock:
            return await self._exchange(fraction=value)

    async def step(self, delta):
        if delta not in (-1, 1):
            raise ValueError("Expected one volume step")
        async with self._lock:
            return await self._exchange(delta=delta)

    async def set_muted(self, muted: bool) -> Status:
        if type(muted) is not bool:
            raise ValueError("Expected a boolean mute state")
        async with self._lock:
            return await self._exchange(muted=muted)

    async def select_input(self, input_id: int) -> Status:
        if type(input_id) is not int or input_id not in SOURCES:
            raise ValueError("Unsupported AIR AMP input")
        async with self._lock, _InputSession(self) as batch:
            # Switching inputs can cancel mute. Never restore an old listening
            # level on a new input. A repeated selection leaves volume alone.
            loop = asyncio.get_running_loop()
            if self._switch_after > loop.time():
                await asyncio.sleep(self._switch_after - loop.time())
            before = await self._exchange(batch=batch)
            if before.input_id == input_id:
                return before
            if before.muted is None:
                raise ProtocolError("Cannot verify mute before input change")
            limit = 0 if before.muted else min(before.volume, 1)
            if before.volume > limit:
                await self._exchange(limit=limit, guard=before, batch=batch)
            after = await self._exchange(source=input_id, limit=limit, guard=before, batch=batch)
            if before.muted and not after.muted:
                after = await self._exchange(muted=True, guard=after, batch=batch)
            return after

    async def _exchange(self, *, fraction=None, delta=0, muted=None,
                        source=None, limit=None, guard=None, batch=None):
        async with asyncio.timeout(12):
            # Once a write might have reached the device, all further attempts
            # are read-only, even if drain() or the acknowledgement failed.
            pending = None
            for delay in (0, 1, 2):
                if delay:
                    await asyncio.sleep(delay)
                try:
                    connection = batch.connect() if batch else self._session()
                    async with connection as (reader, writer):
                        state = await _read_state(reader, writer)
                        if pending is not None and source is not None:
                            return self._check_source(state, source, limit, guard)
                        if pending is not None:
                            if state != pending:
                                raise ProtocolError("State could not be confirmed after reconnect")
                            return state
                        if guard is not None and (state.input_id != guard.input_id
                                                  or state.maximum != guard.maximum):
                            raise ProtocolError("Input or volume scale changed externally")
                        if source is not None:
                            if state.volume > limit or state.muted is None:
                                raise ProtocolError("Input change requires low volume and known mute")
                            if state.muted and not guard.muted:
                                raise ProtocolError("Mute was enabled externally during input change")
                            pending = replace(state, input_id=source)
                            self._switch_after = asyncio.get_running_loop().time() + 4
                            writer.write(f"0657000c{source:04x}".encode("ascii"))
                            await writer.drain()
                            await _replies(reader, {b"a607"})
                            await asyncio.sleep(0.7)
                            actual = await _read_state(reader, writer)
                            return self._check_source(actual, source, limit, guard)
                        if muted is not None:
                            if state.muted is None:
                                raise ProtocolError("No reliable mute status")
                            if state.muted == muted:
                                return state
                            pending = replace(state, muted=muted)
                            writer.write(f"0716000c{int(muted):04x}".encode("ascii"))
                            await writer.drain()
                            ack = await _replies(reader, {b"aa04"})
                            if ack[b"aa04"] != f"{int(muted):04x}".encode("ascii"):
                                raise ProtocolError("Unexpected mute acknowledgement")
                            actual = await _read_state(reader, writer)
                            if actual != pending:
                                raise ProtocolError("Mute readback failed")
                            return actual
                        if fraction is None and not delta and limit is None:
                            return state
                        if limit is not None:
                            target = min(state.volume, limit)
                        elif fraction is None:
                            target = max(0, min(state.maximum, state.volume + delta))
                        else:
                            target = round(fraction * state.maximum)
                        if target == state.volume:
                            return state
                        pending = replace(state, volume=target)
                        writer.write(f"0502000c{target:04x}".encode("ascii"))
                        await writer.drain()
                        ack = await _replies(reader, {b"a502"})
                        if ack[b"a502"].lower() != f"{target:04x}".encode("ascii"):
                            raise ProtocolError("Unexpected volume acknowledgement")
                        actual = await _read_state(reader, writer)
                        if (actual.volume, actual.maximum, actual.input_id) != (
                            target, state.maximum, state.input_id
                        ):
                            raise ProtocolError("Volume or input changed during verification")
                        return actual
                except (ConnectionError, asyncio.IncompleteReadError, TimeoutError):
                    if delay == 2:
                        raise

    @staticmethod
    def _check_source(state, source, limit, guard):
        if (state.input_id != source or state.volume > limit
                or state.maximum != guard.maximum or state.muted is None):
            raise ProtocolError("Could not verify input, mute or volume")
        return state

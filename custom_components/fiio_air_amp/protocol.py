"""Asynchronous client for the local control service of the FiiO AIR AMP.

The amplifier listens on TCP 12100 and accepts one client at a time. Frames are
ASCII: a four character command, the total length as four hexadecimal digits,
then the payload. Replies carry the letter "a" as their first character.

Two rules shape this module:

* A command is written once. When its outcome is unclear, only the status is
  read again. The status read from the amplifier is the only accepted proof.
* The connection is reused for a few seconds, because the amplifier needs about
  one second before it accepts the next client.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
import json
import logging
import math
import re
from typing import Any

from .const import DEFAULT_MAX_RISE, DEFAULT_RESTORE_LEVEL

_LOGGER = logging.getLogger(__name__)

PORT = 12100
MODEL_ID = b"0304"
MAX_LEVEL = 90

# Order of the front panel. Code 5 is the balanced input of another model.
SOURCES = {
    1: "USB",
    2: "Optical",
    3: "Coaxial",
    4: "Line In",
    6: "Bluetooth",
    7: "Streaming",
    8: "Local playback",
}
SOURCES_FR = {2: "Optique", 4: "Entrée ligne", 8: "Lecture locale"}
# Inputs whose audio the amplifier decodes itself. The others only carry samples.
METADATA_SOURCES = frozenset({6, 7, 8})

# Codes documented for the FiiO K17, which shares this protocol.
EQUALIZERS = {
    0xFF: "off",
    0x00: "jazz",
    0x01: "rock",
    0x02: "rnb",
    0x03: "hip_hop",
    0x04: "pop",
    0x05: "dance",
    0x06: "classical",
    **{0xA0 + index: f"custom_{index + 1}" for index in range(10)},
}

CONNECT_TIMEOUT = 4.0
REPLY_TIMEOUT = 3.0
OPTIONAL_REPLY_TIMEOUT = 1.0
OPERATION_TIMEOUT = 25.0
IDLE_TIMEOUT = 8.0
RECONNECT_DELAY = 1.1
ATTEMPTS = 3
SWITCH_INTERVAL = 4.0
SWITCH_SETTLE = 0.7
STEP_MAX_AGE = 2.0
GESTURE_WINDOW = 2.0


class ProtocolError(Exception):
    """The device did not return a usable AIR AMP reply."""


LINK_ERRORS = (OSError, EOFError)
COMMUNICATION_ERRORS = (*LINK_ERRORS, ProtocolError)


@dataclass(frozen=True)
class Track:
    """What the amplifier says it is playing."""

    title: str | None = None
    artist: str | None = None
    album: str | None = None
    duration: int | None = None
    playing: bool = False
    service: str | None = None
    paused: bool = False
    cover: str | None = None


@dataclass(frozen=True)
class Status:
    """State read from the amplifier."""

    volume: int
    maximum: int
    input_id: int
    muted: bool | None = None
    firmware: str | None = None
    track: Track | None = None
    equalizer: int | None = None

    @property
    def source(self) -> str:
        """Return the English name of the input."""
        return SOURCES.get(self.input_id, f"#{self.input_id}")


def source_names(language: str) -> dict[int, str]:
    """Return input names in the language of the installation, in panel order."""
    names = dict(SOURCES)
    if language.lower().split("-")[0] == "fr":
        names.update(SOURCES_FR)
    return names


def _frame(command: str, payload: str = "") -> bytes:
    return f"{command}{len(payload) + 8:04x}{payload}".encode("ascii")


def _parse_status(config: bytes, raw_input: bytes) -> tuple[Status, list[str]]:
    try:
        values = json.loads(config)
        volume, maximum = values["currentVolume"], values["maxVolume"]
    except (ValueError, KeyError, TypeError) as err:
        raise ProtocolError("Invalid configuration") from err
    if (
        type(volume) is not int
        or type(maximum) is not int
        or not 1 <= maximum <= MAX_LEVEL
        or not 0 <= volume <= maximum
        or not re.fullmatch(rb"[0-9a-fA-F]{4}", raw_input)
    ):
        raise ProtocolError("Unexpected volume scale or input")
    mute = values.get("muteMode")
    muted = bool(mute) if type(mute) is int and mute in (0, 1) else None
    version = values.get("soc_version")
    firmware = str(version) if type(version) in (int, str) else None
    return Status(volume, maximum, int(raw_input, 16), muted, firmware), sorted(values)


def _parse_track(payload: bytes) -> Track | None:
    """Parse a playback notification. The song is JSON nested in a string."""
    try:
        outer = json.loads(payload)
        song: Any = outer.get("song") or {}
        if isinstance(song, str):
            song = json.loads(song)
        if not isinstance(song, dict):
            return None
    except ValueError, AttributeError:
        return None

    def text(value: Any) -> str | None:
        return value.strip() or None if isinstance(value, str) else None

    duration = song.get("song_duration_time")
    valid = type(duration) in (int, float) and duration > 0
    return Track(
        title=text(song.get("song_name")),
        artist=text(song.get("song_artist_name")),
        album=text(song.get("song_album_name")),
        duration=round(duration / 1000) if valid else None,
        playing=outer.get("state") == 1,
        service=text(outer.get("work_mode")),
    )


class _Link:
    """One TCP session. A background task reads every incoming frame."""

    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        on_frame: Callable[[bytes, bytes], None],
        on_close: Callable[[], None],
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._on_frame = on_frame
        self._on_close = on_close
        self._waiting: dict[bytes, asyncio.Future[bytes]] = {}
        self.closed = False
        self._task = asyncio.create_task(self._read_frames(), name="fiio_air_amp link")

    async def _read_frames(self) -> None:
        error: Exception = ConnectionResetError("Connection closed by the amplifier")
        try:
            while True:
                head = (await self._reader.readexactly(8)).lower()
                if not re.fullmatch(rb"[0-9a-f]{8}", head):
                    raise ProtocolError("Invalid response header")
                size = int(head[4:], 16)
                if not 8 <= size <= 16384:
                    raise ProtocolError("Invalid response length")
                payload = await self._reader.readexactly(size - 8)
                self._on_frame(head[:4], payload)
                waiter = self._waiting.pop(head[:4], None)
                if waiter and not waiter.done():
                    waiter.set_result(payload)
        except ProtocolError as err:
            error = err
        except LINK_ERRORS:
            pass
        finally:
            self._finish(error)

    def _finish(self, error: Exception) -> None:
        if self.closed:
            return
        self.closed = True
        self._writer.close()
        for waiter in self._waiting.values():
            if not waiter.done():
                waiter.set_exception(error)
        self._waiting.clear()
        self._on_close()

    def close(self) -> None:
        """Close the session. Safe to call more than once."""
        self._finish(ConnectionResetError("Connection closed"))
        self._task.cancel()

    async def request(
        self, frame: bytes, *tags: bytes, timeout: float = REPLY_TIMEOUT
    ) -> list[bytes]:
        """Send a frame once and wait for one reply per tag."""
        if self.closed:
            raise ConnectionResetError("Connection closed")
        loop = asyncio.get_running_loop()
        waiters = {tag: loop.create_future() for tag in tags}
        self._waiting.update(waiters)
        try:
            async with asyncio.timeout(timeout):
                self._writer.write(frame)
                await self._writer.drain()
                await asyncio.wait(waiters.values())
            return [waiter.result() for waiter in waiters.values()]
        finally:
            for tag, waiter in waiters.items():
                if self._waiting.get(tag) is waiter:
                    del self._waiting[tag]
                if not waiter.cancel() and not waiter.cancelled():
                    waiter.exception()  # Mark as retrieved.


class AirAmp:
    """Serialize operations and publish only what the amplifier reported."""

    def __init__(self, host: str, port: int = PORT) -> None:
        self.host = host
        self.port = port
        self.max_level = MAX_LEVEL
        self.max_rise = DEFAULT_MAX_RISE
        self.restore_level = DEFAULT_RESTORE_LEVEL
        self.keep_connected = False
        self.read_equalizer = False
        self.listener: Callable[[Status], None] | None = None

        self.state: Status | None = None
        self.config_keys: list[str] = []
        self.connections = 0

        self._lock = asyncio.Lock()
        self._link: _Link | None = None
        self._idle: asyncio.TimerHandle | None = None
        self._ready_at = 0.0
        self._switch_at = 0.0
        self._level_ticket = 0
        self._steps: list[tuple[float, int]] = []
        self._gesture = (-math.inf, 0)
        self._track_source: int | None = None
        self._track_misses = 0

    # Connection

    @asynccontextmanager
    async def _operation(self) -> AsyncIterator[None]:
        async with self._lock:
            if self._idle:
                self._idle.cancel()
                self._idle = None
            try:
                async with asyncio.timeout(OPERATION_TIMEOUT):
                    yield
            finally:
                if self._link and not self.keep_connected:
                    self._idle = asyncio.get_running_loop().call_later(
                        IDLE_TIMEOUT, self.close
                    )

    async def _connect(self) -> _Link:
        if self._link and not self._link.closed:
            return self._link
        loop = asyncio.get_running_loop()
        await asyncio.sleep(max(0.0, self._ready_at - loop.time()))
        async with asyncio.timeout(CONNECT_TIMEOUT):
            reader, writer = await asyncio.open_connection(self.host, self.port)
        self.connections += 1
        link = _Link(reader, writer, self._handle_frame, self._handle_close)
        self._link = link
        try:
            (identity,) = await link.request(_frame("0599", "0000"), b"a599")
        except BaseException:
            link.close()
            raise
        if identity != MODEL_ID:
            link.close()
            raise ProtocolError("Unknown AIR AMP identification")
        return link

    def _handle_close(self) -> None:
        self._link = None
        self._ready_at = asyncio.get_running_loop().time() + RECONNECT_DELAY

    def close(self) -> None:
        """Release the amplifier for another client."""
        if self._idle:
            self._idle.cancel()
            self._idle = None
        if self._link:
            self._link.close()

    def _handle_frame(self, tag: bytes, payload: bytes) -> None:
        """Follow changes that the amplifier reports by itself."""
        state = self.state
        if state is None:
            return
        if tag == b"a202":
            state = replace(state, track=_parse_track(payload))
        elif re.fullmatch(rb"[0-9a-fA-F]{4}", payload):
            value = int(payload, 16)
            if tag == b"a502" and value <= state.maximum:
                state = replace(state, volume=value)
            elif tag == b"a607" and value != state.input_id:
                state = replace(state, input_id=value, track=None)
            elif tag == b"aa04" and value in (0, 1) and state.muted is not None:
                state = replace(state, muted=bool(value))
            elif tag == b"a639":
                state = replace(state, equalizer=value)
        if state != self.state:
            self.state = state
            # During an operation, its verified result is published instead.
            if self.listener and not self._lock.locked():
                self.listener(state)

    # Reading

    async def _status(self) -> Status:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                link = await self._connect()
                config, raw_input = await link.request(
                    _frame("0501") + _frame("0607", "0000"), b"a501", b"a607"
                )
                status, self.config_keys = _parse_status(config, raw_input)
            except LINK_ERRORS as err:
                _LOGGER.debug("Attempt %s failed: %r", attempt, err)
                self.close()
                if attempt == ATTEMPTS:
                    raise
                self._ready_at += RECONNECT_DELAY * (attempt - 1)
            except ProtocolError:
                self.close()
                raise
            else:
                if self.state:
                    same_input = self.state.input_id == status.input_id
                    status = replace(
                        status,
                        track=self.state.track if same_input else None,
                        equalizer=self.state.equalizer,
                    )
                self.state = status
                return status
        raise AssertionError("unreachable")

    async def _optional(self, frame: bytes, tag: bytes) -> bytes | None:
        """Send a read that this model may not implement."""
        if not self._link:
            return None
        try:
            (payload,) = await self._link.request(
                frame, tag, timeout=OPTIONAL_REPLY_TIMEOUT
            )
        except TimeoutError:
            return None
        except (*LINK_ERRORS, ProtocolError):
            self.close()
            return None
        return payload

    async def read(self) -> Status:
        """Read the state, then the optional details."""
        async with self._operation():
            status = await self._status()
            if status.input_id != self._track_source:
                self._track_source, self._track_misses = status.input_id, 0
            if status.input_id in METADATA_SOURCES and self._track_misses < 2:
                reply = await self._optional(_frame("0202"), b"a202")
                self._track_misses = 0 if reply is not None else self._track_misses + 1
            if self.read_equalizer:
                await self._optional(_frame("0639", "0000"), b"a639")
            assert self.state
            return self.state

    # Writing

    async def _write(
        self,
        command: str,
        value: int,
        reply: bytes,
        accepted: Callable[[Status], bool],
        settle: float = 0.0,
    ) -> Status:
        """Write once, then rely on the status alone."""
        link = await self._connect()
        try:
            await link.request(_frame(command, f"{value:04x}"), reply)
        except (*LINK_ERRORS, ProtocolError) as err:
            _LOGGER.debug("Unclear outcome for %s: %r", command, err)
            self.close()
        status = None
        for _ in range(4 if settle else 1):
            await asyncio.sleep(settle)
            status = await self._status()
            if accepted(status):
                return status
        raise ProtocolError(f"The amplifier did not confirm command {command}")

    async def _write_level(self, level: int) -> Status:
        return await self._write(
            "0502", level, b"a502", lambda status: status.volume == level
        )

    async def _write_mute(self, muted: bool) -> Status:
        return await self._write(
            "0716", int(muted), b"aa04", lambda status: status.muted is muted
        )

    def _ceiling(self, status: Status) -> int:
        """Never raise above the limit, but accept a level set on the knob."""
        return max(status.volume, min(self.max_level, status.maximum))

    def _limited_level(self, status: Status, level: int) -> int:
        """Apply the same rise limit to slider changes and optional restores."""
        target = min(level, self._ceiling(status))
        now = asyncio.get_running_loop().time()
        last, base = self._gesture
        if now - last > GESTURE_WINDOW:
            base = status.volume
        base = min(base, status.volume)
        self._gesture = (now, base)
        if self.max_rise and target > status.volume:
            return max(status.volume, min(target, base + self.max_rise))
        return target

    async def set_level(self, level: int) -> Status | None:
        """Set an absolute level. Return None when a newer request replaced it."""
        if type(level) is not int or level < 0:
            raise ValueError("Expected a positive level")
        self._level_ticket += 1
        ticket = self._level_ticket
        async with self._operation():
            if ticket != self._level_ticket:
                return None
            status = await self._status()
            if ticket != self._level_ticket:
                return None
            target = self._limited_level(status, level)
            if target == status.volume:
                return status
            return await self._write_level(target)

    async def set_fraction(self, value: float) -> Status | None:
        """Set a level between 0 and 1 on the scale of the amplifier."""
        if not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError("Expected a volume between zero and one")
        maximum = self.state.maximum if self.state else (await self.read()).maximum
        return await self.set_level(round(value * maximum))

    async def step(self, delta: int) -> Status | None:
        """Move by a few levels. Presses that arrive together become one write."""
        if type(delta) is not int or not 1 <= abs(delta) <= 10:
            raise ValueError("Expected one to ten levels")
        loop = asyncio.get_running_loop()
        self._steps.append((loop.time(), delta))
        async with self._operation():
            if not self._steps:
                return None
            status = await self._status()
            now = loop.time()
            # A late press must not raise the volume after the button is released.
            total = sum(d for t, d in self._steps if d < 0 or now - t <= STEP_MAX_AGE)
            self._steps.clear()
            target = max(0, min(self._ceiling(status), status.volume + total))
            if target == status.volume:
                return status
            return await self._write_level(target)

    async def set_muted(self, muted: bool) -> Status:
        """Use the native mute of the amplifier."""
        if type(muted) is not bool:
            raise ValueError("Expected a boolean mute state")
        async with self._operation():
            status = await self._status()
            if status.muted is None:
                raise ProtocolError("No reliable mute status")
            if status.muted != muted:
                status = await self._write_mute(muted)
            return status

    async def select_input(self, input_id: int) -> Status:
        """Switch at level 1 or lower, using zero if the input was muted."""
        if type(input_id) is not int or input_id not in SOURCES:
            raise ValueError("Unsupported AIR AMP input")
        async with self._operation():
            # The knob may change while a second switch is waiting.
            loop = asyncio.get_running_loop()
            await asyncio.sleep(max(0.0, self._switch_at - loop.time()))
            before = await self._status()
            if before.input_id == input_id:
                return before
            if before.muted is None:
                raise ProtocolError("Cannot verify mute before input change")
            # Changing the input cancels the mute on the tested amplifier.
            low = 0 if before.muted else min(before.volume, 1)
            if before.volume > low:
                await self._write_level(low)
            self._switch_at = loop.time() + SWITCH_INTERVAL
            after = await self._write(
                "0657",
                input_id,
                b"a607",
                lambda status: status.input_id == input_id,
                settle=SWITCH_SETTLE,
            )
            if after.volume > low:
                raise ProtocolError("The volume rose during the input change")
            if before.muted:
                if not after.muted:
                    after = await self._write_mute(True)
                # Never queue a volume increase for a later unmute.
                return after
            if self.restore_level and after.muted is False and after.volume == low:
                target = self._limited_level(after, before.volume)
                if target > after.volume:
                    after = await self._write_level(target)
            return after

    async def set_equalizer(self, code: int) -> Status:
        """Select an equalizer preset."""
        if type(code) is not int or code not in EQUALIZERS:
            raise ValueError("Unknown equalizer")
        async with self._operation():
            await self._status()
            link = await self._connect()
            try:
                await link.request(_frame("0690", f"{code:04x}"), b"a639")
            except LINK_ERRORS:
                self.close()
            await self._status()
            reply = await self._optional(_frame("0639", "0000"), b"a639")
            if reply is None or reply.lower() != f"{code:04x}".encode("ascii"):
                raise ProtocolError("The amplifier did not confirm the equalizer")
            assert self.state
            return self.state

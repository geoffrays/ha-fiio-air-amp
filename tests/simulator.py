"""Loopback amplifier. It accepts one client and rests after each session."""

import asyncio
import json


def frame(tag: str, payload: str) -> bytes:
    """Build a reply with the letter case used by the device."""
    data = payload.encode()
    return f"{tag}{len(data) + 8:04X}".encode() + data


class Simulator:
    """Reproduce the behaviour observed on the amplifier and on the K17."""

    def __init__(self) -> None:
        self.volume = 30
        self.maximum = 90
        self.mute: object = 0
        self.input = 1
        self.identity = "0304"
        self.equalizer: int | None = None
        self.track: dict | None = None
        self.rest = 0.0
        self.faults: dict[str, str] = {}
        self.raw_status: bytes | None = None
        self.writes: list[tuple[str, int]] = []
        self.requests: list[str] = []
        self.sessions = 0
        self.refused = 0
        self.errors: list[str] = []
        self._writer: asyncio.StreamWriter | None = None
        self._free_at = 0.0
        self._server: asyncio.Server | None = None

    async def start(self) -> int:
        """Listen on a free port."""
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        return self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """Stop listening and drop the client."""
        if self._server:
            self._server.close()
        self.drop()
        await asyncio.sleep(0.01)

    def drop(self) -> None:
        """Cut the current session."""
        if self._writer:
            self._writer.transport.abort()

    def push(self, tag: str, payload: str) -> None:
        """Send a notification that nobody asked for."""
        assert self._writer
        self._writer.write(frame(tag, payload))

    async def _serve(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        loop = asyncio.get_running_loop()
        if self._writer or loop.time() < self._free_at:
            self.refused += 1
            writer.transport.abort()
            return
        self._writer = writer
        self.sessions += 1
        try:
            while True:
                head = (await reader.readexactly(8)).decode()
                payload = (await reader.readexactly(int(head[4:], 16) - 8)).decode()
                if not await self._answer(writer, head[:4], payload):
                    return
        except asyncio.IncompleteReadError, ConnectionError:
            pass
        finally:
            self._writer = None
            self._free_at = loop.time() + self.rest
            writer.close()

    async def _answer(self, writer, command: str, payload: str) -> bool:
        self.requests.append(command)
        fault = self.faults.get(command)
        if fault == "drop_before":
            del self.faults[command]
            return False
        value = int(payload, 16) if payload else 0
        reply = b""
        if command == "0599":
            reply = frame("A599", self.identity)
        elif command == "0501":
            status = {
                "currentVolume": self.volume,
                "maxVolume": self.maximum,
                "muteMode": self.mute,
                "soc_version": 124,
            }
            reply = self.raw_status or frame("a501", json.dumps(status))
        elif command == "0607":
            reply = frame("a607", f"{self.input:04X}")
        elif command == "0202":
            if self.track is not None:
                reply = frame("a202", json.dumps(self.track))
        elif command == "0639":
            if self.equalizer is not None:
                reply = frame("a639", f"{self.equalizer:04X}")
        elif command in ("0502", "0716", "0657", "0690"):
            self.writes.append((command, value))
            if fault != "ignore":
                if command == "0502":
                    self.volume = value
                elif command == "0716":
                    self.mute = value
                elif command == "0690":
                    self.equalizer = value
                else:
                    self.input, self.mute = value, 0
                    if fault == "loud":
                        self.volume = 40
            if fault == "drop_after":
                return False
            tag = {"0502": "a502", "0716": "aa04", "0657": "a607", "0690": "a639"}
            reply = frame("a60a", "000C") + frame(tag[command], payload.upper())
        else:
            self.errors.append(command)
            return False
        # Split the reply, as a network may do.
        writer.write(reply[:3])
        await writer.drain()
        await asyncio.sleep(0)
        writer.write(reply[3:])
        await writer.drain()
        return True

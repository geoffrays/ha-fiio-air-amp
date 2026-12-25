"""Loopback-only tests with a simulated AIR AMP. No hardware necessary."""

import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "protocol", ROOT / "custom_components/fiio_air_amp/protocol.py"
)
protocol = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = protocol
spec.loader.exec_module(protocol)


def reply(tag, data):
    return tag + f"{len(data) + 8:04X}".encode() + data


class ProtocolTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.volume = 30
        self.maximum = 90
        self.identity = b"0304"
        self.input_code = b"0001"
        self.mode = "normal"
        self.writes = []
        self.errors = []
        self.tasks = set()
        self.connections = 0
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        self.client = protocol.AirAmp("127.0.0.1", self.server.sockets[0].getsockname()[1])

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()
        if self.tasks:
            await asyncio.wait_for(asyncio.gather(*self.tasks), 2)
        self.assertEqual(self.errors, [])

    async def handle(self, reader, writer):
        self.tasks.add(asyncio.current_task())
        self.connections += 1
        try:
            while True:
                head = await reader.readexactly(8)
                payload = await reader.readexactly(int(head[4:], 16) - 8)
                if head == b"0599000c":
                    if self.mode == "drop_first" and self.connections == 1:
                        return
                    response = reply(b"A599", self.identity)
                elif head == b"05010008":
                    if self.mode == "bad":
                        writer.write(b"a5010003")
                        return
                    if self.mode == "short":
                        writer.write(b"a5010052{}")
                        return
                    data = json.dumps({"currentVolume": self.volume,
                                       "maxVolume": self.maximum}).encode()
                    response = reply(b"a60a", b"0010") + reply(b"a501", data)
                elif head == b"0607000c":
                    response = reply(b"a607", self.input_code)
                elif head == b"0502000c":
                    target = int(payload, 16)
                    self.writes.append(target)
                    if self.mode != "stale":
                        self.volume = target
                    if self.mode in ("disconnect", "lost_write"):
                        if self.mode == "lost_write":
                            self.volume = 30
                        return
                    response = reply(b"a502", b"0000" if self.mode == "wrong" else payload.upper())
                else:
                    self.errors.append(head)
                    return
                writer.write(response[:3])
                await writer.drain()
                await asyncio.sleep(0)
                writer.write(response[3:])
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        except Exception as exc:
            self.errors.append(repr(exc))
        finally:
            writer.close()
            self.tasks.discard(asyncio.current_task())

    async def test_poll_tracks_external_changes_without_writes(self):
        self.assertEqual(await self.client.read(), protocol.Status(30, 90, 1))
        self.volume = 31
        self.input_code = b"0007"
        state = await self.client.read()
        self.assertEqual((state.volume, state.source), (31, "#7"))
        self.assertEqual(self.writes, [])

    async def test_one_step_and_set_level(self):
        self.assertEqual((await self.client.step(-1)).volume, 29)
        self.assertEqual((await self.client.step(1)).volume, 30)
        self.assertEqual((await self.client.set_fraction(0.5)).volume, 45)
        self.assertEqual(self.writes, [29, 30, 45])

    async def test_step_is_based_on_current_device_volume(self):
        await self.client.read()
        self.volume = 11
        await self.client.step(1)
        self.assertEqual(self.writes, [12])

    async def test_no_write_at_limits(self):
        self.volume = 0
        await self.client.step(-1)
        self.volume = self.maximum
        await self.client.step(1)
        self.assertEqual(self.writes, [])

    async def test_invalid_fraction(self):
        for value in (float("nan"), -0.01, 1.01, float("inf")):
            with self.assertRaises(ValueError):
                await self.client.set_fraction(value)
        self.assertEqual(self.writes, [])

    async def test_unrecognized_device_never_gets_a_write(self):
        self.identity = b"0000"
        with self.assertRaises(protocol.ProtocolError):
            await self.client.step(1)
        self.assertEqual(self.writes, [])

    async def test_unexpected_scale_or_volume(self):
        for self.maximum, self.volume in [(91, 1), (0, 0), (90, 99), (90, -1), (90, True)]:
            with self.assertRaises(protocol.ProtocolError):
                await self.client.step(1)
        self.assertEqual(self.writes, [])

    async def test_bad_frame(self):
        self.mode = "bad"
        with self.assertRaises(protocol.ProtocolError):
            await self.client.read()

    async def test_truncated_reply(self):
        self.mode = "short"
        with self.assertRaises(EOFError):
            await self.client.step(1)
        self.assertEqual(self.writes, [])

    async def test_no_replay_after_lost_ack(self):
        self.mode = "disconnect"
        state = await self.client.step(1)
        self.assertEqual(state.volume, 31)
        self.assertEqual(self.connections, 2)
        self.assertEqual(self.writes, [31])

    async def test_unconfirmed_write_is_not_replayed(self):
        self.mode = "lost_write"
        with self.assertRaises(protocol.ProtocolError):
            await self.client.step(1)
        self.assertEqual(self.connections, 2)
        self.assertEqual(self.writes, [31])

    async def test_early_eof_reopens_for_poll(self):
        self.mode = "drop_first"
        self.assertEqual((await self.client.read()).volume, 30)
        self.assertEqual(self.connections, 2)
        self.assertEqual(self.writes, [])

    async def test_reset_before_third_command_reloads_volume(self):
        await self.client.step(-1)
        await self.client.step(1)
        original = protocol._read_state
        async def reset_once(*args):
            if self.connections == 3:
                self.volume = 24
                raise ConnectionResetError(104, "Connection reset by peer")
            return await original(*args)
        with patch.object(protocol, "_read_state", reset_once):
            state = await self.client.step(1)
        self.assertEqual(state.volume, 25)
        self.assertEqual(self.writes, [29, 30, 25])

    async def test_reset_after_write_does_not_repeat_step(self):
        original = protocol._read_state
        async def reset_during_verification(*args):
            if self.writes and self.connections == 1:
                raise ConnectionResetError(104, "Connection reset by peer")
            return await original(*args)
        with patch.object(protocol, "_read_state", reset_during_verification):
            state = await self.client.step(-1)
        self.assertEqual(state.volume, 29)
        self.assertEqual(self.writes, [29])

    async def test_persistent_reset_has_bounded_retries(self):
        with patch.object(protocol, "_read_state", side_effect=ConnectionResetError):
            with self.assertRaises(ConnectionResetError):
                await self.client.step(1)
        self.assertEqual(self.connections, 3)
        self.assertEqual(self.writes, [])

    async def test_wrong_ack(self):
        self.mode = "wrong"
        with self.assertRaises(protocol.ProtocolError):
            await self.client.step(1)
        self.assertEqual(self.writes, [31])

    async def test_stale_readback(self):
        self.mode = "stale"
        with self.assertRaises(protocol.ProtocolError):
            await self.client.step(-1)
        self.assertEqual(self.writes, [29])

    async def test_serializes_parallel_steps(self):
        await asyncio.gather(self.client.step(1), self.client.step(1))
        self.assertEqual(self.writes, [31, 32])

    async def test_recovers_from_refusal_before_any_write(self):
        connect = asyncio.open_connection
        attempts = 0

        async def open_once(*args):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise ConnectionRefusedError
            return await connect(*args)

        with patch.object(asyncio, "open_connection", open_once):
            result = await self.client.step(-1)
        self.assertEqual(result.volume, 29)
        self.assertEqual(attempts, 2)
        self.assertEqual(self.writes, [29])

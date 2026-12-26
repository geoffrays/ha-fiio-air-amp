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
        self.mute = 0
        self.commands = []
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
                    data = json.dumps({"currentVolume": self.volume, "muteMode": self.mute,
                                       "maxVolume": self.maximum}).encode()
                    response = reply(b"a60a", b"0010") + reply(b"a501", data)
                elif head == b"0607000c":
                    response = reply(b"a607", self.input_code)
                elif head == b"0502000c":
                    target = int(payload, 16)
                    self.commands.append(("volume", target))
                    self.writes.append(target)
                    if self.mode != "stale":
                        self.volume = target
                    if self.mode in ("disconnect", "lost_write"):
                        if self.mode == "lost_write":
                            self.volume = 30
                        return
                    response = reply(b"a502", b"0000" if self.mode == "wrong" else payload.upper())
                elif head == b"0716000c":
                    self.commands.append(("mute", int(payload, 16)))
                    if self.mode != "mute_ignored":
                        self.mute = int(payload, 16)
                    if self.mode == "lost_mute_ack":
                        return
                    response = reply(b"aa04", payload)
                elif head == b"0657000c":
                    self.commands.append(("source", int(payload, 16)))
                    if self.mode != "input_ignored":
                        self.input_code = payload
                        self.mute = 0
                    if self.mode == "lost_input_ack":
                        return
                    response = reply(b"aa04", b"0000") + reply(b"a607", payload)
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
        self.assertEqual(await self.client.read(), protocol.Status(30, 90, 1, False))
        self.volume = 31
        self.input_code = b"0005"
        state = await self.client.read()
        self.assertEqual((state.volume, state.source), (31, "#5"))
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

    async def test_native_mute_and_unmute_leave_volume_alone(self):
        self.assertTrue((await self.client.set_muted(True)).muted)
        self.assertTrue((await self.client.set_muted(True)).muted)
        self.assertFalse((await self.client.set_muted(False)).muted)
        self.assertEqual(self.volume, 30)
        self.assertEqual(self.commands, [("mute", 1), ("mute", 0)])

    async def test_unknown_mute_status_disables_new_writes(self):
        for value in (None, "0", 3, True):
            self.mute = value
            self.assertIsNone((await self.client.read()).muted)
            with self.assertRaises(protocol.ProtocolError):
                await self.client.set_muted(False)
            with self.assertRaises(protocol.ProtocolError):
                await self.client.select_input(2)
        self.assertEqual(self.commands, [])

    async def test_invalid_requests_never_connect(self):
        for invalid in (5, 9, 0, True, "USB"):
            with self.assertRaises(ValueError):
                await self.client.select_input(invalid)
        with self.assertRaises(ValueError):
            await self.client.set_muted("off")
        self.assertEqual(self.connections, 0)

    async def test_mute_ack_is_not_enough(self):
        self.mode = "mute_ignored"
        with self.assertRaises(protocol.ProtocolError):
            await self.client.set_muted(True)
        self.assertEqual(self.commands, [("mute", 1)])

    async def test_mute_lost_ack_verified_without_replay(self):
        self.mode = "lost_mute_ack"
        self.assertTrue((await self.client.set_muted(True)).muted)
        self.assertEqual(self.commands, [("mute", 1)])

    def test_localized_labels_keep_hardware_order(self):
        names = protocol.source_names("fr-FR")
        self.assertEqual(list(names), [1, 2, 3, 4, 6, 7, 8])
        self.assertEqual(list(names.values()), [
            "USB", "Optique", "Coaxial", "Entrée ligne", "Bluetooth", "Streaming", "Lecture locale"
        ])
        self.assertEqual(protocol.source_names("en")[2], "Optical")
        self.assertEqual(protocol.source_names("fr"), names)

    async def test_seven_sources_round_trip_at_zero(self):
        self.volume = 0
        for code, name in [(2, "Optical"), (3, "Coaxial"), (4, "Line In"),
                           (6, "Bluetooth"), (7, "Streaming"), (8, "Local playback"), (1, "USB")]:
            with self.subTest(code=code):
                self.client._switch_after = 0
                state = await self.client.select_input(code)
                self.assertEqual((state.source, state.volume), (name, 0))
                self.assertEqual(self.commands, [("source", code)])
                self.commands.clear()

    async def test_input_switch_reduces_before_changing(self):
        result = await self.client.select_input(2)
        self.assertEqual(self.commands, [("volume", 1), ("source", 2)])
        self.assertEqual((result.source, result.volume, result.muted), ("Optical", 1, False))

    async def test_input_switch_while_muted(self):
        self.mute = 1
        self.input_code = b"0002"
        result = await self.client.select_input(1)
        self.assertEqual(self.commands, [("volume", 0), ("source", 1), ("mute", 1)])
        self.assertEqual((result.source, result.volume, result.muted), ("USB", 0, True))
        self.assertEqual(self.connections, 1)

    async def test_same_input_keeps_volume_and_mute(self):
        self.mute = 1
        self.assertEqual(await self.client.select_input(1), protocol.Status(30, 90, 1, True))
        self.assertEqual(self.commands, [])

    async def test_switch_never_increases_zero_volume(self):
        self.volume = 0
        await self.client.select_input(2)
        self.assertEqual(self.commands, [("source", 2)])

    async def test_no_switch_after_failed_attenuation(self):
        self.mode = "stale"
        with self.assertRaises(protocol.ProtocolError):
            await self.client.select_input(2)
        self.assertEqual(self.commands, [("volume", 1)])

    async def test_lost_input_ack_rechecks_without_replay(self):
        self.mode = "lost_input_ack"
        self.assertEqual((await self.client.select_input(2)).input_id, 2)
        self.assertEqual(self.commands, [("volume", 1), ("source", 2)])

    async def test_reject_input_ack_without_state_change(self):
        self.mode = "input_ignored"
        with self.assertRaises(protocol.ProtocolError):
            await self.client.select_input(2)
        self.assertEqual(self.commands, [("volume", 1), ("source", 2)])

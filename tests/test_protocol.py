"""Client against a simulated amplifier."""

import asyncio
import json

import pytest

from custom_components.fiio_air_amp import protocol
from custom_components.fiio_air_amp.protocol import ProtocolError, Track

VOLUME, MUTE, INPUT = "0502", "0716", "0657"


async def test_read_never_writes(amp, simulator) -> None:
    status = await amp.read()
    assert (status.volume, status.maximum, status.source) == (30, 90, "USB")
    assert (status.muted, status.firmware) == (False, "124")
    assert simulator.writes == []


async def test_connection_is_reused_then_released(amp, simulator, monkeypatch) -> None:
    monkeypatch.setattr(protocol, "IDLE_TIMEOUT", 0.05)
    await amp.read()
    await amp.step(1)
    assert simulator.sessions == 1
    await asyncio.sleep(0.1)
    assert simulator._writer is None
    await amp.read()
    assert simulator.sessions == 2


async def test_keep_connected(amp, simulator, monkeypatch) -> None:
    monkeypatch.setattr(protocol, "IDLE_TIMEOUT", 0.02)
    amp.keep_connected = True
    await amp.read()
    await asyncio.sleep(0.1)
    await amp.read()
    assert simulator.sessions == 1


async def test_waits_for_the_amplifier_between_sessions(amp, simulator) -> None:
    simulator.rest = 0.045
    await amp.read()
    amp.close()
    await amp.read()
    assert (simulator.sessions, simulator.refused) == (2, 0)


async def test_recovers_from_another_client(amp, simulator) -> None:
    _, writer = await asyncio.open_connection("127.0.0.1", amp.port)
    await asyncio.sleep(0.01)
    asyncio.get_running_loop().call_later(0.03, writer.close)
    assert (await amp.read()).volume == 30
    assert simulator.refused >= 1


async def test_gives_up_after_bounded_attempts(amp, simulator) -> None:
    await simulator.stop()
    with pytest.raises(OSError):
        await amp.step(1)


@pytest.mark.parametrize(
    ("maximum", "volume"), [(91, 1), (0, 0), (90, 99), (90, -1), (90, True)]
)
async def test_unexpected_scale_blocks_writes(amp, simulator, maximum, volume) -> None:
    simulator.maximum, simulator.volume = maximum, volume
    with pytest.raises(ProtocolError):
        await amp.step(1)
    assert simulator.writes == []


async def test_other_device_never_gets_a_write(amp, simulator) -> None:
    simulator.identity = "0302"
    with pytest.raises(ProtocolError):
        await amp.step(1)
    assert simulator.requests == ["0599"]


@pytest.mark.parametrize(
    "raw", [b"a5010003", b"zzzz0010", b"a501000A{}", b"a501000Bnul"]
)
async def test_invalid_frames(amp, simulator, raw) -> None:
    simulator.raw_status = raw
    with pytest.raises(ProtocolError):
        await amp.read()


async def test_absolute_and_relative_levels(amp, simulator) -> None:
    assert (await amp.step(-1)).volume == 29
    assert (await amp.step(3)).volume == 32
    assert (await amp.set_fraction(0.5)).volume == 45
    assert simulator.writes == [(VOLUME, 29), (VOLUME, 32), (VOLUME, 45)]


async def test_step_uses_the_level_of_the_amplifier(amp, simulator) -> None:
    await amp.read()
    simulator.volume = 11
    assert (await amp.step(1)).volume == 12


async def test_no_write_at_the_ends(amp, simulator) -> None:
    simulator.volume = 0
    await amp.step(-1)
    simulator.volume = 90
    await amp.step(1)
    assert simulator.writes == []


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -0.01, 1.01])
async def test_invalid_fraction(amp, value) -> None:
    with pytest.raises(ValueError):
        await amp.set_fraction(value)


async def test_invalid_requests_never_connect(amp, simulator) -> None:
    for call in (
        amp.select_input(5),
        amp.select_input(True),
        amp.set_muted("off"),
        amp.step(0),
        amp.step(11),
        amp.set_level(-1),
    ):
        with pytest.raises(ValueError):
            await call
    assert simulator.sessions == 0


async def test_limit_applies_to_every_command(amp, simulator) -> None:
    amp.max_level = 40
    assert (await amp.set_level(90)).volume == 40
    assert (await amp.step(5)).volume == 40
    assert simulator.writes == [(VOLUME, 40)]


async def test_level_above_limit_can_only_go_down(amp, simulator) -> None:
    amp.max_level = 40
    simulator.volume = 70
    assert (await amp.step(1)).volume == 70
    assert (await amp.set_level(60)).volume == 60
    assert (await amp.step(-1)).volume == 59


async def test_rise_is_limited_for_a_whole_gesture(amp, simulator) -> None:
    amp.max_rise = 20
    for target in (60, 80, 90):
        await amp.set_level(target)
    assert simulator.volume == 50
    amp._gesture = (amp._gesture[0] - 10, amp._gesture[1])
    assert (await amp.set_level(90)).volume == 70


async def test_lowering_is_never_limited(amp, simulator) -> None:
    amp.max_rise = 5
    simulator.volume = 90
    assert (await amp.set_level(3)).volume == 3


async def test_slider_keeps_only_the_last_position(amp, simulator) -> None:
    results = await asyncio.gather(*(amp.set_level(v) for v in (31, 32, 33, 34, 28)))
    assert results[:4] == [None] * 4
    assert simulator.writes == [(VOLUME, 28)]


async def test_presses_are_grouped(amp, simulator) -> None:
    await asyncio.gather(*(amp.step(1) for _ in range(5)))
    assert simulator.writes == [(VOLUME, 35)]


async def test_late_presses_do_not_raise_the_volume(
    amp, simulator, monkeypatch
) -> None:
    monkeypatch.setattr(protocol, "STEP_MAX_AGE", 0.02)
    async with amp._lock:
        late = asyncio.gather(amp.step(1), amp.step(1))
        await asyncio.sleep(0.05)
    await late
    assert simulator.writes == []
    async with amp._lock:
        late = asyncio.gather(amp.step(-1), amp.step(-1))
        await asyncio.sleep(0.05)
    await late
    assert simulator.volume == 28


async def test_long_press_stops_on_release(amp, simulator) -> None:
    """Ten presses with a slow amplifier must not continue afterwards."""
    simulator.rest = 0.045
    await amp.read()
    amp.close()

    async def press(index: int) -> None:
        await asyncio.sleep(index * 0.005)
        await amp.step(1)

    await asyncio.gather(*(press(i) for i in range(10)))
    assert simulator.volume == 40
    assert len(simulator.writes) <= 4


@pytest.mark.parametrize("command", [VOLUME, MUTE, INPUT])
async def test_lost_reply_is_checked_without_repeating(amp, simulator, command) -> None:
    simulator.volume = 1
    simulator.faults[command] = "drop_after"
    if command == VOLUME:
        assert (await amp.step(1)).volume == 2
    elif command == MUTE:
        assert (await amp.set_muted(True)).muted
    else:
        assert (await amp.select_input(2)).input_id == 2
    assert len(simulator.writes) == 1


@pytest.mark.parametrize("command", [VOLUME, MUTE, INPUT])
async def test_ignored_command_is_reported_once(amp, simulator, command) -> None:
    simulator.volume = 1
    simulator.faults[command] = "ignore"
    call = {
        VOLUME: lambda: amp.step(1),
        MUTE: lambda: amp.set_muted(True),
        INPUT: lambda: amp.select_input(2),
    }[command]
    with pytest.raises(ProtocolError):
        await call()
    assert len(simulator.writes) == 1


async def test_drop_before_status_is_retried(amp, simulator) -> None:
    simulator.faults["0501"] = "drop_before"
    assert (await amp.step(1)).volume == 31
    assert simulator.sessions == 2


async def test_native_mute_keeps_the_volume(amp, simulator) -> None:
    assert (await amp.set_muted(True)).muted
    assert (await amp.set_muted(True)).muted
    assert not (await amp.set_muted(False)).muted
    assert simulator.writes == [(MUTE, 1), (MUTE, 0)]
    assert simulator.volume == 30


@pytest.mark.parametrize("value", [None, "0", 3, True])
async def test_unknown_mute_blocks_mute_and_input(amp, simulator, value) -> None:
    simulator.mute = value
    assert (await amp.read()).muted is None
    for call in (amp.set_muted(False), amp.select_input(2)):
        with pytest.raises(ProtocolError):
            await call
    assert simulator.writes == []


@pytest.mark.parametrize("start", [0, 1, 30, 70, 90])
async def test_input_change_stays_quiet_by_default(amp, simulator, start) -> None:
    simulator.volume = start
    status = await amp.select_input(2)
    assert (status.volume, status.muted) == (min(start, 1), False)
    expected = [(VOLUME, 1)] if start > 1 else []
    assert simulator.writes == [*expected, (INPUT, 2)]


async def test_input_change_can_restore_with_explicit_opt_in(amp, simulator) -> None:
    amp.restore_level = True
    amp.max_rise = 0
    status = await amp.select_input(2)
    assert (status.input_id, status.volume, status.muted) == (2, 30, False)
    assert simulator.writes == [(VOLUME, 1), (INPUT, 2), (VOLUME, 30)]


async def test_restoration_shares_the_slider_rise_budget(amp, simulator) -> None:
    amp.restore_level = True
    amp.max_rise = 20
    simulator.volume = 70
    assert (await amp.select_input(2)).volume == 21
    assert (await amp.set_level(70)).volume == 21
    assert simulator.writes == [(VOLUME, 1), (INPUT, 2), (VOLUME, 21)]


async def test_restored_level_respects_the_limit(amp, simulator) -> None:
    amp.restore_level = True
    amp.max_rise = 0
    amp.max_level = 25
    assert (await amp.select_input(2)).volume == 25


@pytest.mark.parametrize("restore", [False, True])
async def test_input_change_while_muted_stays_muted(amp, simulator, restore) -> None:
    amp.restore_level = restore
    simulator.volume = 70
    simulator.mute = 1
    status = await amp.select_input(7)
    assert (status.muted, status.volume) == (True, 0)
    assert simulator.writes == [(VOLUME, 0), (INPUT, 7), (MUTE, 1)]
    status = await amp.set_muted(False)
    assert (status.muted, status.volume) == (False, 0)
    assert simulator.writes == [(VOLUME, 0), (INPUT, 7), (MUTE, 1), (MUTE, 0)]


async def test_same_input_changes_nothing(amp, simulator) -> None:
    simulator.mute = 1
    await amp.select_input(1)
    assert simulator.writes == []


async def test_switch_uses_volume_after_cooldown(amp, simulator) -> None:
    """The knob can move during the delay between two source changes."""
    simulator.volume = 1
    loop = asyncio.get_running_loop()
    amp._switch_at = loop.time() + 0.05
    loop.call_later(0.02, setattr, simulator, "volume", 70)
    await amp.select_input(2)
    assert simulator.writes == [(VOLUME, 1), (INPUT, 2)]


async def test_no_input_change_without_attenuation(amp, simulator) -> None:
    simulator.faults[VOLUME] = "ignore"
    with pytest.raises(ProtocolError):
        await amp.select_input(2)
    assert simulator.writes == [(VOLUME, 1)]


async def test_unexpected_loud_input_is_reported(amp, simulator) -> None:
    simulator.faults[INPUT] = "loud"
    with pytest.raises(ProtocolError):
        await amp.select_input(2)


async def test_every_input(amp, simulator, monkeypatch) -> None:
    monkeypatch.setattr(protocol, "SWITCH_INTERVAL", 0)
    for code in (2, 3, 4, 6, 7, 8, 1):
        assert (await amp.select_input(code)).input_id == code


async def test_notifications_are_published(amp, simulator) -> None:
    seen = []
    amp.listener = seen.append
    await amp.read()
    simulator.push("a502", "0021")
    simulator.push("aa04", "0001")
    simulator.push("a607", "0008")
    simulator.push("a502", "zzzz")
    simulator.push("a103", "000003E8")
    await asyncio.sleep(0.02)
    assert (seen[-1].volume, seen[-1].muted, seen[-1].input_id) == (33, True, 8)


async def test_song_nested_as_text(amp, simulator) -> None:
    simulator.input = 7
    song = {
        "song_name": "Peg",
        "song_artist_name": "Steely Dan",
        "song_album_name": "",
        "song_duration_time": 237000,
    }
    simulator.track = {"song": json.dumps(song), "state": 1, "work_mode": "ROON"}
    status = await amp.read()
    assert status.track == Track("Peg", "Steely Dan", None, 237.0, True, "ROON")
    await amp.select_input(1)
    assert amp.state.track is None


@pytest.mark.parametrize("payload", [b"{", b"[]", b'{"song":"{"}', b'{"song":[1]}'])
def test_unusable_song(payload) -> None:
    assert protocol._parse_track(payload) is None


async def test_silent_optional_reads_stop(amp, simulator) -> None:
    simulator.input = 7
    for _ in range(4):
        await amp.read()
    assert simulator.requests.count("0202") == 2
    assert simulator.sessions == 1


async def test_no_song_request_on_cable_inputs(amp, simulator) -> None:
    await amp.read()
    assert "0202" not in simulator.requests


async def test_only_verified_controls_are_sent(amp, simulator) -> None:
    """Unsolicited preset notifications must not enable new commands."""
    initial = await amp.read()
    simulator.push("a639", "0001")
    assert await amp.read() == initial
    await amp.set_level(1)
    await amp.set_muted(True)
    await amp.set_muted(False)
    await amp.select_input(2)
    assert simulator.writes == [(VOLUME, 1), (MUTE, 1), (MUTE, 0), (INPUT, 2)]
    assert set(simulator.requests) == {"0599", "0501", "0607", VOLUME, MUTE, INPUT}
    assert not hasattr(amp, "set_equalizer")


def test_names_follow_the_panel() -> None:
    assert list(protocol.source_names("fr-FR").values()) == [
        "USB",
        "Optique",
        "Coaxial",
        "Entrée ligne",
        "Bluetooth",
        "Streaming",
        "Lecture locale",
    ]
    assert protocol.source_names("en")[2] == "Optical"

"""moOde replies, taken from the source code of version 10.3.7."""

import json

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import pytest

from .test_integration import PLAYER, setup

HOST = "http://moode.local"
SONG = f"{HOST}/command/?cmd=get_currentsong"
MPD = {
    "file": "NAS/Aja.flac",
    "artist": "Steely Dan",
    "album": "Aja",
    "title": "Peg",
    "coverurl": "/coverart.php/NAS%2FAja.flac",
    "outrate": "PCM 16/44.1 kHz, 2ch",
    "state": "play",
    "duration": "237.4",
}
AIRPLAY = {"file": "AirPlay Active", "outrate": "PCM 32/48 kHz, 2ch"}
DETAILS = {
    "title": "Deacon Blues",
    "artist": "Steely Dan",
    "album": "Aja",
    "duration": "456000",
    "cover_url": "imagesw/airplay-covers/cover-1.jpg",
    "playstate": "Resume",
}


async def moode(hass, aioclient_mock, song, **options):
    """Add the integration with moOde on USB."""
    aioclient_mock.get(SONG, text=json.dumps(song))
    return await setup(hass, moode_host="moode.local", moode_input=1, **options)


async def test_library(hass, simulator, aioclient_mock) -> None:
    await moode(hass, aioclient_mock, MPD)
    state = hass.states.get(PLAYER)
    assert state.state == "playing"
    assert state.attributes["media_title"] == "Peg"
    assert state.attributes["media_artist"] == "Steely Dan"
    assert state.attributes["media_duration"] == 237
    assert state.attributes["app_name"] == "moOde"
    assert state.attributes["entity_picture"].startswith("/api/media_player_proxy/")
    entity = hass.data["entity_components"]["media_player"].get_entity(PLAYER)
    assert entity.media_image_url == f"{HOST}/coverart.php/NAS%2FAja.flac"


@pytest.mark.parametrize(
    ("playstate", "state"), [("Resume", "playing"), ("Pause", "paused")]
)
async def test_airplay(hass, simulator, aioclient_mock, playstate, state) -> None:
    aioclient_mock.get(
        f"{HOST}/command/renderer.php?cmd=get_aplmeta",
        text=json.dumps(DETAILS | {"playstate": playstate}),
    )
    await moode(hass, aioclient_mock, AIRPLAY)
    player = hass.states.get(PLAYER)
    assert (player.state, player.attributes["media_title"]) == (state, "Deacon Blues")
    assert player.attributes["media_duration"] == 456
    entity = hass.data["entity_components"]["media_player"].get_entity(PLAYER)
    with pytest.raises(ServiceValidationError):
        await entity.async_media_next_track()


async def test_airplay_without_title(hass, simulator, aioclient_mock) -> None:
    aioclient_mock.get(
        f"{HOST}/command/renderer.php?cmd=get_aplmeta",
        text=json.dumps({"title": "", "artist": "Status", "album": "AirPlay Source"}),
    )
    await moode(hass, aioclient_mock, AIRPLAY)
    state = hass.states.get(PLAYER)
    assert state.state == "playing"
    assert "media_title" not in state.attributes


async def test_spotify_cover(hass, simulator, aioclient_mock) -> None:
    aioclient_mock.get(
        f"{HOST}/command/renderer.php?cmd=get_spotmeta",
        text=json.dumps(DETAILS | {"cover_url": "https://i.scdn.co/image/1"}),
    )
    await moode(hass, aioclient_mock, AIRPLAY | {"file": "Spotify Active"})
    entity = hass.data["entity_components"]["media_player"].get_entity(PLAYER)
    assert entity.media_image_url == "https://i.scdn.co/image/1"


async def test_metadata_file_turned_off(hass, simulator, aioclient_mock) -> None:
    def lines(text):
        return json.dumps({str(i): line for i, line in enumerate(text.split("\n"))})

    aioclient_mock.get(
        f"{HOST}/command/?cmd=status", text=lines("volume: 0\nstate: play\nOK")
    )
    aioclient_mock.get(
        f"{HOST}/command/?cmd=currentsong",
        text=lines("file: NAS/A & B.flac\nTitle: A: B\nArtist: C\nduration: 61.2\nOK"),
    )
    await moode(hass, aioclient_mock, {})
    state = hass.states.get(PLAYER)
    assert (state.state, state.attributes["media_title"]) == ("playing", "A: B")
    entity = hass.data["entity_components"]["media_player"].get_entity(PLAYER)
    assert entity.media_image_url == f"{HOST}/coverart.php/NAS%2FA%20%26%20B.flac"


async def test_stopped(hass, simulator, aioclient_mock) -> None:
    await moode(hass, aioclient_mock, MPD | {"state": "stop"})
    assert hass.states.get(PLAYER).state == "idle"


async def test_controls(hass, simulator, aioclient_mock) -> None:
    await moode(hass, aioclient_mock, MPD)
    entity = hass.data["entity_components"]["media_player"].get_entity(PLAYER)
    for service, command in (
        ("media_pause", "pause%201"),
        ("media_play", "play"),
        ("media_next_track", "next"),
        ("media_previous_track", "previous"),
        ("media_stop", "stop"),
    ):
        aioclient_mock.get(f"{HOST}/command/?cmd={command}", text="{}")
        await getattr(entity, f"async_{service}")()
        assert any(
            str(call[1]) == f"{HOST}/command/?cmd={command}"
            for call in aioclient_mock.mock_calls
        )
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{HOST}/command/?cmd=play", status=500)
    with pytest.raises(HomeAssistantError):
        await entity.async_media_play()


@pytest.mark.parametrize("reply", [{"status": 500}, {"text": "<html>"}])
async def test_moode_failure_keeps_the_amplifier(
    hass, simulator, aioclient_mock, reply
) -> None:
    aioclient_mock.get(SONG, **reply)
    await setup(hass, moode_host="moode.local", moode_input=1)
    assert hass.states.get(PLAYER).state == "on"


async def test_other_input_leaves_moode_alone(hass, simulator, aioclient_mock) -> None:
    simulator.input = 2
    await moode(hass, aioclient_mock, MPD)
    assert hass.states.get(PLAYER).state == "on"
    assert aioclient_mock.call_count == 0


async def test_options(hass, simulator, aioclient_mock) -> None:
    entry = await setup(hass)
    flow = hass.config_entries.options

    async def submit(host):
        result = await flow.async_init(entry.entry_id)
        result = await flow.async_configure(
            result["flow_id"], {"next_step_id": "moode"}
        )
        return await flow.async_configure(
            result["flow_id"], {"moode_host": host, "moode_input": "1"}
        )

    assert (await submit("8.8.8.8"))["errors"] == {"moode_host": "invalid_host"}
    assert (await submit("a/b"))["errors"] == {"moode_host": "invalid_host"}
    aioclient_mock.get(SONG, status=500)
    assert (await submit("moode.local"))["errors"] == {"base": "cannot_connect_moode"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(SONG, text=json.dumps(MPD))
    await submit("moode.local")
    await hass.async_block_till_done()
    assert entry.options["moode_host"] == "moode.local"
    assert hass.states.get(PLAYER).attributes["media_title"] == "Peg"
    await submit("")
    await hass.async_block_till_done()
    assert "moode_host" not in entry.options

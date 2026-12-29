"""Entities, options and address change inside Home Assistant."""

import json
import socket

from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_mock_service,
)

from custom_components.fiio_air_amp import config_flow, protocol
from custom_components.fiio_air_amp.const import DOMAIN
from custom_components.fiio_air_amp.diagnostics import (
    async_get_config_entry_diagnostics,
)

PLAYER = "media_player.fiio_air_amp"


async def setup(hass: HomeAssistant, **options) -> MockConfigEntry:
    """Add a fresh integration entry."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "127.0.0.1"},
        minor_version=config_flow.AirAmpConfigFlow.MINOR_VERSION,
        options=options,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def call(
    hass: HomeAssistant, domain: str, service: str, target: str, **data
) -> None:
    """Call an action and wait for the result."""
    await hass.services.async_call(
        domain, service, {"entity_id": target, **data}, blocking=True
    )
    await hass.async_block_till_done()


async def test_entities(hass: HomeAssistant, simulator) -> None:
    entry = await setup(hass)
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert {e.entity_id for e in entities} == {
        PLAYER,
        "button.fiio_air_amp_volume_up",
        "button.fiio_air_amp_volume_down",
    }
    assert all(e.disabled_by is None for e in entities)
    assert er.async_get(hass).async_get(PLAYER).unique_id == entry.entry_id
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert device.sw_version == "124"
    state = hass.states.get(PLAYER)
    assert state.state == "on"
    assert state.attributes["volume_raw"] == 30
    assert state.attributes["source_list"][1] == "Optical"
    client = entry.runtime_data.amp
    assert client._link
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert client._link is None


async def test_every_volume_command(hass: HomeAssistant, simulator) -> None:
    await setup(hass, step=2)
    await call(hass, "media_player", "volume_up", PLAYER)
    assert simulator.volume == 32
    await call(hass, "media_player", "volume_down", PLAYER)
    await call(hass, "button", "press", "button.fiio_air_amp_volume_down")
    assert simulator.volume == 28
    await call(hass, "button", "press", "button.fiio_air_amp_volume_up")
    await call(hass, "media_player", "volume_set", PLAYER, volume_level=0.4)
    assert hass.states.get(PLAYER).attributes["volume_raw"] == 36
    await call(hass, "media_player", "volume_mute", PLAYER, is_volume_muted=True)
    assert hass.states.get(PLAYER).attributes["is_volume_muted"] is True


async def test_full_volume_request_is_limited(hass: HomeAssistant, simulator) -> None:
    await setup(hass)
    await call(hass, "media_player", "volume_set", PLAYER, volume_level=1)
    assert simulator.volume == 50


async def test_sources(hass: HomeAssistant, simulator) -> None:
    hass.config.language = "fr"
    await setup(hass)
    await call(hass, "media_player", "select_source", PLAYER, source="IN 2")
    assert hass.states.get(PLAYER).attributes["source"] == "Optique"
    with pytest.raises(ServiceValidationError):
        await call(hass, "media_player", "select_source", PLAYER, source="HDMI")


async def test_unconfirmed_command(hass: HomeAssistant, simulator) -> None:
    await setup(hass)
    simulator.faults["0502"] = "ignore"
    with pytest.raises(HomeAssistantError):
        await call(hass, "media_player", "volume_up", PLAYER)
    assert hass.states.get(PLAYER).attributes["volume_raw"] == 30


async def test_availability(hass: HomeAssistant, simulator) -> None:
    entry = await setup(hass)
    simulator.identity = "0000"
    entry.runtime_data.amp.close()
    await entry.runtime_data.async_refresh()
    assert hass.states.get(PLAYER).state == "unavailable"
    simulator.identity = "0304"
    await entry.runtime_data.async_refresh()
    assert hass.states.get(PLAYER).state == "on"


async def test_setup_waits_for_the_amplifier(hass: HomeAssistant, simulator) -> None:
    simulator.identity = "0000"
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "127.0.0.1"}, minor_version=2
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.parametrize("disabled_by", [None, er.RegistryEntryDisabler.INTEGRATION])
async def test_upgrade_retires_only_old_equalizer(hass, simulator, disabled_by) -> None:
    """Upgrading a renamed receiver keeps its ID, options and other entries."""
    options = {"restore_level": True, "step": 2, "ir_host": "192.168.10.8"}
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "127.0.0.1"}, minor_version=3, options=options
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    player = registry.async_get_or_create(
        "media_player",
        DOMAIN,
        entry.entry_id,
        config_entry=entry,
        suggested_object_id="my_receiver",
    )
    retired = registry.async_get_or_create(
        "select",
        DOMAIN,
        f"{entry.entry_id}_equalizer",
        config_entry=entry,
        suggested_object_id="renamed_preset",
        disabled_by=disabled_by,
    )
    # HA loads all active entries for the domain when setting up the first one.
    other = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "127.0.0.2"},
        minor_version=3,
        disabled_by=ConfigEntryDisabler.USER,
    )
    other.add_to_hass(hass)
    untouched = registry.async_get_or_create(
        "select",
        DOMAIN,
        f"{other.entry_id}_equalizer",
        config_entry=other,
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.minor_version == 4
    assert entry.options == options
    assert registry.async_get(retired.entity_id) is None
    assert registry.async_get(untouched.entity_id) is not None
    assert registry.async_get(player.entity_id).id == player.id
    assert hass.states.get(player.entity_id).state == "on"
    assert len(hass.states.get(player.entity_id).attributes["source_list"]) == 7
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert registry.async_get(retired.entity_id) is None
    assert registry.async_get(player.entity_id).id == player.id
    assert not {"0639", "0690"}.intersection(simulator.requests)
    assert not simulator.writes


async def test_native_song(hass: HomeAssistant, simulator) -> None:
    simulator.input = 7
    simulator.track = {
        "song": json.dumps(
            {
                "song_name": "Peg",
                "song_artist_name": "Steely Dan",
                "song_duration_time": 237000,
            }
        ),
        "state": 1,
        "work_mode": "AIRPLAY",
    }
    await setup(hass)
    state = hass.states.get(PLAYER)
    assert state.state == "playing"
    assert state.attributes["media_title"] == "Peg"
    assert state.attributes["media_duration"] == 237
    assert state.attributes["app_name"] == "AIRPLAY"


async def test_linked_player(hass: HomeAssistant, simulator) -> None:
    linked = "media_player.moode"
    hass.states.async_set(linked, "idle", {"media_title": "Old"})
    entry = await setup(hass, linked_players={"1": linked})
    assert hass.states.get(PLAYER).state == "idle"
    assert "media_title" not in hass.states.get(PLAYER).attributes
    features = hass.states.get(PLAYER).attributes["supported_features"]
    hass.states.async_set(
        linked,
        "playing",
        {
            "media_title": "Aja",
            "media_artist": "Steely Dan",
            "entity_picture": "/cover",
        },
    )
    await hass.async_block_till_done()
    state = hass.states.get(PLAYER)
    assert (state.state, state.attributes["media_title"]) == ("playing", "Aja")
    assert state.attributes["entity_picture"] == "/cover"

    for service in (
        "media_play",
        "media_pause",
        "media_stop",
        "media_next_track",
        "media_previous_track",
    ):
        entity = hass.data["entity_components"]["media_player"].get_entity(PLAYER)
        calls = async_mock_service(hass, "media_player", service)
        await getattr(entity, f"async_{service}")()
        assert calls[0].data == {"entity_id": linked}

    simulator.input = 2
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(PLAYER)
    assert state.state == "on"
    assert "media_title" not in state.attributes
    assert state.attributes["supported_features"] == features
    with pytest.raises(ServiceValidationError):
        await entity.async_media_play()


async def test_add_by_address(hass: HomeAssistant, simulator, monkeypatch) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    for bad in ("8.8.8.8", "amp.local", "127.0.0.1"):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: bad}
        )
        assert result["errors"] == {CONF_HOST: "invalid_host"}

    monkeypatch.setattr(config_flow, "_private_address", lambda value: value)
    simulator.identity = "0302"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "127.0.0.1"}
    )
    assert result["errors"] == {"base": "invalid_device"}
    simulator.identity = "0304"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "127.0.0.1"}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id is None
    assert simulator.writes == []

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}, data={CONF_HOST: "127.0.0.1"}
    )
    assert result["reason"] == "already_configured"


async def test_unreachable(hass: HomeAssistant, simulator, monkeypatch) -> None:
    monkeypatch.setattr(config_flow, "_private_address", lambda value: value)
    await simulator.stop()
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}, data={CONF_HOST: "127.0.0.1"}
    )
    assert result["errors"] == {"base": "cannot_connect"}


def test_private_addresses() -> None:
    assert config_flow._private_address(" 192.168.1.4 ") == "192.168.1.4"
    assert config_flow._private_address("0.0.0.0") is None


async def test_change_address(hass: HomeAssistant, simulator, monkeypatch) -> None:
    """Resolve the test hostname to the IPv4-only simulator on every platform."""
    resolve = socket.getaddrinfo

    def resolve_local(host, *args, **kwargs):
        return resolve("127.0.0.1" if host == "localhost" else host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", resolve_local)
    monkeypatch.setattr(
        config_flow, "_private_address", lambda value: value.strip() or None
    )
    entry = await setup(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: " "}
    )
    assert result["errors"] == {CONF_HOST: "invalid_host"}
    entry.runtime_data.amp.close()
    simulator.identity = "0000"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "localhost"}
    )
    assert result["errors"] == {"base": "invalid_device"}
    simulator.identity = "0304"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "localhost"}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_HOST] == "localhost"
    assert er.async_get(hass).async_get(PLAYER).unique_id == entry.entry_id
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "localhost"}
    )
    assert result["reason"] == "reconfigure_successful"


async def test_options(hass: HomeAssistant, simulator) -> None:
    entry = await setup(hass)
    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "volume"})
    result = await flow.async_configure(
        result["flow_id"],
        {
            "max_level": 45.0,
            "max_rise": 0,
            "step": 2,
            "restore_level": False,
            "keep_connected": True,
        },
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.amp.max_level == 45
    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "players"})
    result = await flow.async_configure(
        result["flow_id"], {"input_1": "media_player.moode"}
    )
    await hass.async_block_till_done()
    assert entry.options["linked_players"] == {"1": "media_player.moode"}
    assert entry.options["max_level"] == 45


async def test_upgrade_keeps_entity_and_forgets_address(
    hass: HomeAssistant, simulator
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "127.0.0.1"}, unique_id="127.0.0.1"
    )
    entry.add_to_hass(hass)
    old = er.async_get(hass).async_get_or_create(
        "media_player",
        DOMAIN,
        entry.entry_id,
        config_entry=entry,
        suggested_object_id="salon_ampli",
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert (entry.unique_id, entry.minor_version) == (None, 4)
    assert hass.states.get(old.entity_id).state == "on"


async def test_beta_upgrade_requires_fresh_restore_opt_in(hass, simulator) -> None:
    """Beta 1 saved True even when the user only changed the step."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "127.0.0.1"},
        minor_version=2,
        options={"restore_level": True, "step": 3, "max_rise": 7},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.minor_version == 4
    assert entry.options == {"restore_level": False, "step": 3, "max_rise": 7}
    await call(hass, "media_player", "select_source", PLAYER, source="Optical")
    assert simulator.volume == 1


async def test_restore_opt_in_survives_reload(hass, simulator) -> None:
    entry = await setup(hass, restore_level=True, max_rise=7)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await call(hass, "media_player", "select_source", PLAYER, source="Optical")
    assert simulator.volume == 8


async def test_newer_entry_is_refused(hass: HomeAssistant, simulator) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "127.0.0.1"}, version=2)
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)


async def test_diagnostics_hide_the_network(hass: HomeAssistant, simulator) -> None:
    entry = await setup(hass, linked_players={"1": "media_player.secret"})
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert "127.0.0.1" not in str(data)
    assert "secret" not in str(data)
    assert data["linked_inputs"] == ["1"]
    assert "soc_version" in data["configuration_fields"]


@pytest.mark.parametrize("language", ["en", "fr"])
def test_translations_are_complete(language) -> None:
    def keys(value, path=""):
        if isinstance(value, dict):
            return {k for n, v in value.items() for k in keys(v, f"{path}/{n}")}
        assert value
        return {path}

    folder = protocol.__file__.rsplit("/", 1)[0]
    with open(f"{folder}/strings.json", encoding="utf-8") as file:
        reference = keys(json.load(file))
    with open(f"{folder}/translations/{language}.json", encoding="utf-8") as file:
        assert keys(json.load(file)) == reference

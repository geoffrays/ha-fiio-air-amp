"""Setup, address change and options."""

from ipaddress import IPv4Address
import re
from typing import Any

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    QrCodeSelector,
    QrCodeSelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)
import voluptuous as vol

from .const import (
    CONF_IR_BUTTON,
    CONF_IR_HOST,
    CONF_IR_SENSOR,
    CONF_KEEP_CONNECTED,
    CONF_LINKED_PLAYERS,
    CONF_MAX_LEVEL,
    CONF_MAX_RISE,
    CONF_MOODE_HOST,
    CONF_MOODE_INPUT,
    CONF_RESTORE_LEVEL,
    CONF_STEP,
    CONF_TILE,
    DEFAULT_KEEP_CONNECTED,
    DEFAULT_MAX_LEVEL,
    DEFAULT_MAX_RISE,
    DEFAULT_RESTORE_LEVEL,
    DEFAULT_STEP,
    DOMAIN,
    NAME,
)
from .coordinator import AirAmpConfigEntry
from .moode import Moode, MoodeError
from .power import Infrared, ir_address
from .protocol import (
    LINK_ERRORS,
    MAX_LEVEL,
    SOURCES,
    AirAmp,
    ProtocolError,
    source_names,
)

HOST_SCHEMA = vol.Schema({vol.Required(CONF_HOST): str})


def _number(low: int, high: int) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=low, max=high, step=1, mode=NumberSelectorMode.SLIDER)
    )


VOLUME_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_MAX_LEVEL, default=DEFAULT_MAX_LEVEL): _number(5, MAX_LEVEL),
        vol.Required(CONF_MAX_RISE, default=DEFAULT_MAX_RISE): _number(0, MAX_LEVEL),
        vol.Required(CONF_STEP, default=DEFAULT_STEP): _number(1, 5),
        vol.Required(
            CONF_RESTORE_LEVEL, default=DEFAULT_RESTORE_LEVEL
        ): BooleanSelector(),
        vol.Required(
            CONF_KEEP_CONNECTED, default=DEFAULT_KEEP_CONNECTED
        ): BooleanSelector(),
    }
)


async def _check(host: str) -> str | None:
    """Read the amplifier without changing it. Return an error key."""
    amp = AirAmp(host)
    try:
        await amp.read()
    except ProtocolError:
        return "invalid_device"
    except LINK_ERRORS:
        return "cannot_connect"
    finally:
        amp.close()
    return None


def _private_address(value: str) -> str | None:
    try:
        address = IPv4Address(value.strip())
    except ValueError:
        return None
    usable = address.is_private and not (address.is_loopback or address.is_unspecified)
    return str(address) if usable else None


class AirAmpConfigFlow(ConfigFlow, domain=DOMAIN):
    """Validate the amplifier without writing any setting."""

    VERSION = 1
    MINOR_VERSION = 4

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: AirAmpConfigEntry) -> AirAmpOptionsFlow:
        """Return the options."""
        return AirAmpOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add an amplifier by address."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if (host := _private_address(user_input[CONF_HOST])) is None:
                errors[CONF_HOST] = "invalid_host"
            else:
                self._async_abort_entries_match({CONF_HOST: host})
                if error := await _check(host):
                    errors["base"] = error
                else:
                    return self.async_create_entry(title=NAME, data={CONF_HOST: host})
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(HOST_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address and keep every entity."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            if (host := _private_address(user_input[CONF_HOST])) is None:
                errors[CONF_HOST] = "invalid_host"
            elif host == entry.data[CONF_HOST]:
                return self.async_abort(reason="reconfigure_successful")
            else:
                self._async_abort_entries_match({CONF_HOST: host})
                if error := await _check(host):
                    errors["base"] = error
                else:
                    return self.async_update_reload_and_abort(
                        entry, data_updates={CONF_HOST: host}
                    )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                HOST_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )


class AirAmpOptionsFlow(OptionsFlowWithReload):
    """Volume behaviour and linked players."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose what to configure."""
        menu = ["volume", "infrared", "moode", "players", "apple_home"]
        if self._tile and not self._tile.paired:
            menu.insert(0, "pairing")
        return self.async_show_menu(step_id="init", menu_options=menu)

    @property
    def _tile(self) -> Any:
        return getattr(self.config_entry, "runtime_data", None) and (
            self.config_entry.runtime_data.tile
        )

    async def async_step_infrared(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Check feedback without ever firing an IR command during setup."""
        keys = (CONF_IR_HOST, CONF_IR_BUTTON, CONF_IR_SENSOR)
        options = self.config_entry.options
        errors = {}
        if user_input is not None:
            data = {k: v for k, v in options.items() if k not in keys}
            host, button, sensor = ((user_input.get(k) or "").strip() for k in keys)
            if (host and (button or sensor)) or bool(button) != bool(sensor):
                errors["base"] = "ir_combination"
            elif host:
                try:
                    data[CONF_IR_HOST] = ir_address(host)
                except ValueError:
                    errors[CONF_IR_HOST] = "invalid_host"
            elif button:
                data.update({CONF_IR_BUTTON: button, CONF_IR_SENSOR: sensor})
                selected = er.async_get(self.hass).async_get(button)
                if (
                    not self.hass.states.get(button)
                    or (
                        selected
                        and selected.config_entry_id == self.config_entry.entry_id
                    )
                    or button.split(".", 1)[0] not in ("script", "button")
                    or not sensor.startswith("binary_sensor.")
                ):
                    errors["base"] = "ir_combination"
            if not errors and (host or button):
                try:
                    powered = await Infrared(self.hass, data).powered()
                except HomeAssistantError:
                    errors["base"] = "ir_feedback"
                else:
                    current = getattr(self.config_entry, "runtime_data", None)
                    if (
                        current
                        and current.last_update_success
                        and current.data is not None
                        and not powered
                    ):
                        errors["base"] = "ir_mismatch"
            if not errors:
                return self.async_create_entry(data=data)
        return self.async_show_form(
            step_id="infrared",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Optional(CONF_IR_HOST): str,
                        vol.Optional(CONF_IR_BUTTON): EntitySelector(
                            EntitySelectorConfig(domain=["button", "script"])
                        ),
                        vol.Optional(CONF_IR_SENSOR): EntitySelector(
                            EntitySelectorConfig(domain="binary_sensor")
                        ),
                    }
                ),
                user_input
                if user_input is not None
                else {k: options[k] for k in keys if k in options},
            ),
            errors=errors,
        )

    async def async_step_apple_home(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Turn the tile of this integration on or off."""
        if user_input is not None:
            return self.async_create_entry(
                data={**self.config_entry.options, **user_input}
            )
        return self.async_show_form(
            step_id="apple_home",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_TILE,
                        default=self.config_entry.options.get(CONF_TILE, False),
                    ): BooleanSelector()
                }
            ),
        )

    async def async_step_pairing(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the pairing code."""
        tile = self._tile
        if user_input is not None or tile is None:
            return self.async_create_entry(data=dict(self.config_entry.options))
        return self.async_show_form(
            step_id="pairing",
            data_schema=vol.Schema(
                {
                    vol.Optional("qr_code"): QrCodeSelector(
                        QrCodeSelectorConfig(data=tile.uri, scale=5)
                    )
                }
            ),
            description_placeholders={"code": tile.code},
        )

    async def async_step_moode(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Connect a moOde player to one input."""
        errors: dict[str, str] = {}
        options = self.config_entry.options
        if user_input is not None:
            host = user_input.get(CONF_MOODE_HOST, "").strip()
            data = {**options, CONF_MOODE_INPUT: int(user_input[CONF_MOODE_INPUT])}
            if not host:
                data.pop(CONF_MOODE_HOST, None)
                return self.async_create_entry(data=data)
            address = _private_address(host)
            if address is None and not re.fullmatch(r"[A-Za-z0-9-]+(\.local)?", host):
                errors[CONF_MOODE_HOST] = "invalid_host"
            else:
                host = address or host
                try:
                    await Moode(async_get_clientsession(self.hass), host).read()
                except MoodeError:
                    errors["base"] = "cannot_connect_moode"
                else:
                    return self.async_create_entry(data={**data, CONF_MOODE_HOST: host})
        names = source_names(self.hass.config.language)
        return self.async_show_form(
            step_id="moode",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Optional(CONF_MOODE_HOST): str,
                        vol.Required(CONF_MOODE_INPUT, default="1"): SelectSelector(
                            SelectSelectorConfig(
                                options=[
                                    SelectOptionDict(value=str(code), label=name)
                                    for code, name in names.items()
                                ]
                            )
                        ),
                    }
                ),
                user_input
                or {
                    CONF_MOODE_HOST: options.get(CONF_MOODE_HOST, ""),
                    CONF_MOODE_INPUT: str(options.get(CONF_MOODE_INPUT, 1)),
                },
            ),
            errors=errors,
        )

    async def async_step_volume(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set the limits."""
        if user_input is not None:
            for key in (CONF_MAX_LEVEL, CONF_MAX_RISE, CONF_STEP):
                user_input[key] = int(user_input[key])
            return self.async_create_entry(
                data={**self.config_entry.options, **user_input}
            )
        return self.async_show_form(
            step_id="volume",
            data_schema=self.add_suggested_values_to_schema(
                VOLUME_SCHEMA, self.config_entry.options
            ),
        )

    async def async_step_players(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Link a Home Assistant player to each input."""
        if user_input is not None:
            linked = {
                key.removeprefix("input_"): entity_id
                for key, entity_id in user_input.items()
                if entity_id
            }
            return self.async_create_entry(
                data={**self.config_entry.options, CONF_LINKED_PLAYERS: linked}
            )
        own = [
            entity.entity_id
            for entity in er.async_entries_for_config_entry(
                er.async_get(self.hass), self.config_entry.entry_id
            )
        ]
        selector = EntitySelector(
            EntitySelectorConfig(domain="media_player", exclude_entities=own)
        )
        linked = self.config_entry.options.get(CONF_LINKED_PLAYERS, {})
        return self.async_show_form(
            step_id="players",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {vol.Optional(f"input_{code}"): selector for code in SOURCES}
                ),
                {f"input_{code}": entity_id for code, entity_id in linked.items()},
            ),
        )

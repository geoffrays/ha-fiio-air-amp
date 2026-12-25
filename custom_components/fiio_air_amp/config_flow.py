"""Connect to an AIR AMP by its local IPv4 address."""

from ipaddress import IPv4Address, IPv4Network

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow
from homeassistant.const import CONF_HOST

from . import COMMUNICATION_ERRORS, DOMAIN, NAME
from .protocol import AirAmp, ProtocolError

LAN = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


class AirAmpConfigFlow(ConfigFlow, domain=DOMAIN):
    """Validate device identity, volume and input without writing settings."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                address = IPv4Address(user_input[CONF_HOST].strip())
                if not any(address in net for net in LAN):
                    raise ValueError
            except ValueError:
                errors[CONF_HOST] = "invalid_host"
            else:
                host = str(address)
                await self.async_set_unique_id(host)
                self._abort_if_unique_id_configured()
                try:
                    await AirAmp(host).read()
                except ProtocolError:
                    errors["base"] = "invalid_device"
                except COMMUNICATION_ERRORS:
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_create_entry(title=NAME, data={CONF_HOST: host})

        return self.async_show_form(
            step_id="user", data_schema=vol.Schema({vol.Required(CONF_HOST): str}),
            errors=errors,
        )

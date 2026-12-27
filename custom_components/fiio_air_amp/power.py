"""Optional momentary infrared output with independent power feedback."""

import asyncio
from ipaddress import IPv4Address, IPv4Network
from typing import Literal

from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import CONF_IR_BUTTON, CONF_IR_HOST, CONF_IR_SENSOR, DOMAIN

Operation = Literal["status", "on", "off"]
PRIVATE = tuple(
    IPv4Network(s) for s in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def ir_address(host: str) -> str:
    """Only allow plain LAN addresses, including when loading stored options."""
    address = IPv4Address(host)
    if not any(address in network for network in PRIVATE):
        raise ValueError("Expected a private IPv4 address")
    return str(address)


def power_error(key: str = "ir_unconfirmed") -> HomeAssistantError:
    return HomeAssistantError(translation_domain=DOMAIN, translation_key=key)


class Infrared:
    """Use a restricted local FLIRC helper or a HA button with a binary sensor."""

    def __init__(self, hass: HomeAssistant, options) -> None:
        self.hass = hass
        self.host = (
            ir_address(options[CONF_IR_HOST]) if options.get(CONF_IR_HOST) else None
        )
        self.button = options.get(CONF_IR_BUTTON)
        self.sensor = options.get(CONF_IR_SENSOR)

    async def _remote(self, operation: Operation) -> bool:
        """No shell, password, agent, shared identities or host-key discovery."""
        assert self.host
        directory = self.hass.config.path(".ssh", DOMAIN, self.host)
        try:
            proc = await asyncio.create_subprocess_exec(
                "ssh",
                "-F",
                "/dev/null",
                "-nT",
                "-i",
                f"{directory}/id_ed25519",
                "-o",
                "IdentitiesOnly=yes",
                "-o",
                "IdentityAgent=none",
                "-o",
                "BatchMode=yes",
                "-o",
                "StrictHostKeyChecking=yes",
                "-o",
                "UpdateHostKeys=no",
                "-o",
                "GlobalKnownHostsFile=/dev/null",
                "-o",
                f"UserKnownHostsFile={directory}/known_hosts",
                "-o",
                "ConnectTimeout=4",
                "-o",
                "ConnectionAttempts=1",
                f"pi@{self.host}",
                operation,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                async with asyncio.timeout(6 if operation == "status" else 19):
                    out, _ = await proc.communicate()
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()
        except OSError as err:
            raise power_error("ir_unavailable") from err
        if proc.returncode or out.strip() not in (b"on", b"off"):
            raise power_error(
                "ir_unavailable" if operation == "status" else "ir_unconfirmed"
            )
        return out.strip() == b"on"

    async def powered(self) -> bool:
        """Never convert unknown or unavailable feedback to standby."""
        if self.host:
            return await self._remote("status")
        state = self.hass.states.get(self.sensor)
        if (
            state is None
            or state.state not in ("on", "off")
            or state.attributes.get("restored")
        ):
            raise power_error("ir_unavailable")
        return state.state == "on"

    async def send(self, on: bool, context: Context | None) -> None:
        """Request one change, then require physical confirmation."""
        if self.host:
            if await self._remote("on" if on else "off") != on:
                raise power_error()
            return
        if await self.powered() == on:
            return
        domain, _, name = self.button.partition(".")
        if domain not in ("script", "button"):
            raise power_error("ir_unavailable")
        async with asyncio.timeout(20):
            if domain == "button":
                await self.hass.services.async_call(
                    "button",
                    "press",
                    {"entity_id": self.button},
                    blocking=True,
                    context=context,
                )
            else:
                await self.hass.services.async_call(
                    "script", name, {}, blocking=True, context=context
                )
            for _ in range(24):
                if await self.powered() == on:
                    return
                await asyncio.sleep(0.5)
        raise power_error()

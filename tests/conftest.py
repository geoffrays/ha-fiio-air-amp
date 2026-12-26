"""Shared fixtures."""

from collections.abc import AsyncGenerator
import importlib.util
from unittest.mock import MagicMock

import pytest

from custom_components.fiio_air_amp import protocol

from .simulator import Simulator


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load this repository."""


@pytest.fixture(autouse=True)
def _no_discovery(mock_async_zeroconf: MagicMock) -> None:
    """Keep network discovery out of the tests."""


@pytest.fixture(autouse=True)
def _loopback(socket_enabled: None) -> None:
    """Allow connections to the simulator."""


@pytest.fixture(autouse=True)
def _short_delays(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the ratios of the real delays, twenty times faster."""
    for name in (
        "RECONNECT_DELAY",
        "SWITCH_INTERVAL",
        "SWITCH_SETTLE",
        "STEP_MAX_AGE",
        "REPLY_TIMEOUT",
        "OPTIONAL_REPLY_TIMEOUT",
    ):
        monkeypatch.setattr(protocol, name, getattr(protocol, name) / 20)


@pytest.fixture
async def simulator(monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[Simulator]:
    """Run a simulated amplifier on the default port of the client."""
    device = Simulator()
    port = await device.start()
    monkeypatch.setattr(protocol.AirAmp.__init__, "__defaults__", (port,))
    yield device
    await device.stop()
    assert device.errors == []


@pytest.fixture
async def amp(simulator: Simulator) -> AsyncGenerator[protocol.AirAmp]:
    """Return a client connected to the simulator."""
    client = protocol.AirAmp("127.0.0.1")
    yield client
    client.close()


if importlib.util.find_spec("aiousbwatcher") is None:

    @pytest.fixture(name="mock_bluetooth_adapters")
    def _mock_bluetooth_adapters() -> None:
        """Skip Bluetooth, which this integration does not use."""

"""Exercise the standalone moOde program without hardware or root access."""

import struct
from unittest.mock import MagicMock

import pytest

from examples import flirc_moode as helper


@pytest.fixture
def flirc(monkeypatch, tmp_path):
    device = MagicMock()
    monkeypatch.setattr(helper, "flirc", lambda: device)
    monkeypatch.setattr(helper, "LOCK", str(tmp_path / "lock"))
    monkeypatch.setattr(helper, "usb_state", lambda: "on")
    monkeypatch.setattr(helper, "time", MagicMock(monotonic=lambda: 150.0))
    frames = []

    def report(dev, name, data=b""):
        if name == b"getversion":
            return struct.pack("<HHH", 4, 6, 5)
        frames.append((name, data))

    monkeypatch.setattr(helper, "report", report)
    return frames


def test_ignore_same_and_invalid(flirc):
    assert helper.request("on") == "on"
    assert helper.request("status") == "on"
    with pytest.raises(ValueError):
        helper.request("toggle")
    assert not flirc


def test_no_repeat_on_lost_feedback(flirc):
    with pytest.raises(RuntimeError, match="No USB transition"):
        helper.request("off")
    with pytest.raises(RuntimeError, match="settling"):
        helper.request("off")
    assert flirc[0] == (b"irtranset", bytes([68, 0]))
    assert len(flirc) == 8
    frame = b"".join(chunk for name, chunk in flirc if name == b"irtransraw")
    assert struct.unpack("<68H", frame) == (0, *helper.POWER_US)


def test_power_change_during_preflight(monkeypatch, flirc):
    monkeypatch.setattr(helper, "usb_state", MagicMock(side_effect=["on", "off"]))
    assert helper.request("off") == "off"
    assert not flirc


@pytest.mark.parametrize("target", ["on", "off"])
def test_one_confirmed_press(monkeypatch, flirc, target):
    start = "off" if target == "on" else "on"
    monkeypatch.setattr(
        helper,
        "usb_state",
        MagicMock(side_effect=[start, start, start, target, target]),
    )
    assert helper.request(target) == target
    assert len(flirc) == 8

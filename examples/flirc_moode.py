"""One FiiO AIR AMP, attached over USB. FLIRC Gen2 firmware 4.6.5 only."""

import fcntl
import os
from pathlib import Path
import select
import struct
import sys
import time

# One press of the original power key. Do not send the short repeat frames.
POWER_US = (
    8953,
    4421,
    602,
    483,
    599,
    1604,
    601,
    1603,
    600,
    1603,
    600,
    1604,
    601,
    1604,
    600,
    485,
    599,
    1604,
    599,
    1605,
    600,
    1603,
    600,
    486,
    598,
    1604,
    599,
    1605,
    599,
    1604,
    555,
    530,
    588,
    1615,
    556,
    529,
    597,
    487,
    556,
    529,
    556,
    529,
    556,
    1647,
    597,
    1607,
    557,
    529,
    556,
    529,
    556,
    1648,
    556,
    1647,
    556,
    1647,
    556,
    1648,
    556,
    529,
    556,
    529,
    556,
    1647,
    557,
    1647,
    556,
)
LOCK = "/run/fiio-air-ir.lock"
COOLDOWN = 12


def usb_state() -> str:
    """Check all USB buses, independent of the ALSA card number."""
    found = 0
    for device in Path("/sys/bus/usb/devices").glob("*"):
        if (device / "idVendor").is_file() and (
            (device / "idVendor").read_text().strip() == "2972"
            and (device / "idProduct").read_text().strip() == "0105"
        ):
            found += 1
    if found > 1:
        raise RuntimeError("Ambiguous amplifier")
    return "on" if found else "off"


def flirc() -> Path:
    """Require one Gen2 and its command interface."""
    hits = []
    for hid in Path("/sys/class/hidraw").glob("hidraw*"):
        device = (hid / "device").resolve()
        if (
            "HID_ID=0003:000020A0:00000006" in (device / "uevent").read_text()
            and int((device.parent / "bInterfaceNumber").read_text(), 16) == 0
        ):
            hits.append(Path("/dev") / hid.name)
    if len(hits) != 1:
        raise RuntimeError("Missing or ambiguous FLIRC")
    return hits[0]


def report(dev, name: bytes, body: bytes = b"") -> bytes:
    """Exchange one short HID report. An ambiguous result must not be retried."""
    request = struct.pack("<B12s20s", 2, name, body)
    if dev.write(request) != 33 or not select.select([dev], [], [], 2)[0]:
        raise RuntimeError("No FLIRC acknowledgement")
    answer = dev.read(65)
    if len(answer) != 33 or answer[0] != 1 or answer[1:13].rstrip(b"\0") != name:
        raise RuntimeError("Unexpected FLIRC reply")
    return answer[13:]


def request(target: str) -> str:
    """Act only on a stable, opposite USB state. Record intent before writing."""
    if target not in ("status", "off", "on"):
        raise ValueError("Invalid FiiO command")
    node = flirc()
    if target == "status":
        return usb_state()
    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+") as lock:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if usb_state() == target:
            return target
        if time.monotonic() - float(lock.read() or "-100") < COOLDOWN:
            raise RuntimeError("Previous command is still settling")
        with node.open("r+b", buffering=0) as dev:
            if struct.unpack_from("<HHH", report(dev, b"getversion")) != (4, 6, 5):
                raise RuntimeError("Unsupported FLIRC firmware")
            time.sleep(0.35)
            if usb_state() == target:
                return target
            lock.seek(0)
            lock.truncate()
            lock.write(str(time.monotonic()))
            lock.flush()
            frame = struct.pack("<68H", 0, *POWER_US)
            report(dev, b"irtranset", struct.pack("<H", len(frame) // 2))
            for offset in range(0, len(frame), 20):
                report(dev, b"irtransraw", frame[offset : offset + 20])
        for _ in range(32):
            time.sleep(0.3)
            if usb_state() == target:
                time.sleep(0.4)
                if usb_state() == target:
                    return target
        raise RuntimeError("No USB transition after a single press")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Expected status, on or off")
    print(request(sys.argv[1]))

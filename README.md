# FiiO AIR AMP for Home Assistant

[Guide en français](README.fr.md)

Local volume control for the **FiiO AIR AMP** streaming amplifier. This community
integration creates one Home Assistant receiver and works without a cloud account.
The settings form is available in English and French.

## What you can do

- Read the current volume, set an absolute level, and adjust it by one hardware step.
- See changes made on the amplifier or in FiiO Control at the next successful poll
  (nominally every 15 seconds).
- Read the input. USB is verified. Other inputs display a numeric ID until mapped.
- Inspect the `volume_raw`, `volume_max`, `input_id` and `input_label` attributes.

Home Assistant displays the percentage of the limit reported by the amplifier.
For example, 30 out of 90 appears as 33%. **100% requests the full reported
volume.** Start with a single downward step at a safe listening level.

The receiver reports *on* while its control service responds and *unavailable*
when communication fails. This does not establish whether music is playing.
Power, standby, mute, input selection, transport and EQ controls are outside
the scope of this release.

## Installation

Use Home Assistant Core 2026.12 or later. Give the amplifier a stable private
IPv4 address and allow Home Assistant to reach it on TCP 12100. Keep that
service on your trusted LAN. Do not forward the port from the internet.

1. Copy the repository's `custom_components/fiio_air_amp` directory to
   `/config/custom_components/fiio_air_amp`. Alternatively, when using a hosted copy,
   add its repository URL to HACS as a custom **Integration** and download it.
2. Restart Home Assistant Core.
3. Go to **Settings → Devices & services → Add integration → FiiO AIR AMP**.
4. Enter the reserved IPv4 address. The setup check reads device state only.
5. Assign the device to a room and add its media player to a dashboard.

To remove, delete the integration entry in Home Assistant, remove the component
folder or uninstall it through HACS, then restart Core.

## Apple Home

Use [HomeKit accessory mode](https://www.home-assistant.io/integrations/homekit/#accessory-mode)
with only this receiver selected. Avoid including it in any other bridge.
After pairing, open **Apple TV Remote** in iPhone Control Center, select
the FiiO and press the physical volume down button once. The Home tile
may show only a power button. Apple may offer power and mute controls
even though neither works with this version. This integration does not
provide AirPlay.

## Validation and compatibility

Hardware checks covered the identification response `0304`, USB input ID 1,
a reported maximum of 90, and a one-step round trip via the local protocol.
The Home Assistant 2026.12.3 entity and configuration form were exercised in
an isolated process. HomeKit volume actions were observed in Home Assistant.
Concurrent use with FiiO Control and long-running operation remain unverified.
Other firmware may return different values.
Unknown signatures or incompatible scales are rejected before a volume write.

The client uses short connections and serializes operations. It can reconnect
up to twice after a connection drop. It never repeats a volume write. If the
acknowledgement is lost, it checks the actual volume, maximum and input
on a new connection. If confirmation fails, check the
physical volume before retrying.

Run the included tests from the project directory with Python 3.12 or later.

```sh
python3 -m unittest discover -s tests -v
```

The tests use only the standard library and a simulated amplifier on loopback.
They never contact real audio equipment.

## Manufacturer documentation

FiiO describes [local app control](https://www.fiio.com/newsinfo/1145470.html)
and [mode switching](https://www.fiio.com/newsinfo/1145463.html).
The AIR AMP has seven modes and the K17 has eight. Only the USB input ID
has been verified on the AIR AMP. Its status includes a `muteMode` field.
The meaning of the field and the mute command remain unverified.
The [hardware guide](https://www.fiio.com/newsinfo/1145465.html) distinguishes
infrared standby from using the physical switch to cut power.

## Credits

The wire format and read/write command identifiers were informed by
[pimeys' FiiO K17 protocol research](https://github.com/pimeys/homeassistant-fiio-k17/blob/main/docs/protocol.md).
This is an independent AIR AMP implementation with its own client and fixtures.
See also the [FiiO Control connection guide](https://www.fiio.com/newsinfo/1145470.html).
This project is unaffiliated with FiiO.

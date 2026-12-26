# FiiO AIR AMP for Home Assistant

[Guide en français](README.fr.md)

Local volume, mute and source control for the **FiiO AIR AMP** streaming amplifier. This community
integration creates one Home Assistant receiver and works without a cloud account.
The settings form is available in English and French.

## What you can do

- Read the current volume, set an absolute level, and adjust it by one hardware step.
- See changes made on the amplifier or in FiiO Control at the next successful poll
  (nominally every 15 seconds).
- Set native mute with `media_player.volume_mute`.
- Select all seven inputs with `media_player.select_source`. Unknown input codes stay read-only.
- Read `is_volume_muted`, `source` and `source_list`. Mute and input selection require a valid `muteMode` value of 0 or 1.
- Inspect the `volume_raw`, `volume_max`, `input_id` and `input_label` attributes.

Home Assistant displays the percentage of the limit reported by the amplifier.
For example, 30 out of 90 appears as 33%. **100% requests the full reported
volume.** Start with a single downward step at a safe listening level.

**Changing inputs can cancel mute.** Before switching, the client limits the
volume to one hardware step, or zero when muted. It verifies the level,
switches input and reapplies mute if needed. **Raise the volume gradually
afterwards.** Selecting the current input leaves the level unchanged.
If an operation fails, check volume and mute before retrying.

The receiver reports *on* while its control service responds and *unavailable*
when communication fails. This does not establish whether music is playing.
Power, standby, transport and EQ control remain unsupported.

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

To update, back up the component folder, replace it with the new version and
restart Core. Keep the existing entry and HomeKit pairing. To roll back,
restore the saved folder and restart Core.

## Receiver inputs

| Display | ID | Default | French |
| --- | ---: | --- | --- |
| USB | 1 | USB | USB |
| OPT | 2 | Optical | Optique |
| COAX | 3 | Coaxial | Coaxial |
| LINE | 4 | Line In | Entrée ligne |
| BT | 6 | Bluetooth | Bluetooth |
| STREAM | 7 | Streaming | Streaming |
| LOCAL | 8 | Local playback | Lecture locale |

Names follow the Home Assistant system language at setup. Use the values of
`source_list` in automations. The old `IN 2` command still selects Optical.
ID 5 is excluded. Bluetooth mode may enable discovery. Selecting Local playback
does not by itself start a file.

## Apple Home

Use [HomeKit accessory mode](https://www.home-assistant.io/integrations/homekit/#accessory-mode)
with only this receiver selected. Avoid including it in any other bridge.
After pairing, open **Apple TV Remote** in iPhone Control Center, select
the FiiO and press the physical volume down button once. Use the speaker button
on the remote for mute. HomeKit receives the input list for the receiver.
Control visibility varies by Apple client. Power remains unsupported.
This integration does not provide AirPlay.

### When Home shows only a power button

The receiver settings may list the inputs even when the main controls show
no input picker. Look for the active input on the tile. For directional
navigation, paste the [optional automation](examples/apple-remote.yaml) into
a new Home Assistant automation in YAML mode. Replace every occurrence of
`media_player.fiio_air_amp` if needed. Avoid mapping the same keys twice.
Left selects the previous input and right selects the next, wrapping around.
Wait four seconds after a switch before pressing again. The automation
ignores other devices and key presses while running. This requires HomeKit
to emit `homekit_tv_remote_key_pressed`. If arrow presses do not reach
Home Assistant, use its native source selector. No extra pairing is required.

## Validation and compatibility

Hardware checks covered the identification response `0304`, USB input ID 1,
a reported maximum of 90, and a one-step round trip via the local protocol.
The Home Assistant 2026.12.3 entity and configuration form were exercised in
an isolated process. HomeKit volume actions were observed in Home Assistant.
If the receiver becomes unavailable, close FiiO Control and wait for the next
poll. Concurrent connections may prevent the device from answering identification.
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

- [SoC 124 firmware, Wi-Fi protocol and Apple Home volume controls (French)](docs/firmware-air-amp.fr.md)
- [Network standby tests and K17 firmware comparison (French)](docs/veille-wifi.fr.md)

FiiO describes [local app control](https://www.fiio.com/newsinfo/1145470.html)
and [mode switching](https://www.fiio.com/newsinfo/1145463.html).
The AIR AMP has seven modes and the K17 has eight. We observed and selected all
seven inputs on the AIR AMP at zero volume. Apple TV Remote mute and unmute
were verified with HomeKit. Mute and
source commands use `aa04` and `a607` responses followed by a fresh state check.
The [hardware guide](https://www.fiio.com/newsinfo/1145465.html) distinguishes
infrared standby from using the physical switch to cut power.

## Credits

The wire format and read/write command identifiers were informed by
[pimeys' FiiO K17 protocol research](https://github.com/pimeys/homeassistant-fiio-k17/blob/main/docs/protocol.md).
The [Omarchy protocol notes](https://github.com/homelabsealinsideout/omarchy-fiio-k17/blob/main/docs/PROTOCOL.md) informed the mute test on the AIR AMP.
This is an independent AIR AMP implementation with its own client and fixtures.
See also the [FiiO Control connection guide](https://www.fiio.com/newsinfo/1145470.html).
This project is unaffiliated with FiiO.

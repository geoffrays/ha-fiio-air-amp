# FiiO AIR AMP for Home Assistant

[Guide en français](README.fr.md) · [Changelog](CHANGELOG.md)

Control the FiiO AIR AMP over your own network: volume, mute, inputs and what is
playing. No cloud, no account. It also adds a tile to Apple
Home that shows the current song.

This is an independent project. It is not affiliated with FiiO.

## What you can do

| | Home Assistant | Apple Home app | Remote in Control Center |
| --- | --- | --- | --- |
| Set the volume with a slider | Yes | No, Apple Home offers none | No |
| Volume up and down | Yes | No | iPhone volume keys |
| Mute | Yes | Power button of the tile | Yes |
| Choose one of seven inputs | Yes | Yes | Left and right |
| See the title and artist | Yes | Yes, under the name of the tile | No |
| See the cover | Yes | No | No |
| Play, pause, next | With moOde or a linked player | No | Yes, with moOde or a linked player |
| Standby and wake | No known network command | No | No |

The Apple columns describe the [tile of this integration](#apple-home).

## Install

You need Home Assistant 2026.10 or later and a fixed local address for the amplifier.

1. In HACS, add `https://github.com/geoffrays/ha-fiio-air-amp` as a custom
   repository of type **Integration**, then download **FiiO AIR AMP**.
   To install by hand, copy `custom_components/fiio_air_amp` to
   `/config/custom_components/`.
2. Restart Home Assistant.
3. Open **Settings → Devices & services → Add integration** and choose **FiiO AIR AMP**.
4. Enter the IPv4 address of the amplifier. Setup only reads its state.

Home Assistant must reach TCP port 12100 on the amplifier. This service has no
password, so never open it to the Internet.

## Volume safety

A small amplifier can be very loud. These options are under
**FiiO AIR AMP → Configure → Volume and connection**:

| Option | Default | Effect |
| --- | --- | --- |
| Highest level | 90 | No command goes above it. The knob and the infrared remote are not limited. |
| Largest rise in one gesture | 20 levels | A slider pushed too far stops after 20 levels. Move it again two seconds later to continue. 0 removes the limit. |
| Levels per press | 1 | For the buttons and the iPhone volume keys. |
| Restore the volume after an input change | On | The input changes at level 1, then the previous level returns. |
| Stay connected | Off | Faster updates, but FiiO Control can no longer connect. |

Lowering the volume is never limited. The percentage of the player follows the
scale of the amplifier: 45 out of 90 is 50 %.

## What is playing

**Streaming, Bluetooth and Local playback.** The integration shows the title,
artist and album when the amplifier reports them. This comes from the protocol
of the FiiO K17 and still needs confirmation on the AIR AMP.

**USB, Optical, Coaxial and Line In.** The amplifier only receives sound, so it
cannot know the title. Tell the integration what is connected:

- **moOde.** Open **Configure → moOde player** and enter its address. The
  integration reads the library, AirPlay and Spotify Connect. In moOde, turn on
  **Metadata file** in the system settings: without it, AirPlay and Spotify have
  no title. Play, pause and next work for the library. AirPlay and Spotify are
  controlled by the phone that plays.
- **Anything else.** Open **Configure → Other players** and choose the Home
  Assistant player connected to that input, such as a television. Its title and
  cover appear on the FiiO player, which sends it the playback commands.

## Apple Home

The integration publishes its own tile. Under the name of the amplifier, it shows
the current song, or the input when nothing plays.

1. Open **Configure → Apple Home tile** and turn it on.
2. Open **Configure → Pair with Apple Home** to see the QR code.
3. In Apple Home, choose **Add Accessory** and scan it.
4. If you already share the amplifier through a HomeKit Bridge, remove it from that
   bridge. Otherwise you will see it twice.

Home Assistant may also offer to add the new accessory to itself. Ignore this
suggestion. It ends after the pairing.

| Control | Effect |
| --- | --- |
| Input list | Changes the input. The current one carries the title of the song. |
| Power button | Mutes, then restores the sound. No standby command is known. |
| iPhone volume keys, in the Control Center remote | One press each |
| Left and right in the remote | Previous and next input |
| Up and down in the remote | Next and previous song |
| Play and pause in the remote | moOde or the linked player |

Live titles need a home hub, such as a HomePod or an Apple TV. Apple Home draws no
volume slider for a receiver. This integration adds no fake light or fan to work
around it.

A [HomeKit Bridge in accessory mode](https://www.home-assistant.io/integrations/homekit/#accessory-mode)
also works, without the title. Its arrow keys need
[this automation](examples/apple-remote.yaml), which the tile makes unnecessary.

## Entities

| Entity | Enabled | Role |
| --- | --- | --- |
| Media player | Yes | Volume, mute, input, what is playing |
| Volume up, Volume down | Yes | One press each |
| Equalizer | No | Experimental. Uses the preset codes of the K17. Unavailable if the amplifier does not answer. |

The player also has the attributes `volume_raw`, `volume_max`, `input_id` and
`input_label`.

## When something goes wrong

- **Unavailable.** The amplifier is off, in standby, away from the network, or
  used by FiiO Control. It accepts one client at a time.
- **Command not confirmed.** The integration never repeats a command. It reads
  the amplifier again and reports a difference. Check the display.
- **New address.** Use **Reconfigure** in the menu of the integration. Do not
  delete the entry, so that your entities and the pairing stay.
- **Reporting a bug.** Attach the diagnostics file. The integration leaves out
  the addresses and the names of linked players.

## What has been verified

| | Status |
| --- | --- |
| Volume, mute and seven inputs | Commands checked on an AIR AMP with firmware 124 and signature `0304` |
| Connection reuse, limits, volume restored after an input change | Simulator |
| Apple Home tile | Paired with a HomeKit client over the network, on Home Assistant 2026.12.3. Not yet checked in the Apple Home app |
| moOde | Replies written from the source code of moOde 10.3.7 |
| HomeKit Bridge | Real HomeKit accessory code of Home Assistant 2026.12.3, simulated amplifier |
| Song information and equalizer | Documented for the K17, not confirmed on the AIR AMP |

Research notes, in French: [protocol and firmware](docs/firmware-air-amp.fr.md),
[standby and wake over Wi-Fi](docs/veille-wifi.fr.md).

## Develop

```bash
pip install -r requirements_test.txt
pytest --cov
```

The tests run a local simulator. They never contact an amplifier.

## Thanks

The protocol of the K17 was documented by
[pimeys](https://github.com/pimeys/homeassistant-fiio-k17),
[benedictjohannes](https://github.com/benedictjohannes/fiio-direct-remote) and
[homelabsealinsideout](https://github.com/homelabsealinsideout/omarchy-fiio-k17).

Released under the [MIT License](LICENSE).

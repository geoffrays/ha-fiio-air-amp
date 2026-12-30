# FiiO AIR AMP for Home Assistant

[Guide en français](README.fr.md) · [Install](#install) · [Updates](#updates) · [Infrared power](docs/infrared.md) · [Changelog](CHANGELOG.md)

Control volume, mute and inputs on your FiiO AIR AMP over your local network.
Add standby and wake with an optional infrared transmitter. No cloud or
account is required. An optional Apple Home tile can display the current song.

This is an independent project. It is not affiliated with FiiO.

## What you can do

| | Home Assistant | Apple Home app | Remote in Control Center |
| --- | --- | --- | --- |
| Set the volume with a slider | Yes | No, Apple Home offers none | No |
| Volume up and down | Yes | No | iPhone volume keys |
| Mute | Yes | Tile power button when IR is disabled | Yes |
| Choose one of seven inputs | Yes | Yes | Left and right |
| See the title and artist | Yes | Yes, under the name of the tile | No |
| See the cover | Yes | No | No |
| Play, pause, next | With moOde or a linked player | No | Yes, with moOde or a linked player |
| Standby and wake | Optional infrared control | Power button with IR enabled | Untested |

The Apple columns describe the [tile of this integration](#apple-home).

## Install

You need Home Assistant 2026.10 or later and a fixed local IPv4 address for
the amplifier. **Already configured?** See [Updates](#updates) to keep your
existing entry and Apple Home pairing.

<!-- ha-marketplace:exclude-start -->

### 1. Install from Home Assistant

[![Open FiiO AIR AMP in the Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=geoffrays&repository=ha-fiio-air-amp&category=integration)

Home Assistant 2026.11 and later include the [Marketplace](https://www.home-assistant.io/integrations/marketplace/#custom-repositories).
As an administrator, open the link on the correct instance, connect GitHub if
prompted and confirm the repository. Select **FiiO AIR AMP → Install** and
review the proposed stable version.

You can also open **Settings → Marketplace → Add from link** and enter
`geoffrays/ha-fiio-air-amp`. Select **Integration** if prompted for a type.

**Home Assistant 2026.10** still uses [HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=geoffrays&repository=ha-fiio-air-amp&category=integration).
Add the repository, download the stable release and restart Home Assistant.

**Manual installation.** Copy the `custom_components/fiio_air_amp` folder
from the [stable release](https://github.com/geoffrays/ha-fiio-air-amp/releases/latest)
into `/config/custom_components/` and restart Home Assistant.

### 2. Set up a new amplifier

[![Add FiiO AIR AMP to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=fiio_air_amp)

<!-- ha-marketplace:exclude-end -->

After installation, restart Home Assistant if prompted. If the setup form
does not open, go to **Settings → Devices & services → Add integration →
FiiO AIR AMP**. Enter the amplifier’s IPv4 address. Setup only reads its state.

Home Assistant must reach TCP port 12100 on the amplifier. This service has no
password, so never open it to the Internet.

## Updates

**Upgrading to 0.5.2.** Home Assistant now handles the Apple Home libraries
before setup, even when the optional tile is off. Keep your existing FiiO
entry, infrared settings and Apple Home pairing.

**Coming from 0.5.0 or earlier?** The experimental equalizer was removed in 0.5.1 because
its commands have not been verified on the AIR AMP. If you enabled it, remove
references to the old selector from your dashboards and automations.

**Previously installed by hand?** Back up any local changes. Install the stable
release through the Marketplace once and restart Home Assistant. Keep the
existing FiiO entry and dismiss any prompt to add another one. If you use
HomeKit Bridge, leave the optional Apple Home tile off to preserve the
pairing and avoid a duplicate.

**Already installed through the Marketplace or HACS?** New versions appear
under **Settings → Updates**. For repositories added by link, keep GitHub
connected to the Marketplace. When upgrading to Home Assistant 2026.11, the
Marketplace automatically takes over existing HACS installations.

## Volume safety

A small amplifier can be very loud. These options are under
**FiiO AIR AMP → Configure → Volume and connection**:

| Option | Default | Effect |
| --- | --- | --- |
| Highest level | 90 | The integration cannot raise the volume above this level. The knob and the infrared remote are unaffected. |
| Largest rise in one gesture | 20 levels | A slider pushed too far stops after 20 levels. Move it again two seconds later to continue. 0 removes the limit. |
| Levels per press | 1 | For the buttons and the iPhone volume keys. |
| Restore the volume after an input change | Off | The new input stays at level 1 or lower. When enabled, restoration respects both volume limits. |
| Stay connected | Off | Faster updates, but FiiO Control can no longer connect. |

Lowering the volume is never limited. The player shows 50% at level 45 of 90.

**Upgrading from beta 1** disables automatic volume restoration once. Inputs
can differ in loudness. If you opt back in, a switch from 70 drops to 1, then
returns to at most 21 with the default rise limit. Setting that limit to 0
allows the entire previous level up to the configured maximum. Switching
while muted keeps the volume at zero even after unmuting.

**Using HomeKit Bridge** requires no new pairing for these fixes. A 1% request
through the bridge selects level 1 of 90. A direct Home Assistant request of
`1.0` still means 100%, subject to the limits. Use Home Assistant for precise
levels. The tested bridge rejects raw percentages above 1 before they reach
the integration. The iPhone volume keys use separate relative commands.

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

## Optional infrared power

In 0.5.0 or later, open **FiiO AIR AMP → Configure → Infrared power**.
This feature starts disabled. Use the [setup guide](docs/infrared.md)
to choose one method and verify power feedback.

- **FLIRC on moOde**. Follow the [setup guide](docs/infrared.md) and enter
  only the moOde IPv4 address. Leave the amp attached to moOde over USB and
  keep the front panel in sight of the transmitter. Check that the USB device
  remains present on every input you use and disappears in standby.
- **Other emitter**. Select a button or script that sends one power toggle
  and an independent binary sensor that is on when the amp is awake.
  A ping or a copy of the last requested state is insufficient.

The existing player gains turn-on and turn-off actions. **If you already
use HomeKit Bridge, keep it and leave the separate tile disabled.** The
same power button sends infrared commands. Mute remains available in the
remote. Review scenes that use the power button.

Keep the hardware switch on. Allow the status to settle and wait at least
12 seconds between opposite commands. The key toggles power, so the
integration never retries a press automatically. Check the display, IR path
and USB cable before retrying. To disable, clear all three fields and save.

## Apple Home

The optional tile shows the current song or the active input. Home Assistant
installs the required libraries before setup. The tile works without HomeKit
Bridge and uses a separate pairing. If your amplifier is already in Apple
Home through the bridge, leave the tile off to avoid a duplicate.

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
| Power button | Standby and wake with infrared enabled. Otherwise toggles mute on this optional tile. |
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

The player also has the attributes `volume_raw`, `volume_max`, `input_id` and
`input_label`.

## When something goes wrong

- **Unavailable.** Check the network and close FiiO Control. The amp accepts one client at a time. Confirmed standby appears as off with infrared enabled and unavailable otherwise.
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
| Infrared power | Two complete USB standby/wake cycles with FLIRC Gen2 4.6.5 and Core 2026.12.3, one from Apple Home on Mac and one from Home Assistant. Original HomeKit Bridge tile retained. |
| Automated suite | 149 tests passed on each of Core 2026.10.4 and 2026.12.3 with a simulated amplifier. |
| HomeKit Bridge | On a real AIR AMP, a 1% request through the receiver code produced 1/90. |
| Existing Apple Home pairing | Verified on upgrade from 0.3.0 to 0.4.0b2. The same tile switched USB → Optical → USB. The amplifier reported 3 → 1 → 1 out of 90. |
| Marketplace installation | On Home Assistant 2026.12.3, switching a manual 0.4.0 installation to the Marketplace preserved the existing player and HomeKit Bridge pairing. Apple Home showed a single receiver after restart. |
| Song information | Documented for the K17, not confirmed on the AIR AMP |

Research notes, in French: [protocol and firmware](docs/firmware-air-amp.fr.md),
[standby and wake over Wi-Fi](docs/veille-wifi.fr.md).

## Develop

```bash
pip install -r requirements_test.txt
pytest --cov
```

The tests use a local simulator. They never contact an amplifier.

For 0.5.2, the standard test run used Python 3.14, HAP-python 5.0.0 and
`pytest-homeassistant-custom-component==0.13.375`, which pins Core 2026.10.4.
The second run used a separate environment with Core 2026.12.3, HAP-python
5.2.0 and SQLAlchemy 2.1.9. In that environment only, the test helper
loaded `homeassistant` before pytest for the HTTPX alias and supplied a
no-op compatibility function for the removed `_clear_logger_overwrites`. Both runs used
the unmodified HomeKit Bridge and media player code from their Core versions.

## Thanks

The protocol of the K17 was documented by
[pimeys](https://github.com/pimeys/homeassistant-fiio-k17),
[benedictjohannes](https://github.com/benedictjohannes/fiio-direct-remote) and
[homelabsealinsideout](https://github.com/homelabsealinsideout/omarchy-fiio-k17).

Released under the [MIT License](LICENSE).

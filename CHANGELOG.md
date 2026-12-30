# Changelog

## 0.5.2 — 2026-12-30

- Declare the Apple Home tile and QR code libraries in the integration
  manifest so Home Assistant can install them before setup. Starting the tile
  no longer loads HomeKit Bridge's requirements.
- Keep the existing receiver and Apple Home pairing. The standalone tile
  remains optional.

## 0.5.1 — 2026-12-29

- Remove the experimental equalizer. Its preset codes were documented for
  the K17 and have not been verified on the AIR AMP. The integration no longer
  queries presets or sends commands to change them.
- On upgrade, remove only the retired selector from the entity registry,
  even if it was renamed or enabled. Remove any references to it from your
  automations and dashboards. Keep the existing receiver and HomeKit pairing.

## 0.5.0 — 2026-12-27

- Add optional infrared standby and wake to the existing media player and
  HomeKit power button. Existing pairings and source identifiers stay in place.
- Use a FLIRC on moOde with USB feedback, or a button or script plus an
  independent binary sensor. Setup checks feedback without sending a command.
- Keep a confirmed sleeping amp available for wake. Refuse ambiguous commands
  and suppress duplicate presses. Infrared stays disabled until configured.
- Verified standby and wake from Apple Home on Mac and Home Assistant with
  the original HomeKit Bridge pairing, a FLIRC USB Gen2 running 4.6.5 and
  an AIR AMP on USB. Other inputs require checking USB feedback first.

[Infrared setup](docs/infrared.md) · [Guide en français](docs/infrared.fr.md)

## 0.4.1 — 2026-12-27

- Classify the AIR AMP under Speakers & audio with local network connectivity.
- Add Marketplace installation links and setup instructions in English and
  French, including how to keep an existing HomeKit Bridge pairing.
- Validate the integration with the Marketplace and Hassfest checks on GitHub.

The amplifier controls and pairing code are unchanged from 0.4.0. Keep your
existing Home Assistant entry when updating.

## 0.4.0 — 2026-12-26

This stable release uses the same integration code as 0.4.0b2.

- Set a volume ceiling, limit slider increases and choose the step size for
  the new volume buttons. Input changes stay at level 1 or lower by default.
- Read playback information from moOde or a linked player. The optional Apple
  Home tile can display the current track and requires separate pairing.
  Leave it off to keep using your existing HomeKit Bridge without duplicates.
- Change the amplifier address while keeping the receiver and its pairing.
- Verified on an AIR AMP with firmware 124. A 1% request through the HomeKit
  receiver code produced 1/90. Switching from USB to Optical in Apple Home
  reduced the level from 3 to 1. Returning to USB kept it at 1. A separate
  muted switch stayed at zero after unmuting.

## 0.4.0 beta 2

### Volume safety

- Fixed a HomeKit Bridge request for 1% that could reach 90/90 even with
  beta 1's default rise limit. The receiver checks the origin of the service
  call, so native Home Assistant requests of `1.0` still mean 100%.
- Input changes now leave the volume at 1 or lower by default. Upgrading
  resets automatic restoration to off once, including entries saved with
  beta 1's default enabled. The other options and pairing are preserved.
- Opt-in restoration respects both the level ceiling and the rise limit.
  A switch while muted leaves the volume at zero, even on a later unmute.
- Tested with the Home Assistant 2026.10.4 and 2026.12.3 HomeKit receiver
  and a simulated amplifier. See 0.4.0 above for subsequent hardware tests.

## 0.4.0 beta 1

This version is tested against a simulated amplifier and real Home Assistant
and HomeKit code. Its new write sequences still need a check on the hardware.

### Added

- Volume limit, largest rise per gesture and levels per press.
- Volume up and volume down buttons.
- Apple Home tile that shows the current song, with pairing in the options.
- What moOde plays, including AirPlay and Spotify Connect.
- Title, artist, album and playback state, when the amplifier reports them.
- Linked players: show what plays on each input and control it.
- Address change without losing entities or the Apple Home pairing.
- Diagnostics, firmware version, icon, translated errors.
- Experimental equalizer presets, disabled by default.

### Changed

- The connection is reused for eight seconds instead of being opened for each command.
- Presses that arrive together become one write. Late presses no longer raise the volume.
- The previous volume returns after an input change. An option keeps it at 1.
- The IP address is no longer used as an identifier. Existing entries migrate by themselves.

### Known issue

- The new tile converted percentages correctly. The rise limit alone did
  not fix 1% requests from the existing HomeKit Bridge. See beta 2 above.

## 0.3.0

- All seven inputs, and input navigation with the Apple remote.

## 0.2.0

- Native mute and input selection.

## 0.1.1

- Recovery after a lost connection, without repeating a volume command.

## 0.1.0

- First version: volume and current input.

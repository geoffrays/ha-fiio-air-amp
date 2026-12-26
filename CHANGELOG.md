# Changelog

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
  and a simulated amplifier. No live hardware or Apple Home test for beta 2.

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

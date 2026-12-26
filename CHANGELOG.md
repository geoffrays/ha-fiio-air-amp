# Changelog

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

### Fixed

- A HomeKit request for 1 % asked for full volume, because the Home Assistant
  bridge sends 1 and the action reads it as 100 %. The rise is now limited.

## 0.3.0

- All seven inputs, and input navigation with the Apple remote.

## 0.2.0

- Native mute and input selection.

## 0.1.1

- Recovery after a lost connection, without repeating a volume command.

## 0.1.0

- First version: volume and current input.

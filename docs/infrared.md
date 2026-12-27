# Standby and wake for the FiiO AIR AMP

[Guide en français](infrared.fr.md) · [Integration overview](../README.md)

The AIR AMP remote has a single toggle key. The integration checks the amp
over FiiO Link and uses a separate power observation before it sends that key.
Power control starts disabled. In **Settings → Devices & services → FiiO AIR
AMP → Configure → Infrared power**, choose one method. Saving reads the
sensor without sending a command.

**Already paired with Apple Home?** Keep the existing receiver and its
HomeKit Bridge. Leave the optional separate tile off. If you already use
the separate tile on its own, keep it as your only receiver. With infrared
enabled its power button controls standby and wake. Mute remains separate.
Check any scenes that use the power button.

## Method 1 · Home Assistant button or script and sensor

Use this option if Home Assistant already controls your IR transmitter.
It requires no SSH or moOde.

1. Prepare a `button` or `script` that sends the remote’s power key
   exactly once. Avoid repeat loops and calls back to the FiiO player.
2. Select a separate `binary_sensor` that is on when the amp is awake and
   off in standby. A power meter with a threshold tested in both states
   can work. Check it using the physical controls first. A ping or a copy
   of the last requested state is insufficient.
3. Leave the IPv4 field empty, select both entities and save.

This method was tested in simulation. The FLIRC method below was also
tested with a physical AIR AMP on its USB input.

## Method 2 · FLIRC USB on moOde

The Marketplace installs the Home Assistant integration. Install the two
moOde files separately. The helper checks the local USB device under a
lock, emits at most one frame per request and checks the result. It includes
the power code. It runs on demand and leaves the FLIRC programming intact.

### Requirements

- One FLIRC USB Gen2 (`20a0:0006`, command interface 0, firmware 4.6.5)
  and one AIR AMP (`2972:0105`) on the same moOde host. The helper is
  intentionally restricted to this combination. Aim the FLIRC at the front
  of the amp. A USB extension cable can help with placement.
- Confirm with `lsusb` that the FiiO stays present on each input you use and
  disappears when you put it in standby. Leave both USB cables connected.
  If input selection or another device changes the USB state, use a separate
  power sensor and the button/script option instead.
- Home Assistant Core must have an OpenSSH client available in its own
  runtime. The built-in helper expects the moOde user `pi`, TCP port 22
  and a fixed private IPv4 address. Keep SSH on your LAN. Reserve both
  addresses or update the key restrictions when they change.
- Use only a host you administer. The wrapper runs three exact commands
  via non-interactive sudo and Python 3. Keep all helper files and parent
  directories owned by root and unwritable by other users.

### Install on moOde

Review [the wrapper](../examples/fiio-ir-command) and
[the Python helper](../examples/flirc_moode.py) from the same version
as the integration. From a directory containing those files, run on moOde

```sh
sudo install -d -o root -g root -m 755 /usr/local/lib/fiio-ir
sudo install -o root -g root -m 755 fiio-ir-command /usr/local/lib/fiio-ir/
sudo install -o root -g root -m 644 flirc_moode.py /usr/local/lib/fiio-ir/
sudo -n /usr/bin/python3 -IB /usr/local/lib/fiio-ir/flirc_moode.py status
```

The last command prints `on` when the USB amp is present and `off` otherwise.
It does not transmit IR. If sudo requires a password, have an administrator
allow just these invocations with the exact arguments `status`, `on` and
`off` individually. Never grant unrestricted passwordless Python or shell
access for the integration.

### Restrict the SSH key

1. On Home Assistant, create a private directory under the configuration
   directory, e.g. `/config/.ssh/fiio_air_amp/<moOde-IPv4>/` (mode 700).
   Generate a new dedicated Ed25519 key pair there as `id_ed25519` and
   `id_ed25519.pub`. Use a file readable only by the Core user (mode 600)
   and no interactive passphrase. Keep the private key on Home Assistant.
   In the empty directory run
   `ssh-keygen -t ed25519 -N '' -f ./id_ed25519 -C fiio-ir`.
2. Verify moOde's SSH host public key on its local console or through a
   previously trusted connection. Read it with
   `cat /etc/ssh/ssh_host_ed25519_key.pub`. On Home Assistant, create
   `known_hosts` in the same directory as the private key with one verified
   line of the form `<moOde-IPv4> ssh-ed25519 <moOde-host-public-key>`.
3. On moOde, back up the existing authorized keys, then append one line to
   the `pi` account's `~/.ssh/authorized_keys`. Replace the placeholders
   with the source IPv4 address seen by moOde and the public key data.
   Use the second field of `id_ed25519.pub` as the public key data. Keep
   the [OpenSSH restrictions](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT)
   and the other keys already in that file.

```text
from="<HA-IPv4>",restrict,command="/usr/local/lib/fiio-ir/fiio-ir-command" ssh-ed25519 <public-key-data> fiio-ir
```

4. In the **existing** FiiO entry, choose **Configure → Infrared power**.
   Enter only the moOde address. Saving checks the feedback link. Use the
   existing HomeKit Bridge if the player is already in Apple Home.

## Test and troubleshoot

Stop playback, lower the volume, keep the amplifier's main switch on and check the display.
Request standby from the existing player. Verify that the amp disappears
from USB and the player reads off. Wait at least 12 seconds before wake.
Check that USB returns and FiiO Link reports the actual input and volume.
If the state is uncertain, check the hardware before issuing a new command.
An obstructed IR path, an unplugged cable, a powered-off host or loss of both
feedback paths can prevent or misrepresent a power change.

On our USB test setup, the amp disappeared two seconds after the standby
command reached moOde and returned five seconds after wake. Network control
took a few more seconds to reconnect.

| Symptom | Check |
| --- | --- |
| Feedback unavailable | Check the sensor, FLIRC connection, SSH client in Core, keys, user and permitted source address. |
| A responsive amp appears off in USB feedback | Check the cable, input and sensor polarity. The integration blocks a conflicting toggle. |
| Unconfirmed change | Check the display and line of sight before trying again. Let FiiO Link reconnect. |
| Player unavailable | Close FiiO Control and check connectivity. Network loss alone cannot confirm standby. Simultaneous network and USB loss can look like standby. |

## Disable or remove

To disable infrared, clear all three infrared fields and save. To decommission
the helper, remove just its restricted key line on moOde, its two helper
files and any dedicated sudo policy, then retire its dedicated key directory
on Home Assistant. Leave the existing media player and HomeKit pairing intact.

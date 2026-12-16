# RedThunder K95 clock synchronization for Fedora and Arch Linux

A Python 3 helper sends local time and date to the K95 over Linux hidraw. It
supports the wired keyboard `258a:019d` and the wireless receiver `258a:0150`.
A systemd timer runs at boot and every minute, and a udev rule triggers a sync
when the keyboard or receiver is connected. Unplugging the device is treated as
a no-op.

The helper matches each interface by its exact HID report descriptor rather
than a fixed hidraw number.

The installer detects Fedora and Arch Linux from `/etc/os-release` and selects
the matching setup automatically. Fedora keeps its SELinux context relabel via
`restorecon`; Arch skips that step because SELinux is not enabled by default.

## Connection

- **Wired:** connect the keyboard by USB cable and select **wired mode**. The
  driver uses vendor interface `01` of `258a:019d` and its 520-byte feature
  report ID `0x09`.
- **Wireless:** plug in the `258a:0150` receiver and turn the keyboard on. The
  driver uses vendor interface `01`, which exposes the 20-byte report ID
  `0x13`. The boot keyboard interface `00` is ignored. The driver sends the
  clock packet and waits for the receiver to echo it.

The helper uses the system timezone from `/etc/localtime`, including DST, and
copies the computer's local time. Normal system time synchronization keeps that
time accurate.

## Install or reinstall

```sh
cd ~/Workspace/RedThunkder-K95-Clock-Driver
python3 -m unittest -v
sudo bash install.sh
```

Runtime requirements on both distributions are Python 3 with its standard
library, systemd, and udev. On Arch, install them with
`sudo pacman -S --needed python systemd` if they are not already present.

The installer verifies the systemd units and udev rule, reloads systemd and
udev, enables the timer, and runs the service once.

## Status and manual sync

```sh
systemctl list-timers redthunder-k95-clock.timer
journalctl -u redthunder-k95-clock.service -n 20 --no-pager
sudo systemctl start redthunder-k95-clock.service
python3 k95_clock.py --dry-run
```

The oneshot service normally shows **inactive (dead)** between runs; the timer
should show **active (waiting)**. A successful transfer is logged as
`clock report sent`. Wireless sync also requires the receiver's matching echo;
a timeout is reported as a failed sync. There is no clock readback on the
wired path; the keyboard display confirms the result.

If the clock stops updating, check the connection mode and run `--dry-run`. A
firmware revision may expose a different descriptor; inspect it before
extending the match. Permission, USB, and acknowledgement errors appear in the
journal and are retried at the next minute.

## Remove

```sh
cd ~/Workspace/RedThunkder-K95-Clock-Driver
sudo bash uninstall.sh
```

## Layout

- `k95_clock.py`: hidraw clock sync helper
- `test_k95_clock.py`: unit tests
- `lib/platform.sh`: Fedora/Arch detection and platform settings
- `systemd/`: service and timer units
- `udev/`: device connection rule
- `install.sh` / `uninstall.sh`: system installation scripts
- `PROTOCOL.md`: packet formats and reverse-engineering notes

`innoextract` was used during initial research to inspect the vendor installer
and is not a runtime dependency.

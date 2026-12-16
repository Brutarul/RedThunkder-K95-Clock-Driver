# K95 clock protocol and evidence

## Source

The official downloads page <https://redthundergame.com/gsjj> lists
**RedThunder K95 US Setup.zip** (2025-08-07), download ID 165048.
The examined package was retrieved from the public mirror linked at
<https://oemdrivers.com/keyboard-redthunder-k75> (the archive contains the K95
installer and configuration).

SHA-256 of the analyzed files:

```text
7f266b05ae3efb16ec1abc8942d788b2dd77d92d703505c42be9431cd9e86d1c  k95-us.zip
92283ec395787b3976d8947ff829cf07587e710aca92e96fb767e8cf69817e17  OemDrv.exe
```

`app/Dev/kb/K95/KB.ini` identifies `Fw=26`, wired VID/PID `258a:019d`, wireless
VID/PID `258a:0150`, and `SendSysParam=2000`.

The installer was extracted with innoextract. OemDrv.exe was statically
disassembled and its clock-packet routines emulated in Unicorn with a fake USB
handle; HidD_SetFeature was intercepted rather than executed. No Windows utility
or firmware updater was run on the keyboard.

## Reverse-engineering landmarks (OemDrv.exe image base 0x400000)

- `0x40b8e6` selects the G5 keyboard class for Fw 26.
- `0x468c30` builds the 14-byte system status block from Windows SYSTEMTIME and
  three status values, then calls virtual slot `0x54`.
- For wired G5KB, vtable `0x615014` slot `0x54` points to `0x490120`.
- `0x490120` sends command `0x0b`, 14 payload bytes, through `0x48f100`.
- `0x48f100` constructs a zero-padded 520-byte feature report and calls
  HidD_SetFeature via `0x5bd7cc`.
- For wireless CDev3632, vtable `0x612a64` slot `0x54` points to `0x48a590`.
- `0x48a590` sends command `0x0b`, 14 payload bytes, through `0x489b90`.
- `0x489b90` wraps payload chunks in 20-byte report ID `0x13` packets, sends
  them with `WriteFile` via `0x48a940`, and waits for matching input packets
  through `0x489760`.
- Fw 26 uses wired report ID 9. The connected wired device descriptor specifies
  feature report 9 with 519 data bytes, matching 520 bytes including the report
  ID.
- The wireless receiver exposes interface `00` as a boot keyboard. Vendor
  interface `01` has report ID `0x13` with 19 input bytes and 19 output bytes,
  matching 20 bytes including the report ID.

## Wired packet

All offsets include the report ID at byte 0. Numeric fields are binary, not BCD.

| Offset | Bytes | Meaning |
| --- | --- | --- |
| 0 | `09` | HID feature report ID |
| 1 | `0b` | System status / clock command |
| 2–3 | `00 00` | Subcommand / reserved |
| 4 | `01` | Packet count |
| 5 | `00` | Packet index |
| 6–7 | `0e 00` | Payload length, little-endian (14) |
| 8–10 | `00 00 00` | Non-clock system-status fields, supplied as zero |
| 11–12 | e.g. `ea 07` | Full year, little-endian (2026) |
| 13 | 1–12 | Month |
| 14 | 1–31 | Day of month |
| 15 | 0–23 | Hour, local time |
| 16 | 0–59 | Minute |
| 17 | 0–59 | Second |
| 18 | 0–6 | Day of week, Sunday = 0 |
| 19–21 | zero | Unused trailing payload bytes |
| 22–519 | zero | Padding |

The vendor clock builder leaves the final three payload bytes uninitialized;
this implementation explicitly zeros them. The other three non-clock status
bytes are also zero because the helper does not supply PC utilization/status
data.

Emulating the vendor code for Friday, 2026-10-30 14:37:52 produces:

```text
09 0b 00 00 01 00 0e 00 00 00 00 ea 07 0a 1e 0e 25 34 05 00 00 00
```

followed by zero padding to 520 bytes. This is the independent test oracle.
Linux transmits it with `HIDIOCSFEATURE(520)`. No checksum or preceding
configuration/firmware command is required for the tested wired keyboard.

## Wireless packet

The wireless path carries the same 14-byte clock payload inside a 20-byte
hidraw output report on interface `01`. The receiver echoes the accepted packet
as a 20-byte input report.

| Offset | Bytes | Meaning |
| --- | --- | --- |
| 0 | `13` | HID output report ID |
| 1 | `0b` | System status / clock command |
| 2 | `01` | Packet count |
| 3 | `00` | Packet index |
| 4 | `0e` | High nibble subcommand (`0`), low nibble payload length (14) |
| 5–7 | `00 00 00` | Non-clock system-status fields, supplied as zero |
| 8–9 | e.g. `ea 07` | Full year, little-endian (2026) |
| 10 | 1–12 | Month |
| 11 | 1–31 | Day of month |
| 12 | 0–23 | Hour, local time |
| 13 | 0–59 | Minute |
| 14 | 0–59 | Second |
| 15 | 0–6 | Day of week, Sunday = 0 |
| 16–18 | zero | Unused trailing payload bytes |
| 19 | checksum | Sum of bytes 0–18 modulo 256 |

For Friday, 2026-10-30 14:37:52 the packet is:

```text
13 0b 01 00 0e 00 00 00 ea 07 0a 1e 0e 25 34 05 00 00 00 b2
```

Linux writes the 20 bytes to `/dev/hidrawN` and reads input reports until a
packet with report ID `0x13`, command `0x0b`, error flag clear, index `0`, and a
valid checksum is received.

## Hardware validation

On 2026-10-30 at 23:30:14 CET, the 520-byte wired report was accepted through
`/dev/hidraw9`. I confirmed that the keyboard displayed the matching local date
and time. Hidraw numbering is dynamic; production code discovers it through
sysfs on every run.

On 2026-12-16 at 13:08:00 +02:00, the wireless packet was sent through
`/dev/hidraw6` on Arch Linux:

```text
13 0b 01 00 0e 00 00 00 ea 07 0c 10 0d 08 00 03 00 00 00 52
```

The receiver returned the identical 20-byte packet, confirming acknowledgement.

The systemd service also completed successfully after installation on Arch
Linux, and the timer was verified enabled and active. Protocol and
error-handling tests, systemd unit validation, and udev rule validation passed.
Physical replug, reboot, and suspend/resume were not exercised during initial
installation.

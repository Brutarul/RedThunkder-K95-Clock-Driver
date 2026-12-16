#!/usr/bin/python3

import argparse
import datetime as dt
import errno
import fcntl
import os
from pathlib import Path
import select
import struct
import sys
import time


REPORT_SIZE = 520
WIRELESS_REPORT_SIZE = 20
WIRELESS_RESPONSE_TIMEOUT = 2.0
HIDIOCSFEATURE = (3 << 30) | (REPORT_SIZE << 16) | (ord('H') << 8) | 0x06
HIDIOCGRAWINFO = (2 << 30) | (8 << 16) | (ord('H') << 8) | 0x03

HID_BUS_USB = 0x03
VENDOR_ID = 0x258A
PRODUCT_ID = 0x019D
WIRELESS_PRODUCT_ID = 0x0150
INTERFACE_NUMBER = '01'
DEVICE_NAME = 'SINO WEALTH K95'
WIRELESS_DEVICE_NAME = 'SINOWEALTH Gaming KB'
HID_ID = '0003:0000258A:0000019D'
WIRELESS_HID_ID = '0003:0000258A:00000150'
WIRED_REPORT_ID = 0x09
WIRELESS_REPORT_ID = 0x13
CLOCK_COMMAND = 0x0B

REPORT_DESCRIPTOR = bytes.fromhex(
    '0601000980a10185011981298315002501950375018102950175058101c0'
    '050c0901a101850219002aff02150026ff7f950175108100c0'
    '0602ff0901a1018503150026ff00092f750895038102c0'
    '05010906a1018504050719e029e715002501750195088102050719002967'
    '150025017501956881020985098709880989098a098b09910992750195088102c0'
    '0600ff0901a1018505150026ff00190029ff75089505b102c0'
    '0600ff0901a1018506150026ff00190129027508960704b102c0'
    '0602ff0902a1018509150026ff007508950709028100150026ff0019012902'
    '7508960702b102c0'
    '05010902a10185070901a1000509150025011901290575019505810295038101'
    '050116008026ff7f093009317510950281061581257f0938750895018106'
    '050c0a380295018106c0c0'
)
WIRELESS_REPORT_DESCRIPTOR = bytes.fromhex(
    '0602ff0902a1018513150026ff00750895130902810009029100c00601000980'
    'a10185011981298315002501950375018102950175058101c0050c0901a10185'
    '0219002aff02150026ff7f950175108100c00602ff0901a1018503150026ff00'
    '092f750895038102c005010906a1018504050719e029e7150025017501950881'
    '02050719002967150025017501956881020985098709880989098a098b099109'
    '92750195088102c00600ff0901a1018505150026ff00190029ff75089505b102'
    'c00600ff0901a1018506150026ff00190129027508960704b102c00601ff0901'
    'a101850a150026ff001901290275089507b102c005010902a10185070901a100'
    '0509150025011901290575019505810295038101050116008026ff7f09300931'
    '7510950281061581257f0938750895018106050c0a380295018106c0c0050109'
    '0ea101850b050d0921a100050909019501750115002501810205010937950175'
    '0f550f651436f0f146100e16f0f126100e810609307510550d6513350046c05d'
    '150026ff7f8102093146b0368102050d094836b80b46b80b16b80b26b80b8103'
    'c0c0'
)


def clock_payload(now):
    payload = bytearray(14)
    struct.pack_into(
        '<H6B',
        payload,
        3,
        now.year,
        now.month,
        now.day,
        now.hour,
        now.minute,
        now.second,
        (now.weekday() + 1) % 7,
    )
    return payload


def clock_report(now):
    payload = clock_payload(now)
    report = bytearray(REPORT_SIZE)
    report[:6] = bytes([WIRED_REPORT_ID, CLOCK_COMMAND, 0, 0, 1, 0])
    struct.pack_into('<H', report, 6, len(payload))
    report[8:8 + len(payload)] = payload
    return report


def wireless_packet(now):
    payload = clock_payload(now)
    packet = bytearray(WIRELESS_REPORT_SIZE)
    packet[0] = WIRELESS_REPORT_ID
    packet[1] = CLOCK_COMMAND
    packet[2] = 1
    packet[3] = 0
    packet[4] = len(payload)
    packet[5:5 + len(payload)] = payload
    packet[-1] = sum(packet[:-1]) & 0xFF
    return packet


def is_k95(device):
    try:
        info = dict(
            line.split('=', 1)
            for line in (device / 'uevent').read_text().splitlines()
        )
        interface = device.resolve().parent
        return (
            info.get('HID_ID') == HID_ID
            and info.get('HID_NAME') == DEVICE_NAME
            and (interface / 'bInterfaceNumber').read_text().strip() == INTERFACE_NUMBER
            and (device / 'report_descriptor').read_bytes() == REPORT_DESCRIPTOR
        )
    except FileNotFoundError:
        return False


def is_wireless_k95(device):
    try:
        info = dict(
            line.split('=', 1)
            for line in (device / 'uevent').read_text().splitlines()
        )
        interface = device.resolve().parent
        return (
            info.get('HID_ID') == WIRELESS_HID_ID
            and info.get('HID_NAME', '').strip() == WIRELESS_DEVICE_NAME
            and (interface / 'bInterfaceNumber').read_text().strip() == INTERFACE_NUMBER
            and (device / 'report_descriptor').read_bytes() == WIRELESS_REPORT_DESCRIPTOR
        )
    except FileNotFoundError:
        return False


def find_devices():
    devices = []
    hidraw = Path('/sys/class/hidraw')
    for entry in sorted(hidraw.glob('hidraw*')):
        device = entry / 'device'
        if is_k95(device):
            devices.append((Path('/dev') / entry.name, 'wired'))
        elif is_wireless_k95(device):
            devices.append((Path('/dev') / entry.name, 'wireless'))
    return devices


def read_wireless_ack(fd, path):
    deadline = time.monotonic() + WIRELESS_RESPONSE_TIMEOUT
    attempts = 0
    while attempts < 20:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        ready, _, _ = select.select([fd], [], [], remaining)
        if not ready:
            break
        try:
            response = os.read(fd, 64)
        except BlockingIOError:
            continue
        if not response:
            break
        attempts += 1
        if len(response) != WIRELESS_REPORT_SIZE:
            continue
        if response[0] == 0xFF:
            raise RuntimeError(f'{path}: device disconnected')
        if (
            response[0] == WIRELESS_REPORT_ID
            and response[1] == CLOCK_COMMAND
            and (response[2] & 0x80) == 0
            and response[3] == 0
            and response[-1] == (sum(response[:-1]) & 0xFF)
        ):
            return
    raise RuntimeError(f'{path}: clock acknowledgement timeout')


def sync_device(path, kind='wired'):
    if kind not in ('wired', 'wireless'):
        raise ValueError(f'unsupported device kind: {kind}')
    fd = os.open(path, os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = bytearray(8)
        fcntl.ioctl(fd, HIDIOCGRAWINFO, info)
        expected_pid = PRODUCT_ID if kind == 'wired' else WIRELESS_PRODUCT_ID
        if struct.unpack('=IHH', info) != (HID_BUS_USB, VENDOR_ID, expected_pid):
            raise RuntimeError(f'{path}: identity changed')

        device = Path('/sys/class/hidraw') / path.name / 'device'
        now = dt.datetime.now().astimezone()
        if kind == 'wired':
            if not is_k95(device):
                raise RuntimeError(f'{path}: unsupported device/interface')
            report = clock_report(now)
            sent = fcntl.ioctl(fd, HIDIOCSFEATURE, report)
            if sent != REPORT_SIZE:
                raise RuntimeError(f'{path}: short HID transfer ({sent}/{REPORT_SIZE})')
        elif kind == 'wireless':
            if not is_wireless_k95(device):
                raise RuntimeError(f'{path}: unsupported device/interface')
            packet = wireless_packet(now)
            sent = os.write(fd, packet)
            if sent != len(packet):
                raise RuntimeError(f'{path}: short HID transfer ({sent}/{len(packet)})')
            read_wireless_ack(fd, path)
        print(f'{path}: clock report sent for {now.isoformat(timespec="seconds")}')
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(
        description='Synchronize a wired or wireless RedThunder K95 display with Linux local time.'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='show device and packet without opening USB',
    )
    parser.add_argument(
        '--allow-missing',
        action='store_true',
        help='exit successfully when the keyboard is unplugged',
    )
    args = parser.parse_args()

    try:
        devices = find_devices()
        if not devices:
            if not args.allow_missing:
                print(
                    'No supported wired or wireless K95 found. '
                    'Connect its USB cable or wireless receiver.',
                    file=sys.stderr,
                )
            return 0 if args.allow_missing else 1

        for path, kind in devices:
            if args.dry_run:
                now = dt.datetime.now().astimezone()
                if kind == 'wired':
                    report = clock_report(now)
                    print(
                        f'{path}: wired; {now.isoformat(timespec="seconds")}; '
                        f'{len(report)} bytes; prefix: {report[:22].hex(" ")}'
                    )
                else:
                    packet = wireless_packet(now)
                    print(
                        f'{path}: wireless; {now.isoformat(timespec="seconds")}; '
                        f'{len(packet)} bytes; packet: {packet.hex(" ")}'
                    )
            else:
                try:
                    sync_device(path, kind)
                except OSError as exc:
                    if args.allow_missing and exc.errno in (errno.ENOENT, errno.ENODEV):
                        continue
                    raise
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f'K95 clock sync failed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())

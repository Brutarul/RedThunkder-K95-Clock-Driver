#!/usr/bin/bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
source lib/platform.sh

if [[ $EUID -ne 0 ]]; then
    echo 'Run: sudo bash uninstall.sh' >&2
    exit 1
fi

setup_platform

systemctl disable --now redthunder-k95-clock.timer 2>/dev/null || true
systemctl stop redthunder-k95-clock.service 2>/dev/null || true
rm -f /etc/udev/rules.d/90-redthunder-k95-clock.rules
rm -f /etc/systemd/system/redthunder-k95-clock.service /etc/systemd/system/redthunder-k95-clock.timer
rm -f /usr/local/libexec/redthunder-k95-clock.py
systemctl daemon-reload
udevadm control --reload-rules
echo "Removed RedThunder K95 clock synchronization from ${PLATFORM}."

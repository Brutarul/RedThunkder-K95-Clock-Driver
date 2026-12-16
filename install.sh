#!/usr/bin/bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
source lib/platform.sh

if [[ $EUID -ne 0 ]]; then
    echo 'Run: sudo bash install.sh' >&2
    exit 1
fi

setup_platform

for command in install python3 systemctl udevadm systemd-analyze; do
    if ! command -v "$command" >/dev/null; then
        echo "Missing required command: $command" >&2
        exit 1
    fi
done

if [[ $RELABEL_SELINUX -eq 1 ]] && ! command -v restorecon >/dev/null; then
    echo 'Missing required command: restorecon' >&2
    exit 1
fi

install -D -o root -g root -m 0644 k95_clock.py /usr/local/libexec/redthunder-k95-clock.py
install -D -o root -g root -m 0644 \
    systemd/redthunder-k95-clock.service /etc/systemd/system/redthunder-k95-clock.service
install -D -o root -g root -m 0644 \
    systemd/redthunder-k95-clock.timer /etc/systemd/system/redthunder-k95-clock.timer
install -D -o root -g root -m 0644 \
    udev/90-redthunder-k95-clock.rules /etc/udev/rules.d/90-redthunder-k95-clock.rules

if [[ $RELABEL_SELINUX -eq 1 ]]; then
    restorecon \
        /usr/local/libexec/redthunder-k95-clock.py \
        /etc/systemd/system/redthunder-k95-clock.service \
        /etc/systemd/system/redthunder-k95-clock.timer \
        /etc/udev/rules.d/90-redthunder-k95-clock.rules
fi

systemd-analyze verify \
    /etc/systemd/system/redthunder-k95-clock.service \
    /etc/systemd/system/redthunder-k95-clock.timer
udevadm verify /etc/udev/rules.d/90-redthunder-k95-clock.rules
systemctl daemon-reload
udevadm control --reload-rules
systemctl enable --now redthunder-k95-clock.timer
systemctl start redthunder-k95-clock.service
echo "Installed on ${PLATFORM}. Clock synchronization is enabled at boot, on USB connection, and every minute."

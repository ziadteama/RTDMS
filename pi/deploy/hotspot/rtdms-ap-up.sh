#!/usr/bin/env bash
set -euo pipefail

DRY_RUN=0
for arg in "$@"; do
    case "$arg" in
        --dry-run)
            DRY_RUN=1
            ;;
        -h|--help)
            echo "Usage: $0 [--dry-run]"
            exit 0
            ;;
        *)
            echo "Unknown argument: $arg" >&2
            exit 1
            ;;
    esac
done

COUNTRY="${RTDMS_WIFI_COUNTRY:-EG}"
CHANNEL="${RTDMS_WIFI_CHANNEL:-36}"
SSID="${RTDMS_SSID:-RTDMS-Pi}"
CON_NAME="rtdms-ap"

if ! [[ "$CHANNEL" =~ ^[0-9]+$ ]]; then
    echo "Error: RTDMS_WIFI_CHANNEL must be an integer, got: $CHANNEL" >&2
    exit 1
fi

if [[ "$CHANNEL" -ge 52 && "$CHANNEL" -le 144 ]]; then
    echo "Error: DFS channels 52-144 are not permitted, requested channel: $CHANNEL" >&2
    exit 1
fi

if [[ -n "${RTDMS_WIFI_BAND:-}" ]]; then
    BAND="$RTDMS_WIFI_BAND"
elif [[ "$CHANNEL" -le 14 ]]; then
    BAND="bg"
else
    BAND="a"
fi

PSK_FILE="${RTDMS_PSK_FILE:-${STATE_DIRECTORY:-/var/lib/rtdms}/wifi_psk}"
if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "nmcli connection add type wifi ifname '*' con-name $CON_NAME ssid $SSID 802-11-wireless.mode ap 802-11-wireless.band $BAND 802-11-wireless.channel $CHANNEL wifi.powersave 2 ipv4.method shared ipv4.addresses 10.42.0.1/24 wifi-sec.key-mgmt wpa-psk connection.autoconnect no"
    echo "nmcli radio wifi on"
    echo "nmcli con up $CON_NAME passwd-file /dev/stdin"
    exit 0
fi
if [[ ! -r "$PSK_FILE" ]]; then
    echo "Start rtdms-pi or provision the setup label first." >&2
    exit 1
fi
PSK="$(tr -d '\r\n' < "$PSK_FILE")"
[[ "$PSK" =~ ^[a-zA-Z0-9_-]{24}$ ]] || exit 1

if command -v iw >/dev/null 2>&1; then
    iw reg set "$COUNTRY" || true
fi

if nmcli connection show "$CON_NAME" >/dev/null 2>&1; then
    nmcli connection modify "$CON_NAME" \
        ssid "$SSID" \
        802-11-wireless.mode ap \
        802-11-wireless.band "$BAND" \
        802-11-wireless.channel "$CHANNEL" \
        wifi.powersave 2 \
        ipv4.method shared \
        ipv4.addresses 10.42.0.1/24 \
        wifi-sec.key-mgmt wpa-psk \
        connection.autoconnect no
else
    nmcli connection add type wifi ifname '*' con-name "$CON_NAME" \
        ssid "$SSID" \
        802-11-wireless.mode ap \
        802-11-wireless.band "$BAND" \
        802-11-wireless.channel "$CHANNEL" \
        wifi.powersave 2 \
        ipv4.method shared \
        ipv4.addresses 10.42.0.1/24 \
        wifi-sec.key-mgmt wpa-psk \
        connection.autoconnect no
fi

# Do not pass credentials in process arguments or reuse a previously stored PSK.
nmcli connection modify "$CON_NAME" wifi-sec.psk "" wifi-sec.psk-flags 2
nmcli radio wifi on
printf '802-11-wireless-security.psk:%s\n' "$PSK" | nmcli con up "$CON_NAME" passwd-file /dev/stdin

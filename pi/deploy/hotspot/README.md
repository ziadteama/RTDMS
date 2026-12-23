# RTDMS Wi-Fi Hotspot

## Usage
- Bring up: `sudo pi/deploy/hotspot/rtdms-ap-up.sh [--dry-run]`
- Tear down: `sudo pi/deploy/hotspot/rtdms-ap-down.sh [--dry-run]`

## Wi-Fi password
The password is derived from the unit's setup code and written by the runtime (or `rtdms-pair`) to
`wifi_psk` in its state directory; this script never generates one. The default is
`/var/lib/rtdms/wifi_psk`. With the user service pass its path:
`sudo RTDMS_PSK_FILE=/home/<user>/.local/state/rtdms/wifi_psk pi/deploy/hotspot/rtdms-ap-up.sh`

## Non-DFS Channel Reason
DFS channels (52-144) require radar detection (CAC) causing startup delays or drops.
A fixed non-DFS 5 GHz channel (default 36) guarantees immediate AP availability.

## Hardware Status
This hotspot configuration is not verified on hardware.

## 2.4 GHz Fallback
Fallback to 2.4 GHz channel 6 only if a test phone will not join 5 GHz (env override).

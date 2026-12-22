/**
 * Keeps the Bluetooth link to the paired unit running. Reads the pairing from the stores (name in
 * settings, token in the secure store), starts the link when there is one and we are not in demo
 * mode, stops it otherwise, and remembers the peripheral id once connected so the next start can
 * skip the scan. No timers here: the link owns its own reconnect backoff.
 */
import { getBleLink } from '@/pi/ble';
import { requestBlePermissions } from '@/pi/ble/permissions';
import { setLive, useLive } from '@/state/live';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';

/** While held, the running link lets go of the unit so pairing can talk to it alone. */
let holds = 0;
const holdListeners = new Set<() => void>();

/** Returns the release function. Safe to call it twice. */
export function holdBleLink(): () => void {
  holds += 1;
  holdListeners.forEach((l) => l());
  let held = true;
  return () => {
    if (!held) return;
    held = false;
    holds -= 1;
    holdListeners.forEach((l) => l());
  };
}

/**
 * name + owner secret of the active pairing, or null (demo, held, or nothing paired). A release
 * build never connects without the secret; development may use a unit in open mode.
 */
function pairing(): { name: string; token: string | null } | null {
  const { demo, bleName } = useSettings.getState();
  const token = useSecure.getState().piToken;
  return holds === 0 && !demo && bleName && (token || __DEV__) ? { name: bleName, token } : null;
}

export function startBleLink(): () => void {
  const link = getBleLink();
  let active = true;
  let wanted: string | null = null;
  let granted = false;

  const evaluate = () => {
    const p = pairing();
    const key = p ? `${p.name}\n${p.token ?? ''}` : '';
    if (key === wanted) return;
    wanted = key;
    setLive({ pairAgain: false });
    if (!p) {
      link.stop();
      setLive({ btOff: false });
      return;
    }
    void begin(key);
  };

  // Ask for the Bluetooth permission before the first start; denied means we simply do not start.
  const begin = async (key: string) => {
    if (!granted) granted = await requestBlePermissions().catch(() => false);
    // The pairing may have changed, or the service stopped, while the dialog was open.
    if (!active || !granted || key !== wanted) return;
    const p = pairing();
    if (p) link.start({ ...p, deviceId: useSettings.getState().bleDeviceId });
  };

  const offState = link.onState((state) => {
    setLive({ btOff: link.btOff });
    if (state === 'online') setLive({ pairAgain: false });
    else if (link.lastError === 'auth') setLive({ pairAgain: true });
    const id = link.deviceId;
    if (state === 'online' && id && id !== useSettings.getState().bleDeviceId) useSettings.getState().set({ bleDeviceId: id });
  });
  const offSettings = useSettings.subscribe(evaluate);
  const offSecure = useSecure.subscribe(evaluate);
  holdListeners.add(evaluate);
  evaluate();

  return () => {
    active = false;
    offState();
    offSettings();
    offSecure();
    holdListeners.delete(evaluate);
    link.stop();
    setLive({ btOff: false });
  };
}

/** A paired unit this phone can no longer open: refused, or (release) paired without a secret. */
export function useNeedsPairing(): boolean {
  const refused = useLive((s) => s.pairAgain);
  const noSecret = useSecure((s) => !s.piToken);
  const paired = useSettings((s) => !!s.bleName && !s.demo);
  return paired && (refused || (noSecret && !__DEV__));
}

/**
 * FR-CON-3 app alerts. The push carries the alert only; details are fetched after sign-in. A build
 * without Firebase configuration cannot get a token: then this phone gets texts only, and nothing
 * may crash. expo-notifications is loaded on first use so drivers never initialise it.
 */
import type * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';

export const PUSH_CHANNEL = 'sahi-emergency';
const load = () => require('expo-notifications') as typeof Notifications;

/** True only when the service stored this phone's token. */
export async function registerPush(save: (token: string) => Promise<boolean>): Promise<boolean> {
  if (Platform.OS !== 'android') return false;
  try {
    const n = load();
    await n.setNotificationChannelAsync(PUSH_CHANNEL, {
      name: 'Emergency alerts',
      importance: n.AndroidImportance.MAX,
      lockscreenVisibility: n.AndroidNotificationVisibility.PUBLIC,
    });
    if (!(await n.requestPermissionsAsync()).granted) return false;
    const { data } = await n.getDevicePushTokenAsync();
    return typeof data === 'string' && !!data && (await save(data));
  } catch {
    return false;
  }
}

/** A tap (also the one that started the app) calls `open`; arrival in the foreground calls `received`. */
export function watchPush(open: () => void, received: () => void): () => void {
  if (Platform.OS !== 'android') return () => {};
  try {
    const n = load();
    n.setNotificationHandler({
      handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false }),
    });
    const tapped = n.addNotificationResponseReceivedListener(open);
    const arrived = n.addNotificationReceivedListener(received);
    if (n.getLastNotificationResponse()) {
      n.clearLastNotificationResponse();
      open();
    }
    return () => { tapped.remove(); arrived.remove(); };
  } catch {
    return () => {};
  }
}

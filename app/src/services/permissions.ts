import { Camera } from 'expo-camera';
import * as Location from 'expo-location';
import { PermissionsAndroid, Platform } from 'react-native';

import { hasBlePermissions } from '@/pi/ble/permissions';

export type PermissionKey = 'location' | 'notifications' | 'sms' | 'camera' | 'bluetooth' | 'microphone';
export type PermissionState = 'granted' | 'denied' | 'undetermined' | 'unsupported';

type AndroidPermission = (typeof PermissionsAndroid.PERMISSIONS)[keyof typeof PermissionsAndroid.PERMISSIONS];

async function android(pick: (p: typeof PermissionsAndroid.PERMISSIONS) => AndroidPermission[], ask: boolean): Promise<PermissionState> {
  // PermissionsAndroid does not exist on web / iOS: only touch it on Android.
  if (Platform.OS !== 'android') return 'unsupported';
  const list = pick(PermissionsAndroid.PERMISSIONS);
  if (ask) {
    const r = Object.values(await PermissionsAndroid.requestMultiple(list));
    if (r.every((v) => v === PermissionsAndroid.RESULTS.GRANTED)) return 'granted';
    // Only "never ask again" is blocked: a plain refusal can be asked again.
    return r.includes(PermissionsAndroid.RESULTS.NEVER_ASK_AGAIN) ? 'denied' : 'undetermined';
  }
  const checks = await Promise.all(list.map((p) => PermissionsAndroid.check(p)));
  return checks.every(Boolean) ? 'granted' : 'undetermined';
}

export async function permission(key: PermissionKey, ask: boolean): Promise<PermissionState> {
  if (Platform.OS === 'web') return 'unsupported';
  switch (key) {
    case 'location': {
      const r = ask ? await Location.requestForegroundPermissionsAsync() : await Location.getForegroundPermissionsAsync();
      // "Approximate" is not enough to say where a crash happened.
      if (r.granted && r.android?.accuracy !== 'coarse') return 'granted';
      return r.canAskAgain ? 'undetermined' : 'denied';
    }
    case 'camera': {
      const r = ask ? await Camera.requestCameraPermissionsAsync() : await Camera.getCameraPermissionsAsync();
      return r.granted ? 'granted' : r.canAskAgain ? 'undetermined' : 'denied';
    }
    case 'notifications':
      if (Platform.OS === 'android' && Number(Platform.Version) < 33) return 'granted';
      return android((p) => [p.POST_NOTIFICATIONS], ask);
    case 'bluetooth': {
      // "Nearby devices" on Android 12+, location on older Android.
      if (Platform.OS !== 'android') return 'unsupported';
      if (await hasBlePermissions()) return 'granted';
      if (!ask) return 'undetermined';
      return android((p) => (Number(Platform.Version) >= 31 ? [p.BLUETOOTH_SCAN, p.BLUETOOTH_CONNECT] : [p.ACCESS_FINE_LOCATION]), true);
    }
    case 'sms':
      return android((p) => [p.SEND_SMS, p.CALL_PHONE], ask);
    case 'microphone':
      return android((p) => [p.RECORD_AUDIO], ask);
  }
}

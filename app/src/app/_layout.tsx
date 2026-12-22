import { useEffect, useSyncExternalStore } from 'react';
import { DarkTheme, DefaultTheme, router, usePathname, Stack, ThemeProvider as NavigationTheme } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { AppState, View } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';

import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { dx } from '@/i18n/diagnostics';
import { useDrivingLock } from '@/screens/drive/use-driving-lock';
import { active, snapshots, watchSos } from '@/services/sos-controller';
import { destination } from '@/state/navigation';
import { refreshInbox, signedIn, useContact } from '@/services/contact-role';
import { observeEmergencies } from '@/services/emergency';
import { retryCloudDeletion } from '@/services/privacy';
import { watchPush } from '@/services/push';
import { useRuntime } from '@/services/runtime';
import { useSettings } from '@/state/settings';
import { stackOptions, ThemeProvider, useTheme } from '@/theme';
import { useAppFonts } from '@/theme/fonts';

function DriverRuntime() {
  useRuntime();
  return null;
}

function subscribeSos(refresh: () => void) {
  const stop = watchSos(refresh);
  const sub = AppState.addEventListener('change', refresh);
  return () => { stop(); sub.remove(); };
}

function hasEmergency() {
  try { return snapshots().some(active); }
  catch { return false; } // observeEmergencies reports unavailable protection.
}

const hidden = { headerShown: false };

/** A tapped app alert leads to the inbox, or to the phone check first. Guards keep drivers on the road screens. */
function openFromPush() {
  const { identity } = useContact.getState();
  if (!identity) return;
  const to = signedIn(identity) && identity.consented ? '/contact/inbox' : '/contact/verify';
  // A tap that starts the app arrives before the navigator has mounted.
  setTimeout(() => router.push(to), 0);
}

function Navigator() {
  const t = useT();
  const { scheme, colors } = useTheme();
  const onboarded = useSettings((s) => s.onboarded);
  const role = useSettings(s => s.role);
  const moving = useDrivingLock();
  // Local demo countdowns start with a route push. Recheck on navigation as well as native events.
  usePathname();
  const emergency = useSyncExternalStore(subscribeSos, hasEmergency, () => false);
  const home = destination(onboarded, role, emergency, moving);
  const parked = home === '/live';
  const setup = home === '/role';
  useEffect(observeEmergencies, []);
  // FR-SET-3: finish a cloud deletion that could not be reached before.
  useEffect(() => { void retryCloudDeletion().catch(() => {}); }, []);
  useEffect(() => watchPush(openFromPush, () => { void refreshInbox().catch(() => {}); }), []);
  const base = scheme === 'dark' ? DarkTheme : DefaultTheme;
  return (
    <NavigationTheme
      value={{
        ...base,
        colors: { ...base.colors, background: colors.background, card: colors.background, text: colors.onInk, border: colors.separator, primary: colors.onInk },
      }}
    >
      {/* headers sit on the ink in both themes; screens with a light panel override this */}
      <StatusBar style="light" />
      {role !== 'contact' && <DriverRuntime />}
      <Stack
        screenOptions={stackOptions(colors)}
      >
        <Stack.Protected guard={!emergency && home !== '/driving'}>
          <Stack.Screen name="index" options={hidden} />
          <Stack.Screen name="contact/invite" options={hidden} />
          <Stack.Screen name="contact/verify" options={hidden} />
          <Stack.Screen name="contact/consent" options={hidden} />
        </Stack.Protected>
        <Stack.Protected guard={setup || parked}>
          <Stack.Screen name="keep-running" options={hidden} />
        </Stack.Protected>
        {/* A driver who is also a contact keeps the inbox while setting driving up. */}
        <Stack.Protected guard={home === '/contact/inbox' || (role === 'both' && (setup || parked))}>
          <Stack.Screen name="contact/inbox" options={hidden} />
          <Stack.Screen name="contact/request/[id]" options={hidden} />
          <Stack.Screen name="contact/preferences" options={hidden} />
        </Stack.Protected>
        <Stack.Protected guard={setup}>
          <Stack.Screen name="(onboarding)" options={{ headerShown: false }} />
        </Stack.Protected>
        <Stack.Protected guard={home === '/driving'}>
          <Stack.Screen name="driving" options={hidden} />
        </Stack.Protected>
        <Stack.Protected guard={parked}>
          <Stack.Screen name="driving-alert" options={hidden} />
          <Stack.Screen name="health" options={hidden} />
          <Stack.Screen name="trips/replay" options={hidden} />
          <Stack.Screen name="trips/score" options={hidden} />
          <Stack.Screen name="trips/alert" options={hidden} />
          <Stack.Screen name="trips/coaching" options={hidden} />
          <Stack.Screen name="trips/clips" options={hidden} />
          <Stack.Screen name="trips/share" options={hidden} />
          <Stack.Screen name="settings/unit" options={hidden} />
          <Stack.Screen name="settings/alerts" options={{ title: t('settings.alerts') }} />
          <Stack.Screen name="settings/emergency" options={{ title: t('settings.emergency') }} />
          <Stack.Screen name="settings/about" options={hidden} />
          <Stack.Screen name="settings/permissions" options={hidden} />
          <Stack.Screen name="settings/update" options={hidden} />
          <Stack.Screen name="settings/devices" options={hidden} />
          <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
          <Stack.Screen name="trip/[id]" options={{ title: t('trip.title'), headerShown: false, animation: 'fade' }} />
          <Stack.Screen name="incident/[id]" options={{ title: t('incident.title') }} />
          <Stack.Screen name="calibrate" options={{ title: t('cal.title'), presentation: 'modal', headerShown: false }} />
          <Stack.Screen name="phone-calibration" options={{ title: t('cal.eye.title'), presentation: 'modal' }} />
          <Stack.Screen name="contacts" options={hidden} />
          <Stack.Screen name="pair" options={{ title: t('onb.pair.title'), presentation: 'modal' }} />
          <Stack.Screen name="privacy" options={hidden} />
          <Stack.Screen
            name="diagnostics"
            options={{
              title: dx('diag.title'),
              headerTitle: () => (
                <View>
                  <Text variant="headline" color={colors.onInk}>
                    {dx('diag.title')}
                  </Text>
                  <Text variant="caption" color={colors.onInkMuted}>
                    {dx('diag.subtitle')}
                  </Text>
                </View>
              ),
            }}
          />
        </Stack.Protected>
        {/* Never guarded: an active SOS must reach delivery and call for help. */}
        <Stack.Screen
          name="sos"
          options={{ presentation: 'fullScreenModal', animation: 'fade', gestureEnabled: false, headerShown: false }}
        />
        <Stack.Screen name="sos/delivery" options={hidden} />
        <Stack.Screen name="sos/recovered" options={hidden} />
        <Stack.Screen name="sos/call" options={hidden} />
        <Stack.Screen name="sos/all-clear" options={hidden} />
      </Stack>
    </NavigationTheme>
  );
}

export default function RootLayout() {
  useAppFonts();
  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <ThemeProvider>
        <Navigator />
      </ThemeProvider>
    </GestureHandlerRootView>
  );
}

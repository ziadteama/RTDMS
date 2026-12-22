import { useEffect } from 'react';
import { DarkTheme, DefaultTheme, Stack, ThemeProvider as NavigationTheme } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { View } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';

import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { dx } from '@/i18n/diagnostics';
import { observeEmergencies } from '@/services/emergency';
import { useRuntime } from '@/services/runtime';
import { useSettings } from '@/state/settings';
import { stackOptions, ThemeProvider, useTheme } from '@/theme';
import { useAppFonts } from '@/theme/fonts';

function Navigator() {
  const t = useT();
  const { scheme, colors } = useTheme();
  const onboarded = useSettings((s) => s.onboarded);
  useEffect(observeEmergencies, []);
  useRuntime();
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
      <Stack
        screenOptions={stackOptions(colors)}
      >
        <Stack.Protected guard={!onboarded}>
          <Stack.Screen name="(onboarding)" options={{ headerShown: false }} />
        </Stack.Protected>
        <Stack.Protected guard={onboarded}>
          <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
          <Stack.Screen name="trip/[id]" options={{ title: t('trip.title'), headerShown: false, animation: 'fade' }} />
          <Stack.Screen name="incident/[id]" options={{ title: t('incident.title') }} />
          <Stack.Screen name="calibrate" options={{ title: t('cal.title'), presentation: 'modal', headerShown: false }} />
          <Stack.Screen name="phone-calibration" options={{ title: t('cal.eye.title'), presentation: 'modal' }} />
          <Stack.Screen name="contacts" options={{ title: t('contacts.title') }} />
          <Stack.Screen name="pair" options={{ title: t('onb.pair.title'), presentation: 'modal' }} />
          <Stack.Screen name="privacy" options={{ title: t('settings.whatStored') }} />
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
          <Stack.Screen
            name="sos"
            options={{ presentation: 'fullScreenModal', animation: 'fade', gestureEnabled: false, headerShown: false }}
          />
        </Stack.Protected>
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

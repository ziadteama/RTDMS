import { Stack } from 'expo-router';

import { useT } from '@/i18n';
import { stackOptions, useTheme } from '@/theme';

export default function OnboardingLayout() {
  const t = useT();
  const { colors } = useTheme();
  return (
    <Stack
      screenOptions={stackOptions(colors)}
    >
      <Stack.Screen name="role" options={{ headerShown: false }} />
      <Stack.Screen name="test-message" options={{ headerShown: false }} />
      <Stack.Screen name="ready" options={{ headerShown: false }} />
      <Stack.Screen name="consent"  options={{ title: t('onb.consent.title') }} />
      <Stack.Screen name="permissions" options={{ title: t('onb.perm.title') }} />
      <Stack.Screen name="connect" options={{ title: t('onb.pair.title') }} />
      <Stack.Screen name="eye-calibration" options={{ title: t('cal.title') }} />
      <Stack.Screen name="emergency-contacts" options={{ title: t('onb.contacts.title') }} />
    </Stack>
  );
}

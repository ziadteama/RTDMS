import { Stack } from 'expo-router';

import { useT } from '@/i18n';
import { stackOptions, useTheme } from '@/theme';

/** The screen draws its own header panel; the title is kept for screen readers and the back stack. */
export default function Layout() {
  const t = useT();
  const { colors } = useTheme();
  return (
    <Stack screenOptions={{ ...stackOptions(colors), headerShown: false }}>
      <Stack.Screen name="index" options={{ title: t('tab.settings') }} />
    </Stack>
  );
}

import { useFonts } from 'expo-font';

/** The config plugin does not cover web, so the web build loads the same files at runtime. */
export function useAppFonts(): void {
  useFonts({
    'Outfit-Regular': require('../../assets/fonts/Outfit-Regular.ttf'),
    'Outfit-Bold': require('../../assets/fonts/Outfit-Bold.ttf'),
  });
}

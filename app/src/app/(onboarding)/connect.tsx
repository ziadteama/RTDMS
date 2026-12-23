import { router } from 'expo-router';

import { Screen } from '@/components/screen';
import { Pair } from '@/screens/pair';
import { useSettings } from '@/state/settings';

export default function Connect() {
  return (
    <Screen>
      <Pair onDone={() => router.push(useSettings.getState().demo ? '/emergency-contacts' : '/eye-calibration')} />
    </Screen>
  );
}

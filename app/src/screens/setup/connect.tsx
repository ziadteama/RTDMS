import { router } from 'expo-router';

import { Pair } from './pair';
import { useSetupStep } from './progress';

export default function Connect() {
  useSetupStep('/connect');
  return <Pair onDone={() => router.push('/eye-calibration')} />;
}

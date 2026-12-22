import { router } from 'expo-router';

import { Pair } from './pair';

export default function PairRoute() {
  return <Pair progress={false} onDone={() => router.replace('/calibrate')} />;
}

import { router } from 'expo-router';

import { EyeCalibrationScreen } from '@/screens/setup/calibration';

export default function EyeCalibrationRoute() {
  return <EyeCalibrationScreen onDone={() => router.back()} />;
}

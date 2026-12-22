import { router } from 'expo-router';

import { PiCalibrationScreen } from '@/screens/setup/pi-calibration';

import { useSetupStep } from './progress';

export default function OnboardingEyeCalibrationRoute() {
  useSetupStep('/eye-calibration');
  return <PiCalibrationScreen isOnboarding onDone={() => router.push('/emergency-contacts')} />;
}

import { Redirect } from 'expo-router';

import { useDrivingLock } from '@/screens/drive/use-driving-lock';
import { useEmergency } from '@/screens/sos/use-sos';
import { destination } from '@/state/navigation';
import { useSettings } from '@/state/settings';

export default function Index() {
  const onboarded = useSettings(s => s.onboarded);
  const role = useSettings(s => s.role);
  const emergency = useEmergency();
  const moving = useDrivingLock();
  return <Redirect href={destination(onboarded, role, emergency, moving)} />;
}

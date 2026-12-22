import { Redirect } from 'expo-router';

import { destination } from '@/state/navigation';
import { useSettings } from '@/state/settings';

export default function Index() {
  const onboarded = useSettings(s => s.onboarded);
  const role = useSettings(s => s.role);
  return <Redirect href={destination(onboarded, role, false, false)} />;
}

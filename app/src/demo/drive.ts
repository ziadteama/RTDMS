import { useSettings } from '@/state/settings';
import { alertAt, statusAt, speedAt } from './scenario';

export { pickDemo, useDemoHold } from './hold';

export function useDriveDemo(second: number) {
  const demo = useSettings(s => s.demo);
  return demo ? { status: statusAt(second), alert: alertAt(second), speed: speedAt(second) } : null;
}

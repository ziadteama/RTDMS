import { useSettings } from '@/state/settings';

export type DemoRequest = { id: string; kind: 'manual' | 'crash' | 'unresponsive'; active: boolean };
const inbox: DemoRequest[] = [
  { id: 'demo-current', kind: 'manual', active: true },
  { id: 'demo-closed', kind: 'crash', active: false },
];

export const useContactDemo = () => useSettings(s => s.demo ? inbox : null);

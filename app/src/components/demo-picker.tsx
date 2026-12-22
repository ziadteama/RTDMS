import { DEMO_MOMENTS, pickDemo, useDemoHold, type DemoPick } from '@/demo/hold';
import { useT } from '@/i18n';

import { ChoiceSheet } from './choice-sheet';

const PICKS: DemoPick[] = ['drive', ...(Object.keys(DEMO_MOMENTS) as (keyof typeof DEMO_MOMENTS)[])];

/** Demo mode only: choose what the pretend unit sees. */
export function DemoPicker({ onClose }: { onClose: () => void }) {
  const t = useT();
  const pick = useDemoHold((s) => s.pick);
  return <ChoiceSheet label={t('demo.pick')} value={pick} options={PICKS.map((value) => ({ value, label: t(`demo.${value}`) }))} onChange={pickDemo} onClose={onClose} />;
}

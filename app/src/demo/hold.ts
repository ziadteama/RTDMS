/** Demo mode can hold one moment of the scripted drive, so any alert can be looked at and heard. */
import { create } from 'zustand';

/** Seconds into the scenario (demo/scenario.ts), one per state worth trying. */
export const DEMO_MOMENTS = {
  normal: 35,
  distracted: 25,
  call: 45,
  texting: 70,
  drowsy: 92,
  max: 105,
  unresponsive: 105,
  crash: 35,
  noFace: 115,
} as const;

export type DemoPick = 'drive' | keyof typeof DEMO_MOMENTS;

/** `count` numbers each pick as its own alert episode, so picking the same one again sounds again. */
export const useDemoHold = create<{ pick: DemoPick; count: number }>(() => ({ pick: 'drive', count: 0 }));

export const pickDemo = (pick: DemoPick) => useDemoHold.setState((s) => ({ pick, count: s.count + 1 }));

export function heldMoment(): { at: number; episode: number; emergency?: 'unresponsive' | 'crash' } | null {
  const { pick, count } = useDemoHold.getState();
  return pick === 'drive' ? null : { at: DEMO_MOMENTS[pick], episode: count, ...(pick === 'unresponsive' || pick === 'crash' ? { emergency: pick } : {}) };
}

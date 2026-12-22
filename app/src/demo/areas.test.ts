import { act, renderHook } from '@testing-library/react-native';
import { Linking } from 'react-native';

import { createSosClient } from '@/services/relay/client';
import { createCloudSession } from '@/services/relay/session';
import { clearSos, command, startSos } from '@/services/sos-controller';
import { useSettings } from '@/state/settings';

import { useContactDemo } from './contact';
import { useDriveDemo } from './drive';
import { useSettingsDemo } from './settings';
import { useSetupDemo } from './setup';
import { useSosDemo } from './sos';
import { useTripsDemo } from './trips';

jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: null }));
jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));

test('all six demo sources are opt-in and leave no fixtures in live mode', async () => {
  const { result } = await renderHook(() => [
    useSetupDemo(), useDriveDemo(25), useSosDemo(), useTripsDemo(), useSettingsDemo(), useContactDemo(),
  ]);
  expect(result.current.every(x => x === null)).toBe(true);
  await act(async () => useSettings.getState().set({ demo: true }));
  expect(result.current.every(Boolean)).toBe(true);
  expect(result.current[1]).toMatchObject({ alert: { pattern: 'short_beep' } });
  await act(async () => useSettings.getState().reset());
  expect(result.current.every(x => x === null)).toBe(true);
});

test('demo blocks configured cloud reads, registration, deletion and SMS even on Send now', async () => {
  process.env.EXPO_PUBLIC_SOS_URL = 'https://example.invalid';
  const fetch = jest.fn();
  const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined);
  useSettings.getState().set({ demo: true });
  const relay = createSosClient(createCloudSession({ fetch }));
  await Promise.all([relay.get('demo'), relay.syncContacts('', []), relay.unregister()]);
  startSos({ kind: 'manual', id: 1, uuid: 'demo', seconds: 30, fix: null,
    contacts: [{ id: '1', phone: '', name: '' }] }, true);
  expect(command('demo', false)?.contacts[0]?.state).toBe('UNKNOWN');
  expect(fetch).not.toHaveBeenCalled();
  expect(open).not.toHaveBeenCalled();
  clearSos();
  open.mockRestore();
  delete process.env.EXPO_PUBLIC_SOS_URL;
  useSettings.getState().reset();
});

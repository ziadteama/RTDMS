import { act, fireEvent, render, screen } from '@testing-library/react-native';

import { INITIAL_LIVE, setLive, useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import Alerts from './alerts';

jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: null }));
jest.mock('expo-router', () => ({ useFocusEffect: jest.fn() }));
jest.mock('@/components/controls', () => ({ Toggle: () => null }));
jest.mock('@/services/alerts', () => ({ presentAlert: jest.fn() }));

beforeEach(() => {
  useSettings.getState().reset();
  useLive.setState(INITIAL_LIVE);
});

test('says the strongest alarm cannot be switched off', async () => {
  await render(<Alerts />);
  expect(screen.getByText('The strongest alarm always sounds and vibrates. You can’t switch it off.')).toBeTruthy();
});

test('sensitivity is shown as saved only once the unit confirmed it', async () => {
  await render(<Alerts />);
  await fireEvent.press(screen.getByText('Phone use'));
  expect(screen.getByText('Not on your unit yet. Sahi sends it when the unit is connected.')).toBeTruthy();
  await fireEvent.press(screen.getByRole('radio', { name: 'High' }));
  expect(useSettings.getState().alerts.phone.sensitivity).toBe('high');
  expect(screen.queryByText(/saved this/)).toBeNull();
  await act(async () => setLive({ sensitivitySync: 'saved' }));
  expect(screen.getByText('Your unit has saved this. It doesn’t change detection yet.')).toBeTruthy();
});

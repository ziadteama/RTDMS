import { PLAYER } from './live-view';

jest.mock('react-native-webview', () => ({ WebView: () => null }));

type Play = (url: string, token: string | null, show: (jpeg: Uint8Array) => void, wait: () => Promise<boolean>) => Promise<void>;
// The page is a string, so test exactly the code that ships in it.
const load = (fetcher: unknown) => new Function('fetch', `${PLAYER}; return play;`)(fetcher) as Play;

const jpeg = (n: number) => [0xff, 0xd8, n, 0xff, 0x00, n, 0xff, 0xd9];
const part = (n: number) => [...Array.from('--frame\r\n\r\n', (c) => c.charCodeAt(0)), ...jpeg(n)];

function stream(chunks: number[][]) {
  const left = chunks.map((c) => Uint8Array.from(c));
  return { ok: true, status: 200, body: { getReader: () => ({ read: async () => (left.length ? { done: false, value: left.shift() } : { done: true }) }) } };
}

it('sends the owner secret and cuts frames wherever the network splits them', async () => {
  const bytes = [...part(1), ...part(2), ...part(3)];
  for (let size = 1; size <= bytes.length; size++) {
    const chunks: number[][] = [];
    for (let i = 0; i < bytes.length; i += size) chunks.push(bytes.slice(i, i + size));
    const fetcher = jest.fn(async (_url: string, _init: { headers: Record<string, string> }) => stream(chunks));
    const shown: number[][] = [];
    await load(fetcher)('http://unit/stream.mjpg', 'secret', (f) => shown.push([...f]), async () => false);
    expect(fetcher.mock.calls[0]![1].headers).toEqual({ Authorization: 'Bearer secret' });
    expect(shown.at(-1)).toEqual(jpeg(3));
    for (const frame of shown) expect(frame).toEqual(jpeg(frame[2]!));
  }
});

it('stops when the unit refuses the secret, and retries after a lost stream', async () => {
  const refused = jest.fn(async () => ({ ok: false, status: 401 }));
  const wait = jest.fn(async () => true);
  await load(refused)('u', null, () => {}, wait);
  expect(wait).not.toHaveBeenCalled();
  const lost = jest.fn(async () => { throw new Error('gone'); });
  let tries = 0;
  await load(lost)('u', null, () => {}, async () => ++tries < 3);
  expect(lost).toHaveBeenCalledTimes(3);
});

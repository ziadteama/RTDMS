import { memo } from 'react';
import { View } from 'react-native';
import { WebView } from 'react-native-webview';

import { radius } from '@/theme';

/**
 * Runs inside the WebView. `<img src>` cannot send the owner secret that contract 1.8 requires,
 * so the page fetches the MJPEG stream itself and cuts it into JPEGs (FFD8 … FFD9; that pair
 * cannot occur inside JPEG image data). Plain ES2018: Android 10 WebViews run it.
 */
export const PLAYER = `async function play(url, token, show, wait) {
  for (;;) {
    try {
      const res = await fetch(url, { cache: 'no-store', headers: token ? { Authorization: 'Bearer ' + token } : {} });
      if (res.status === 401) return;
      if (!res.ok) throw 0;
      const reader = res.body.getReader();
      let buf = new Uint8Array(0), from = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        const next = new Uint8Array(buf.length + value.length);
        next.set(buf); next.set(value, buf.length); buf = next;
        let start = -1, last = null;
        for (let i = from ? from - 1 : 0; i + 1 < buf.length; i++) {
          if (buf[i] !== 255) continue;
          if (buf[i + 1] === 217) {
            for (start = 0; start < i && !(buf[start] === 255 && buf[start + 1] === 216); start++);
            if (start < i) last = buf.slice(start, i + 2);
            buf = buf.slice(i + 2); i = -1;
          }
        }
        from = buf.length;
        if (last) show(last);
        if (buf.length > 4e6) { buf = new Uint8Array(0); from = 0; }
      }
    } catch (e) {}
    if (!(await wait())) return;
  }
}`;

const json = (value: string | null) => JSON.stringify(value).replaceAll('<', '\\u003c');

/**
 * MJPEG live view. stream.py only JPEG-encodes while someone watches, so the view unmounts whenever
 * it is hidden (driving lock, other tab). It is transparent until a frame arrives: over Bluetooth
 * alone there is no video, and whatever sits behind it stays visible instead of an empty box.
 */
export const LiveView = memo(function LiveView({ url, token, label }: { url: string; token: string | null; label: string }) {
  const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><style>html,body{margin:0;height:100%;background:transparent}img{width:100%;height:100%;object-fit:cover}img:not([src]){display:none}</style></head><body><img alt=""><script>${PLAYER}
const img = document.querySelector('img'); let old;
play(${json(url)}, ${json(token)}, (jpeg) => {
  const src = URL.createObjectURL(new Blob([jpeg], { type: 'image/jpeg' }));
  img.src = src; if (old) URL.revokeObjectURL(old); old = src;
}, () => new Promise((r) => setTimeout(() => r(true), 1500)));</script></body></html>`;
  return (
    <View style={{ flex: 1, borderRadius: radius.md, overflow: 'hidden' }}>
      <WebView
        source={{ html, baseUrl: url }}
        originWhitelist={['*']}
        onShouldStartLoadWithRequest={(request) => request.url === url || request.url.startsWith('about:')}
        scrollEnabled={false}
        style={{ backgroundColor: 'transparent' }}
        androidLayerType="hardware"
        accessibilityLabel={label}
      />
    </View>
  );
});

import { memo } from 'react';
import { View } from 'react-native';
import { WebView } from 'react-native-webview';

import { radius } from '@/theme';

/**
 * MJPEG live view. React Native's Image does not stream multipart MJPEG reliably on Android, so a
 * WebView shows `<img src=".../stream.mjpg">` (the spec's choice). stream.py only JPEG-encodes while
 * someone watches, so the view unmounts whenever it is hidden (driving lock, other tab).
 * It is transparent until a frame arrives: over Bluetooth alone there is no video, and whatever
 * sits behind it stays visible instead of an empty box.
 */
export const LiveView = memo(function LiveView({ url, label }: { url: string; label: string }) {
  const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><style>html,body{margin:0;height:100%;background:transparent}img{width:100%;height:100%;object-fit:cover}</style></head><body><img src="${url}" alt=""></body></html>`;
  return (
    <View style={{ flex: 1, borderRadius: radius.md, overflow: 'hidden' }}>
      <WebView
        source={{ html, baseUrl: url }}
        originWhitelist={['*']}
        scrollEnabled={false}
        javaScriptEnabled={false}
        style={{ backgroundColor: 'transparent' }}
        androidLayerType="hardware"
        accessibilityLabel={label}
      />
    </View>
  );
});

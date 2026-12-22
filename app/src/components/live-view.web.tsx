import { memo } from 'react';
import { View } from 'react-native';

import { radius } from '@/theme';

// Web build: a plain <img> streams MJPEG natively in browsers. Empty alt: a failed load shows nothing.
export const LiveView = memo(function LiveView({ url, label }: { url: string; label: string }) {
  return (
    <View accessibilityLabel={label} style={{ flex: 1, borderRadius: radius.md, overflow: 'hidden' }}>
      <img src={url} alt="" style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
    </View>
  );
});

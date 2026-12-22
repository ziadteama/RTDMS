import { useEffect } from 'react';
import { View } from 'react-native';
import Animated, { Easing, ReduceMotion, cancelAnimation, useAnimatedProps, useSharedValue, withTiming } from 'react-native-reanimated';
import Svg, { Circle } from 'react-native-svg';

import { Text } from './text';

const AnimatedCircle = Animated.createAnimatedComponent(Circle);
const LENGTH = 2 * Math.PI * 108;

/** Seconds left inside a ring that drains at a constant speed. Reduce motion keeps it: it is the time left, not decoration. */
export function CountRing({ seconds, left, size, color }: { seconds: number; left: number; size: number; color: string }) {
  const p = useSharedValue(1);
  useEffect(() => {
    p.set(1);
    p.set(withTiming(0, { duration: seconds * 1000, easing: Easing.linear, reduceMotion: ReduceMotion.Never }));
    return () => cancelAnimation(p);
  }, [seconds, p]);
  const arc = useAnimatedProps(() => ({ strokeDashoffset: LENGTH * (1 - p.get()) }));
  return (
    <View style={{ width: size, height: size, alignItems: 'center', justifyContent: 'center' }}>
      <Svg width={size} height={size} viewBox="0 0 240 240" style={{ position: 'absolute', transform: [{ rotate: '-90deg' }] }}>
        <Circle cx={120} cy={120} r={108} fill="none" stroke={color} strokeOpacity={0.28} strokeWidth={12} />
        <AnimatedCircle cx={120} cy={120} r={108} fill="none" stroke={color} strokeWidth={12} strokeLinecap="round" strokeDasharray={`${LENGTH} ${LENGTH}`} animatedProps={arc} />
      </Svg>
      <Text variant="countdown" color={color} align="center" accessibilityLiveRegion="assertive" accessibilityLabel={`${left}`}>
        {left}
      </Text>
    </View>
  );
}

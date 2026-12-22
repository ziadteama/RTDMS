import { memo } from 'react';
import { View, type ViewStyle } from 'react-native';
import Animated, { cubicBezier, useReducedMotion } from 'react-native-reanimated';
import Svg, { Circle, Ellipse, G, Path, Rect, Text as SvgText } from 'react-native-svg';

import type { DriverState } from '@/pi/alert';
import type { AlertPattern } from '@/pi/types';
import { CAR_INK, CAR_OFF, font, motion, useTheme } from '@/theme';

export type Face = 'ok' | 'drive' | 'away' | 'phone' | 'drowsy' | 'max' | 'noFace' | 'offline' | 'paused' | 'closed';

type Pose = {
  /** 0 = eyes open, 1 = shut. */
  lid: number;
  /** Where the eyes look, −1…1. */
  lookX: number;
  lookY: number;
  pupil: number;
  /** 1 = smile, 0 = flat, negative = frown. */
  mouth: number;
  yawn: number;
  beam: number;
  phone: number;
  sink: number;
};

const BASE: Pose = { lid: 0, lookX: 0, lookY: 0, pupil: 1, mouth: 1, yawn: 0, beam: 0, phone: 0, sink: 0 };
const FACES: Record<Face, Pose> = {
  ok: BASE,
  drive: { ...BASE, beam: 1 },
  away: { ...BASE, lookX: 1, mouth: 0.3 },
  phone: { ...BASE, lookX: 0.75, lookY: 0.75, mouth: -0.5, phone: 1 },
  drowsy: { ...BASE, lid: 0.66, lookY: 0.35, yawn: 1, sink: 6 },
  max: { ...BASE, lid: 1, mouth: -0.6, sink: 9 },
  noFace: { ...BASE, pupil: 0, mouth: 0.3 },
  offline: { ...BASE, lid: 0.5, pupil: 0, mouth: 0.3 },
  paused: { ...BASE, lid: 1, mouth: 0.7 },
  closed: { ...BASE, lid: 1 },
};

/** The headlights are the driver's eyes: the car's face is the Pi's driver state, never a phone-side guess. */
export function faceFor(state: DriverState | 'paused', pattern: AlertPattern | null): Face {
  switch (state) {
    case 'drowsy':
    case 'warning':
      return pattern === 'max' ? 'max' : 'drowsy';
    case 'distracted':
      return 'away';
    case 'attentive':
      return 'drive';
    case 'starting':
      return 'ok';
    default:
      return state;
  }
}

export const CAR_RATIO = 300 / 250;
const NOD = { from: { transform: [{ scale: 1 }] }, to: { transform: [{ scale: 1.045 }] } };
const EYES = [88, 212] as const;
const EYE_Y = 146;

/**
 * Body in SVG, moving parts as plain views on top, so an expression change only moves transforms and
 * opacity and never redraws the SVG. Under reduce motion the face changes at once.
 */
export const Car = memo(function Car({ face, height, tyre, pulse }: { face: Face; height: number; tyre?: string; pulse?: boolean }) {
  const { colors } = useTheme();
  const reduced = useReducedMotion();
  const k = height / 250;
  const p = FACES[face];
  const c = face === 'offline' ? CAR_OFF : colors.car;
  const ease = {
    transitionProperty: ['transform', 'opacity'] as ('transform' | 'opacity')[],
    transitionDuration: reduced ? 0 : motion.base,
    transitionTimingFunction: cubicBezier(0.23, 1, 0.32, 1),
  };
  const box = (x: number, y: number, w: number, h: number, r = 0): ViewStyle => ({
    position: 'absolute', left: x * k, top: y * k, width: w * k, height: h * k, borderRadius: r * k,
  });
  const lidY = -51 + p.lid * 50;
  return (
    <Animated.View
      pointerEvents="none"
      aria-hidden
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      style={[
        { width: 300 * k, height },
        pulse && !reduced && {
          animationName: NOD, animationDuration: motion.pulse, animationIterationCount: 'infinite', animationDirection: 'alternate',
          animationTimingFunction: cubicBezier(0.77, 0, 0.175, 1),
        },
      ]}
    >
      <Svg width={300 * k} height={height} viewBox="0 0 300 250" style={{ position: 'absolute' }}>
        <Ellipse cx={150} cy={234} rx={120} ry={8} fill="#000000" opacity={0.16} />
        <Rect x={40} y={172} width={42} height={62} rx={12} fill={tyre ?? colors.car.tyre} />
        <Rect x={218} y={172} width={42} height={62} rx={12} fill={tyre ?? colors.car.tyre} />
      </Svg>
      <Animated.View style={{ position: 'absolute', width: 300 * k, height, transform: [{ translateY: p.sink * k }], ...ease }}>
        <Svg width={300 * k} height={height} viewBox="0 0 300 250" style={{ position: 'absolute' }}>
          <Rect x={44} y={82} width={34} height={22} rx={10} fill={c.dark} />
          <Rect x={222} y={82} width={34} height={22} rx={10} fill={c.dark} />
          <Path fill={c.body} d="M74 104C80 54 92 32 118 28Q150 24 182 28C208 32 220 54 226 104Z" />
          <Path fill="#17312F" d="M88 100C93 62 101 46 121 43Q150 40 179 43C199 46 207 62 212 100Z" />
          <Path fill="#0E2220" d="M106 100v-16q0-12 12-12h6q12 0 12 12v16zM164 100v-16q0-12 12-12h6q12 0 12 12v16z" />
          <Path fill="#FFFFFF" opacity={0.09} d="M103 100L121 43h17L120 100z" />
          <Rect x={139} y={46} width={22} height={10} rx={5} fill="#06100F" />
          <Circle cx={150} cy={51} r={3} fill={face === 'offline' ? '#C9D2CF' : '#46E39A'} />
          <Path fill={c.body} d="M42 134C44 110 58 98 84 96H216C242 98 256 110 258 134L262 178C263 201 253 210 236 210H64C47 210 37 201 38 178Z" />
          <Path fill={c.light} d="M66 108C92 99 208 99 234 108C222 120 186 124 150 124C114 124 78 120 66 108Z" />
          <Path fill={c.dark} d="M38.5 176H261.5L262 180C263 201 253 210 236 210H64C47 210 37 201 38 180Z" />
          <Rect x={125} y={181} width={50} height={21} rx={5} fill="#FFFFFF" />
          <G>
            <SvgText x={150} y={196.5} textAnchor="middle" fontFamily={font.bold} fontSize={15} letterSpacing={1.2} fill={CAR_INK}>
              SAHI
            </SvgText>
          </G>
        </Svg>
        {/* mouth: scales around its own middle, so a negative value is a frown */}
        <Animated.View style={[box(124, 135, 52, 42), { opacity: 1 - p.yawn, transform: [{ scaleY: p.mouth }] }, ease]}>
          <Svg width={52 * k} height={42 * k} viewBox="124 135 52 42">
            <Path fill={CAR_INK} d="M124 146H176C175 160 166 167 150 167C134 167 125 160 124 146Z" />
          </Svg>
        </Animated.View>
        <Animated.View style={[box(137, 141, 26, 30, 13), { backgroundColor: CAR_INK, opacity: p.yawn, transform: [{ scale: p.yawn ? 1 : 0.2 }] }, ease]} />
        {EYES.map((x) => (
          <Animated.View key={`beam${x}`} style={[box(x - 42, EYE_Y - 42, 84, 84, 42), { backgroundColor: '#FFF0A8', opacity: p.beam * 0.42 }, ease]} />
        ))}
        {EYES.map((x) => (
          <View key={`eye${x}`} style={[box(x - 30, EYE_Y - 30, 60, 60, 30), { backgroundColor: CAR_INK }]}>
            <View style={[box(5, 5, 50, 50, 25), { backgroundColor: '#FFFDF2', overflow: 'hidden' }]}>
              <Animated.View
                style={[box(13, 13, 24, 24, 12), { backgroundColor: CAR_INK, opacity: p.pupil, transform: [{ translateX: p.lookX * 11 * k }, { translateY: p.lookY * 11 * k }] }, ease]}
              >
                <View style={[box(12, 3, 8, 8, 4), { backgroundColor: '#FFFFFF' }]} />
              </Animated.View>
              <Animated.View style={[box(-2, 0, 54, 51), { backgroundColor: c.body, borderBottomWidth: 5 * k, borderBottomColor: CAR_INK, transform: [{ translateY: lidY * k }] }, ease]} />
            </View>
          </View>
        ))}
      </Animated.View>
      <Animated.View style={[box(222, 160, 46, 82, 9), { backgroundColor: '#06100F', opacity: p.phone, transform: [{ translateY: (1 - p.phone) * 60 * k }, { rotate: '14deg' }] }, ease]}>
        <View style={[box(5, 6, 36, 70, 5), { backgroundColor: '#FFFFFF' }]}>
          <View style={[box(6, 8, 24, 6, 3), { backgroundColor: '#8FA3A0' }]} />
          <View style={[box(6, 19, 16, 6, 3), { backgroundColor: '#8FA3A0' }]} />
        </View>
      </Animated.View>
    </Animated.View>
  );
});

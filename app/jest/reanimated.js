// Reanimated 4.7's own mock loads the native module and throws. Animations finish at once here.
const React = require('react');
const RN = require('react-native');

const shared = (value) => ({
  value,
  get() { return this.value; },
  set(next) { this.value = typeof next === 'function' ? next(this.value) : next; },
});
const settle = (value, _config, done) => { done?.(true); return value; };
const easing = () => (n) => n;
const chain = () => new Proxy({}, { get: (_, key) => (key === 'build' ? () => ({}) : () => chain()) });

const known = {
  __esModule: true,
  default: {
    View: RN.View, Text: RN.Text, Image: RN.Image, ScrollView: RN.ScrollView, FlatList: RN.FlatList,
    createAnimatedComponent: (component) => component,
  },
  useSharedValue: (value) => React.useRef(shared(value)).current,
  useDerivedValue: (get) => shared(get()),
  useAnimatedStyle: (get) => get(),
  useAnimatedProps: (get) => get(),
  useAnimatedReaction: () => {},
  useAnimatedRef: () => React.useRef(null),
  useReducedMotion: () => true,
  withTiming: settle, withSpring: settle,
  withDelay: (_ms, value) => value, withRepeat: (value) => value,
  withSequence: (...values) => values.at(-1),
  cancelAnimation: () => {},
  runOnJS: (fn) => fn, runOnUI: (fn) => fn,
  interpolate: (value) => value, interpolateColor: (_value, _in, out) => out[0],
  cubicBezier: easing,
  ReduceMotion: { Never: 'never', Always: 'always', System: 'system' },
  Extrapolation: { CLAMP: 'clamp' },
  Easing: new Proxy({}, { get: () => easing() }),
};
// Layout animations (FadeIn, SlideInDown, LinearTransition, …) only need to be chainable.
module.exports = new Proxy(known, { get: (target, key) => (key in target || typeof key !== 'string' ? target[key] : chain()) });

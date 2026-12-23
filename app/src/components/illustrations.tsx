import type { ReactNode } from 'react';
import { View } from 'react-native';
import Svg, { Circle, G, Path, Rect, Text as SvgText } from 'react-native-svg';

import { t } from '@/i18n';
import { CAR_INK, CAR_OFF, palettes, type, useTheme } from '@/theme';

import { Car, type Face } from './car';

const ink = palettes.dark;
const paths = {
  clock: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 6v6l4 2',
  sent: 'M3 4l19 8-19 8 3-8z M6 12h16',
  delivered: 'm2 12 4 4L16 6m-6 7 3 3L23 6',
  unknown: 'M8 8a4 4 0 1 1 6 3.5q-2 1-2 3M12 19h.01',
  failed: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9l6 6m0-6-6 6',
  minus: 'M5 12h14',
  sms: 'M5 4h14q3 0 3 3v8q0 3-3 3H9l-6 4V7q0-3 2-3M7 9h11M7 13h7',
  update: 'M5 19h14M12 3v12L6 9m6 6 6-6',
  retry: 'M4 10a8.5 8.5 0 1 1 1 7M4 4v6h6',
  lock: 'M7 10V7a5 5 0 0 1 10 0v3M5 10h14v11H5zM12 14v3',
  heart: 'M12 21 4 13C-3 5 7 0 12 7c5-7 15-2 8 6Z',
  trash: 'M3 6h18M9 3h6M6 6l1 15h10l1-15M10 10v7m4-7v7',
  share: 'M12 14V2L7 7m5-5 5 5M5 11H3v10h18V11h-2',
  bluetooth: 'm5 6 13 12-6 4V2l6 4L5 18',
  away: 'M4 12h16m-6-6 6 6-6 6',
  heavy: 'M3 9q9 10 18 0M6 12l-2 3m8-1v4m6-6 2 3',

  eye: 'M2 12s3-6 10-6 10 6 10 6-3 6-10 6-10-6-10-6Z M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6',
  drive: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0Z M2 11h20 M8 11l4 4 4-4 M12 15v7',
  path: 'M4 6a2 2 0 1 0 0 .01 M20 18a2 2 0 1 0 0 .01 M4 8v9a3 3 0 0 0 6 0V7a3 3 0 0 1 6 0v11h2',
  settings: 'M3 6h18M3 12h18M3 18h18M8 3v6m8 0v6m-7 0v6',
  next: 'm9 5 7 7-7 7', back: 'M20 12H4m7-7-7 7 7 7',
  pause: 'M7 5h3v14H7z M14 5h3v14h-3z', play: 'm8 5 11 7-11 7Z',
  focus: 'M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5 M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
  check: 'm4 12 5 5L20 6', phone: 'M5 3h4l2 5-3 2c1 3 3 5 6 6l2-3 5 2v4c0 2-2 2-4 2C9 20 4 15 3 7c0-2 0-4 2-4Z',
  bell: 'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9m-8 12a2 2 0 0 0 4 0',
  clip: 'M3 5h18v14H3z M3 9h18m-13-4 3 4m4-4 3 4', pin: 'M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z M14 10a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z',
  unit: 'M4 6h16v12H4z M15 12a3 3 0 1 0-6 0 3 3 0 0 0 6 0Z M6 9h.01',
  person: 'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z M4 21v-2a8 8 0 0 1 16 0v2',
  shield: 'm12 3 8 3v5c0 5-4 8-8 10-4-2-8-5-8-10V6z m-4 9 3 3 5-6',
};
export type GlyphName = keyof typeof paths;

function Glyph({ name, x, y, size }: { name: GlyphName; x: number; y: number; size: number }) {
  return <G transform={`translate(${x} ${y}) scale(${size / 24})`}>
    <Path d={paths[name]} stroke="currentColor" fill="none" strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round"/>
  </G>;
}

export function StatusIcon({ glyph, color, size = 16 }: { glyph: GlyphName; color: string; size?: number }) {
  return <Svg width={size} height={size} viewBox="0 0 24 24" color={color}>
    <Glyph name={glyph} x={0} y={0} size={24} />
  </Svg>;
}

function Drawing({ children, label }: { children: ReactNode; label?: string }) {
  const { colors } = useTheme();
  return <View style={{ width: '100%', aspectRatio: 1.6, maxHeight: 228 }}>
    <Svg width="100%" height="100%" color={colors.text} viewBox="0 0 320 200"
      accessible={!!label} accessibilityLabel={label} accessibilityRole="image">{children}</Svg>
  </View>;
}

/** Badge in the upper right of a 320 by 200 drawing. */
export function StatusBadge({ glyph }: { glyph: GlyphName }) {
  const { colors } = useTheme();
  return <G>
    <Circle cx="257" cy="42" r="32" fill={colors.surface}/>
    <Circle cx="257" cy="42" r="27" fill={colors.surfaceRaised}/>
    <Glyph name={glyph} x={243} y={28} size={28}/>
  </G>;
}

export function DashboardUnit({ mode }: { mode: GlyphName | 'button' }) {
  const { colors } = useTheme();
  const press = mode === 'button';
  const off = ['failed','minus','bluetooth','clock'].includes(mode);
  return <Drawing label={t(press ? 'art.button' : 'art.unit')}>
    <Path d="M0 176Q160 146 320 176M24 183Q160 159 296 183" stroke={colors.textTertiary} opacity=".55" fill="none"/>
    <Path fill={ink.car.tyre} d="M117 164q0-9 12-10l14-4v-18h34v18l14 4q12 1 12 10z"/>
    <Rect x="112" y="162" width="96" height="7" rx="3" fill={ink.background}/>
    <Rect x="45" y="49" width="230" height="96" rx="29" fill={CAR_OFF.dark}/>
    <Rect x="44" y="54" width="232" height="96" rx="29" fill={ink.car.tyre}/>
    <Rect x="49" y="58" width="222" height="84" rx="25" fill={CAR_INK}/>
    <Rect x="53" y="62" width="214" height="76" rx="22" fill={ink.background}/>
    {[0,1,2,3,4].map(i => <Rect key={i} x={65+i*6} y="94" width="3" height="14" rx="1.5" fill={ink.car.tyre}/>)}
    <G transform="translate(145 100)">
      <Circle r="43" fill={ink.surface} stroke={CAR_OFF.dark} strokeWidth="2"/>
      <Circle r="36" stroke={ink.car.tyre} strokeWidth="5" strokeDasharray="1 3" fill={ink.background}/>
      <Circle r="27" fill={CAR_INK} stroke={ink.car.dark}/>
      <Circle r="19" fill={ink.background}/><Circle r="10" fill={ink.surfaceRaised}/>
      <Path d="M-21 1A21 21 0 0 1 0-21" stroke={ink.car.light} strokeWidth="3" fill="none"/>
      <Circle cx="9" cy="-8" r="5" fill={ink.tile.soft.bg}/><Circle cx="-7" cy="9" r="3" fill={ink.car.body}/>
    </G>
    <Rect x="219" y="75" width="16" height="5" rx="2.5" fill={off ? CAR_OFF.dark : ink.brand}/>
    <Circle cx="227" cy="107" r="15" fill={ink.surfaceRaised} stroke={press ? ink.car.light : CAR_OFF.dark} strokeWidth="2"/>
    <Circle cx="227" cy="107" r="5" fill="none" stroke={ink.onInkMuted}/>
    {press ? <G fill={colors.text} fontFamily={type.label.fontFamily} fontSize={type.label.fontSize}><Path d="M227 125v26h44M227 71V29h-44" stroke={colors.text} strokeWidth="1.5" fill="none"/><SvgText x="176" y="34" textAnchor="end">{t('art.light')}</SvgText><SvgText x="278" y="156">{t('art.pair')}</SvgText></G> : <StatusBadge glyph={mode} />}
  </Drawing>;
}

export function PairingLabel() {
  const { colors } = useTheme();
  return <Drawing label={t('art.code')}>
    <Path d="M61 47V9h38m122 0h38v38m0 106v38h-38m-122 0H61v-38" fill="none" stroke={colors.brand} strokeWidth="4"/>
  <Rect x="84" y="16" width="152" height="168" rx="12" fill={ink.tile.strong.fg} stroke={ink.onInkMuted}/>
  <G transform="translate(107.5 31) scale(5)" fill={ink.background}>
    {['0 0','14 0','0 14'].map(pos => <Path key={pos} transform={`translate(${pos})`} fillRule="evenodd" d="M0 0h7v7H0zM1 1h5v5H1zM2 2h3v3H2z"/>)}
    <Path d="M8 0h2v2H8zm3 1h2v4h-1V3h-1zM8 3h2v4H8zm3 3h2v2h-2zM0 8h4v1H0zm5 0h4v2H5zm5 1h3v2h-3zm4-1h2v2h-2zm3 0h4v1h-4zM0 10h2v3H1v-1H0zm3 0h1v2h2v1H3zm3 1h3v2H6zm3 1h5v3h-2v-2H9zm6-1h4v1h-3v2h-1zm5-1h1v5h-2v-2h1zM8 14h2v4H8zm3 2h2v3h-2zm3 0h4v2h-4zm3-3h1v2h-1zm2 3h2v4h-2zM8 19h2v2H8zm3 1h5v1h-5zm5-1h2v1h-2z"/>
  </G><SvgText x="160" y="164" fontFamily={type.label.fontFamily} fontSize={type.label.fontSize} fill={CAR_INK} textAnchor="middle">{t('art.code')}</SvgText>
  </Drawing>;
}

export function PhoneSettings({ glyph = 'settings', switches = true }: { glyph?: GlyphName; switches?: boolean }) {
  return <Drawing>
    <Rect x="100" y="6" width="120" height="188" rx="22" fill={ink.background} stroke={CAR_OFF.dark} strokeWidth="2"/>
    <Rect x="106" y="12" width="108" height="176" rx="17" fill={ink.surfaceRaised}/>
    <Circle cx="160" cy="21" r="4" fill={ink.background}/><Path stroke={ink.tile.strong.fg} d="M140 181h40"/>
    {switches ? <><G color={ink.car.light}><Glyph name={glyph} x={144} y={34} size={32}/></G>{[82,122].map(y => <G key={y} transform={`translate(71 ${y})`}><Rect width="178" height="36" rx="10" fill={ink.tile.soft.bg}/><Path stroke={ink.tile.strong.bg} strokeWidth="4" d="M14 14h68m-68 8h40"/><Rect x="129" y="8" width="35" height="20" rx="10" fill={ink.tile.strong.bg}/><Circle cx="154" cy="18" r="7" fill={ink.tile.strong.fg}/></G>)}</> : <>
    <G color={ink.car.light}><Glyph name={'person'} x={138} y={39} size={44}/></G>
    <Path d="M139 100h42m-53 16h64" stroke={ink.textSecondary} strokeWidth="5" strokeLinecap="round"/>
    <Rect x="124" y="139" width="72" height="19" rx="9" fill={ink.car.light}/><StatusBadge glyph={glyph}/></>}
  </Drawing>;
}

export function Envelope({ glyph = 'sms' }: { glyph?: GlyphName }) {
  return <Drawing>
    <Path fill={ink.tile.strong.bg} d="M68 81l92-60 92 60v92H68Z"/>
    <Rect x="90" y="31" width="140" height="120" rx="12" fill={ink.tile.soft.bg}/>
    <G color={CAR_INK}><Glyph name={glyph} x={140} y={52} size={40}/></G>
    <Path fill={ink.car.body} d="M68 81l92 52 92-52v82q0 12-12 12H80q-12 0-12-12Z"/>
    <Path fill={ink.car.light} d="M70 170l80-52q10-6 20 0l80 52q-3 5-10 5H80q-7 0-10-5Z"/>
  </Drawing>;
}

export function FilmStrip({ glyph = 'clip' }: { glyph?: GlyphName }) {
  return <Drawing>
    <Rect x="53" y="30" width="214" height="140" rx="16" fill={ink.background} stroke={CAR_OFF.dark}/>
  <Rect x="60" y="51" width="200" height="98" rx="6" fill={ink.surfaceRaised}/>
  {[38,155].map(y => <G key={y}>{Array.from({length:10},(_,i) => <Rect key={i} x={65+i*20} y={y} width="10" height="7" rx="2" fill={CAR_OFF.dark}/>)}</G>)}
  <Circle cx="160" cy="100" r="32" fill={ink.car.light}/><G color={CAR_INK}><Glyph name={glyph} x={144} y={84} size={32}/></G>
  </Drawing>;
}

export function RoadScene({ face = 'ok' }: { face?: Face }) {
  const { colors } = useTheme();
  return <View style={{ width: '100%', alignItems: 'center', paddingBottom: 28 }}>
    <Svg style={{ position: 'absolute', bottom: 0 }} width="100%" height={200} viewBox="0 0 352 200" preserveAspectRatio="none">
    
  <Path fill={colors.panel.calm.bg} d="M0 71Q69 37 130 53T235 49T352 54V200H0Z"/>
  <Path fill={colors.path.low} d="M0 99Q90 50 206 80T352 68V200H0Z"/>
  <Path fill={colors.path.band} d="M0 98Q60 122 191 93T352 91V200H0Z"/>
  <Path fill={colors.surfaceRaised} d="M0 200C6 128 321 132 180 75C342 122 147 138 352 200Z"/>
  <Path d="M158 200C127 146 325 126 180 75" fill="none" stroke={colors.text} strokeWidth="3" strokeDasharray="14 12"/>

    </Svg>
    <Car face={face} height={186} />
  </View>;
}

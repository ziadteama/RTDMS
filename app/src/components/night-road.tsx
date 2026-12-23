import Svg, { Circle, G, Path } from 'react-native-svg';

import { t } from '@/i18n';
import { palettes } from '@/theme';

// ADR-022. The custom lettering and mark are drawn on ink.
const ink = palettes.dark;

function Mark() {
  return <G fill={ink.car.light}>
    <Path fill="none" stroke={ink.car.light} strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" d="M57 39 A10.25 10.25 0 0 0 57 59.5 A10.25 10.25 0 0 1 57 80 H43"/>
    <Circle cx="62" cy="28" r="5"/>
  
  </G>;
}

export function NightRoad({ wordmark = false, width = wordmark ? 128 : 48 }: { wordmark?: boolean; width?: number }) {
  return (
    <Svg accessible accessibilityRole="image" accessibilityLabel={t('app.name')}
      width={width} height={wordmark ? width * 140 / 456 : width} viewBox={wordmark ? '119 31 456 140' : '0 0 108 108'}>
      {wordmark ? <G>
        <G transform="translate(161 100) scale(2.1) translate(-54 -54)" fill={ink.car.light}>
    <Mark />
  </G>
  <G fill={ink.onInk} transform="translate(256 47)">
    <Path d="M80 28 L63 32 C60 21 52 14 39 14 C28 14 20 19 20 27 C20 35 26 38 37 41 L54 46 C72 51 82 58 82 75 C82 95 65 108 41 108 C19 108 3 96 0 77 L18 74 C21 86 29 92 42 92 C55 92 64 86 64 77 C64 69 58 66 46 63 L28 58 C11 53 2 45 2 29 C2 10 18 -2 40 -2 C61 -2 76 9 80 28 Z"/>
    <Path fillRule="evenodd" d="M101 51 C104 34 117 25 137 25 C159 25 171 35 171 56 V106 H156 V95 C150 104 140 108 127 108 C110 108 99 98 99 84 C99 68 110 61 131 58 L154 55 C154 44 148 40 137 40 C127 40 120 44 118 55 Z M154 68 L134 71 C122 73 116 76 116 83 C116 90 121 94 130 94 C144 94 154 85 154 72 Z"/>
    <Path d="M196 106 V0 H213 V37 C218 29 227 25 238 25 C259 25 269 39 269 60 V106 H252 V62 C252 48 246 41 234 41 C221 41 213 50 213 65 V106 Z"/>
    <Path d="M295 28 H312 V106 H295 Z"/>
    <Path fill={ink.car.light} d="M293 4 A10.5 10.5 0 1 0 314 4 A10.5 10.5 0 1 0 293 4 Z"/>
  </G>

      </G> : <G transform="translate(54 54) scale(1.38) translate(-55 -54)"><Mark /></G>}
    </Svg>
  );
}

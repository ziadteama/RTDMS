import { View } from 'react-native';
import Svg, { Path } from 'react-native-svg';

import { t } from '@/i18n';
import { useTheme } from '@/theme';
import { Text } from './text';

const arc = 'M10 75a65 65 0 0 1 130 0';
const length = Math.PI * 65;

export function ScoreRing({ score }: { score: number | null }) {
  const { colors } = useTheme();
  const valid = score !== null && score >= 0 && score <= 100;
  return <View accessible accessibilityRole="image" style={{ width: 96, minHeight: 58, justifyContent: 'flex-end' }}
    accessibilityLabel={valid ? t('score.outOf', { score }) : t('score.unavailable')}>
    <Svg width={96} height={54} viewBox="0 0 150 84" style={{ position: 'absolute', top: 0 }}>
      <Path d={arc} fill="none" stroke={colors.separator} strokeWidth={10} strokeLinecap="round" />
      {valid && score > 0 && <Path d={arc} fill="none" stroke={colors.brand} strokeWidth={10}
        strokeLinecap="round" strokeDasharray={[length * score / 100, length]} />}
    </Svg>
    <Text variant="metric" align="center" numberOfLines={1} adjustsFontSizeToFit style={{ marginHorizontal: 10, marginTop: 16 }}>
      {valid ? score : t('common.unknown')}
    </Text>
  </View>;
}

import { ActivityIndicator } from 'react-native';
import { useReducedMotion } from 'react-native-reanimated';

import { t } from '@/i18n';
import { useTheme } from '@/theme';

import { Button } from './button';
import { TitleCard } from './flow';
import { Icon } from './icon';

type Props = { title: string; copy?: string } & (
  | { state: 'loading' | 'empty' }
  | { state: 'error'; retry?: () => void }
);

export function ContentState(props: Props) {
  const { colors } = useTheme();
  const reduced = useReducedMotion();
  return <TitleCard title={props.title} copy={props.copy}>
    {props.state === 'loading' && !reduced && <ActivityIndicator color={colors.text} accessibilityLabel={props.title} />}
    {props.state === 'error' && <Icon name="warning" color={colors.alert.continuous} />}
    {props.state === 'error' && props.retry && <Button title={t('common.retry')} onPress={props.retry} />}
  </TitleCard>;
}

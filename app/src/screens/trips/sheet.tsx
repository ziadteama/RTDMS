/** A bottom sheet with its own content (the shared sheets take only a sentence and buttons). */
import type { ReactNode } from 'react';
import { KeyboardAvoidingView, Modal, Pressable, ScrollView, StyleSheet, View } from 'react-native';

import { useInsets } from '@/components/panel';
import { t } from '@/i18n';
import { radius, spacing, useTheme } from '@/theme';

export function Sheet({ onClose, children }: { onClose: () => void; children: ReactNode }) {
  const { colors } = useTheme();
  const insets = useInsets();
  return (
    <Modal visible transparent animationType="none" statusBarTranslucent onRequestClose={onClose}>
      <KeyboardAvoidingView behavior="padding" style={{ flex: 1, justifyContent: 'flex-end' }} accessibilityViewIsModal>
        <Pressable accessibilityRole="button" accessibilityLabel={t('common.dismiss')} onPress={onClose}
          style={[StyleSheet.absoluteFill, { backgroundColor: colors.scrim }]} />
        <View style={{ maxHeight: '80%', backgroundColor: colors.surface, borderTopLeftRadius: radius.lg, borderTopRightRadius: radius.lg, paddingBottom: Math.max(insets.bottom, spacing.lg) }}>
          <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: spacing.gutter, gap: spacing.md }}>
            {children}
          </ScrollView>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

import type { PropsWithChildren } from 'react';
import { View } from 'react-native';
import { Text } from 'react-native-paper';
import { AppCard } from '../ui/AppCard';
import { colors, foundations } from '../../src/design/theme';

type GuideSectionProps = PropsWithChildren<{
  title: string;
  description?: string;
}>;

export function GuideSection({
  title,
  description,
  children,
}: GuideSectionProps) {
  return (
    <AppCard>
      <View style={{ gap: foundations.space.s }}>
        <Text
          accessibilityRole="header"
          variant="titleLarge"
          style={{ color: colors.text }}
        >
          {title}
        </Text>
        {description ? (
          <Text variant="bodyMedium" style={{ color: colors.mutedText }}>
            {description}
          </Text>
        ) : null}
        {children}
      </View>
    </AppCard>
  );
}

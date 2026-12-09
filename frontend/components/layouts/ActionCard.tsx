import { Link, type Href } from 'expo-router';
import { StyleSheet, View } from 'react-native';
import { AppButton } from '../ui/AppButton';
import { AppCard } from '../ui/AppCard';
import type { EchoIcon } from '../ui/IconBadge';
import { foundations } from '../../src/design/theme';
import { SectionHeading } from './AppPage';

export function ActionCard({
  title,
  description,
  icon,
  href,
  action,
}: {
  title: string;
  description: string;
  icon: EchoIcon;
  href: Href;
  action: string;
}) {
  return (
    <AppCard contentStyle={styles.content}>
      <View style={styles.info}>
        <SectionHeading title={title} description={description} icon={icon} />
      </View>
      <View style={styles.action}>
        <Link href={href} asChild>
          <AppButton kind="text" size="compact" icon="arrow-right">
            {action}
          </AppButton>
        </Link>
      </View>
    </AppCard>
  );
}

const styles = StyleSheet.create({
  content: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: foundations.space.s,
  },
  info: { flexBasis: 185, flexGrow: 1, flexShrink: 1, minWidth: 0 },
  action: { maxWidth: '100%' },
});

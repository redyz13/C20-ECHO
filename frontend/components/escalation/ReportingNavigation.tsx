import { Link } from 'expo-router';
import { View } from 'react-native';
import { layoutStyles } from '../layouts/AppPage';
import { AppButton } from '../ui/AppButton';

const destinations = [
  { id: 'alerts', label: 'Segnalazioni', href: '/supervisor/reporting/' },
  {
    id: 'escalation',
    label: 'Safe Escalation',
    href: '/supervisor/reporting/escalation',
  },
  {
    id: 'fallback',
    label: 'Report di fallback',
    href: '/supervisor/reporting/reviewed',
  },
] as const;

export function ReportingNavigation({
  active,
}: {
  active: (typeof destinations)[number]['id'];
}) {
  return (
    <View
      role="navigation"
      accessibilityLabel="Sezioni dei report"
      style={layoutStyles.actions}
    >
      {destinations.map((destination) => (
        <Link key={destination.id} href={destination.href} asChild>
          <AppButton
            kind={active === destination.id ? 'primary' : 'secondary'}
            accessibilityState={{ selected: active === destination.id }}
          >
            {destination.label}
          </AppButton>
        </Link>
      ))}
    </View>
  );
}

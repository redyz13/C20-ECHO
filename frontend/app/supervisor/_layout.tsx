import { Slot } from 'expo-router';
import { RoleLayout } from '../../components/layouts/RoleLayout';

export default function SupervisorLayout() {
  return (
    <RoleLayout role="supervisor">
      <Slot />
    </RoleLayout>
  );
}

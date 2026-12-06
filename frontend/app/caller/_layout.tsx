import { Slot } from 'expo-router';
import { RoleLayout } from '../../components/layouts/RoleLayout';

export default function CallerLayout() {
  return (
    <RoleLayout role="caller">
      <Slot />
    </RoleLayout>
  );
}

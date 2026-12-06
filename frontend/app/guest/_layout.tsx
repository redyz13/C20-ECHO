import { Slot } from 'expo-router';
import { RoleLayout } from '../../components/layouts/RoleLayout';

export default function GuestLayout() {
  return (
    <RoleLayout role="guest">
      <Slot />
    </RoleLayout>
  );
}

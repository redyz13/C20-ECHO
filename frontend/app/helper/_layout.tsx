import { Slot } from 'expo-router';
import { RoleLayout } from '../../components/layouts/RoleLayout';

export default function HelperLayout() {
  return (
    <RoleLayout role="helper">
      <Slot />
    </RoleLayout>
  );
}

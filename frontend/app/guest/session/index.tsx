import { SessionLayout } from '../../../components/layouts/SessionLayout';
import { RouteShell } from '../../../components/navigation/RouteShell';

export default function GuestSession() {
  return (
    <SessionLayout>
      <RouteShell title="Sessione di ascolto" />
    </SessionLayout>
  );
}
